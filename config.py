import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _construir_uri_bd():
    """
    Orden de prioridad para la URI de la base de datos:
      1. DATABASE_URL completo desde el entorno (SQLite tmp, MySQL, etc.)
      2. Credenciales POSTGRES_* del entorno -> PostgreSQL
      3. SQLite de siempre (instance/laboratorio.db)
    """
    uri_env = os.environ.get('DATABASE_URL')
    if uri_env:
        return uri_env
    motor = (os.environ.get('MOTOR_BD') or '').strip().lower()
    if motor == 'sqlite':
        ruta = os.path.join(BASE_DIR, 'instance', 'laboratorio.db')
        return 'sqlite:///' + ruta.replace('\\', '/') + '?check_same_thread=False'
    post_host = os.environ.get('POSTGRES_HOST') or 'localhost'
    post_port = int(os.environ.get('POSTGRES_PORT') or 5432)
    post_user = os.environ.get('POSTGRES_USER') or 'postgres'
    post_pass = os.environ.get('POSTGRES_PASSWORD') or ''
    post_db = os.environ.get('POSTGRES_DB') or 'dimalaboratorio'
    if motor == 'postgres' or os.environ.get('POSTGRES_HOST'):
        return f'postgresql+psycopg2://{post_user}:{post_pass}@{post_host}:{post_port}/{post_db}'
    ruta = os.path.join(BASE_DIR, 'instance', 'laboratorio.db')
    return 'sqlite:///' + ruta.replace('\\', '/') + '?check_same_thread=False'


def _env_path():
    return os.path.join(BASE_DIR, '.env')


def _leer_env():
    """Lee el .env conservando el orden de las líneas existentes."""
    path = _env_path()
    lineas = []
    if os.path.exists(path):
        with open(path, 'r', encoding='utf-8') as f:
            lineas = f.read().splitlines()
    return lineas


def _escribir_env(lineas):
    with open(_env_path(), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lineas) + '\n')


def _actualizar_env(claves_valores):
    """Actualiza o agrega claves KEY=VALUE en el .env sin tocar el resto."""
    lineas = _leer_env()
    pendientes = dict(claves_valores)
    nuevas = []
    for linea in lineas:
        clave = linea.split('=', 1)[0].strip() if '=' in linea and not linea.lstrip().startswith('#') else None
        if clave and clave in pendientes:
            nuevas.append(f'{clave}={pendientes.pop(clave)}')
        else:
            nuevas.append(linea)
    for clave, valor in pendientes.items():
        nuevas.append(f'{clave}={valor}')
    _escribir_env(nuevas)


def guardar_motor_bd(motor, postgres=None):
    """
    Persiste la elección de motor de base de datos en el archivo .env.
    Devuelve (ok, mensaje). El cambio toma efecto al reiniciar el servidor.
    """
    motor = (motor or '').strip().lower()
    if motor not in ('sqlite', 'postgres'):
        return False, 'Motor de base de datos no válido.'
    if motor == 'sqlite':
        _actualizar_env({'MOTOR_BD': 'sqlite'})
        return True, ('Motor cambiado a SQLite (archivo instance/laboratorio.db). '
                      'Reinicie el servidor para aplicar el cambio.')
    pg = postgres or {}
    host = (pg.get('host') or '').strip() or 'localhost'
    port = (pg.get('port') or '').strip() or '5432'
    user = (pg.get('user') or '').strip() or 'postgres'
    password = pg.get('password') or ''
    db = (pg.get('db') or '').strip() or 'dimalaboratorio'
    _actualizar_env({
        'MOTOR_BD': 'postgres',
        'POSTGRES_HOST': host,
        'POSTGRES_PORT': port,
        'POSTGRES_USER': user,
        'POSTGRES_PASSWORD': password,
        'POSTGRES_DB': db,
    })
    return True, ('Motor cambiado a PostgreSQL. '
                  'Reinicie el servidor para aplicar el cambio.')


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    SQLALCHEMY_DATABASE_URI = _construir_uri_bd()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Motor activo ('sqlite', 'postgresql', ...) para ajustes por dialecto
    MOTOR_BD = (SQLALCHEMY_DATABASE_URI.split(':', 1)[0]
                .replace('postgresql+psycopg2', 'postgresql'))
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
    }

    HOST = os.environ.get('HOST') or '0.0.0.0'
    PORT = int(os.environ.get('PORT') or 5000)
    DEBUG = os.environ.get('DEBUG', 'False').lower() in ('1', 'true', 'yes', 'on')
    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB para logo


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
    HOST = os.environ.get('HOST') or '0.0.0.0'


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
