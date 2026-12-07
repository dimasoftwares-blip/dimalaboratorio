"""
Modelos del Sistema de Gestión de Laboratorio Clínico (DimaLaboratorio).

Motor de base de datos configurable: SQLite (por defecto) o PostgreSQL.
Las consultas usan SQLAlchemy ORM, por lo que el cambio de motor solo
requiere ajustar la URI de conexión en config.py / .env.
"""
import json
import os
from datetime import datetime, date

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _ahora():
    return datetime.now()


def edad_desde(fecha_nacimiento, referencia=None):
    """Calcula la edad en años cumplidos a una fecha de referencia."""
    if not fecha_nacimiento:
        return None
    ref = referencia or date.today()
    fn = fecha_nacimiento if isinstance(fecha_nacimiento, date) else fecha_nacimiento.date()
    edad = ref.year - fn.year
    if (ref.month, ref.day) < (fn.month, fn.day):
        edad -= 1
    return edad


# ---------------------------------------------------------------------------
# Usuarios y seguridad
# ---------------------------------------------------------------------------

ROLES = {
    'administrador': 'Administrador',
    'bioanalista': 'Bioanalista',
    'recepcion': 'Recepción / Caja',
}


class Usuario(UserMixin, db.Model):
    __tablename__ = 'usuarios'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(360), nullable=False)
    rol = db.Column(db.String(20), default='recepcion')
    nombre_completo = db.Column(db.String(200))
    activo = db.Column(db.Boolean, default=True)
    ultimo_acceso = db.Column(db.DateTime)
    fecha_registro = db.Column(db.DateTime, default=_ahora)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def es_administrador(self):
        return self.rol == 'administrador'

    @property
    def es_bioanalista(self):
        return self.rol in ('administrador', 'bioanalista')


# ---------------------------------------------------------------------------
# Configuración de la empresa / laboratorio
# ---------------------------------------------------------------------------

class Empresa(db.Model):
    __tablename__ = 'empresa'
    id = db.Column(db.Integer, primary_key=True)
    razon_social = db.Column(db.String(200), nullable=False, default='')
    nombre_comercial = db.Column(db.String(200), default='')
    rif = db.Column(db.String(20), nullable=False, default='')
    # Dirección fiscal
    estado = db.Column(db.String(100), default='')
    municipio = db.Column(db.String(100), default='')
    parroquia = db.Column(db.String(100), default='')
    direccion = db.Column(db.Text, default='')
    # Contacto
    telefono = db.Column(db.String(30), default='')
    telefono_secundario = db.Column(db.String(30), default='')
    email = db.Column(db.String(120), default='')
    sitio_web = db.Column(db.String(120), default='')
    logo = db.Column(db.String(255), default='')
    # Bioanalista / Director Técnico
    bioanalista_nombre = db.Column(db.String(200), default='')
    bioanalista_colegiacion = db.Column(db.String(100), default='')  # Nro. colegiación / MPPS
    bioanalista_firma = db.Column(db.String(255), default='')        # imagen de firma/sello
    # Moneda y tasas
    moneda_base = db.Column(db.String(10), default='USD')            # USD | VES
    tasa_usd_bs = db.Column(db.Float, default=0.0)                   # Bs por USD
    formato_miles = db.Column(db.String(1), default='.')             # separador de miles
    # Correlativos / numeración
    prefijo_orden = db.Column(db.String(10), default='ORD-')
    correlativo_orden = db.Column(db.Integer, default=0)
    prefijo_factura = db.Column(db.String(10), default='FAC-')
    correlativo_factura = db.Column(db.Integer, default=0)
    prefijo_recibo = db.Column(db.String(10), default='REC-')
    correlativo_recibo = db.Column(db.Integer, default=0)
    # Fiscal Venezuela
    alicuota_iva = db.Column(db.Float, default=16.0)                 # %
    servicios_exentos_iva = db.Column(db.Boolean, default=True)      # salud: exento por defecto
    # Métodos de pago habilitados (separados por coma)
    metodos_pago = db.Column(db.String(500), default='Efectivo Bs,Efectivo USD,Transferencia Bancaria,Pago Móvil,Punto de Venta,Zelle,Cashea')

    @classmethod
    def get(cls):
        emp = cls.query.first()
        if not emp:
            emp = cls()
            db.session.add(emp)
            db.session.commit()
        return emp

    @property
    def nombre_mostrar(self):
        return self.nombre_comercial or self.razon_social or 'Laboratorio Clínico'

    @property
    def direccion_fiscal_completa(self):
        partes = [p for p in [self.direccion, self.parroquia, self.municipio,
                              self.estado, self.rif] if p]
        return ', '.join(partes)


