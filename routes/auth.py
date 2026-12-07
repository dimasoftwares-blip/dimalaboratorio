from datetime import datetime
from functools import wraps

from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user

from models import db, Usuario, registrar_log

bp = Blueprint('auth', __name__)


def exigir_roles(*roles):
    """Decorador de control de acceso por rol."""
    def deco(f):
        @wraps(f)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.rol not in roles:
                flash('No tiene permisos para acceder a este módulo.', 'danger')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return wrapper
    return deco


def solo_admin(f):
    return exigir_roles('administrador')(f)


def staff(f):
    """Cualquier usuario autenticado del laboratorio."""
    return login_required(f)


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        usuario = Usuario.query.filter_by(username=username).first()
        if usuario and usuario.activo and usuario.check_password(password):
            usuario.ultimo_acceso = datetime.now()
            db.session.commit()
            login_user(usuario)
            registrar_log('inicio_sesion', 'auth', f'Usuario {username} inició sesión')
            flash(f'Bienvenido, {usuario.nombre_completo or username}.', 'success')
            return redirect(request.args.get('next') or url_for('index'))
        flash('Usuario o contraseña incorrectos.', 'danger')
    return render_template('login.html')


@bp.route('/logout')
@login_required
def logout():
    registrar_log('cierre_sesion', 'auth', f'Usuario {current_user.username} cerró sesión')
    logout_user()
    return redirect(url_for('auth.login'))
