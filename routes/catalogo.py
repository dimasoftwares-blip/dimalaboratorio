"""Catálogo del laboratorio: médicos referentes, áreas, exámenes,
parámetros/analitos y perfiles/paquetes."""
import json

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import current_user

from models import (db, Medico, AreaLaboratorio, Examen, ParametroExamen,
                    PerfilExamen, PerfilItem, registrar_log)
from routes.auth import staff, exigir_roles

bp = Blueprint('catalogo', __name__, url_prefix='/catalogo')


# ---------------------------------------------------------------------------
# Médicos referentes
# ---------------------------------------------------------------------------

@bp.route('/medicos')
@staff
def medicos():
    q = request.args.get('q', '').strip()
    query = Medico.query
    if q:
        like = f'%{q}%'
        query = query.filter(db.or_(
            Medico.nombre.ilike(like), Medico.apellido.ilike(like),
            Medico.especialidad.ilike(like), Medico.centro.ilike(like)))
    medicos = query.order_by(Medico.apellido, Medico.nombre).all()
    return render_template('catalogo/medicos.html', medicos=medicos, q=q)


@bp.route('/medicos/nuevo', methods=['GET', 'POST'])
@staff
def medico_nuevo():
    if request.method == 'POST':
        m = Medico(
            nombre=request.form.get('nombre', '').strip(),
            apellido=request.form.get('apellido', '').strip(),
            especialidad=request.form.get('especialidad', '').strip(),
            centro=request.form.get('centro', '').strip(),
            rif=request.form.get('rif', '').strip(),
            telefono=request.form.get('telefono', '').strip(),
            email=request.form.get('email', '').strip(),
            direccion=request.form.get('direccion', '').strip(),
        )
        if not m.nombre or not m.apellido:
            flash('Nombre y apellido son obligatorios.', 'danger')
            return render_template('catalogo/medico_form.html', medico=None)
        db.session.add(m)
        db.session.commit()
        registrar_log('crear', 'catalogo', f'Médico {m.nombre_completo}')
        flash('Médico registrado.', 'success')
        return redirect(url_for('catalogo.medicos'))
    return render_template('catalogo/medico_form.html', medico=None)


@bp.route('/medicos/<int:id>/editar', methods=['GET', 'POST'])
@staff
def medico_editar(id):
    m = db.session.get(Medico, id)
    if not m:
        flash('Médico no encontrado.', 'danger')
        return redirect(url_for('catalogo.medicos'))
    if request.method == 'POST':
        m.nombre = request.form.get('nombre', '').strip()
        m.apellido = request.form.get('apellido', '').strip()
        m.especialidad = request.form.get('especialidad', '').strip()
        m.centro = request.form.get('centro', '').strip()
        m.rif = request.form.get('rif', '').strip()
        m.telefono = request.form.get('telefono', '').strip()
        m.email = request.form.get('email', '').strip()
        m.direccion = request.form.get('direccion', '').strip()
        m.activo = bool(request.form.get('activo'))
        db.session.commit()
        flash('Médico actualizado.', 'success')
        return redirect(url_for('catalogo.medicos'))
    return render_template('catalogo/medico_form.html', medico=m)


# ---------------------------------------------------------------------------
# Áreas de laboratorio
# ---------------------------------------------------------------------------

@bp.route('/areas')
@staff
def areas():
    areas = AreaLaboratorio.query.order_by(AreaLaboratorio.orden, AreaLaboratorio.nombre).all()
    return render_template('catalogo/areas.html', areas=areas)


@bp.route('/areas/nueva', methods=['POST'])
@staff
def area_nueva():
    nombre = request.form.get('nombre', '').strip()
    if nombre:
        if AreaLaboratorio.query.filter_by(nombre=nombre).first():
            flash('Ya existe un área con ese nombre.', 'danger')
        else:
            db.session.add(AreaLaboratorio(
                nombre=nombre,
                descripcion=request.form.get('descripcion', '').strip(),
                orden=int(request.form.get('orden') or 0)))
            db.session.commit()
            flash('Área registrada.', 'success')
    return redirect(url_for('catalogo.areas'))