class Configuracion(db.Model):
    """Parámetros clave-valor del sistema."""
    __tablename__ = 'configuracion'
    clave = db.Column(db.String(80), primary_key=True)
    valor = db.Column(db.Text, default='')

    @classmethod
    def get(cls, clave, defecto=''):
        row = cls.query.get(clave)
        return row.valor if row else defecto

    @classmethod
    def set(cls, clave, valor):
        row = cls.query.get(clave)
        if row is None:
            row = cls(clave=clave)
            db.session.add(row)
        row.valor = valor


# ---------------------------------------------------------------------------
# Pacientes
# ---------------------------------------------------------------------------

class Paciente(db.Model):
    __tablename__ = 'pacientes'
    id = db.Column(db.Integer, primary_key=True)
    cedula = db.Column(db.String(20), unique=True, nullable=False)   # V-12345678-9 / E-... / pasaporte
    nombre = db.Column(db.String(100), nullable=False)
    apellido = db.Column(db.String(100), nullable=False)
    fecha_nacimiento = db.Column(db.Date)
    sexo = db.Column(db.String(15), default='')                     # Masculino / Femenino / Otro
    telefono = db.Column(db.String(30), default='')
    telefono_secundario = db.Column(db.String(30), default='')
    email = db.Column(db.String(120), default='')
    direccion = db.Column(db.Text, default='')
    estado = db.Column(db.String(100), default='')
    ciudad = db.Column(db.String(100), default='')
    grupo_sanguineo = db.Column(db.String(10), default='')
    alergias = db.Column(db.Text, default='')
    antecedentes = db.Column(db.Text, default='')                   # antecedentes relevantes
    observaciones = db.Column(db.Text, default='')
    activo = db.Column(db.Boolean, default=True)
    fecha_registro = db.Column(db.DateTime, default=_ahora)

    medico_tratante_id = db.Column(db.Integer, db.ForeignKey('medicos.id'))
    medico_tratante = db.relationship('Medico', foreign_keys=[medico_tratante_id])

    @property
    def nombre_completo(self):
        return f'{self.nombre} {self.apellido}'.strip()

    @property
    def edad(self):
        return edad_desde(self.fecha_nacimiento)

    @property
    def sexo_clave(self):
        s = (self.sexo or '').lower()
        if 'masc' in s or s == 'm':
            return 'hombre'
        if 'fem' in s or s == 'f':
            return 'mujer'
        return ''

    @classmethod
    def buscar(cls, q):
        """Búsqueda rápida por cédula, nombre o apellido."""
        like = f'%{q}%'
        return cls.query.filter(
            db.or_(
                cls.cedula.ilike(like),
                cls.nombre.ilike(like),
                cls.apellido.ilike(like),
                db.func.concat(cls.nombre, ' ', cls.apellido).ilike(like),
            )
        ).order_by(cls.apellido, cls.nombre).limit(50).all()


# ---------------------------------------------------------------------------
# Médicos referentes / centros que refieren
# ---------------------------------------------------------------------------

class Medico(db.Model):
    __tablename__ = 'medicos'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), nullable=False)
    apellido = db.Column(db.String(100), nullable=False)
    especialidad = db.Column(db.String(120), default='')
    centro = db.Column(db.String(200), default='')                  # clínica / centro que refiere
    rif = db.Column(db.String(20), default='')
    telefono = db.Column(db.String(30), default='')
    email = db.Column(db.String(120), default='')
    direccion = db.Column(db.Text, default='')
    activo = db.Column(db.Boolean, default=True)
    fecha_registro = db.Column(db.DateTime, default=_ahora)

    @property
    def nombre_completo(self):
        return f'{self.nombre} {self.apellido}'.strip()


