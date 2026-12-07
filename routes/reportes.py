"""Reportes: resultados imprimibles y exportación a PDF."""
from io import BytesIO
import os

from flask import Blueprint, render_template, send_file, flash, redirect, url_for, current_app
from flask_login import current_user

from models import (db, OrdenLaboratorio, ResultadoExamen, ResultadoValor,
                    ParametroExamen)
from routes.auth import staff
from routes.resultados import examenes_de_item

bp = Blueprint('reportes', __name__, url_prefix='/reportes')


def _link_callback(uri, rel):
    """Resuelve rutas /static/... y uploads/... a archivos del disco para xhtml2pdf."""
    if uri.startswith('static/') or uri.startswith('/static/'):
        path = os.path.join(current_app.root_path, 'static', uri.replace('/static/', '').replace('static/', ''))
    elif uri.startswith('uploads/') or uri.startswith('/static/uploads/'):
        path = os.path.join(current_app.root_path, 'static', uri.replace('/static/', '').replace('uploads/', 'uploads/'))
    else:
        path = os.path.join(current_app.root_path, 'static', uri.lstrip('/'))
    return path if os.path.exists(path) else uri


def _construir_resultados(orden):
    """Estructura lista para plantilla: secciones por examen con valores."""
    secciones = []
    for item in orden.items:
        for examen in examenes_de_item(item):
            res = ResultadoExamen.query.filter_by(
                orden_item_id=item.id, examen_id=examen.id).first()
            if not res:
                continue
            valores = sorted(res.valores, key=lambda v: (v.parametro.orden if v.parametro else 0))
            secciones.append({'examen': examen, 'resultado': res, 'valores': valores})
    return secciones


@bp.route('/resultados/<int:orden_id>')
@staff
def resultados(orden_id):
    orden = db.session.get(OrdenLaboratorio, orden_id)
    if not orden:
        flash('Orden no encontrada.', 'danger')
        return redirect(url_for('ordenes.index'))
    secciones = _construir_resultados(orden)
    return render_template('reportes/resultados.html', orden=orden, secciones=secciones)


@bp.route('/resultados/<int:orden_id>/pdf')
@staff
def resultados_pdf(orden_id):
    orden = db.session.get(OrdenLaboratorio, orden_id)
    if not orden:
        return redirect(url_for('ordenes.index'))
    secciones = _construir_resultados(orden)
    html = render_template('reportes/resultados_pdf.html', orden=orden, secciones=secciones)
    try:
        from xhtml2pdf import pisa
        buffer = BytesIO()
        pisa.CreatePDF(html, dest=buffer, link_callback=_link_callback)
        buffer.seek(0)
        return send_file(buffer, mimetype='application/pdf',
                         as_attachment=True,
                         download_name=f'resultados_{orden.correlativo}.pdf')
    except Exception as e:
        flash(f'No se pudo generar el PDF ({e}). Use la vista de impresión.', 'warning')
        return redirect(url_for('reportes.resultados', orden_id=orden_id))


@bp.route('/orden/<int:orden_id>/ticket_pdf')
@staff
def ticket_pdf(orden_id):
    orden = db.session.get(OrdenLaboratorio, orden_id)
    if not orden:
        return redirect(url_for('ordenes.index'))
    html = render_template('reportes/ticket_pdf.html', orden=orden)
    try:
        from xhtml2pdf import pisa
        buffer = BytesIO()
        pisa.CreatePDF(html, dest=buffer, link_callback=_link_callback)
        buffer.seek(0)
        return send_file(buffer, mimetype='application/pdf',
                         as_attachment=True,
                         download_name=f'ticket_{orden.correlativo}.pdf')
    except Exception:
        return redirect(url_for('ordenes.ticket', id=orden_id))