@bp.route('/areas/<int:id>/editar', methods=['POST'])
@staff
def area_editar(id):
    a = db.session.get(AreaLaboratorio, id)
    if a:
        a.nombre = request.form.get('nombre', a.nombre).strip()
        a.descripcion = request.form.get('descripcion', a.descripcion).strip()
        a.orden = int(request.form.get('orden') or a.orden or 0)
        a.activo = bool(request.form.get('activo'))
        db.session.commit()
        flash('Área actualizada.', 'success')
    return redirect(url_for('catalogo.areas'))


@bp.route('/areas/<int:id>/eliminar', methods=['POST'])
@staff
def area_eliminar(id):
    a = db.session.get(AreaLaboratorio, id)
    if a:
        if a.examenes:
            flash('No se puede eliminar: el área tiene exámenes asociados.', 'danger')
        else:
            db.session.delete(a)
            db.session.commit()
            flash('Área eliminada.', 'success')
    return redirect(url_for('catalogo.areas'))


# ---------------------------------------------------------------------------
# Exámenes y parámetros
# ---------------------------------------------------------------------------

@bp.route('/examenes')
@staff
def examenes():
    q = request.args.get('q', '').strip()
    area_id = request.args.get('area_id', type=int)
    query = Examen.query
    if q:
        like = f'%{q}%'
        query = query.filter(db.or_(Examen.nombre.ilike(like), Examen.codigo.ilike(like)))
    if area_id:
        query = query.filter_by(area_id=area_id)
    examenes = query.order_by(Examen.nombre).all()
    areas = AreaLaboratorio.query.order_by(AreaLaboratorio.orden).all()
    return render_template('catalogo/examenes.html', examenes=examenes, areas=areas, q=q, area_id=area_id)


def _guardar_examen_form(e=None):
    nuevo = e is None
    e = e or Examen()
    e.codigo = request.form.get('codigo', '').strip().upper()
    e.nombre = request.form.get('nombre', '').strip()
    e.area_id = int(request.form['area_id']) if request.form.get('area_id') else None
    e.tipo_muestra = request.form.get('tipo_muestra', '').strip()
    e.preparacion = request.form.get('preparacion', '').strip()
    e.tiempo_entrega = request.form.get('tiempo_entrega', '').strip()
    e.precio_usd = float(request.form.get('precio_usd') or 0)
    e.precio_bs = float(request.form.get('precio_bs') or 0)
    e.es_perfil = bool(request.form.get('es_perfil'))
    e.activo = bool(request.form.get('activo', 'on')) if request.method == 'POST' else e.activo
    return e, nuevo


@bp.route('/examenes/nuevo', methods=['GET', 'POST'])
@staff
def examen_nuevo():
    areas = AreaLaboratorio.query.order_by(AreaLaboratorio.orden).all()
    if request.method == 'POST':
        e, _ = _guardar_examen_form()
        if not e.codigo or not e.nombre:
            flash('Código y nombre son obligatorios.', 'danger')
            return render_template('catalogo/examen_form.html', examen=None, areas=areas)
        if Examen.query.filter_by(codigo=e.codigo).first():
            flash(f'El código {e.codigo} ya existe.', 'danger')
            return render_template('catalogo/examen_form.html', examen=None, areas=areas)
        db.session.add(e)
        db.session.commit()
        registrar_log('crear', 'catalogo', f'Examen {e.nombre} ({e.codigo})')
        flash('Examen registrado. Ahora puede agregar sus parámetros.', 'success')
        return redirect(url_for('catalogo.examen_editar', id=e.id))
    return render_template('catalogo/examen_form.html', examen=None, areas=areas)


