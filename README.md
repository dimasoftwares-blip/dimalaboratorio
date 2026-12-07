# DimaLaboratorio — Sistema de Gestión de Laboratorio Clínico

Sistema web en **Flask** que replica la interfaz, estética y patrones de UX/UI de
**DimaClinic**, adaptado al dominio de laboratorio clínico con enfoque
venezolano (RIF, cédulas V-/E-, métodos de pago locales, moneda USD/Bs).

## Características

- **Autenticación y roles**: Administrador, Bioanalista, Recepción/Caja.
- **Pacientes**: registro con cédula venezolana (V-/E-/G-) o pasaporte,
  edad calculada automáticamente, sexo, grupo sanguíneo, alergias y antecedentes.
- **Catálogo**: médicos referentes, áreas de laboratorio (Hematología,
  Química, Uroanálisis, etc.), exámenes con parámetros/analitos, valores de
  referencia (rangos generales y por edad/sexo), tipos de resultado
  (numérico, texto, selección) y perfiles/paquetes.
- **Órdenes**: correlativo configurable, estados del flujo
  (*Pendiente de muestra → Muestra tomada → En proceso → Validado → Entregado → Anulado*),
  ticket imprimible.
- **Resultados**: captura ágil por parámetro con **resaltado automático**
  de valores fuera de rango (alto/bajo/crítico) sin bloquear observaciones,
  validación por bioanalista y control de estados.
- **Reportes**: vista imprimible y **PDF** (xhtml2pdf) con encabezado de
  empresa (logo, RIF, dirección), datos del paciente y firma del bioanalista.
- **Facturación Venezuela**: precios USD/Bs, descuentos, exoneración/IVA,
  métodos de pago (Efectivo Bs/USD, Pago Móvil, Transferencia, P. de Venta,
  Zelle, Cashea), referencias bancarias, saldos y cuentas por cobrar.
- **Configuración de Empresa**: datos fiscales, logo, bioanalista responsable
  (colegiación/firma), moneda y tasa BCV, correlativos y **selector de motor
  de base de datos** (SQLite activo / PostgreSQL preparado).
- **Auditoría** y **respaldo/exportación** de la base SQLite.

## Ejecución

```bash
pip install -r requirements.txt
python init_db.py      # crea instance/laboratorio.db + datos semilla
python app.py          # http://localhost:5000
```

Credenciales semilla:

| Usuario      | Contraseña  | Rol          |
|--------------|-------------|--------------|
| `admin`      | `admin123`  | Administrador|
| `bioanalista`| `lab12345`  | Bioanalista  |
| `recepcion`  | `recep123`  | Recepción    |

## Base de datos

- **SQLite** (por defecto): `instance/laboratorio.db`, con
  `PRAGMA foreign_keys = ON` activado en el engine.
- **PostgreSQL** (preparado): cambie `MOTOR_BD=postgres` en `.env` (o desde
  *Administración → Configuración → Motor de Base de Datos*) y ajuste
  `POSTGRES_*`. Como todo el acceso a datos es vía SQLAlchemy ORM, **no se
  requiere reescribir la lógica de negocio**; solo cree la base destino y
  ejecute `python init_db.py` con el nuevo motor.

## Estructura

```
dimalaboratorio/
├── app.py               # Factory, login, filtros, blueprints
├── config.py            # Config + selector de motor (.env)
├── models.py            # Modelos SQLAlchemy
├── init_db.py           # Esquema + datos semilla
├── routes/              # Blueprints: auth, pacientes, catalogo,
│                        # ordenes, resultados, facturacion, admin, reportes
├── templates/           # base.html (sidebar estilo DimaClinic) + módulos
└── static/              # vendor bootstrap/tailwind/fontawesome + css
```
