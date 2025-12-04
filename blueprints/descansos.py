from flask import Blueprint, render_template, request, jsonify, current_app
from db.data import get_connection
from werkzeug.utils import secure_filename
import os
from datetime import datetime
from werkzeug.utils import secure_filename

descansos_bp = Blueprint('descansos', __name__, url_prefix='/descansos')

# Configuración de archivos
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg'}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def secure_filename_custom(filename):
    """Versión mejorada de secure_filename"""
    filename = secure_filename(filename)
    # Reemplazar espacios por guiones bajos y quitar caracteres problemáticos
    return filename.replace(' ', '_').replace('%', '').replace('$', '')

def create_user_folder(dni):
    """Crea la carpeta del usuario si no existe"""
    user_folder = os.path.join(current_app.config['UPLOAD_FOLDER'], dni)
    try:
        os.makedirs(user_folder, exist_ok=True)
        return user_folder
    except OSError as e:
        current_app.logger.error(f"Error al crear carpeta para DNI {dni}: {str(e)}")
        raise

@descansos_bp.route('/', methods=['GET', 'POST'])
def vista_descansos():
    if request.method == 'POST':
        try:
            # Validar campos requeridos
            required_fields = [
                'dni', 'fecha_inicio', 'fecha_fin', 'centro_salud',
                'tipo_descanso', 'medico', 'codigo_medico',
                'diagnostico', 'zona_afectada', 'documento'
            ]
            
            missing_fields = [field for field in required_fields if not request.form.get(field) and field != 'documento']
            if missing_fields:
                return render_template('descansos.html', 
                                    mensaje=f"Faltan campos requeridos: {', '.join(missing_fields)}")

            # Validar documento
            if 'documento' not in request.files:
                return render_template('descansos.html', 
                                    mensaje="Debe subir un documento médico")
            
            archivo = request.files['documento']
            if archivo.filename == '':
                return render_template('descansos.html', 
                                    mensaje="No se ha seleccionado ningún archivo")

            # Obtener datos del formulario
            datos = {
                'dni': request.form['dni'],
                'fecha_inicio': request.form['fecha_inicio'],
                'fecha_fin': request.form['fecha_fin'],
                'dias': request.form['dias'],
                'centro_salud': request.form['centro_salud'],
                'tipo_descanso': request.form['tipo_descanso'],
                'medico': request.form['medico'],
                'codigo_medico': request.form['codigo_medico'],
                'diagnostico': request.form['diagnostico'],
                'zona_afectada': request.form['zona_afectada'],
                'descripcion': request.form.get('descripcion', ''),
                'username': request.form.get('username', 'sistema')
            }

            # Validar fechas
            fecha_inicio = datetime.strptime(datos['fecha_inicio'], '%Y-%m-%d')
            fecha_fin = datetime.strptime(datos['fecha_fin'], '%Y-%m-%d')
            if fecha_fin < fecha_inicio:
                return render_template('descansos.html', 
                                    mensaje="La fecha fin no puede ser anterior a la fecha inicio")

            # Validar archivo
            if not allowed_file(archivo.filename):
                return render_template('descansos.html', 
                                    mensaje="Tipo de archivo no permitido. Solo PDF, PNG, JPG, JPEG")
            
            # Verificar tamaño del archivo
            archivo.seek(0, os.SEEK_END)
            file_size = archivo.tell()
            archivo.seek(0)
            if file_size > MAX_FILE_SIZE:
                return render_template('descansos.html',
                                    mensaje=f"El archivo excede el tamaño máximo de {MAX_FILE_SIZE/1024/1024}MB")

            # Crear carpeta por DNI
            user_folder = create_user_folder(datos['dni'])
            
            # Generar nombre único para el archivo
            filename = secure_filename_custom(archivo.filename)
            filepath = os.path.join(user_folder, filename)
            
            # Evitar sobreescritura
            counter = 1
            while os.path.exists(filepath):
                name, ext = os.path.splitext(filename)
                filename = f"{name}_{counter}{ext}"
                filepath = os.path.join(user_folder, filename)
                counter += 1

            # Guardar archivo
            archivo.save(filepath)
            datos['documento'] = filename  # Guardamos solo el nombre del archivo

            conn = get_connection()
            with conn.cursor(dictionary=True) as cursor:
                # Verificar que el trabajador existe
                cursor.execute("SELECT 1 FROM trabajadores WHERE dni = %s", (datos['dni'],))
                if not cursor.fetchone():
                    # Eliminar archivo subido si el trabajador no existe
                    try:
                        os.remove(filepath)
                    except OSError as e:
                        current_app.logger.error(f"Error al eliminar archivo: {str(e)}")
                    
                    return render_template('descansos.html', 
                                        mensaje="El trabajador no existe en el sistema")

                # Validar solapamiento de fechas
                cursor.execute("""
                    SELECT COUNT(*) AS total
                    FROM descansos_medicos
                    WHERE dni = %s
                    AND (
                        (fecha_inicio <= %s AND fecha_fin >= %s) OR
                        (fecha_inicio <= %s AND fecha_fin >= %s) OR
                        (fecha_inicio >= %s AND fecha_fin <= %s)
                    )
                """, (
                    datos['dni'], datos['fecha_inicio'], datos['fecha_inicio'],
                    datos['fecha_fin'], datos['fecha_fin'],
                    datos['fecha_inicio'], datos['fecha_fin']
                ))
                if cursor.fetchone()['total'] > 0:
                    # Eliminar archivo si hay solapamiento
                    try:
                        os.remove(filepath)
                    except OSError as e:
                        current_app.logger.error(f"Error al eliminar archivo: {str(e)}")
                    
                    return render_template('descansos.html', 
                                        mensaje="Ya existe un descanso médico registrado en ese rango de fechas")

                # Insertar descanso médico
                cursor.execute("""
                    INSERT INTO descansos_medicos 
                    (dni, fecha_inicio, fecha_fin, dias, diagnostico, zona_afectada,
                    centro_salud, tipo_descanso, medico, codigo_medico, documento, descripcion, username) 
                    VALUES (%(dni)s, %(fecha_inicio)s, %(fecha_fin)s, %(dias)s, %(diagnostico)s, %(zona_afectada)s,
                    %(centro_salud)s, %(tipo_descanso)s, %(medico)s, %(codigo_medico)s, %(documento)s, %(descripcion)s, %(username)s)
                """, datos)

                # Actualizar días acumulados
                año = fecha_inicio.year
                cursor.execute("""
                    INSERT INTO control_dias_acumulados (dni, año, total_dias)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE 
                    total_dias = total_dias + %s,
                    fecha_actualizacion = CURRENT_TIMESTAMP
                """, (datos['dni'], año, datos['dias'], datos['dias']))

                conn.commit()
                return render_template('descansos.html', 
                                    mensaje="Descanso médico registrado correctamente")

        except Exception as e:
            current_app.logger.error(f"Error al registrar descanso: {str(e)}")
            return render_template('descansos.html', 
                                mensaje=f"Error al registrar el descanso: {str(e)}")
        finally:
            if 'conn' in locals():
                conn.close()

    return render_template('descansos.html')

