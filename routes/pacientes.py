"""Módulo de Pacientes: registro, búsqueda por cédula/nombre y ficha."""
import re
from datetime import datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import current_user

from models import db, Paciente, Medico, registrar_log
from routes.auth import staff

bp = Blueprint('pacientes', __name__, url_prefix='/pacientes')


def _parse_fecha(s):
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except (ValueError, TypeError):
            continue
    return None


def _normalizar_cedula(cedula):
    """Normaliza cédulas venezolanas: V-12345678-9 / E-... / pasaporte."""
    c = (cedula or '').strip().upper()
    c = re.sub(r'\s+', '', c)
    # V-12345678-9 -> V123456789
    c = c.replace('-', '')
    if re.match(r'^[VEGJ]\d+', c):
        return c
    return c


def _datos_form():
    return dict(
        cedula=_normalizar_cedula(request.form.get('cedula')),
        nombre=request.form.get('nombre', '').strip(),
        apellido=request.form.get('apellido', '').strip(),
        fecha_nacimiento=_parse_fecha(request.form.get('fecha_nacimiento')),
        sexo=request.form.get('sexo', '').strip(),
        telefono=request.form.get('telefono', '').strip(),
        telefono_secundario=request.form.get('telefono_secundario', '').strip(),
        email=request.form.get('email', '').strip(),
        direccion=request.form.get('direccion', '').strip(),
        estado=request.form.get('estado', '').strip(),
        ciudad=request.form.get('ciudad', '').strip(),
        grupo_sanguineo=request.form.get('grupo_sanguineo', '').strip(),
        alergias=request.form.get('alergias', '').strip(),
        antecedentes=request.form.get('antecedentes', '').strip(),
        observaciones=request.form.get('observaciones', '').strip(),
        medico_tratante_id=request.form.get('medico_tratante_id') or None,
    )


@bp.route('/')
@staff
def index():
    q = request.args.get('q', '').strip()
    pacientes = Paciente.buscar(q) if q else Paciente.query.order_by(
        Paciente.apellido, Paciente.nombre).limit(300).all()
    return render_template('pacientes/index.html', pacientes=pacientes, q=q)


@bp.route('/nuevo', methods=['GET', 'POST'])
@staff
def nuevo():
    medicos = Medico.query.filter_by(activo=True).order_by(Medico.apellido).all()
    if request.method == 'POST':
        d = _datos_form()
        if not d['cedula'] or not d['nombre'] or not d['apellido']:
            flash('Cédula, nombre y apellido son obligatorios.', 'danger')
            return render_template('pacientes/form.html', paciente=None, medicos=medicos)
        if Paciente.query.filter_by(cedula=d['cedula']).first():
            flash(f'Ya existe un paciente con la cédula {d["cedula"]}.', 'danger')
            return render_template('pacientes/form.html', paciente=None, medicos=medicos, form=d)
        if d['medico_tratante_id']:
            d['medico_tratante_id'] = int(d['medico_tratante_id'])
        paciente = Paciente(**d)
        db.session.add(paciente)
        db.session.commit()
        registrar_log('crear', 'pacientes', f'Paciente {paciente.nombre_completo} ({paciente.cedula})')
        flash('Paciente registrado correctamente.', 'success')
        return redirect(url_for('pacientes.index'))
    return render_template('pacientes/form.html', paciente=None, medicos=medicos)


@bp.route('/<int:id>/editar', methods=['GET', 'POST'])
@staff
def editar(id):
    paciente = db.session.get(Paciente, id)
    if not paciente:
        flash('Paciente no encontrado.', 'danger')
        return redirect(url_for('pacientes.index'))
    medicos = Medico.query.filter_by(activo=True).order_by(Medico.apellido).all()
    if request.method == 'POST':
        d = _datos_form()
        if not d['cedula'] or not d['nombre'] or not d['apellido']:
            flash('Cédula, nombre y apellido son obligatorios.', 'danger')
            return render_template('pacientes/form.html', paciente=paciente, medicos=medicos, form=d)
        dup = Paciente.query.filter(Paciente.cedula == d['cedula'], Paciente.id != id).first()
        if dup:
            flash(f'La cédula {d["cedula"]} ya está registrada por otro paciente.', 'danger')
            return render_template('pacientes/form.html', paciente=paciente, medicos=medicos, form=d)
        for k, v in d.items():
            setattr(paciente, k, v)
        db.session.commit()
        registrar_log('actualizar', 'pacientes', f'Paciente {paciente.nombre_completo} editado')
        flash('Paciente actualizado correctamente.', 'success')
        return redirect(url_for('pacientes.index'))
    return render_template('pacientes/form.html', paciente=paciente, medicos=medicos)


@bp.route('/<int:id>/detalle')
@staff
def detalle(id):
    p = db.session.get(Paciente, id)
    if not p:
        return jsonify({'error': 'no encontrado'}), 404
    return jsonify({
        'id': p.id, 'cedula': p.cedula, 'nombre_completo': p.nombre_completo,
        'nombre': p.nombre, 'apellido': p.apellido,
        'fecha_nacimiento': p.fecha_nacimiento.strftime('%d/%m/%Y') if p.fecha_nacimiento else '',
        'edad': p.edad, 'sexo': p.sexo, 'telefono': p.telefono,
        'telefono_secundario': p.telefono_secundario, 'email': p.email,
        'direccion': p.direccion, 'estado': p.estado, 'ciudad': p.ciudad,
        'grupo_sanguineo': p.grupo_sanguineo,
        'alergias': p.alergias, 'antecedentes': p.antecedentes,
        'observaciones': p.observaciones,
        'fecha_registro': p.fecha_registro.strftime('%d/%m/%Y') if p.fecha_registro else '',
        'medico_tratante': p.medico_tratante.nombre_completo if p.medico_tratante else '',
    })


@bp.route('/<int:id>/eliminar', methods=['POST'])
@staff
def eliminar(id):
    p = db.session.get(Paciente, id)
    if p:
        p.activo = False
        db.session.commit()
        registrar_log('eliminar', 'pacientes', f'Paciente {p.nombre_completo} desactivado')
        flash('Paciente desactivado.', 'success')
    return redirect(url_for('pacientes.index'))
