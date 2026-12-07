"""Órdenes de laboratorio: creación, estados del flujo, ticket."""
from datetime import datetime

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, jsonify)
from flask_login import current_user

from models import (db, OrdenLaboratorio, OrdenItem, Paciente, Medico, Examen,
                    PerfilExamen, PerfilItem, Empresa, Factura, FacturaItem,
                    ESTADOS_ORDEN, registrar_log)
from routes.auth import staff, exigir_roles

bp = Blueprint('ordenes', __name__, url_prefix='/ordenes')


@bp.route('/')
@staff
def index():
    estado = request.args.get('estado', '')
    q = request.args.get('q', '').strip()
    query = OrdenLaboratorio.query
    if estado:
        query = query.filter_by(estado=estado)
    if q:
        like = f'%{q}%'
        query = query.join(Paciente).filter(
            db.or_(Paciente.cedula.ilike(like), Paciente.nombre.ilike(like),
                   Paciente.apellido.ilike(like),
                   OrdenLaboratorio.correlativo.ilike(like)))
    ordenes = query.order_by(OrdenLaboratorio.fecha.desc()).limit(300).all()
    return render_template('ordenes/index.html', ordenes=ordenes,
                           estado=estado, q=q, estados=ESTADOS_ORDEN)


def _siguiente_correlativo(prefijo, contador):
    return f'{prefijo}{contador:06d}'


@bp.route('/nueva', methods=['GET', 'POST'])
@staff
def nueva():
    pacientes = Paciente.query.filter_by(activo=True).order_by(
        Paciente.apellido, Paciente.nombre).limit(500).all()
    medicos = Medico.query.filter_by(activo=True).order_by(
        Medico.apellido, Medico.nombre).all()
    examenes = Examen.query.filter_by(activo=True).order_by(Examen.nombre).all()
    perfiles = PerfilExamen.query.filter_by(activo=True).order_by(
        PerfilExamen.nombre).all()

    if request.method == 'POST':
        paciente_id = request.form.get('paciente_id', type=int)
        if not paciente_id:
            flash('Debe seleccionar un paciente.', 'danger')
            return render_template('ordenes/nueva.html', pacientes=pacientes,
                                   medicos=medicos, examenes=examenes,
                                   perfiles=perfiles)
        paciente = db.session.get(Paciente, paciente_id)
        if not paciente:
            flash('Paciente no válido.', 'danger')
            return redirect(url_for('ordenes.nueva'))

        emp = Empresa.get()
        emp.correlativo_orden = (emp.correlativo_orden or 0) + 1
        orden = OrdenLaboratorio(
            correlativo=_siguiente_correlativo(emp.prefijo_orden, emp.correlativo_orden),
            paciente_id=paciente.id,
            medico_id=request.form.get('medico_id', type=int) or None,
            usuario_id=current_user.id,
            fecha=datetime.now(),
            prioridad=request.form.get('prioridad', 'rutina'),
            indicacion=request.form.get('indicacion', '').strip(),
            observaciones=request.form.get('observaciones', '').strip(),
        )
        db.session.add(orden)
        db.session.flush()

        tasa = emp.tasa_usd_bs or 0
        total_usd = total_bs = 0.0

        # Ítems: exámenes individuales (checkbox examenes_ids[])
        for eid in request.form.getlist('examen_ids'):
            ex = db.session.get(Examen, int(eid))
            if not ex or not ex.activo:
                continue
            precio_usd = ex.precio_usd or 0
            precio_bs = ex.precio_bs or (precio_usd * tasa if tasa else 0)
            db.session.add(OrdenItem(
                orden_id=orden.id, tipo='examen', examen_id=ex.id,
                precio_usd=precio_usd, precio_bs=precio_bs))
            total_usd += precio_usd
            total_bs += precio_bs

        # Ítems: perfiles (checkbox perfil_ids[])
        for pid in request.form.getlist('perfil_ids'):
            pf = db.session.get(PerfilExamen, int(pid))
            if not pf or not pf.activo:
                continue
            precio_usd = pf.precio_usd or 0
            precio_bs = pf.precio_bs or (precio_usd * tasa if tasa else 0)
            db.session.add(OrdenItem(
                orden_id=orden.id, tipo='perfil', perfil_id=pf.id,
                precio_usd=precio_usd, precio_bs=precio_bs))
            total_usd += precio_usd
            total_bs += precio_bs

        if not orden.items:
            db.session.rollback()
            flash('Debe seleccionar al menos un examen o perfil.', 'danger')
            return render_template('ordenes/nueva.html', pacientes=pacientes,
                                   medicos=medicos, examenes=examenes,
                                   perfiles=perfiles)

        orden.total_usd = round(total_usd, 2)
        orden.total_bs = round(total_bs, 2)
        db.session.commit()
        registrar_log('crear', 'ordenes', f'Orden {orden.correlativo} - {paciente.nombre_completo}')
        flash(f'Orden {orden.correlativo} creada correctamente.', 'success')
        return redirect(url_for('ordenes.detalle', id=orden.id))

    return render_template('ordenes/nueva.html', pacientes=pacientes,
                           medicos=medicos, examenes=examenes,
                           perfiles=perfiles)


