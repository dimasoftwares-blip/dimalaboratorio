"""
DimaLaboratorio - Sistema de Gestión de Laboratorio Clínico
============================================================
Aplicación Flask principal. Replica la identidad visual y los patrones
de navegación de DimaClinic adaptados al dominio de laboratorio clínico.

Ejecución:
    python init_db.py        # crea instance/laboratorio.db + datos semilla
    python app.py            # http://localhost:5000
"""
import os
from datetime import datetime

from flask import Flask, render_template, redirect, url_for, flash, request
from flask_login import LoginManager, login_required, current_user
from sqlalchemy import event
from sqlalchemy.engine import Engine

from config import config
from models import db, Usuario, Empresa, OrdenLaboratorio, Paciente, Factura


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    """Activa foreign keys y modo WAL en SQLite (no aplica a PostgreSQL)."""
    try:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()
    except Exception:
        pass  # otros motores (PostgreSQL) no usan PRAGMA


def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    app.config['UPLOAD_FOLDER'] = app.config.get('UPLOAD_FOLDER') or os.path.join(
        app.root_path, 'static', 'uploads')
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    db.init_app(app)

    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Por favor inicie sesión para continuar.'
    login_manager.login_message_category = 'warning'

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(Usuario, int(user_id))

    # ------------------------------------------------------------------
    # Filtros Jinja
    # ------------------------------------------------------------------
    @app.template_filter('ves')
    def filtro_ves(monto, moneda='USD'):
        """Formato numérico venezolano: 1.234,56"""
        try:
            m = float(monto or 0)
        except (TypeError, ValueError):
            m = 0.0
        s = f'{m:,.2f}'
        s = s.replace(',', 'X').replace('.', ',').replace('X', '.')
        simbolo = 'Bs.' if moneda in ('VES', 'Bs', 'bs') else '$'
        return f'{simbolo} {s}'

    @app.template_filter('fecha')
    def filtro_fecha(dt, fmt='%d/%m/%Y'):
        if not dt:
            return ''
        if isinstance(dt, str):
            try:
                dt = datetime.fromisoformat(dt)
            except ValueError:
                return dt
        return dt.strftime(fmt)

    @app.template_filter('hora')
    def filtro_hora(dt):
        if not dt:
            return ''
        if isinstance(dt, str):
            try:
                dt = datetime.fromisoformat(dt)
            except ValueError:
                return dt
        return dt.strftime('%H:%M')

    @app.context_processor
    def inject_globals():
        return {
            'empresa': Empresa.get(),
            'motor_bd': app.config.get('MOTOR_BD', 'sqlite'),
        }

    # ------------------------------------------------------------------
    # Blueprints
    # ------------------------------------------------------------------
    from routes import auth, pacientes, catalogo, ordenes, resultados, facturacion, admin, reportes
    app.register_blueprint(auth.bp)
    app.register_blueprint(pacientes.bp)
    app.register_blueprint(catalogo.bp)
    app.register_blueprint(ordenes.bp)
    app.register_blueprint(resultados.bp)
    app.register_blueprint(facturacion.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(reportes.bp)

    # ------------------------------------------------------------------
    # Rutas principales
    # ------------------------------------------------------------------
    @app.route('/')
    @login_required
    def index():
        hoy = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        stats = {
            'pacientes': Paciente.query.filter_by(activo=True).count(),
            'ordenes_hoy': OrdenLaboratorio.query.filter(OrdenLaboratorio.fecha >= hoy).count(),
            'ordenes_pendientes': OrdenLaboratorio.query.filter(
                OrdenLaboratorio.estado.in_(['pendiente_muestra', 'muestra_tomada', 'en_proceso'])).count(),
            'ordenes_validas': OrdenLaboratorio.query.filter_by(estado='validado').count(),
            'facturas_mes': Factura.query.filter(Factura.fecha >= hoy.replace(day=1)).count(),
            'ingresos_mes_usd': db.session.query(db.func.sum(Factura.total_usd)).filter(
                Factura.fecha >= hoy.replace(day=1), Factura.estado != 'anulada').scalar() or 0,
        }
        ultimas_ordenes = OrdenLaboratorio.query.order_by(
            OrdenLaboratorio.fecha.desc()).limit(8).all()
        return render_template('index.html', stats=stats, ultimas_ordenes=ultimas_ordenes)

    @app.route('/buscar_paciente')
    @login_required
    def buscar_paciente():
        """Búsqueda rápida AJAX de pacientes (cédula, nombre, apellido)."""
        q = request.args.get('q', '').strip()
        resultados = Paciente.buscar(q) if q else []
        return {'resultados': [{
            'id': p.id, 'cedula': p.cedula, 'nombre': p.nombre_completo,
            'edad': p.edad, 'sexo': p.sexo, 'telefono': p.telefono,
        } for p in resultados]}

    return app


app = create_app()

if __name__ == '__main__':
    app.run(host=app.config.get('HOST', '0.0.0.0'),
            port=app.config.get('PORT', 5000),
            debug=app.config.get('DEBUG', False))
