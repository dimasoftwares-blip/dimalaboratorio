"""Facturación, cobros y control de saldos (métodos de pago Venezuela)."""
from datetime import datetime

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, jsonify)
from flask_login import current_user

from models import (db, Factura, FacturaItem, Pago, Paciente, Medico, Examen,
                    PerfilExamen, Empresa, METODOS_PAGO_DEFAULT, registrar_log)
from routes.auth import staff, exigir_roles

bp = Blueprint('facturacion', __name__, url_prefix='/facturacion')


def _siguiente_correlativo(prefijo, contador):
    return f'{prefijo}{contador:06d}'


def _metodos_pago():
    emp = Empresa.get()
    metodos = [m.strip() for m in (emp.metodos_pago or '').split(',') if m.strip()]
    return metodos or METODOS_PAGO_DEFAULT


@bp.route('/')
@staff
def index():
    estado = request.args.get('estado', '')
    q = request.args.get('q', '').strip()
    query = Factura.query
    if estado:
        query = query.filter_by(estado=estado)
    if q:
        like = f'%{q}%'
        query = query.join(Paciente).filter(db.or_(
            Paciente.cedula.ilike(like), Paciente.nombre.ilike(like),
            Paciente.apellido.ilike(like), Factura.correlativo.ilike(like),
            Factura.rif_cliente.ilike(like)))
    facturas = query.order_by(Factura.fecha.desc()).limit(300).all()
    return render_template('facturacion/index.html', facturas=facturas,
                           estado=estado, q=q,
                           estados=['pendiente', 'pagada', 'credito', 'anulada'])


@bp.route('/nueva', methods=['GET', 'POST'])
@staff
def nueva():
    pacientes = Paciente.query.filter_by(activo=True).order_by(
        Paciente.apellido, Paciente.nombre).limit(500).all()
    examenes = Examen.query.filter_by(activo=True).order_by(Examen.nombre).all()
    perfiles = PerfilExamen.query.filter_by(activo=True).order_by(PerfilExamen.nombre).all()
    emp = Empresa.get()

    if request.method == 'POST':
        paciente_id = request.form.get('paciente_id', type=int)
        if not paciente_id:
            flash('Debe seleccionar un paciente.', 'danger')
            return redirect(url_for('facturacion.nueva'))
        paciente = db.session.get(Paciente, paciente_id)

        emp.correlativo_factura = (emp.correlativo_factura or 0) + 1
        factura = Factura(
            correlativo=_siguiente_correlativo(emp.prefijo_factura, emp.correlativo_factura),
            numero_control=request.form.get('numero_control', '').strip(),
            paciente_id=paciente.id,
            usuario_id=current_user.id,
            rif_cliente=request.form.get('rif_cliente', '').strip() or paciente.cedula,
            razon_social_cliente=request.form.get('razon_social_cliente', '').strip() or paciente.nombre_completo,
            direccion_cliente=request.form.get('direccion_cliente', '').strip(),
            telefono_cliente=request.form.get('telefono_cliente', '').strip() or paciente.telefono,
            descuento_pct=float(request.form.get('descuento_pct') or 0),
            exonerado=bool(request.form.get('exonerado')),
            motivo_exoneracion=request.form.get('motivo_exoneracion', '').strip(),
            observaciones=request.form.get('observaciones', '').strip(),
            iva_pct=0.0 if (emp.servicios_exentos_iva or request.form.get('exonerado')) else (emp.alicuota_iva or 0),
        )
        db.session.add(factura)
        db.session.flush()

        tasa = emp.tasa_usd_bs or 0
        subtotal_usd = subtotal_bs = 0.0
        for eid in request.form.getlist('examen_ids'):
            ex = db.session.get(Examen, int(eid))
            if not ex or not ex.activo:
                continue
            cant = float(request.form.get(f'cant_{eid}') or 1)
            precio_usd = float(request.form.get(f'precio_{eid}') or ex.precio_usd or 0)
            precio_bs = precio_usd * tasa if tasa else 0
            db.session.add(FacturaItem(
                factura_id=factura.id, descripcion=ex.nombre, cantidad=cant,
                precio_unit_usd=precio_usd, precio_unit_bs=precio_bs,
                subtotal_usd=round(precio_usd * cant, 2),
                subtotal_bs=round(precio_bs * cant, 2),
                exonerado=factura.iva_pct == 0))
            subtotal_usd += precio_usd * cant
            subtotal_bs += precio_bs * cant

        factura.subtotal_usd = round(subtotal_usd, 2)
        factura.subtotal_bs = round(subtotal_bs, 2)
        factura.descuento_usd = round(subtotal_usd * factura.descuento_pct / 100, 2)
        base = factura.subtotal_usd - factura.descuento_usd
        factura.iva_usd = round(base * factura.iva_pct / 100, 2)
        factura.total_usd = round(base + factura.iva_usd, 2)
        factura.total_bs = round((subtotal_bs - subtotal_bs * factura.descuento_pct / 100)
                                 * (1 + factura.iva_pct / 100), 2) if tasa else 0
        db.session.commit()
        registrar_log('crear', 'facturacion', f'Factura manual {factura.correlativo}')
        flash(f'Factura {factura.correlativo} creada.', 'success')
        return redirect(url_for('facturacion.detalle', id=factura.id))

    return render_template('facturacion/nueva.html', pacientes=pacientes,
                           examenes=examenes, perfiles=perfiles, emp=emp)


