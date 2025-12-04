from flask import Blueprint, render_template, request, jsonify, send_file, current_app
from db.data import get_connection
from datetime import datetime
from fpdf import FPDF
import io
import os
from io import BytesIO

lista_descansos_bp = Blueprint('lista', __name__, url_prefix='/lista')

@lista_descansos_bp.route('/')
def vista_listadescansos():
    conn = get_connection()
    if conn is None:
        return "Error al conectar con la base de datos"

    try:
        # Obtener parámetros de búsqueda
        dni = request.args.get('dni', '')
        sucursal = request.args.get('sucursal', '')
        anio = request.args.get('anio', str(datetime.now().year))

        with conn.cursor(dictionary=True) as cursor:
            # Consulta optimizada para calcular días subsidiados
            sql = """
                SELECT 
                    t.dni,
                    t.nombre_completo,
                    t.sucursal,
                    cd.año,
                    cd.total_dias,
                    GREATEST(cd.total_dias - 20, 0) AS dias_subsidio,
                    GROUP_CONCAT(dm.id ORDER BY dm.fecha_inicio DESC SEPARATOR '|') as ids_descansos
                FROM trabajadores t
                JOIN control_dias_acumulados cd ON t.dni = cd.dni
                LEFT JOIN descansos_medicos dm ON t.dni = dm.dni AND YEAR(dm.fecha_inicio) = cd.año
                WHERE 1=1
            """
            
            params = []
            
            if dni:
                sql += " AND t.dni LIKE %s"
                params.append(f'%{dni}%')
                
            if sucursal:
                sql += " AND t.sucursal LIKE %s"
                params.append(f'%{sucursal}%')
                
            if anio:
                sql += " AND cd.año = %s"
                params.append(anio)
            
            sql += " GROUP BY t.dni, cd.año ORDER BY t.nombre_completo, cd.año DESC"
            
            cursor.execute(sql, params)
            resumen = cursor.fetchall()

            # Asegurar que dias_subsidio no sea negativo
            for item in resumen:
                item['dias_subsidio'] = max(item.get('dias_subsidio', 0), 0)

            # Obtener lista de sucursales para el filtro
            cursor.execute("SELECT DISTINCT sucursal FROM trabajadores WHERE sucursal IS NOT NULL ORDER BY sucursal")
            sucursales = [s['sucursal'] for s in cursor.fetchall()]

    finally:
        conn.close()

    return render_template('lista_descansos.html', 
                         resumen=resumen,
                         sucursales=sucursales,
                         año_actual=datetime.now().year,
                         filtros={
                             'dni': dni,
                             'sucursal': sucursal,
                             'anio': anio
                         })

