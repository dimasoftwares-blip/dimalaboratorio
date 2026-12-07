"""Administración: configuración de empresa, usuarios, auditoría y respaldo."""
import os
import shutil
import sqlite3
from datetime import datetime

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, send_file, current_app)
from flask_login import current_user
from werkzeug.utils import secure_filename

from config import guardar_motor_bd
from models import db, Empresa, Usuario, Configuracion, LogAuditoria, registrar_log
from routes.auth import staff, solo_admin

bp = Blueprint('admin', __name__, url_prefix='/admin')

ALLOWED_LOGO = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'svg'}


# ---------------------------------------------------------------------------
# Configuración de empresa / laboratorio
# ---------------------------------------------------------------------------

@bp.route('/configuracion', methods=['GET', 'POST'])
@solo_admin
def configuracion():
    emp = Empresa.get()
    if request.method == 'POST':
        accion = request.form.get('accion', 'empresa')

        if accion == 'empresa':
            emp.razon_social = request.form.get('razon_social', '').strip()
            emp.nombre_comercial = request.form.get('nombre_comercial', '').strip()
            emp.rif = request.form.get('rif', '').strip().upper()
            emp.estado = request.form.get('estado', '').strip()
            emp.municipio = request.form.get('municipio', '').strip()
            emp.parroquia = request.form.get('parroquia', '').strip()
            emp.direccion = request.form.get('direccion', '').strip()
            emp.telefono = request.form.get('telefono', '').strip()
            emp.telefono_secundario = request.form.get('telefono_secundario', '').strip()
            emp.email = request.form.get('email', '').strip()
            emp.sitio_web = request.form.get('sitio_web', '').strip()
            _guardar_logo(emp)

        elif accion == 'bioanalista':
            emp.bioanalista_nombre = request.form.get('bioanalista_nombre', '').strip()
            emp.bioanalista_colegiacion = request.form.get('bioanalista_colegiacion', '').strip()
            _guardar_firma(emp)

        elif accion == 'moneda':
            emp.moneda_base = request.form.get('moneda_base', 'USD')
            emp.tasa_usd_bs = float(request.form.get('tasa_usd_bs') or 0)
            emp.formato_miles = request.form.get('formato_miles', '.')
            emp.alicuota_iva = float(request.form.get('alicuota_iva') or 0)
            emp.servicios_exentos_iva = bool(request.form.get('servicios_exentos_iva'))
            emp.metodos_pago = request.form.get('metodos_pago', '').strip()

        elif accion == 'correlativos':
            emp.prefijo_orden = request.form.get('prefijo_orden', 'ORD-').strip() or 'ORD-'
            emp.prefijo_factura = request.form.get('prefijo_factura', 'FAC-').strip() or 'FAC-'
            emp.prefijo_recibo = request.form.get('prefijo_recibo', 'REC-').strip() or 'REC-'
            for campo in ('correlativo_orden', 'correlativo_factura', 'correlativo_recibo'):
                v = request.form.get(campo)
                if v is not None and v != '':
                    setattr(emp, campo, int(v))

        elif accion == 'motor_bd':
            motor = request.form.get('motor_bd', 'sqlite')
            pg = {
                'host': request.form.get('pg_host'), 'port': request.form.get('pg_port'),
                'user': request.form.get('pg_user'), 'password': request.form.get('pg_password'),
                'db': request.form.get('pg_db'),
            }
            ok, msg = guardar_motor_bd(motor, pg)
            flash(msg, 'success' if ok else 'danger')
            registrar_log('configuracion', 'admin', f'Motor BD -> {motor}')
            return redirect(url_for('admin.configuracion', tab='motor'))

        db.session.commit()
        registrar_log('configuracion', 'admin', f'Configuración empresa actualizada ({accion})')
        flash('Configuración guardada correctamente.', 'success')
        tab_map = {'motor_bd': 'motor'}
        tab_dest = tab_map.get(accion, accion)
        return redirect(url_for('admin.configuracion', tab=tab_dest))

    tab = request.args.get('tab', 'empresa')
    return render_template('admin/configuracion.html', emp=emp, tab=tab,
                           motor_bd_actual=current_app.config.get('MOTOR_BD', 'sqlite'))


def _guardar_logo(emp):
    f = request.files.get('logo')
    if not f or not f.filename:
        return
    ext = f.filename.rsplit('.', 1)[-1].lower() if '.' in f.filename else ''
    if ext not in ALLOWED_LOGO:
        flash('Formato de logo no válido.', 'danger')
        return
    nombre = 'logo_empresa.' + ext
    ruta = os.path.join(current_app.config['UPLOAD_FOLDER'], nombre)
    f.save(ruta)
    emp.logo = f'uploads/{nombre}'


