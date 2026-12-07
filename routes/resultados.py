"""Carga, cálculo de alertas y validación de resultados de laboratorio."""
from datetime import datetime

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, jsonify)
from flask_login import current_user

from models import (db, OrdenLaboratorio, OrdenItem, ResultadoExamen,
                    ResultadoValor, ParametroExamen, Examen, Paciente,
                    registrar_log)
from routes.auth import staff, exigir_roles

bp = Blueprint('resultados', __name__, url_prefix='/resultados')

ESTADOS_FLUJO = ['pendiente_muestra', 'muestra_tomada', 'en_proceso', 'validado']


def examenes_de_item(item):
    """Exámenes evaluables de un ítem (perfiles se expanden a componentes)."""
    if item.tipo == 'perfil' and item.perfil:
        return [pi.examen for pi in item.perfil.items if pi.examen]
    return [item.examen] if item.examen else []


def _get_o_crear_resultado(item, examen):
    r = ResultadoExamen.query.filter_by(orden_item_id=item.id, examen_id=examen.id).first()
    if not r:
        r = ResultadoExamen(orden_item_id=item.id, examen_id=examen.id,
                            estado='borrador', usuario_carga_id=current_user.id)
        db.session.add(r)
        db.session.flush()
    return r


def _calcular_alerta(parametro, valor_texto, edad, sexo):
    """Devuelve (alerta, valor_numerico, flag)."""
    alerta, flag = '', None
    if parametro.tipo_resultado == 'numerico':
        try:
            valor_numerico = float(str(valor_texto).replace(',', '.'))
        except (TypeError, ValueError):
            valor_numerico = None
        if valor_numerico is not None:
            ref_min, ref_max, c_min, c_max = parametro.rango_aplicable(edad, sexo)
            if c_min is not None and valor_numerico < c_min:
                alerta, flag = 'critico_bajo', 'LL'
            elif c_max is not None and valor_numerico > c_max:
                alerta, flag = 'critico_alto', 'HH'
            elif ref_min is not None and valor_numerico < ref_min:
                alerta, flag = 'bajo', 'L'
            elif ref_max is not None and valor_numerico > ref_max:
                alerta, flag = 'alto', 'H'
            else:
                alerta = 'normal'
            return alerta, valor_numerico, flag
    return alerta, None, flag


@bp.route('/')
@staff
def index():
    q = request.args.get('q', '').strip()
    estado = request.args.get('estado', '')
    query = OrdenLaboratorio.query.filter(OrdenLaboratorio.estado.in_(ESTADOS_FLUJO))
    if estado:
        query = query.filter_by(estado=estado)
    if q:
        like = f'%{q}%'
        query = query.join(Paciente).filter(
            db.or_(Paciente.cedula.ilike(like), Paciente.nombre.ilike(like),
                   Paciente.apellido.ilike(like),
                   OrdenLaboratorio.correlativo.ilike(like)))
    ordenes = query.order_by(OrdenLaboratorio.fecha.desc()).limit(200).all()
    return render_template('resultados/index.html', ordenes=ordenes, q=q, estado=estado)


@bp.route('/orden/<int:orden_id>')
@staff
def orden(orden_id):
    orden = db.session.get(OrdenLaboratorio, orden_id)
    if not orden:
        flash('Orden no encontrada.', 'danger')
        return redirect(url_for('resultados.index'))
    edad = orden.paciente.edad if orden.paciente else None
    sexo = orden.paciente.sexo_clave if orden.paciente else ''

    secciones = []
    for item in orden.items:
        for examen in examenes_de_item(item):
            res = ResultadoExamen.query.filter_by(
                orden_item_id=item.id, examen_id=examen.id).first()
            valores = {v.parametro_id: v for v in res.valores} if res else {}
            secciones.append({
                'item': item, 'examen': examen, 'resultado': res,
                'parametros': examen.parametros,
                'valores': valores,
            })
    return render_template('resultados/captura.html', orden=orden,
                           secciones=secciones, edad=edad, sexo=sexo)