@bp.route('/<int:id>')
@staff
def detalle(id):
    factura = db.session.get(Factura, id)
    if not factura:
        flash('Factura no encontrada.', 'danger')
        return redirect(url_for('facturacion.index'))
    return render_template('facturacion/detalle.html', factura=factura,
                           metodos_pago=_metodos_pago())


@bp.route('/<int:id>/pagar', methods=['POST'])
@staff
def pagar(id):
    factura = db.session.get(Factura, id)
    if not factura or factura.estado == 'anulada':
        return redirect(url_for('facturacion.index'))
    emp = Empresa.get()
    metodo = request.form.get('metodo', 'Efectivo USD')
    moneda = request.form.get('moneda', 'USD')
    try:
        monto_usd = float(str(request.form.get('monto_usd', '0')).replace(',', '.'))
    except ValueError:
        monto_usd = 0.0
    monto_bs = float(str(request.form.get('monto_bs', '0')).replace(',', '.')) if request.form.get('monto_bs') else 0.0
    if monto_usd <= 0 and monto_bs <= 0:
        flash('Indique un monto válido.', 'danger')
        return redirect(url_for('facturacion.detalle', id=id))
    # conversión: si paga en Bs, registrar equivalente en USD con la tasa
    if moneda == 'VES' and monto_usd == 0 and emp.tasa_usd_bs:
        monto_usd = round(monto_bs / emp.tasa_usd_bs, 2)
    if moneda == 'USD' and monto_bs == 0 and emp.tasa_usd_bs:
        monto_bs = round(monto_usd * emp.tasa_usd_bs, 2)

    pago = Pago(
        factura_id=factura.id, usuario_id=current_user.id, metodo=metodo,
        moneda=moneda, monto_usd=round(monto_usd, 2), monto_bs=round(monto_bs, 2),
        referencia=request.form.get('referencia', '').strip(),
        telefono_pago_movil=request.form.get('telefono_pago_movil', '').strip(),
        banco_emisor=request.form.get('banco_emisor', '').strip(),
        observaciones=request.form.get('observaciones', '').strip(),
    )
    db.session.add(pago)
    if factura.saldo_usd <= 0.005:
        factura.estado = 'pagada'
    db.session.commit()
    registrar_log('crear', 'facturacion', f'Pago {pago.id} factura {factura.correlativo} ({metodo})')
    flash('Pago registrado.', 'success')
    return redirect(url_for('facturacion.detalle', id=id))


@bp.route('/<int:id>/anular', methods=['POST'])
@exigir_roles('administrador')
def anular(id):
    factura = db.session.get(Factura, id)
    if factura:
        factura.estado = 'anulada'
        db.session.commit()
        registrar_log('anular', 'facturacion', f'Factura {factura.correlativo} anulada')
        flash('Factura anulada.', 'warning')
    return redirect(url_for('facturacion.index'))


@bp.route('/<int:id>/editar', methods=['GET', 'POST'])
@staff
def editar(id):
    factura = db.session.get(Factura, id)
    if not factura:
        return redirect(url_for('facturacion.index'))
    if request.method == 'POST':
        factura.numero_control = request.form.get('numero_control', '').strip()
        factura.rif_cliente = request.form.get('rif_cliente', '').strip()
        factura.razon_social_cliente = request.form.get('razon_social_cliente', '').strip()
        factura.direccion_cliente = request.form.get('direccion_cliente', '').strip()
        factura.telefono_cliente = request.form.get('telefono_cliente', '').strip()
        factura.descuento_pct = float(request.form.get('descuento_pct') or 0)
        factura.exonerado = bool(request.form.get('exonerado'))
        factura.motivo_exoneracion = request.form.get('motivo_exoneracion', '').strip()
        factura.observaciones = request.form.get('observaciones', '').strip()
        emp = Empresa.get()
        factura.iva_pct = 0.0 if (emp.servicios_exentos_iva or factura.exonerado) else (emp.alicuota_iva or 0)
        base = factura.subtotal_usd - factura.subtotal_usd * factura.descuento_pct / 100
        factura.descuento_usd = round(factura.subtotal_usd * factura.descuento_pct / 100, 2)
        factura.iva_usd = round(base * factura.iva_pct / 100, 2)
        factura.total_usd = round(base + factura.iva_usd, 2)
        tasa = emp.tasa_usd_bs or 0
        factura.total_bs = round((factura.subtotal_bs - factura.subtotal_bs * factura.descuento_pct / 100)
                                 * (1 + factura.iva_pct / 100), 2) if tasa else 0
        db.session.commit()
        flash('Factura actualizada.', 'success')
        return redirect(url_for('facturacion.detalle', id=id))
    return render_template('facturacion/editar.html', factura=factura)


@bp.route('/cobrar')
@staff
def cobrar():
    """Cuentas por cobrar: facturas con saldo pendiente."""
    facturas = [f for f in Factura.query.order_by(Factura.fecha.desc()).all()
                if f.estado != 'anulada' and f.saldo_usd > 0.005]
    return render_template('facturacion/cobrar.html', facturas=facturas, now=datetime.now())