# ---------------------------------------------------------------------------
# Catálogo: áreas, exámenes, perfiles y parámetros
# ---------------------------------------------------------------------------

class AreaLaboratorio(db.Model):
    __tablename__ = 'areas_laboratorio'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), unique=True, nullable=False)
    descripcion = db.Column(db.String(255), default='')
    orden = db.Column(db.Integer, default=0)
    activo = db.Column(db.Boolean, default=True)


class Examen(db.Model):
    __tablename__ = 'examenes'
    id = db.Column(db.Integer, primary_key=True)
    codigo = db.Column(db.String(30), unique=True, nullable=False)
    nombre = db.Column(db.String(200), nullable=False)
    area_id = db.Column(db.Integer, db.ForeignKey('areas_laboratorio.id'))
    tipo_muestra = db.Column(db.String(120), default='')            # sangre total, suero, orina...
    preparacion = db.Column(db.String(255), default='')             # ayuno 8h, etc.
    tiempo_entrega = db.Column(db.String(60), default='')           # estimado
    precio_usd = db.Column(db.Float, default=0.0)
    precio_bs = db.Column(db.Float, default=0.0)
    es_perfil = db.Column(db.Boolean, default=False)
    activo = db.Column(db.Boolean, default=True)
    fecha_registro = db.Column(db.DateTime, default=_ahora)

    area = db.relationship('AreaLaboratorio', backref='examenes')
    parametros = db.relationship('ParametroExamen', backref='examen',
                                 cascade='all, delete-orphan', order_by='ParametroExamen.orden')


class ParametroExamen(db.Model):
    """Analito / resultado individual de un examen."""
    __tablename__ = 'parametros_examen'
    id = db.Column(db.Integer, primary_key=True)
    examen_id = db.Column(db.Integer, db.ForeignKey('examenes.id'), nullable=False)
    nombre = db.Column(db.String(150), nullable=False)
    unidad = db.Column(db.String(40), default='')
    tipo_resultado = db.Column(db.String(20), default='numerico')   # numerico | texto | seleccion
    opciones = db.Column(db.Text, default='')                       # JSON list para 'seleccion'
    # Rangos de referencia. Rangos específicos por sexo/edad se guardan en JSON:
    # [{"sexo":"hombre|mujer|", "edad_min":0, "edad_max":120, "min":.., "max":..}]
    ref_min = db.Column(db.Float)
    ref_max = db.Column(db.Float)
    rangos_json = db.Column(db.Text, default='')
    critico_min = db.Column(db.Float)                               # límites críticos opcionales
    critico_max = db.Column(db.Float)
    orden = db.Column(db.Integer, default=0)

    @property
    def opciones_lista(self):
        try:
            return json.loads(self.opciones) if self.opciones else []
        except Exception:
            return []

    @property
    def rangos(self):
        try:
            return json.loads(self.rangos_json) if self.rangos_json else []
        except Exception:
            return []

    def rango_aplicable(self, edad=None, sexo=''):
        """Devuelve (min, max, critico_min, critico_max) aplicables según edad/sexo."""
        mejor = None
        mejor_score = -1
        for r in self.rangos:
            edad_min = r.get('edad_min')
            edad_max = r.get('edad_max')
            rsexo = (r.get('sexo') or '').lower()
            if sexo and rsexo and rsexo != sexo:
                continue
            # filtrar por edad
            ok_edad = True
            if edad is not None:
                if edad_min is not None and edad < edad_min:
                    ok_edad = False
                if edad_max is not None and edad > edad_max:
                    ok_edad = False
            if not ok_edad:
                continue
            score = (1 if rsexo == sexo else 0) + (1 if not rsexo else 0)
            if score > mejor_score:
                mejor_score = score
                mejor = r
        if mejor:
            return (mejor.get('min', self.ref_min), mejor.get('max', self.ref_max),
                    mejor.get('critico_min', self.critico_min), mejor.get('critico_max', self.critico_max))
        return self.ref_min, self.ref_max, self.critico_min, self.critico_max


