from flask import Blueprint, render_template, request, flash
from db.data import get_connection
from datetime import datetime
from math import ceil

subsidios_lista_bp = Blueprint('subsidios_lista', __name__, url_prefix='/subsidios')

# Configuración
ITEMS_PER_PAGE = 15

@subsidios_lista_bp.route('/lista')
def lista_subsidios():
    try:
        # Obtener parámetros de filtrado
        dni = request.args.get('dni', '').strip()
        estado = request.args.get('estado', '')
        fecha = request.args.get('fecha', '')
        page = request.args.get('page', 1, type=int)
        
        conn = get_connection()
        if conn is None:
            flash("Error de conexión a la base de datos", "danger")
            return render_template('subsidios_lista.html', 
                                lista=[], 
                                current_page=1,
                                total_pages=1,
                                filter_dni=dni,
                                filter_estado=estado,
                                filter_fecha=fecha)

        with conn.cursor(dictionary=True) as cursor:
            # Consulta base con conteo total
            query = """
                SELECT 
                    s.id, s.dni, t.nombre_completo, 
                    s.fecha_generacion, s.monto, s.estado,
                    s.dias_subsidiables,
                    dm.fecha_inicio, dm.fecha_fin, dm.dias,
                    s.total_remuneraciones, s.subsidio_diario,
                    s.descanso_id, s.username, s.fecha_registro
                FROM subsidios s
                JOIN trabajadores t ON s.dni = t.dni
                JOIN descansos_medicos dm ON s.descanso_id = dm.id
                WHERE 1=1
            """
            count_query = "SELECT COUNT(*) as total FROM subsidios s WHERE 1=1"
            params = []
            filters = []

            # Aplicar filtros
            if dni:
                filters.append(" AND s.dni LIKE %s")
                params.append(f"%{dni}%")
            
            if estado:
                filters.append(" AND s.estado = %s")
                params.append(estado)
            
            if fecha:
                year, month = fecha.split('-')
                filters.append(" AND YEAR(s.fecha_generacion) = %s AND MONTH(s.fecha_generacion) = %s")
                params.extend([year, month])

            # Aplicar filtros a ambas consultas
            where_clause = "".join(filters)
            query += where_clause + " ORDER BY s.fecha_generacion DESC LIMIT %s OFFSET %s"
            count_query += where_clause

            # Paginación
            offset = (page - 1) * ITEMS_PER_PAGE
            paginated_params = params + [ITEMS_PER_PAGE, offset]

            # Ejecutar consultas
            cursor.execute(query, paginated_params)
            subsidios = cursor.fetchall()

            cursor.execute(count_query, params)
            total = cursor.fetchone()['total']
            total_pages = ceil(total / ITEMS_PER_PAGE)

            # Formatear datos para la vista
            for sub in subsidios:
                if sub['fecha_generacion']:
                    sub['fecha_generacion'] = sub['fecha_generacion'].strftime('%d/%m/%Y')
                if sub['fecha_inicio']:
                    sub['fecha_inicio'] = sub['fecha_inicio'].strftime('%d/%m/%Y')
                if sub['fecha_fin']:
                    sub['fecha_fin'] = sub['fecha_fin'].strftime('%d/%m/%Y')
                if sub['fecha_registro']:
                    sub['fecha_registro'] = sub['fecha_registro'].strftime('%d/%m/%Y %H:%M')
                
                # Formatear montos
                sub['monto_fmt'] = f"S/ {sub['monto']:.2f}" if sub['monto'] else "S/ 0.00"
                sub['subsidio_diario_fmt'] = f"S/ {sub['subsidio_diario']:.2f}" if sub['subsidio_diario'] else "S/ 0.00"
                sub['total_remuneraciones_fmt'] = f"S/ {sub['total_remuneraciones']:.2f}" if sub['total_remuneraciones'] else "S/ 0.00"

        return render_template('subsidios_lista.html',
                            lista=subsidios,
                            current_page=page,
                            total_pages=total_pages,
                            per_page=ITEMS_PER_PAGE,
                            filter_dni=dni,
                            filter_estado=estado,
                            filter_fecha=fecha)

    except Exception as e:
        print(f"Error al obtener subsidios: {str(e)}")
        flash(f"Error al cargar la lista de subsidios: {str(e)}", "danger")
        return render_template('subsidios_lista.html', 
                            lista=[],
                            current_page=1,
                            total_pages=1,
                            filter_dni='',
                            filter_estado='',
                            filter_fecha='')
    finally:
        if conn:
            conn.close()