@descansos_bp.route('/buscar_dni', methods=['GET'])
def buscar_dni():
    dni = request.args.get('dni', '').strip()
    if not dni or len(dni) < 8:
        return jsonify({"error": "DNI inválido"}), 400

    conn = get_connection()
    try:
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT nombre_completo AS nombre, nombre_cargo AS cargo, estado_empleado
                FROM trabajadores 
                WHERE dni = %s
            """, (dni,))
            trabajador = cursor.fetchone()

            if not trabajador:
                return jsonify({"error": "Empleado no encontrado"}), 404
            
            if trabajador['estado_empleado'] != 'Activo':
                return jsonify({
                    "nombre": trabajador['nombre'],
                    "cargo": trabajador['cargo'],
                    "advertencia": "El empleado no está activo"
                })

            return jsonify({
                "nombre": trabajador['nombre'],
                "cargo": trabajador['cargo']
            })
    except Exception as e:
        current_app.logger.error(f"Error al buscar DNI {dni}: {str(e)}")
        return jsonify({"error": "Error interno al buscar empleado"}), 500
    finally:
        conn.close()

@descansos_bp.route('/sugerir_dni', methods=['GET'])
def sugerir_dni():
    term = request.args.get('term', '').strip()
    if not term or len(term) < 3:
        return jsonify([])

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT dni FROM trabajadores 
                WHERE dni LIKE %s 
                AND estado_empleado = 'Activo'
                ORDER BY dni
                LIMIT 10
            """, (f'{term}%',))
            resultados = [fila[0] for fila in cursor.fetchall()]
            return jsonify(resultados)
    except Exception as e:
        current_app.logger.error(f"Error al sugerir DNIs: {str(e)}")
        return jsonify([])
    finally:
        conn.close()