@bp.route('/examenes/<int:id>/editar', methods=['GET', 'POST'])
@staff
def examen_editar(id):
    e = db.session.get(Examen, id)
    if not e:
        flash('Examen no encontrado.', 'danger')
        return redirect(url_for('catalogo.examenes'))
    areas = AreaLaboratorio.query.order_by(AreaLaboratorio.orden).all()
    if request.method == 'POST':
        _guardar_examen_form(e)
        dup = Examen.query.filter(Examen.codigo == e.codigo, Examen.id != e.id).first()
        if dup:
            flash(f'El código {e.codigo} ya está en uso.', 'danger')
            return render_template('catalogo/examen_form.html', examen=e, areas=areas)
        db.session.commit()
        flash('Examen actualizado.', 'success')
        return redirect(url_for('catalogo.examenes'))
    return render_template('catalogo/examen_form.html', examen=e, areas=areas)


@bp.route('/examenes/<int:id>/eliminar', methods=['POST'])
@staff
def examen_eliminar(id):
    e = db.session.get(Examen, id)
    if e:
        e.activo = False
        db.session.commit()
        registrar_log('eliminar', 'catalogo', f'Examen {e.nombre} desactivado')
        flash('Examen desactivado.', 'success')
    return redirect(url_for('catalogo.examenes'))


# --- Parámetros del examen -------------------------------------------------

@bp.route('/examenes/<int:id>/parametros/nuevo', methods=['POST'])
@staff
def parametro_nuevo(id):
    e = db.session.get(Examen, id)
    if not e:
        return redirect(url_for('catalogo.examenes'))
    p = ParametroExamen(
        examen_id=e.id,
        nombre=request.form.get('nombre', '').strip(),
        unidad=request.form.get('unidad', '').strip(),
        tipo_resultado=request.form.get('tipo_resultado', 'numerico'),
        opciones=request.form.get('opciones', '').strip(),
        ref_min=_float_o_none(request.form.get('ref_min')),
        ref_max=_float_o_none(request.form.get('ref_max')),
        critico_min=_float_o_none(request.form.get('critico_min')),
        critico_max=_float_o_none(request.form.get('critico_max')),
        rangos_json=request.form.get('rangos_json', '').strip(),
        orden=int(request.form.get('orden') or (len(e.parametros) + 1)),
    )
    if p.nombre:
        if p.tipo_resultado == 'seleccion' and p.opciones:
            # validar JSON o convertir "a, b, c" en lista
            try:
                json.loads(p.opciones)
            except Exception:
                p.opciones = json.dumps([x.strip() for x in p.opciones.split(',') if x.strip()])
        if p.rangos_json:
            try:
                json.loads(p.rangos_json)
            except Exception:
                flash('El JSON de rangos por edad/sexo no es válido.', 'danger')
                return redirect(url_for('catalogo.examen_editar', id=e.id))
        db.session.add(p)
        db.session.commit()
        flash('Parámetro agregado.', 'success')
    return redirect(url_for('catalogo.examen_editar', id=e.id))


@bp.route('/parametros/<int:id>/editar', methods=['POST'])
@staff
def parametro_editar(id):
    p = db.session.get(ParametroExamen, id)
    if not p:
        return redirect(url_for('catalogo.examenes'))
    p.nombre = request.form.get('nombre', p.nombre).strip()
    p.unidad = request.form.get('unidad', '').strip()
    p.tipo_resultado = request.form.get('tipo_resultado', 'numerico')
    p.opciones = request.form.get('opciones', '').strip()
    p.ref_min = _float_o_none(request.form.get('ref_min'))
    p.ref_max = _float_o_none(request.form.get('ref_max'))
    p.critico_min = _float_o_none(request.form.get('critico_min'))
    p.critico_max = _float_o_none(request.form.get('critico_max'))
    p.rangos_json = request.form.get('rangos_json', '').strip()
    p.orden = int(request.form.get('orden') or p.orden or 0)
    db.session.commit()
    flash('Parámetro actualizado.', 'success')
    return redirect(url_for('catalogo.examen_editar', id=p.examen_id))