class PerfilExamen(db.Model):
    """Paquete/perfil que agrupa exámenes individuales a precio propio."""
    __tablename__ = 'perfiles_examen'
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(200), nullable=False)
    descripcion = db.Column(db.String(255), default='')
    preparacion = db.Column(db.String(255), default='')
    tiempo_entrega = db.Column(db.String(60), default='')
    precio_usd = db.Column(db.Float, default=0.0)
    precio_bs = db.Column(db.Float, default=0.0)
    activo = db.Column(db.Boolean, default=True)

    items = db.relationship('PerfilItem', backref='perfil', cascade='all, delete-orphan')


class PerfilItem(db.Model):
    __tablename__ = 'perfil_items'
    id = db.Column(db.Integer, primary_key=True)
    perfil_id = db.Column(db.Integer, db.ForeignKey('perfiles_examen.id'), nullable=False)
    examen_id = db.Column(db.Integer, db.ForeignKey('examenes.id'), nullable=False)
    examen = db.relationship('Examen')


# ---------------------------------------------------------------------------
# Órdenes de laboratorio
# ---------------------------------------------------------------------------

ESTADOS_ORDEN = [
    ('pendiente_muestra', 'Pendiente de muestra'),
    ('muestra_tomada', 'Muestra tomada'),
    ('en_proceso', 'En proceso'),
    ('validado', 'Validado / Listo'),
    ('entregado', 'Entregado'),
    ('anulado', 'Anulado'),
]

ESTADOS_RESULTADO = [
    ('borrador', 'Borrador'),
    ('validado', 'Validado por bioanalista'),
    ('entregado', 'Entregado'),
]


class OrdenLaboratorio(db.Model):
    __tablename__ = 'ordenes_laboratorio'
    id = db.Column(db.Integer, primary_key=True)
    correlativo = db.Column(db.String(30), unique=True, nullable=False)
    paciente_id = db.Column(db.Integer, db.ForeignKey('pacientes.id'), nullable=False)
    medico_id = db.Column(db.Integer, db.ForeignKey('medicos.id'))
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    fecha = db.Column(db.DateTime, default=_ahora)
    estado = db.Column(db.String(30), default='pendiente_muestra')
    prioridad = db.Column(db.String(15), default='rutina')           # rutina | urgente
    indicacion = db.Column(db.String(255), default='')               # motivo / indicación clínica
    observaciones = db.Column(db.Text, default='')
    total_usd = db.Column(db.Float, default=0.0)
    total_bs = db.Column(db.Float, default=0.0)

    paciente = db.relationship('Paciente')
    medico = db.relationship('Medico')
    usuario = db.relationship('Usuario')
    items = db.relationship('OrdenItem', backref='orden', cascade='all, delete-orphan')
    factura = db.relationship('Factura', backref='orden', uselist=False)

    @property
    def estado_label(self):
        return dict(ESTADOS_ORDEN).get(self.estado, self.estado)


class OrdenItem(db.Model):
    """Examen o perfil solicitado dentro de una orden."""
    __tablename__ = 'orden_items'
    id = db.Column(db.Integer, primary_key=True)
    orden_id = db.Column(db.Integer, db.ForeignKey('ordenes_laboratorio.id'), nullable=False)
    tipo = db.Column(db.String(15), default='examen')                # examen | perfil
    examen_id = db.Column(db.Integer, db.ForeignKey('examenes.id'))
    perfil_id = db.Column(db.Integer, db.ForeignKey('perfiles_examen.id'))
    cantidad = db.Column(db.Integer, default=1)
    precio_usd = db.Column(db.Float, default=0.0)
    precio_bs = db.Column(db.Float, default=0.0)
    estado_resultado = db.Column(db.String(20), default='pendiente') # pendiente|borrador|validado|entregado
    notas = db.Column(db.Text, default='')

    examen = db.relationship('Examen')
    perfil = db.relationship('PerfilExamen')

    @property
    def nombre(self):
        if self.tipo == 'perfil' and self.perfil:
            return self.perfil.nombre
        return self.examen.nombre if self.examen else '—'

    @property
    def area_nombre(self):
        return self.examen.area.nombre if self.examen and self.examen.area else ''

    @property
    def tipo_muestra(self):
        return self.examen.tipo_muestra if self.examen else ''