@bp.route('/<int:id>')
@staff
def detalle(id):
    orden = db.session.get(OrdenLaboratorio, id)
    if not orden:
        flash('Orden no encontrada.', 'danger')
        return redirect(url_for('ordenes.index'))
    return render_template('ordenes/detalle.html', orden=orden,
                           estados=ESTADOS_ORDEN)


@bp.route('/<int:id>/estado', methods=['POST'])
@staff
def cambiar_estado(id):
    orden = db.session.get(OrdenLaboratorio, id)
    if not orden:
        return redirect(url_for('ordenes.index'))
    nuevo = request.form.get('estado')
    validos = dict(ESTADOS_ORDEN)
    if nuevo in validos:
        orden.estado = nuevo
        db.session.commit()
        registrar_log('estado', 'ordenes', f'Orden {orden.correlativo} -> {validos[nuevo]}')
        flash(f'Estado actualizado: {validos[nuevo]}.', 'success')
    return redirect(url_for('ordenes.detalle', id=orden.id))


@bp.route('/<int:id>/ticket')
@staff
def ticket(id):
    """Ticket/resumen imprimible de la solicitud."""
    orden = db.session.get(OrdenLaboratorio, id)
    if not orden:
        flash('Orden no encontrada.', 'danger')
        return redirect(url_for('ordenes.index'))
    return render_template('ordenes/ticket.html', orden=orden)


@bp.route('/<int:id>/facturar', methods=['POST'])
@staff
def facturar(id):
    """Genera una factura preliminar a partir de la orden."""
    orden = db.session.get(OrdenLaboratorio, id)
    if not orden:
        return redirect(url_for('ordenes.index'))
    if orden.factura:
        flash('La orden ya tiene una factura asociada.', 'warning')
        return redirect(url_for('facturacion.detalle', id=orden.factura.id))

    emp = Empresa.get()
    emp.correlativo_factura = (emp.correlativo_factura or 0) + 1
    factura = Factura(
        correlativo=_siguiente_correlativo(emp.prefijo_factura, emp.correlativo_factura),
        numero_control='',
        paciente_id=orden.paciente_id,
        orden_id=orden.id,
        usuario_id=current_user.id,
        rif_cliente=orden.paciente.cedula,
        razon_social_cliente=orden.paciente.nombre_completo,
        telefono_cliente=orden.paciente.telefono,
        subtotal_usd=orden.total_usd,
        subtotal_bs=orden.total_bs,
        iva_pct=0.0 if emp.servicios_exentos_iva else (emp.alicuota_iva or 0),
    )
    # IVA sobre subtotal (si aplica)
    factura.iva_usd = round(factura.subtotal_usd * factura.iva_pct / 100, 2)
    factura.total_usd = round(factura.subtotal_usd + factura.iva_usd, 2)
    tasa = emp.tasa_usd_bs or 0
    factura.total_bs = round(factura.subtotal_bs + factura.subtotal_bs * factura.iva_pct / 100, 2) if tasa else 0
    db.session.add(factura)
    db.session.flush()

    # Expandir ítems: perfiles se desglosan en sus exámenes para trazabilidad
    for item in orden.items:
        if item.tipo == 'perfil' and item.perfil:
            for pi in item.perfil.items:
                ex = pi.examen
                precio = ex.precio_usd or 0
                db.session.add(FacturaItem(
                    factura_id=factura.id,
                    descripcion=f'{item.perfil.nombre} — {ex.nombre}',
                    cantidad=item.cantidad,
                    precio_unit_usd=precio,
                    precio_unit_bs=ex.precio_bs or round(precio * tasa, 2),
                    subtotal_usd=round(precio * item.cantidad, 2),
                    subtotal_bs=round((ex.precio_bs or precio * tasa) * item.cantidad, 2),
                    exonerado=emp.servicios_exentos_iva,
                ))
        else:
            db.session.add(FacturaItem(
                factura_id=factura.id,
                descripcion=item.nombre,
                cantidad=item.cantidad,
                precio_unit_usd=item.precio_usd,
                precio_unit_bs=item.precio_bs,
                subtotal_usd=round(item.precio_usd * item.cantidad, 2),
                subtotal_bs=round(item.precio_bs * item.cantidad, 2),
                exonerado=emp.servicios_exentos_iva,
            ))
    db.session.commit()
    registrar_log('crear', 'facturacion', f'Factura {factura.correlativo} desde orden {orden.correlativo}')
    flash(f'Factura {factura.correlativo} generada.', 'success')
    return redirect(url_for('facturacion.detalle', id=factura.id))


@bp.route('/<int:id>/anular', methods=['POST'])
@staff
def anular(id):
    orden = db.session.get(OrdenLaboratorio, id)
    if orden and orden.estado != 'anulado':
        orden.estado = 'anulado'
        db.session.commit()
        registrar_log('anular', 'ordenes', f'Orden {orden.correlativo} anulada')
        flash('Orden anulada.', 'warning')
    return redirect(url_for('ordenes.detalle', id=id))
