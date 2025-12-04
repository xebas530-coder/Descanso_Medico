from datetime import date, datetime, timedelta
from flask import Blueprint, render_template, session, redirect, url_for
from db.data import get_connection
from decimal import Decimal
import json

dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')

@dashboard_bp.route('/')
def dashboard_view():
    if 'usuario' not in session:
        return redirect(url_for('login.login'))

    conn = get_connection()
    if conn is None:
        return "Error al conectar con la base de datos", 500

    today = date.today()
    last_year = today - timedelta(days=365)
    
    try:
        with conn.cursor(dictionary=True) as cur:
            # --- Métricas principales ---
            cur.execute("""
                SELECT 
                    COUNT(*) AS total,
                    SUM(CASE WHEN estado_empleado = 'Activo' THEN 1 ELSE 0 END) AS activos,
                    SUM(CASE WHEN estado_empleado = 'Inactivo' THEN 1 ELSE 0 END) AS inactivos,
                    SUM(CASE WHEN fecha_cese IS NOT NULL THEN 1 ELSE 0 END) AS cesados
                FROM trabajadores
            """)
            metricas_trabajadores = cur.fetchone()

            cur.execute("""
                SELECT 
                    COUNT(*) AS total,
                    SUM(CASE WHEN %s BETWEEN fecha_inicio AND fecha_fin THEN 1 ELSE 0 END) AS activos,
                    SUM(CASE WHEN fecha_fin < %s THEN 1 ELSE 0 END) AS finalizados,
                    SUM(CASE WHEN fecha_inicio > %s THEN 1 ELSE 0 END) AS programados,
                    AVG(dias) AS promedio_dias
                FROM descansos_medicos
            """, (today, today, today))
            metricas_descansos = cur.fetchone()

            # --- Evolución mensual ---
            cur.execute("""
                SELECT 
                    DATE_FORMAT(fecha_inicio, '%Y-%m') AS mes,
                    COUNT(*) AS total,
                    SUM(CASE WHEN tipo_descanso = 'Enfermedad' THEN 1 ELSE 0 END) AS enfermedad,
                    SUM(CASE WHEN tipo_descanso = 'Accidente' THEN 1 ELSE 0 END) AS accidente
                FROM descansos_medicos
                WHERE fecha_inicio >= %s
                GROUP BY mes
                ORDER BY mes
            """, (last_year,))
            evolucion_mensual = cur.fetchall()

            # --- Distribución por sucursal ---
            cur.execute("""
                SELECT 
                    t.sucursal,
                    COUNT(*) AS total,
                    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM descansos_medicos), 1) AS porcentaje
                FROM descansos_medicos d
                JOIN trabajadores t ON d.dni = t.dni
                GROUP BY t.sucursal
                ORDER BY total DESC
                LIMIT 5
            """)
            top_sucursales = cur.fetchall()

            # --- Top trabajadores ---
            cur.execute("""
                SELECT 
                    d.dni,
                    t.nombre_completo,
                    t.sucursal,
                    COUNT(*) AS cantidad,
                    SUM(d.dias) AS total_dias,
                    ROUND(AVG(d.dias), 1) AS promedio
                FROM descansos_medicos d
                JOIN trabajadores t ON d.dni = t.dni
                GROUP BY d.dni, t.nombre_completo, t.sucursal
                ORDER BY total_dias DESC
                LIMIT 10
            """)
            top_trabajadores = cur.fetchall()

            # --- Tipos de descanso ---
            cur.execute("""
                SELECT 
                    tipo_descanso,
                    COUNT(*) AS cantidad,
                    ROUND(AVG(dias), 1) AS promedio_dias,
                    SUM(dias) AS total_dias
                FROM descansos_medicos
                WHERE tipo_descanso IS NOT NULL
                GROUP BY tipo_descanso
            """)
            tipos_descanso = cur.fetchall()

    except Exception as e:
        print(f"Error en consultas SQL: {str(e)}")
        return render_template('error.html', 
                               error="Error al obtener datos del dashboard",
                               detalle=str(e)), 500
    finally:
        if conn:
            conn.close()

    # --- Procesamiento para visualización ---
    try:
        # Evolución mensual
        meses_labels = []
        for r in evolucion_mensual:
            try:
                fecha = datetime.strptime(r['mes'], '%Y-%m')
                meses_labels.append(fecha.strftime('%b %Y'))
            except ValueError as ve:
                print(f"[ERROR mes inválido]: {r['mes']} -> {ve}")
                meses_labels.append("Fecha inválida")

        meses_data = {
            'total': [float(r['total']) for r in evolucion_mensual],
            'enfermedad': [float(r['enfermedad']) for r in evolucion_mensual],
            'accidente': [float(r['accidente']) for r in evolucion_mensual]
        }

        # Sucursales
        sucursales_labels = [r['sucursal'] for r in top_sucursales]
        sucursales_data = [float(r['total']) for r in top_sucursales]

        # Tipos de descanso
        tipos_labels = [r['tipo_descanso'] for r in tipos_descanso]
        tipos_data = [float(r['cantidad']) for r in tipos_descanso]

    except Exception as e:
        print(f"Error procesando datos: {str(e)}")
        return render_template('error.html',
                               error="Error al preparar datos para visualización",
                               detalle=str(e)), 500

    return render_template(
        'dashboard.html',
        hoy=today.strftime('%d/%m/%Y'),
        ultima_actualizacion=datetime.now().strftime('%d/%m/%Y %H:%M'),
        metricas={
            'trabajadores': metricas_trabajadores,
            'descansos': metricas_descansos
        },
        evolucion_mensual=json.dumps({
            'labels': meses_labels,
            'data': meses_data
        }, ensure_ascii=False),
        top_sucursales=json.dumps({
            'labels': sucursales_labels,
            'data': sucursales_data
        }, ensure_ascii=False),
        tipos_descanso=json.dumps({
            'labels': tipos_labels,
            'data': tipos_data
        }, ensure_ascii=False),
        top_trabajadores=top_trabajadores
    )