# ---------------------------------------------------------------------------
# Resultados
# ---------------------------------------------------------------------------

class ResultadoExamen(db.Model):
    """Resultado global de un examen dentro de un ítem de orden
    (para perfiles, un ResultadoExamen por cada examen componente)."""
    __tablename__ = 'resultados_examen'
    id = db.Column(db.Integer, primary_key=True)
    orden_item_id = db.Column(db.Integer, db.ForeignKey('orden_items.id'), nullable=False)
    examen_id = db.Column(db.Integer, db.ForeignKey('examenes.id'))
    estado = db.Column(db.String(20), default='borrador')             # borrador|validado|entregado
    observaciones = db.Column(db.Text, default='')
    usuario_carga_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    fecha_carga = db.Column(db.DateTime, default=_ahora)
    usuario_validacion_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    fecha_validacion = db.Column(db.DateTime)
    usuario_entrega_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    fecha_entrega = db.Column(db.DateTime)

    orden_item = db.relationship('OrdenItem', backref='resultados')
    examen = db.relationship('Examen')
    usuario_carga = db.relationship('Usuario', foreign_keys=[usuario_carga_id])
    usuario_validacion = db.relationship('Usuario', foreign_keys=[usuario_validacion_id])


class ResultadoValor(db.Model):
    """Valor de un parámetro dentro de un resultado de examen."""
    __tablename__ = 'resultados_valores'
    id = db.Column(db.Integer, primary_key=True)
    resultado_examen_id = db.Column(db.Integer, db.ForeignKey('resultados_examen.id'), nullable=False)
    parametro_id = db.Column(db.Integer, db.ForeignKey('parametros_examen.id'), nullable=False)
    valor = db.Column(db.String(120), default='')
    valor_numerico = db.Column(db.Float)
    alerta = db.Column(db.String(20), default='')                    # normal|alto|bajo|critico_alto|critico_bajo
    flag = db.Column(db.String(20), default='')                     # H|L|HH|LL estilo laboratorio
    observacion = db.Column(db.String(255), default='')

    resultado_examen = db.relationship('ResultadoExamen', backref=db.backref('valores', cascade='all, delete-orphan'))
    parametro = db.relationship('ParametroExamen')


# ---------------------------------------------------------------------------
# Facturación y pagos
# ---------------------------------------------------------------------------

METODOS_PAGO_DEFAULT = [
    'Efectivo Bs', 'Efectivo USD', 'Transferencia Bancaria',
    'Pago Móvil', 'Punto de Venta', 'Zelle', 'Cashea', 'Otro',
]