@descansos_bp.route('/buscar_diagnostico', methods=['GET'])
def buscar_diagnostico():
    term = request.args.get('term', '').strip()
    if not term or len(term) < 3:
        return jsonify([])

    conn = get_connection()
    try:
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT diagnostico, zona_afectada 
                FROM diagnostico_categoria 
                WHERE diagnostico LIKE %s 
                ORDER BY diagnostico
                LIMIT 10
            """, (f'%{term}%',))
            resultados = cursor.fetchall()
            return jsonify(resultados)
    except Exception as e:
        current_app.logger.error(f"Error al buscar diagnósticos: {str(e)}")
        return jsonify([])
    finally:
        conn.close()

@descansos_bp.route('/historial/<dni>', methods=['GET'])
def historial_descansos(dni):
    if not dni or len(dni) < 8:
        return jsonify({"error": "DNI inválido"}), 400

    conn = get_connection()
    try:
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute("SELECT 1 FROM trabajadores WHERE dni = %s", (dni,))
            if not cursor.fetchone():
                return jsonify({"error": "Trabajador no encontrado"}), 404

            cursor.execute("""
                SELECT id, fecha_inicio, fecha_fin, dias, diagnostico, zona_afectada,
                       centro_salud, tipo_descanso, medico, documento, descripcion
                FROM descansos_medicos
                WHERE dni = %s
                ORDER BY fecha_inicio DESC
                LIMIT 50
            """, (dni,))
            descansos = cursor.fetchall()

            cursor.execute("""
                SELECT año, total_dias 
                FROM control_dias_acumulados
                WHERE dni = %s
                ORDER BY año DESC
            """, (dni,))
            dias_acumulados = cursor.fetchall()

            return jsonify({
                "descansos": descansos,
                "dias_acumulados": dias_acumulados
            })
    except Exception as e:
        current_app.logger.error(f"Error al obtener historial para DNI {dni}: {str(e)}")
        return jsonify({"error": "Error interno al obtener historial"}), 500
    finally:
        conn.close()



#consulta medico - medicos del peru

@descansos_bp.route('/verificar_cmp', methods=['POST'])
def verificar_cmp():
    import requests
    from bs4 import BeautifulSoup
    data = request.get_json()
    payload = {
        "cmp": data.get("cmp", ""),
        "appaterno": data.get("appaterno", ""),
        "apmaterno": data.get("apmaterno", ""),
        "nombres": data.get("nombres", "")
    }

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://aplicaciones.cmp.org.pe/conoce_a_tu_medico/index.php",
        "Origin": "https://aplicaciones.cmp.org.pe",
        "Content-Type": "application/x-www-form-urlencoded"
    }

    try:
        response = requests.post("https://aplicaciones.cmp.org.pe/conoce_a_tu_medico/datos-colegiado.php",
                                 data=payload, headers=headers, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        tabla = soup.find("table", {"border": "1"})
        if tabla:
            fila = tabla.find_all("tr")[1]
            celdas = fila.find_all("td")
            return jsonify({
                "cmp": celdas[1].text.strip(),
                "appaterno": celdas[2].text.strip(),
                "apmaterno": celdas[3].text.strip(),
                "nombres": celdas[4].text.strip(),
                "detalle_url": "https://aplicaciones.cmp.org.pe/conoce_a_tu_medico/" + celdas[0].find("a")["href"]
            })
        else:
            return jsonify({"error": "No se encontró al médico"}), 404
    except Exception as e:
        return jsonify({"error": f"Error al consultar CMP: {str(e)}"}), 500
