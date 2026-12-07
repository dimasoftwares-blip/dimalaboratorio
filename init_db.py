"""
Inicializa la base de datos del laboratorio y carga datos de prueba.

Uso:
    python init_db.py

Crea instance/laboratorio.db (SQLite) con el esquema completo y datos
semilla: usuarios, empresa, áreas, exámenes con parámetros, perfiles,
médicos y un par de pacientes/órdenes de ejemplo.
"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from models import (db, Usuario, Empresa, Configuracion, Paciente, Medico,
                    AreaLaboratorio, Examen, ParametroExamen, PerfilExamen,
                    PerfilItem, OrdenLaboratorio, OrdenItem)


def seed(app):
    with app.app_context():
        # ---------- Usuarios ----------
        usuarios = [
            ('admin', 'admin@dimalab.local', 'admin123', 'administrador', 'Administrador del Sistema'),
            ('bioanalista', 'bio@dimalab.local', 'lab12345', 'bioanalista', 'Lic. Bioanalista'),
            ('recepcion', 'recepcion@dimalab.local', 'recep123', 'recepcion', 'Recepción / Caja'),
        ]
        for username, email, pwd, rol, nombre in usuarios:
            if not Usuario.query.filter_by(username=username).first():
                u = Usuario(username=username, email=email, rol=rol, nombre_completo=nombre)
                u.set_password(pwd)
                db.session.add(u)
        db.session.flush()

        # ---------- Empresa ----------
        emp = Empresa.get()
        if not emp.razon_social:
            emp.razon_social = 'Inversiones Diagnósticas Karina, C.A.'
            emp.nombre_comercial = 'DimaLaboratorio'
            emp.rif = 'J-12345678-9'
            emp.estado = 'Miranda'
            emp.municipio = 'Los Salias'
            emp.parroquia = 'San Juan'
            emp.direccion = 'Calle Principal, Edif. Centro Médico, Local PB'
            emp.telefono = '0212-555-0101'
            emp.email = 'contacto@dimalaboratorio.com'
            emp.bioanalista_nombre = 'Lic. María Pérez'
            emp.bioanalista_colegiacion = 'CB-04567 / MPPS'
            emp.tasa_usd_bs = 36.50
            emp.moneda_base = 'USD'

        # ---------- Configuración ----------
        Configuracion.set('sistema_nombre', 'DimaLaboratorio')
        Configuracion.set('version', '1.0.0')

        # ---------- Médicos referentes ----------
        if Medico.query.count() == 0:
            medicos = [
                ('Carlos', 'Rodríguez', 'Medicina Interna', 'Clínica Santa Fe', 'J-30111222-3', '0414-555-0101'),
                ('Ana', 'González', 'Pediatría', 'Hospital Central', 'J-30222333-4', '0412-555-0202'),
                ('Luis', 'Martínez', 'Cardiología', 'Clínica del Este', 'J-30333444-5', '0424-555-0303'),
                ('Particular', '', '', '', '', ''),
            ]
            for n, a, esp, centro, rif, tel in medicos:
                db.session.add(Medico(nombre=n, apellido=a, especialidad=esp,
                                      centro=centro, rif=rif, telefono=tel))

        # ---------- Pacientes ----------
        if Paciente.query.count() == 0:
            db.session.add_all([
                Paciente(cedula='V123456789', nombre='Juan', apellido='Pérez',
                         fecha_nacimiento=date(1985, 3, 15), sexo='Masculino',
                         telefono='0414-123-4567', email='juan@example.com',
                         estado='Miranda', ciudad='Los Teques',
                         grupo_sanguineo='O+', antecedentes='Hipertensión controlada'),
                Paciente(cedula='V987654321', nombre='María', apellido='González',
                         fecha_nacimiento=date(1992, 7, 22), sexo='Femenino',
                         telefono='0424-987-6543', email='maria@example.com',
                         estado='Caracas', ciudad='Chacao',
                         grupo_sanguineo='A+', alergias='Penicilina'),
            ])

        # ---------- Áreas ----------
        areas_data = [
            ('Hematología', 'Hemograma, coagulación, grupo sanguíneo', 1),
            ('Química Clínica', 'Química sanguínea, perfil lipídico, electrolitos', 2),
            ('Uroanálisis', 'Examen físico, químico y microscópico de orina', 3),
            ('Inmunología', 'Pruebas inmunológicas y hormonales', 4),
            ('Microbiología', 'Cultivos, antibiogramas, serologías', 5),
            ('Endocrinología', 'Perfil tiroideo, glucosa, HbA1c', 6),
        ]
        areas = {}
        for nombre, desc, orden in areas_data:
            a = AreaLaboratorio.query.filter_by(nombre=nombre).first()
            if not a:
                a = AreaLaboratorio(nombre=nombre, descripcion=desc, orden=orden)
                db.session.add(a)
            areas[nombre] = a
        db.session.flush()

        # ---------- Exámenes con parámetros ----------
        def examen(codigo, nombre, area, muestra='Sangre total', prep='', entrega='24 horas',
                   precio=10.0, params=None):
            e = Examen.query.filter_by(codigo=codigo).first()
            if e:
                return e
            e = Examen(codigo=codigo, nombre=nombre, area=area, tipo_muestra=muestra,
                       preparacion=prep, tiempo_entrega=entrega, precio_usd=precio)
            db.session.add(e)
            db.session.flush()
            for i, p in enumerate(params or []):
                db.session.add(ParametroExamen(examen_id=e.id, orden=i + 1, **p))
            return e

        # Hematología
        examen('HEM001', 'Hemoglobina', areas['Hematología'], 'Sangre total EDTA',
               'Ninguna', 'Mismo día', 4.0, [
                   dict(nombre='Hemoglobina', unidad='g/dL', tipo_resultado='numerico',
                        ref_min=13.0, ref_max=17.5, critico_min=7.0, critico_max=20.0)])
        examen('HEM002', 'Hematocrito', areas['Hematología'], 'Sangre total EDTA',
               'Ninguna', 'Mismo día', 4.0, [
                   dict(nombre='Hematocrito', unidad='%VC', tipo_resultado='numerico',
                        ref_min=40.0, ref_max=52.0)])
        examen('HEM003', 'Recuento Leucocitos', areas['Hematología'], 'Sangre total EDTA',
               'Ninguna', 'Mismo día', 5.0, [
                   dict(nombre='Leucocitos', unidad='10³/µL', tipo_resultado='numerico',
                        ref_min=4.0, ref_max=11.0, critico_min=1.5, critico_max=30.0)])
        examen('HEM004', 'Plaquetas', areas['Hematología'], 'Sangre total EDTA',
               'Ninguna', 'Mismo día', 5.0, [
                   dict(nombre='Plaquetas', unidad='10³/µL', tipo_resultado='numerico',
                        ref_min=150.0, ref_max=450.0, critico_min=50.0, critico_max=1000.0)])
        examen('HEM005', 'Eritrosedimentación (VSG)', areas['Hematología'], 'Sangre total',
               'Ninguna', 'Mismo día', 3.5, [
                   dict(nombre='VSG', unidad='mm/h', tipo_resultado='numerico',
                        ref_min=0, ref_max=15)])
        examen('HEM010', 'Grupo Sanguíneo y Factor Rh', areas['Hematología'], 'Sangre total EDTA',
               'Ninguna', 'Mismo día', 6.0, [
                   dict(nombre='Grupo', unidad='', tipo_resultado='seleccion',
                        opciones='O+,O-,A+,A-,B+,B-,AB+,AB-'),
                   dict(nombre='Factor Rh', unidad='', tipo_resultado='seleccion',
                        opciones='Positivo,Negativo')])

        # Química
        examen('QMC001', 'Glucosa', areas['Química Clínica'], 'Suero',
               'Ayuno 8 horas', 'Mismo día', 4.5, [
                   dict(nombre='Glucosa', unidad='mg/dL', tipo_resultado='numerico',
                        ref_min=70.0, ref_max=99.0, critico_min=50.0, critico_max=400.0)])
        examen('QMC002', 'Urea', areas['Química Clínica'], 'Suero',
               'Ninguna', 'Mismo día', 4.0, [
                   dict(nombre='Urea', unidad='mg/dL', tipo_resultado='numerico',
                        ref_min=15.0, ref_max=45.0)])
        examen('QMC003', 'Creatinina', areas['Química Clínica'], 'Suero',
               'Ninguna', 'Mismo día', 4.5, [
                   dict(nombre='Creatinina', unidad='mg/dL', tipo_resultado='numerico',
                        ref_min=0.6, ref_max=1.2)])
        examen('QMC004', 'Colesterol Total', areas['Química Clínica'], 'Suero',
               'Ayuno 12 horas', '24 horas', 5.0, [
                   dict(nombre='Colesterol Total', unidad='mg/dL', tipo_resultado='numerico',
                        ref_min=0, ref_max=200.0)])
        examen('QMC005', 'Triglicéridos', areas['Química Clínica'], 'Suero',
               'Ayuno 12 horas', '24 horas', 5.0, [
                   dict(nombre='Triglicéridos', unidad='mg/dL', tipo_resultado='numerico',
                        ref_min=0, ref_max=150.0)])
        examen('QMC006', 'HDL', areas['Química Clínica'], 'Suero',
               'Ayuno 12 horas', '24 horas', 5.0, [
                   dict(nombre='HDL', unidad='mg/dL', tipo_resultado='numerico',
                        ref_min=40.0, ref_max=80.0)])
        examen('QMC007', 'LDL', areas['Química Clínica'], 'Suero',
               'Ayuno 12 horas', '24 horas', 5.0, [
                   dict(nombre='LDL', unidad='mg/dL', tipo_resultado='numerico',
                        ref_min=0, ref_max=100.0)])
        examen('QMC008', 'TGO (AST)', areas['Química Clínica'], 'Suero',
               'Ninguna', '24 horas', 4.5, [
                   dict(nombre='TGO', unidad='U/L', tipo_resultado='numerico',
                        ref_min=10.0, ref_max=40.0)])
        examen('QMC009', 'TGP (ALT)', areas['Química Clínica'], 'Suero',
               'Ninguna', '24 horas', 4.5, [
                   dict(nombre='TGP', unidad='U/L', tipo_resultado='numerico',
                        ref_min=7.0, ref_max=56.0)])

        # Uroanálisis
        examen('URO001', 'Uroanálisis Completo', areas['Uroanálisis'], 'Orina',
               'Muestra de chorro medio', 'Mismo día', 8.0, [
                   dict(nombre='Color', unidad='', tipo_resultado='texto'),
                   dict(nombre='Aspecto', unidad='', tipo_resultado='seleccion',
                        opciones='Claro,Turbio'),
                   dict(nombre='Densidad', unidad='', tipo_resultado='numerico',
                        ref_min=1.005, ref_max=1.030),
                   dict(nombre='pH', unidad='', tipo_resultado='numerico',
                        ref_min=4.5, ref_max=8.0),
                   dict(nombre='Leucocitos', unidad='/campo', tipo_resultado='numerico',
                        ref_min=0, ref_max=5),
                   dict(nombre='Eritrocitos', unidad='/campo', tipo_resultado='numerico',
                        ref_min=0, ref_max=3),
                   dict(nombre='Células Epiteliales', unidad='/campo', tipo_resultado='texto'),
                   dict(nombre='Bacterias', unidad='', tipo_resultado='seleccion',
                        opciones='Ausentes,Escasas,Moderadas,Numerosas')])

        # Inmunología / Endocrinología
        examen('INM001', 'TSH', areas['Inmunología'], 'Suero',
               'Ninguna', '48 horas', 12.0, [
                   dict(nombre='TSH', unidad='µUI/mL', tipo_resultado='numerico',
                        ref_min=0.4, ref_max=4.0)])
        examen('INM002', 'T4 Libre', areas['Inmunología'], 'Suero',
               'Ninguna', '48 horas', 14.0, [
                   dict(nombre='T4 Libre', unidad='ng/dL', tipo_resultado='numerico',
                        ref_min=0.8, ref_max=1.8)])
        examen('INM003', 'HbA1c', areas['Endocrinología'], 'Sangre total EDTA',
               'Ninguna', '24 horas', 15.0, [
                   dict(nombre='Hemoglobina Glicosilada', unidad='%', tipo_resultado='numerico',
                        ref_min=4.0, ref_max=5.6)])
        examen('INM004', 'Proteína C Reactiva (PCR)', areas['Inmunología'], 'Suero',
               'Ninguna', '24 horas', 9.0, [
                   dict(nombre='PCR', unidad='mg/L', tipo_resultado='numerico',
                        ref_min=0, ref_max=5.0)])

        # Microbiología
        examen('MIC001', 'Urocultivo con Antibiograma', areas['Microbiología'], 'Orina',
               'Muestra de chorro medio en frasco estéril', '72 horas', 25.0, [
                   dict(nombre='Urocultivo', unidad='', tipo_resultado='texto'),
                   dict(nombre='Antibiograma', unidad='', tipo_resultado='texto')])

        # ---------- Perfiles ----------
        if PerfilExamen.query.count() == 0:
            def perfil(nombre, desc, prep, entrega, precio, codigos):
                p = PerfilExamen(nombre=nombre, descripcion=desc, preparacion=prep,
                                 tiempo_entrega=entrega, precio_usd=precio)
                db.session.add(p)
                db.session.flush()
                for c in codigos:
                    ex = Examen.query.filter_by(codigo=c).first()
                    if ex:
                        db.session.add(PerfilItem(perfil_id=p.id, examen_id=ex.id))

            perfil('Hemograma Completo', 'Hemograma con fórmula', 'Ninguna', 'Mismo día', 18.0,
                   ['HEM001', 'HEM002', 'HEM003', 'HEM004', 'HEM005'])
            perfil('Química Sanguínea Básica', 'Glucosa, urea y creatinina', 'Ayuno 8 horas', '24 horas', 15.0,
                   ['QMC001', 'QMC002', 'QMC003'])
            perfil('Perfil Lipídico', 'Colesterol total, HDL, LDL y triglicéridos', 'Ayuno 12 horas', '24 horas', 28.0,
                   ['QMC004', 'QMC005', 'QMC006', 'QMC007'])
            perfil('Perfil Tiroideo', 'TSH y T4 libre', 'Ninguna', '48 horas', 30.0,
                   ['INM001', 'INM002'])
            perfil('Check-up General', 'Hemograma + química básica + uroanálisis', 'Ayuno 8 horas', '24-48 horas', 55.0,
                   ['HEM001', 'HEM002', 'HEM003', 'HEM004', 'QMC001', 'QMC002', 'QMC003', 'URO001'])

        # ---------- Orden de ejemplo ----------
        if OrdenLaboratorio.query.count() == 0:
            p1 = Paciente.query.filter_by(cedula='V123456789').first()
            m1 = Medico.query.filter(Medico.especialidad == 'Medicina Interna').first()
            if p1:
                orden = OrdenLaboratorio(
                    correlativo='ORD-000001', paciente_id=p1.id,
                    medico_id=m1.id if m1 else None, usuario_id=1,
                    estado='muestra_tomada', prioridad='rutina',
                    indicacion='Control anual', total_usd=46.0, total_bs=round(46.0 * 36.50, 2))
                db.session.add(orden)
                db.session.flush()
                for ex in Examen.query.filter(Examen.codigo.in_(['HEM001', 'HEM002', 'HEM003', 'QMC001'])).all():
                    db.session.add(OrdenItem(orden_id=orden.id, tipo='examen',
                                             examen_id=ex.id, precio_usd=ex.precio_usd,
                                             precio_bs=round(ex.precio_usd * 36.50, 2)))
                emp.correlativo_orden = 1

        db.session.commit()
        print('[OK] Base de datos inicializada correctamente.')
        print('  Usuario admin: admin / admin123')
        print('  Bioanalista:   bioanalista / lab12345')
        print('  Recepción:     recepcion / recep123')


def main():
    app = create_app()
    with app.app_context():
        db.create_all()
    seed(app)


if __name__ == '__main__':
    main()