class Factura(db.Model):
    __tablename__ = 'facturas'
    id = db.Column(db.Integer, primary_key=True)
    correlativo = db.Column(db.String(40), unique=True, nullable=False)
    numero_control = db.Column(db.String(40), default='')            # Nro. de control fiscal
    paciente_id = db.Column(db.Integer, db.ForeignKey('pacientes.id'))
    orden_id = db.Column(db.Integer, db.ForeignKey('ordenes_laboratorio.id'))
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    fecha = db.Column(db.DateTime, default=_ahora)
    # Datos fiscales del cliente (pueden diferir del paciente)
    rif_cliente = db.Column(db.String(20), default='')
    razon_social_cliente = db.Column(db.String(200), default='')
    direccion_cliente = db.Column(db.String(255), default='')
    telefono_cliente = db.Column(db.String(30), default='')
    # Totales (moneda base = USD por defecto)
    subtotal_usd = db.Column(db.Float, default=0.0)
    subtotal_bs = db.Column(db.Float, default=0.0)
    descuento_pct = db.Column(db.Float, default=0.0)
    descuento_usd = db.Column(db.Float, default=0.0)
    iva_pct = db.Column(db.Float, default=0.0)                       # 0 si exento
    iva_usd = db.Column(db.Float, default=0.0)
    total_usd = db.Column(db.Float, default=0.0)
    total_bs = db.Column(db.Float, default=0.0)
    estado = db.Column(db.String(20), default='pendiente')           # pendiente|pagada|anulada|credito
    observaciones = db.Column(db.Text, default='')
    exonerado = db.Column(db.Boolean, default=False)
    motivo_exoneracion = db.Column(db.String(200), default='')

    paciente = db.relationship('Paciente')
    usuario = db.relationship('Usuario')
    items = db.relationship('FacturaItem', backref='factura', cascade='all, delete-orphan')
    pagos = db.relationship('Pago', backref='factura', cascade='all, delete-orphan')

    @property
    def total_pagado_usd(self):
        return sum(p.monto_usd for p in self.pagos if p.estado != 'anulado')

    @property
    def saldo_usd(self):
        return round(self.total_usd - self.total_pagado_usd, 2)

    @property
    def estado_pago(self):
        if self.estado == 'anulada':
            return 'Anulada'
        saldo = self.saldo_usd
        if saldo <= 0.005:
            return 'Pagada'
        if self.total_pagado_usd > 0:
            return 'Abono'
        return 'Pendiente'


class FacturaItem(db.Model):
    __tablename__ = 'factura_items'
    id = db.Column(db.Integer, primary_key=True)
    factura_id = db.Column(db.Integer, db.ForeignKey('facturas.id'), nullable=False)
    descripcion = db.Column(db.String(250), nullable=False)
    cantidad = db.Column(db.Float, default=1.0)
    precio_unit_usd = db.Column(db.Float, default=0.0)
    precio_unit_bs = db.Column(db.Float, default=0.0)
    subtotal_usd = db.Column(db.Float, default=0.0)
    subtotal_bs = db.Column(db.Float, default=0.0)
    exonerado = db.Column(db.Boolean, default=False)


class Pago(db.Model):
    __tablename__ = 'pagos'
    id = db.Column(db.Integer, primary_key=True)
    factura_id = db.Column(db.Integer, db.ForeignKey('facturas.id'), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    fecha = db.Column(db.DateTime, default=_ahora)
    metodo = db.Column(db.String(50), nullable=False)
    moneda = db.Column(db.String(10), default='USD')                  # USD | VES | divisa
    monto_usd = db.Column(db.Float, default=0.0)
    monto_bs = db.Column(db.Float, default=0.0)
    referencia = db.Column(db.String(120), default='')                # nro. referencia bancaria/pago móvil
    telefono_pago_movil = db.Column(db.String(30), default='')
    banco_emisor = db.Column(db.String(120), default='')
    estado = db.Column(db.String(15), default='confirmado')           # confirmado|anulado
    observaciones = db.Column(db.String(255), default='')

    usuario = db.relationship('Usuario')


# ---------------------------------------------------------------------------
# Auditoría
# ---------------------------------------------------------------------------

class LogAuditoria(db.Model):
    __tablename__ = 'logs_auditoria'
    id = db.Column(db.Integer, primary_key=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey('usuarios.id'))
    accion = db.Column(db.String(100), nullable=False)
    modulo = db.Column(db.String(50), default='')
    descripcion = db.Column(db.Text, default='')
    fecha = db.Column(db.DateTime, default=_ahora)
    ip_address = db.Column(db.String(45), default='')

    usuario = db.relationship('Usuario')


def registrar_log(accion, modulo='', descripcion=''):
    from flask import request
    from flask_login import current_user
    try:
        log = LogAuditoria(
            usuario_id=current_user.id if current_user.is_authenticated else None,
            accion=accion, modulo=modulo, descripcion=descripcion,
            ip_address=request.remote_addr or '')
        db.session.add(log)
        db.session.commit()
    except Exception:
        db.session.rollback()