def _guardar_firma(emp):
    f = request.files.get('firma')
    if not f or not f.filename:
        return
    ext = f.filename.rsplit('.', 1)[-1].lower() if '.' in f.filename else ''
    if ext not in ALLOWED_LOGO:
        flash('Formato de firma no válido.', 'danger')
        return
    nombre = 'firma_bioanalista.' + ext
    ruta = os.path.join(current_app.config['UPLOAD_FOLDER'], nombre)
    f.save(ruta)
    emp.bioanalista_firma = f'uploads/{nombre}'


# ---------------------------------------------------------------------------
# Respaldo de base de datos SQLite
# ---------------------------------------------------------------------------

@bp.route('/respaldo')
@solo_admin
def respaldo():
    uri = current_app.config['SQLALCHEMY_DATABASE_URI']
    if not uri.startswith('sqlite'):
        flash('El respaldo automático solo está disponible con SQLite. Exporte desde PostgreSQL con pg_dump.', 'warning')
        return redirect(url_for('admin.configuracion'))
    # ruta del archivo sqlite
    ruta = uri.replace('sqlite:///', '').split('?')[0]
    if not os.path.isabs(ruta):
        ruta = os.path.join(current_app.root_path, ruta)
    if not os.path.exists(ruta):
        flash('Archivo de base de datos no encontrado.', 'danger')
        return redirect(url_for('admin.configuracion'))
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    destino = os.path.join(current_app.instance_path,
                           f'respaldo_laboratorio_{stamp}.db')
    # backup consistente usando la API de SQLite
    origen = sqlite3.connect(ruta)
    copia = sqlite3.connect(destino)
    with copia:
        origen.backup(copia)
    copia.close()
    origen.close()
    registrar_log('respaldo', 'admin', f'Respaldo creado: {os.path.basename(destino)}')
    return send_file(destino, as_attachment=True,
                     download_name=os.path.basename(destino))


@bp.route('/respaldo/lista')
@solo_admin
def respaldos_lista():
    carpeta = current_app.instance_path
    archivos = sorted(
        [f for f in os.listdir(carpeta) if f.startswith('respaldo_') and f.endswith('.db')],
        reverse=True)
    return render_template('admin/respaldos.html', archivos=archivos)


# ---------------------------------------------------------------------------
# Usuarios y roles
# ---------------------------------------------------------------------------

@bp.route('/usuarios')
@solo_admin
def usuarios():
    usuarios = Usuario.query.order_by(Usuario.username).all()
    return render_template('admin/usuarios.html', usuarios=usuarios)


@bp.route('/usuarios/nuevo', methods=['GET', 'POST'])
@solo_admin
def usuario_nuevo():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        if not username or not email or not password:
            flash('Todos los campos son obligatorios.', 'danger')
            return redirect(url_for('admin.usuario_nuevo'))
        if Usuario.query.filter(db.or_(Usuario.username == username, Usuario.email == email)).first():
            flash('El nombre de usuario o correo ya existe.', 'danger')
            return redirect(url_for('admin.usuario_nuevo'))
        u = Usuario(username=username, email=email, rol=request.form.get('rol', 'recepcion'),
                    nombre_completo=request.form.get('nombre_completo', '').strip())
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        registrar_log('crear', 'admin', f'Usuario {username} creado')
        flash('Usuario creado.', 'success')
        return redirect(url_for('admin.usuarios'))
    return render_template('admin/usuario_form.html', usuario=None)


@bp.route('/usuarios/<int:id>/editar', methods=['GET', 'POST'])
@solo_admin
def usuario_editar(id):
    u = db.session.get(Usuario, id)
    if not u:
        return redirect(url_for('admin.usuarios'))
    if request.method == 'POST':
        u.email = request.form.get('email', u.email).strip()
        u.nombre_completo = request.form.get('nombre_completo', '').strip()
        u.rol = request.form.get('rol', u.rol)
        u.activo = bool(request.form.get('activo'))
        password = request.form.get('password', '')
        if password:
            u.set_password(password)
        db.session.commit()
        flash('Usuario actualizado.', 'success')
        return redirect(url_for('admin.usuarios'))
    return render_template('admin/usuario_form.html', usuario=u)


@bp.route('/usuarios/<int:id>/eliminar', methods=['POST'])
@solo_admin
def usuario_eliminar(id):
    u = db.session.get(Usuario, id)
    if u and u.id != current_user.id:
        u.activo = False
        db.session.commit()
        flash('Usuario desactivado.', 'success')
    return redirect(url_for('admin.usuarios'))


# ---------------------------------------------------------------------------
# Auditoría
# ---------------------------------------------------------------------------

@bp.route('/auditoria')
@solo_admin
def auditoria():
    logs = LogAuditoria.query.order_by(LogAuditoria.fecha.desc()).limit(500).all()
    return render_template('admin/auditoria.html', logs=logs)
