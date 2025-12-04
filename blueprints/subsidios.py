from flask import Blueprint, render_template, request, redirect, url_for, flash, session, send_file, jsonify
from db.data import get_connection
from datetime import datetime, date
from decimal import Decimal, getcontext
from io import BytesIO
from fpdf import FPDF
from functools import wraps
from dateutil.relativedelta import relativedelta
import json

subsidios_bp = Blueprint('subsidios', __name__, url_prefix='/subsidios')

# Configurar precisión decimal
getcontext().prec = 10

# Decorador para manejo de errores y conexiones DB
def handle_db_errors(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        conn = None
        try:
            conn = get_connection()
            if conn is None:
                flash("Error de conexión a la base de datos", "danger")
                return redirect(url_for('subsidios.seleccionar_descanso'))
            return f(conn, *args, **kwargs)
        except Exception as e:
            flash(f"Error inesperado: {str(e)}", "danger")
            return redirect(url_for('subsidios.seleccionar_descanso'))
        finally:
            if conn:
                conn.close()
    return wrapper

@subsidios_bp.route('/registrar', methods=['GET'])
@handle_db_errors
def seleccionar_descanso(conn):
    with conn.cursor(dictionary=True) as cursor:
        cursor.execute("""
            SELECT dm.id, dm.dni, t.nombre_completo, dm.fecha_inicio, dm.fecha_fin, dm.dias,
                   cda.total_dias, GREATEST(0, cda.total_dias - 20) AS dias_subsidiables
            FROM descansos_medicos dm
            JOIN trabajadores t ON dm.dni = t.dni
            JOIN control_dias_acumulados cda ON dm.dni = cda.dni AND YEAR(dm.fecha_inicio) = cda.año
            LEFT JOIN subsidios s ON dm.id = s.descanso_id
            WHERE cda.total_dias > 20 AND s.id IS NULL
            ORDER BY dm.fecha_inicio DESC
        """)
        descansos = cursor.fetchall()
        return render_template('subsidios.html', 
                             descansos=descansos, 
                             modo='seleccion', 
                             hoy=date.today().strftime('%Y-%m-%d'),
                             current_year=date.today().year)

@subsidios_bp.route('/registrar/<int:descanso_id>', methods=['GET', 'POST'])
@handle_db_errors
def registrar_subsidio(conn, descanso_id):
    meses = [
        (1, 'Enero'), (2, 'Febrero'), (3, 'Marzo'), 
        (4, 'Abril'), (5, 'Mayo'), (6, 'Junio'),
        (7, 'Julio'), (8, 'Agosto'), (9, 'Setiembre'), 
        (10, 'Octubre'), (11, 'Noviembre'), (12, 'Diciembre')
    ]
    
    with conn.cursor(dictionary=True) as cursor:
        # Verificar si el subsidio ya existe
        cursor.execute("SELECT id FROM subsidios WHERE descanso_id = %s", (descanso_id,))
        if cursor.fetchone():
            flash("Ya existe un subsidio para este descanso médico", "warning")
            return redirect(url_for('subsidios.seleccionar_descanso'))

        # Obtener datos del descanso
        cursor.execute("""
            SELECT dm.*, t.nombre_completo, t.sucursal, t.tipo_trabajador,
                   cda.total_dias, GREATEST(0, cda.total_dias - 20) AS dias_subsidiables
            FROM descansos_medicos dm
            JOIN trabajadores t ON dm.dni = t.dni
            JOIN control_dias_acumulados cda ON dm.dni = cda.dni AND YEAR(dm.fecha_inicio) = cda.año
            WHERE dm.id = %s
        """, (descanso_id,))
        datos = cursor.fetchone()

        if not datos:
            flash("Descanso médico no encontrado", "danger")
            return redirect(url_for('subsidios.seleccionar_descanso'))

        # Obtener las 12 últimas remuneraciones registradas
        cursor.execute("""
            SELECT mes, anio, sueldo, asignacion_familiar as asig_familiar, 
                   horas_extra_25 as he25, horas_extra_35 as he35, 
                   bono_nocturno, prima_textil, total
            FROM remuneraciones 
            WHERE dni = %s
            ORDER BY anio DESC, mes DESC 
            LIMIT 12
        """, (datos['dni'],))
        remuneraciones_existentes = cursor.fetchall()

        # Calcular los 12 meses anteriores a la fecha de inicio del descanso
        fecha_inicio = datos['fecha_inicio']
        meses_calculo = []
        for i in range(12):
            fecha = fecha_inicio - relativedelta(months=i)
            meses_calculo.append({
                'mes': fecha.month,
                'anio': fecha.year,
                'sueldo': 0,
                'asig_familiar': 0,
                'he25': 0,
                'he35': 0,
                'bono_nocturno': 0,
                'prima_textil': 0,
                'total': 0
            })

        # Combinar con datos existentes
        remuneraciones_form = []
        meses_completos = 0
        for mes_calc in meses_calculo:
            encontrado = False
            for rem in remuneraciones_existentes:
                if rem['mes'] == mes_calc['mes'] and rem['anio'] == mes_calc['anio']:
                    remuneraciones_form.append(rem)
                    encontrado = True
                    if rem['sueldo'] > 0:
                        meses_completos += 1
                    break
            if not encontrado:
                remuneraciones_form.append(mes_calc)

        if request.method == 'POST':
            try:
                remuneraciones = []
                total_general = Decimal('0')
                
                # Procesar datos del formulario
                for i in range(12):
                    mes = int(request.form.get(f'mes_{i}'))
                    anio = int(request.form.get(f'anio_{i}'))
                    sueldo = Decimal(request.form.get(f'sueldo_{i}', 0))
                    asignacion = Decimal(request.form.get(f'asignacion_{i}', 0))
                    he25 = Decimal(request.form.get(f'he25_{i}', 0))
                    he35 = Decimal(request.form.get(f'he35_{i}', 0))
                    bono = Decimal(request.form.get(f'bono_nocturno_{i}', 0))
                    prima = Decimal(request.form.get(f'prima_textil_{i}', 0))
                    total = sueldo + asignacion + he25 + he35 + bono + prima
                    
                    if sueldo <= 0:
                        raise ValueError(f"Sueldo inválido para {meses[mes-1][1]} {anio}")
                    
                    remuneraciones.append({
                        'mes': mes,
                        'anio': anio,
                        'sueldo': float(sueldo),
                        'asignacion_familiar': float(asignacion),
                        'horas_extra_25': float(he25),
                        'horas_extra_35': float(he35),
                        'bono_nocturno': float(bono),
                        'prima_textil': float(prima),
                        'total': float(total)
                    })
                    total_general += total

                # Validar que los meses correspondan a los 12 meses anteriores
                for i, rem in enumerate(remuneraciones):
                    fecha_esperada = fecha_inicio - relativedelta(months=i)
                    if rem['mes'] != fecha_esperada.month or rem['anio'] != fecha_esperada.year:
                        raise ValueError(
                            f"El mes {i+1} debe ser {meses[fecha_esperada.month-1][1]} {fecha_esperada.year}"
                        )

                # Calcular subsidio
                dias_subsidio = datos['dias_subsidiables']
                subsidio_diario = total_general / Decimal('360')
                monto_total = (subsidio_diario * Decimal(dias_subsidio)).quantize(Decimal('0.00'))

                # Registrar subsidio
                cursor.execute("""
                    INSERT INTO subsidios (
                        dni, descanso_id, monto, subsidio_diario, estado, fecha_generacion,
                        año, dias_subsidiables, total_remuneraciones, username
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    datos['dni'], descanso_id, float(monto_total), float(subsidio_diario), 
                    'Pendiente', date.today(), datos['fecha_inicio'].year, 
                    dias_subsidio, float(total_general), session.get('usuario', 'Sistema')
                ))
                
                # Registrar remuneraciones
                for rem in remuneraciones:
                    cursor.execute("""
                        INSERT INTO remuneraciones (
                            dni, mes, anio, sueldo, asignacion_familiar,
                            horas_extra_25, horas_extra_35, bono_nocturno,
                            prima_textil, total, descanso_id
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            sueldo = VALUES(sueldo),
                            asignacion_familiar = VALUES(asignacion_familiar),
                            horas_extra_25 = VALUES(horas_extra_25),
                            horas_extra_35 = VALUES(horas_extra_35),
                            bono_nocturno = VALUES(bono_nocturno),
                            prima_textil = VALUES(prima_textil),
                            total = VALUES(total)
                    """, (
                        datos['dni'], rem['mes'], rem['anio'], rem['sueldo'], rem['asignacion_familiar'],
                        rem['horas_extra_25'], rem['horas_extra_35'], rem['bono_nocturno'],
                        rem['prima_textil'], rem['total'], descanso_id
                    ))
                
                conn.commit()
                subsidio_id = cursor.lastrowid
                flash(f"Subsidio generado por S/ {monto_total:.2f}", "success")
                return redirect(url_for('subsidios.ver_subsidio', subsidio_id=subsidio_id))

            except ValueError as ve:
                conn.rollback()
                flash(f"Datos inválidos: {str(ve)}", "danger")
            except Exception as e:
                conn.rollback()
                flash(f"Error al procesar subsidio: {str(e)}", "danger")

        return render_template('subsidios.html',
                            datos=datos,
                            modo='registro',
                            remuneraciones=remuneraciones_form,
                            meses=meses,
                            current_year=date.today().year,
                            fecha_inicio=fecha_inicio,
                            meses_completos=meses_completos)

@subsidios_bp.route('/ver/<int:subsidio_id>')
@handle_db_errors
def ver_subsidio(conn, subsidio_id):
    meses = {
        1: 'Enero', 2: 'Febrero', 3: 'Marzo', 
        4: 'Abril', 5: 'Mayo', 6: 'Junio',
        7: 'Julio', 8: 'Agosto', 9: 'Setiembre', 
        10: 'Octubre', 11: 'Noviembre', 12: 'Diciembre'
    }
    
    with conn.cursor(dictionary=True) as cursor:
        cursor.execute("""
            SELECT s.*, t.nombre_completo, t.tipo_trabajador, 
                   dm.fecha_inicio, dm.fecha_fin, dm.dias
            FROM subsidios s
            JOIN descansos_medicos dm ON s.descanso_id = dm.id
            JOIN trabajadores t ON s.dni = t.dni
            WHERE s.id = %s
        """, (subsidio_id,))
        subsidio = cursor.fetchone()

        if not subsidio:
            flash("Subsidio no encontrado", "danger")
            return redirect(url_for('subsidios.seleccionar_descanso'))

        # Obtener remuneraciones
        cursor.execute("""
            SELECT mes, anio, sueldo, asignacion_familiar, horas_extra_25,
                   horas_extra_35, bono_nocturno, prima_textil, total
            FROM remuneraciones 
            WHERE dni = %s AND descanso_id = %s
            ORDER BY anio DESC, mes DESC
            LIMIT 12
        """, (subsidio['dni'], subsidio['descanso_id']))
        subsidio['remuneraciones'] = cursor.fetchall()

        return render_template('subsidios.html', 
                             modo='detalle', 
                             subsidio=subsidio,
                             meses=meses)

@subsidios_bp.route('/imprimir/<int:subsidio_id>')
@handle_db_errors
def imprimir_pdf(conn, subsidio_id):
    try:
        meses = ['', 'Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Set', 'Oct', 'Nov', 'Dic']
        
        with conn.cursor(dictionary=True) as cursor:
            # Obtener datos del subsidio
            cursor.execute("""
                SELECT s.*, t.nombre_completo, t.tipo_trabajador, 
                       dm.fecha_inicio, dm.fecha_fin, dm.dias
                FROM subsidios s
                JOIN descansos_medicos dm ON s.descanso_id = dm.id
                JOIN trabajadores t ON s.dni = t.dni
                WHERE s.id = %s
            """, (subsidio_id,))
            data = cursor.fetchone()

            if not data:
                flash("Subsidio no encontrado", "danger")
                return redirect(url_for('subsidios.seleccionar_descanso'))

            # Obtener remuneraciones
            cursor.execute("""
                SELECT mes, anio, sueldo, asignacion_familiar, horas_extra_25,
                       horas_extra_35, bono_nocturno, prima_textil, total
                FROM remuneraciones 
                WHERE dni = %s AND descanso_id = %s
                ORDER BY anio DESC, mes DESC
                LIMIT 12
            """, (data['dni'], subsidio_id))
            remuneraciones = cursor.fetchall()

        # Crear PDF
        pdf = FPDF()
        pdf.add_page()
        
        # Encabezado
        pdf.set_font('Arial', 'B', 16)
        pdf.cell(0, 10, 'COMPROBANTE DE SUBSIDIO POR DESCANSO MÉDICO', 0, 1, 'C')
        pdf.ln(10)
        
        # Datos del trabajador
        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, 'DATOS DEL TRABAJADOR', 0, 1)
        pdf.set_font('Arial', '', 10)
        
        pdf.cell(40, 8, 'Nombre Completo:', 0, 0)
        pdf.cell(0, 8, data['nombre_completo'], 0, 1)
        pdf.cell(40, 8, 'DNI:', 0, 0)
        pdf.cell(0, 8, data['dni'], 0, 1)
        pdf.cell(40, 8, 'Tipo Trabajador:', 0, 0)
        pdf.cell(0, 8, data['tipo_trabajador'], 0, 1)
        pdf.ln(5)
        
        # Datos del descanso
        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, 'DATOS DEL DESCANSO MÉDICO', 0, 1)
        pdf.set_font('Arial', '', 10)
        
        pdf.cell(40, 8, 'Fecha Inicio:', 0, 0)
        pdf.cell(0, 8, data['fecha_inicio'].strftime('%d/%m/%Y'), 0, 1)
        pdf.cell(40, 8, 'Fecha Fin:', 0, 0)
        pdf.cell(0, 8, data['fecha_fin'].strftime('%d/%m/%Y'), 0, 1)
        pdf.cell(40, 8, 'Días Totales:', 0, 0)
        pdf.cell(0, 8, str(data['dias']), 0, 1)
        pdf.cell(40, 8, 'Días Subsidiables:', 0, 0)
        pdf.cell(0, 8, str(data['dias_subsidiables']), 0, 1)
        pdf.ln(10)
        
        # Tabla de remuneraciones
        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, 'DETALLE DE REMUNERACIONES (ÚLTIMOS 12 MESES)', 0, 1)
        
        # Encabezados de tabla
        pdf.set_font('Arial', 'B', 10)
        pdf.set_fill_color(200, 220, 255)
        col_widths = [20, 15, 25, 25, 20, 20, 25, 25, 25]
        headers = ['Mes', 'Año', 'Sueldo', 'Asignación', 'HE 25%', 'HE 35%', 'Bono Noct.', 'Prima Textil', 'Total']
        
        for i, header in enumerate(headers):
            pdf.cell(col_widths[i], 8, header, 1, 0, 'C', 1)
        pdf.ln()
        
        # Filas de datos
        pdf.set_font('Arial', '', 8)
        
        for rem in remuneraciones:
            pdf.cell(col_widths[0], 8, meses[rem['mes']], 1, 0, 'C')
            pdf.cell(col_widths[1], 8, str(rem['anio']), 1, 0, 'C')
            pdf.cell(col_widths[2], 8, f"S/ {rem['sueldo']:.2f}", 1, 0, 'R')
            pdf.cell(col_widths[3], 8, f"S/ {rem['asignacion_familiar']:.2f}", 1, 0, 'R')
            pdf.cell(col_widths[4], 8, f"S/ {rem['horas_extra_25']:.2f}", 1, 0, 'R')
            pdf.cell(col_widths[5], 8, f"S/ {rem['horas_extra_35']:.2f}", 1, 0, 'R')
            pdf.cell(col_widths[6], 8, f"S/ {rem['bono_nocturno']:.2f}", 1, 0, 'R')
            pdf.cell(col_widths[7], 8, f"S/ {rem['prima_textil']:.2f}", 1, 0, 'R')
            pdf.cell(col_widths[8], 8, f"S/ {rem['total']:.2f}", 1, 1, 'R')
        
        # Total remuneraciones
        pdf.set_font('Arial', 'B', 10)
        pdf.cell(sum(col_widths[:-1]), 8, 'TOTAL REMUNERACIONES:', 1, 0, 'R')
        pdf.cell(col_widths[-1], 8, f"S/ {data['total_remuneraciones']:.2f}", 1, 1, 'R')
        
        # Cálculo del subsidio
        pdf.ln(10)
        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, 'CÁLCULO DEL SUBSIDIO', 0, 1)
        pdf.set_font('Arial', '', 10)
        
        pdf.multi_cell(0, 8, f"Subsidio Diario = Total Remuneraciones / 360 = S/ {data['total_remuneraciones']:.2f} / 360 = S/ {data['subsidio_diario']:.2f}")
        pdf.multi_cell(0, 8, f"Monto Total = Subsidio Diario × Días Subsidiables = S/ {data['subsidio_diario']:.2f} × {data['dias_subsidiables']} = S/ {data['monto']:.2f}")
        
        # Pie de página
        pdf.ln(15)
        pdf.cell(0, 8, 'Firma del Responsable: ___________________________', 0, 1, 'R')
        pdf.cell(0, 8, 'Fecha: ' + data['fecha_generacion'].strftime('%d/%m/%Y'), 0, 1, 'R')

        # Crear archivo temporal
        import tempfile
        import os
        temp_dir = tempfile.mkdtemp()
        pdf_path = os.path.join(temp_dir, f"subsidio_{subsidio_id}.pdf")
        pdf.output(pdf_path)

        # Enviar el archivo
        from flask import send_file
        response = send_file(
            pdf_path,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=f"subsidio_{subsidio_id}.pdf"
        )

        # Configurar limpieza del archivo temporal
        import functools
        response.call_on_close(functools.partial(os.remove, pdf_path))
        response.call_on_close(functools.partial(os.rmdir, temp_dir))

        return response

    except Exception as e:
        print(f"Error al generar PDF: {str(e)}")
        flash(f"Error al generar el PDF: {str(e)}", "danger")
        return redirect(url_for('subsidios.ver_subsidio', subsidio_id=subsidio_id))

@subsidios_bp.route('/marcar-pagado/<int:subsidio_id>', methods=['POST'])
@handle_db_errors
def marcar_pagado(conn, subsidio_id):
    with conn.cursor(dictionary=True) as cursor:
        cursor.execute("""
            UPDATE subsidios 
            SET estado = 'Pagado', fecha_pago = %s 
            WHERE id = %s
        """, (date.today(), subsidio_id))
        conn.commit()
    flash("Subsidio marcado como pagado correctamente", "success")
    return redirect(url_for('subsidios.ver_subsidio', subsidio_id=subsidio_id))

@subsidios_bp.route('/api/calcular', methods=['POST'])
def api_calcular_subsidio():
    try:
        data = request.get_json()
        if not data or 'remuneraciones' not in data or 'dias_subsidiables' not in data:
            return jsonify({'error': 'Datos incompletos'}), 400
        
        remuneraciones = data['remuneraciones']
        dias_subsidiables = Decimal(str(data['dias_subsidiables']))
        
        if len(remuneraciones) != 12:
            return jsonify({'error': 'Se requieren exactamente 12 remuneraciones'}), 400
        
        total = Decimal('0')
        for rem in remuneraciones:
            total += Decimal(str(rem.get('total', 0)))
        
        subsidio_diario = total / Decimal('360')
        monto_total = (subsidio_diario * dias_subsidiables).quantize(Decimal('0.00'))
        
        return jsonify({
            'total_remuneraciones': float(total.quantize(Decimal('0.00'))),
            'subsidio_diario': float(subsidio_diario.quantize(Decimal('0.00'))),
            'monto_total': float(monto_total),
            'dias_subsidiables': int(dias_subsidiables)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500