@bp.route('/parametros/<int:id>/eliminar', methods=['POST'])
@staff
def parametro_eliminar(id):
    p = db.session.get(ParametroExamen, id)
    if p:
        examen_id = p.examen_id
        db.session.delete(p)
        db.session.commit()
        flash('Parámetro eliminado.', 'success')
        return redirect(url_for('catalogo.examen_editar', id=examen_id))
    return redirect(url_for('catalogo.examenes'))


def _float_o_none(v):
    try:
        return float(str(v).replace(',', '.')) if v not in (None, '') else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Perfiles / paquetes
# ---------------------------------------------------------------------------

@bp.route('/perfiles')
@staff
def perfiles():
    perfiles = PerfilExamen.query.order_by(PerfilExamen.nombre).all()
    return render_template('catalogo/perfiles.html', perfiles=perfiles)


@bp.route('/perfiles/nuevo', methods=['GET', 'POST'])
@staff
def perfil_nuevo():
    examenes = Examen.query.filter_by(activo=True).order_by(Examen.nombre).all()
    if request.method == 'POST':
        p = PerfilExamen(
            nombre=request.form.get('nombre', '').strip(),
            descripcion=request.form.get('descripcion', '').strip(),
            preparacion=request.form.get('preparacion', '').strip(),
            tiempo_entrega=request.form.get('tiempo_entrega', '').strip(),
            precio_usd=float(request.form.get('precio_usd') or 0),
            precio_bs=float(request.form.get('precio_bs') or 0),
        )
        if not p.nombre:
            flash('El nombre del perfil es obligatorio.', 'danger')
            return render_template('catalogo/perfil_form.html', perfil=None, examenes=examenes)
        db.session.add(p)
        db.session.flush()
        for eid in request.form.getlist('examen_ids'):
            db.session.add(PerfilItem(perfil_id=p.id, examen_id=int(eid)))
        db.session.commit()
        flash('Perfil registrado.', 'success')
        return redirect(url_for('catalogo.perfiles'))
    return render_template('catalogo/perfil_form.html', perfil=None, examenes=examenes)


@bp.route('/perfiles/<int:id>/editar', methods=['GET', 'POST'])
@staff
def perfil_editar(id):
    p = db.session.get(PerfilExamen, id)
    if not p:
        flash('Perfil no encontrado.', 'danger')
        return redirect(url_for('catalogo.perfiles'))
    examenes = Examen.query.filter_by(activo=True).order_by(Examen.nombre).all()
    if request.method == 'POST':
        p.nombre = request.form.get('nombre', p.nombre).strip()
        p.descripcion = request.form.get('descripcion', '').strip()
        p.preparacion = request.form.get('preparacion', '').strip()
        p.tiempo_entrega = request.form.get('tiempo_entrega', '').strip()
        p.precio_usd = float(request.form.get('precio_usd') or 0)
        p.precio_bs = float(request.form.get('precio_bs') or 0)
        p.activo = bool(request.form.get('activo', 'on'))
        # Reemplazar ítems
        PerfilItem.query.filter_by(perfil_id=p.id).delete()
        for eid in request.form.getlist('examen_ids'):
            db.session.add(PerfilItem(perfil_id=p.id, examen_id=int(eid)))
        db.session.commit()
        flash('Perfil actualizado.', 'success')
        return redirect(url_for('catalogo.perfiles'))
    return render_template('catalogo/perfil_form.html', perfil=p, examenes=examenes)


@bp.route('/perfiles/<int:id>/eliminar', methods=['POST'])
@staff
def perfil_eliminar(id):
    p = db.session.get(PerfilExamen, id)
    if p:
        p.activo = False
        db.session.commit()
        flash('Perfil desactivado.', 'success')
    return redirect(url_for('catalogo.perfiles'))