@lista_descansos_bp.route('/detalle/<dni>/<anio>')
def obtener_detalle_descansos(dni, anio):
    conn = get_connection()
    try:
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT dm.*, t.nombre_completo, t.sucursal
                FROM descansos_medicos dm
                JOIN trabajadores t ON dm.dni = t.dni
                WHERE dm.dni = %s AND YEAR(dm.fecha_inicio) = %s
                ORDER BY dm.fecha_inicio DESC
            """, (dni, anio))
            descansos = cursor.fetchall()

            # Formatear fechas
            for d in descansos:
                d['fecha_inicio'] = d['fecha_inicio'].strftime('%d/%m/%Y') if d['fecha_inicio'] else ''
                d['fecha_fin'] = d['fecha_fin'].strftime('%d/%m/%Y') if d['fecha_fin'] else ''

            cursor.execute("""
                SELECT total_dias FROM control_dias_acumulados
                WHERE dni = %s AND año = %s
            """, (dni, anio))
            total = cursor.fetchone()
            total_dias = total['total_dias'] if total else 0

            return jsonify({
                'descansos': descansos,
                'total_dias': total_dias,
                'dias_subsidio': max(total_dias - 20, 0)
            })
    finally:
        conn.close()

class CustomPDF(FPDF):
    def header(self):
        # Ruta absoluta al logo
        logo_path = os.path.join(current_app.root_path, 'static', 'img', 'logo.png')
        if os.path.exists(logo_path):
            self.image(logo_path, 10, 8, 45)  # X, Y, ancho
        self.set_font("Arial", 'B', 14)
        self.set_text_color(33, 37, 41)
        self.cell(0, 10, "REPORTE DE DESCANSOS MÉDICOS", ln=True, align='C')
        self.ln(10)

    def footer(self):
        self.set_y(-15)
        self.set_font("Arial", 'I', 8)
        self.set_text_color(100, 100, 100)
        self.cell(0, 10, f'Página {self.page_no()}', align='C')

@lista_descansos_bp.route('/pdf/<dni>/<anio>')
def generar_pdf_detalle(dni, anio):
    conn = get_connection()
    try:
        with conn.cursor(dictionary=True) as cursor:
            cursor.execute("""
                SELECT dm.*, t.nombre_completo, t.sucursal
                FROM descansos_medicos dm
                JOIN trabajadores t ON dm.dni = t.dni
                WHERE dm.dni = %s AND YEAR(dm.fecha_inicio) = %s
                ORDER BY dm.fecha_inicio DESC
            """, (dni, anio))
            descansos = cursor.fetchall()

            cursor.execute("""
                SELECT total_dias FROM control_dias_acumulados
                WHERE dni = %s AND año = %s
            """, (dni, anio))
            total = cursor.fetchone()
            total_dias = total['total_dias'] if total else 0
            dias_subsidio = max(total_dias - 20, 0)

            nombre = descansos[0]['nombre_completo'] if descansos else '---'
            sucursal = descansos[0]['sucursal'] if descansos else '---'
            fecha_actual = datetime.now().strftime('%d/%m/%Y')

            pdf = CustomPDF()
            pdf.set_auto_page_break(auto=True, margin=15)
            pdf.add_page()

            # Info general
            pdf.set_font("Arial", '', 12)
            pdf.set_text_color(0, 0, 0)
            pdf.cell(0, 10, f"Nombre completo: {nombre}", ln=True)
            pdf.cell(0, 10, f"DNI: {dni}", ln=True)
            pdf.cell(0, 10, f"Sucursal: {sucursal}", ln=True)
            pdf.cell(0, 10, f"Año del reporte: {anio}", ln=True)
            pdf.cell(0, 10, f"Total días acumulados: {total_dias}", ln=True)
            pdf.cell(0, 10, f"Días subsidiados (ESSALUD): {dias_subsidio}", ln=True)

            if dias_subsidio > 0:
                pdf.set_text_color(200, 30, 30)
                pdf.cell(0, 10, f"SUBSIDIO ACTIVO: {dias_subsidio} días cubiertos por ESSALUD", ln=True)
            else:
                pdf.set_text_color(30, 150, 30)
                pdf.cell(0, 10, "Estado: NORMAL (no aplica subsidio)", ln=True)

            pdf.set_text_color(0, 0, 0)
            pdf.cell(0, 10, f"Fecha de generación: {fecha_actual}", ln=True)
            pdf.ln(5)

            # Tabla
            pdf.set_fill_color(240, 240, 240)
            pdf.set_font("Arial", 'B', 10)
            pdf.cell(25, 8, "Inicio", 1, 0, 'C', 1)
            pdf.cell(25, 8, "Fin", 1, 0, 'C', 1)
            pdf.cell(15, 8, "Días", 1, 0, 'C', 1)
            pdf.cell(45, 8, "Diagnóstico", 1, 0, 'C', 1)
            pdf.cell(40, 8, "Centro Salud", 1, 0, 'C', 1)
            pdf.cell(30, 8, "Estado", 1, 1, 'C', 1)

            pdf.set_font("Arial", '', 10)
            for d in descansos:
                estado = "Subsidiado" if d['dias'] > 20 else "Normal"
                estado_color = (255, 100, 100) if estado == "Subsidiado" else (200, 255, 200)

                pdf.cell(25, 8, d['fecha_inicio'].strftime('%d/%m/%Y'), 1)
                pdf.cell(25, 8, d['fecha_fin'].strftime('%d/%m/%Y'), 1)
                pdf.cell(15, 8, str(d['dias']), 1, 0, 'C')
                pdf.cell(45, 8, (d['diagnostico'] or '')[:40], 1)
                pdf.cell(40, 8, (d['centro_salud'] or '')[:30], 1)
                pdf.set_fill_color(*estado_color)
                pdf.cell(30, 8, estado, 1, 1, 'C', True)

            # Envío del archivo PDF
            pdf_output = bytes(pdf.output(dest='S'))
            pdf_stream = BytesIO(pdf_output)
            pdf_stream.seek(0)

            return send_file(
                pdf_stream,
                mimetype='application/pdf',
                as_attachment=False,
                download_name=f"descansos_{dni}_{anio}.pdf"
            )
    finally:
        conn.close()