@bp.route('/orden/<int:orden_id>/guardar', methods=['POST'])
@staff
def guardar(orden_id):
    orden = db.session.get(OrdenLaboratorio, orden_id)
    if not orden:
        return redirect(url_for('resultados.index'))
    paciente = orden.paciente
    edad = paciente.edad if paciente else None
    sexo = paciente.sexo_clave if paciente else ''

    guardados = 0
    for item in orden.items:
        for examen in examenes_de_item(item):
            res = _get_o_crear_resultado(item, examen)
            if res.estado == 'validado':
                continue  # no sobrescribir resultados validados
            # observaciones del examen
            obs_key = f'obs_{res.id}'
            res.observaciones = request.form.get(obs_key, res.observaciones or '')
            for p in examen.parametros:
                campo = f'p_{p.id}'
                if campo not in request.form:
                    continue
                valor_texto = request.form.get(campo, '').strip()
                obs = request.form.get(f'po_{p.id}', '').strip()
                alerta, valor_num, flag = _calcular_alerta(p, valor_texto, edad, sexo)
                v = ResultadoValor.query.filter_by(
                    resultado_examen_id=res.id, parametro_id=p.id).first()
                if v is None:
                    v = ResultadoValor(resultado_examen_id=res.id, parametro_id=p.id)
                    db.session.add(v)
                v.valor = valor_texto
                v.valor_numerico = valor_num
                v.alerta = alerta
                v.flag = flag
                v.observacion = obs
                guardados += 1
            if res.estado == 'borrador':
                res.usuario_carga_id = current_user.id
                res.fecha_carga = datetime.now()
            db.session.flush()

    # actualizar estado de la orden si corresponde
    if orden.estado == 'pendiente_muestra':
        orden.estado = 'en_proceso'
    db.session.commit()
    registrar_log('actualizar', 'resultados', f'Resultados orden {orden.correlativo} guardados')
    flash(f'Resultados guardados ({guardados} valores).', 'success')
    return redirect(url_for('resultados.orden', orden_id=orden.id))


@bp.route('/resultado/<int:rid>/validar', methods=['POST'])
@exigir_roles('administrador', 'bioanalista')
def validar(rid):
    res = db.session.get(ResultadoExamen, rid)
    if res and res.estado != 'validado':
        res.estado = 'validado'
        res.usuario_validacion_id = current_user.id
        res.fecha_validacion = datetime.now()
        # propagar a ítem
        item = res.orden_item
        if item:
            estados_items = [r.estado for r in item.resultados]
            if estados_items and all(e == 'validado' for e in estados_items):
                item.estado_resultado = 'validado'
        # si todos los ítems están validados -> orden lista
        orden = res.orden_item.orden if res.orden_item else None
        if orden:
            items_pend = [i for i in orden.items
                          if any(r.estado != 'validado' for r in i.resultados) or not i.resultados]
            if not items_pend:
                orden.estado = 'validado'
        db.session.commit()
        flash('Resultado validado por el bioanalista.', 'success')
    return redirect(url_for('resultados.orden', orden_id=res.orden_item.orden_id) if res and res.orden_item else redirect(url_for('resultados.index')))


@bp.route('/resultado/<int:rid>/reabrir', methods=['POST'])
@exigir_roles('administrador', 'bioanalista')
def reabrir(rid):
    res = db.session.get(ResultadoExamen, rid)
    if res and res.estado == 'validado':
        res.estado = 'borrador'
        res.usuario_validacion_id = None
        res.fecha_validacion = None
        item = res.orden_item
        if item:
            item.estado_resultado = 'borrador'
        orden = item.orden if item else None
        if orden and orden.estado == 'validado':
            orden.estado = 'en_proceso'
        db.session.commit()
        flash('Resultado reabierto a borrador.', 'warning')
    return redirect(url_for('resultados.orden', orden_id=res.orden_item.orden_id) if res and res.orden_item else redirect(url_for('resultados.index')))


@bp.route('/<int:orden_id>/entregar', methods=['POST'])
@staff
def entregar(orden_id):
    orden = db.session.get(OrdenLaboratorio, orden_id)
    if not orden:
        return redirect(url_for('resultados.index'))
    if orden.estado == 'validado':
        orden.estado = 'entregado'
        ahora = datetime.now()
        for item in orden.items:
            for r in item.resultados:
                if r.estado == 'validado':
                    r.estado = 'entregado'
                    r.usuario_entrega_id = current_user.id
                    r.fecha_entrega = ahora
            item.estado_resultado = 'entregado'
        db.session.commit()
        registrar_log('entregar', 'resultados', f'Orden {orden.correlativo} entregada')
        flash('Orden marcada como entregada.', 'success')
    else:
        flash('Solo se pueden entregar órdenes en estado Validado.', 'warning')
    return redirect(url_for('resultados.orden', orden_id=orden.id))


@bp.route('/api/alerta', methods=['POST'])
def api_alerta():
    """Cálculo de alerta en vivo para la interfaz de captura."""
    data = request.get_json(force=True) or {}
    try:
        p = ParametroExamen(
            tipo_resultado=data.get('tipo_resultado', 'numerico'),
            ref_min=_f(data.get('ref_min')), ref_max=_f(data.get('ref_max')),
            critico_min=_f(data.get('critico_min')), critico_max=_f(data.get('critico_max')),
            rangos_json=data.get('rangos_json') or '')
        alerta, _, flag = _calcular_alerta(
            p, data.get('valor', ''), _f(data.get('edad')), data.get('sexo', ''))
        return jsonify({'alerta': alerta, 'flag': flag})
    except Exception:
        return jsonify({'alerta': '', 'flag': ''})


def _f(v):
    try:
        return float(str(v).replace(',', '.')) if v not in (None, '') else None
    except (TypeError, ValueError):
        return None
