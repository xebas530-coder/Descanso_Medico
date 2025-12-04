from flask import Blueprint, render_template, request
from db.data import get_connection
import math
from datetime import datetime, date  # Importamos ambos tipos

trabajadores_bp = Blueprint('trabajadores', __name__, url_prefix='/trabajadores')

@trabajadores_bp.route('/', methods=['GET'])
def trabajadores_view():
    # Obtener parámetros de filtrado y paginación
    filtros = {
        'sucursal': request.args.get('sucursal', ''),
        'estado': request.args.get('estado', ''),
        'area': request.args.get('area', ''),
        'dni': request.args.get('dni', ''),
        'nombre': request.args.get('nombre', '')
    }
    page = request.args.get('page', 1, type=int)
    per_page = 15

    connection = get_connection()
    if connection is None:
        return "Error al conectar con la base de datos"

    try:
        with connection.cursor(dictionary=True) as cursor:
            # Consulta base con conteo total
            base_query = "FROM trabajadores WHERE 1=1"
            params = []
            
            # Aplicar filtros dinámicamente
            if filtros['sucursal']:
                base_query += " AND sucursal = %s"
                params.append(filtros['sucursal'])
                
            if filtros['estado']:
                base_query += " AND estado_empleado = %s"
                params.append(filtros['estado'])
                
            if filtros['area']:
                base_query += " AND nombre_area = %s"
                params.append(filtros['area'])
                
            if filtros['dni']:
                base_query += " AND dni LIKE %s"
                params.append(f"%{filtros['dni']}%")
                
            if filtros['nombre']:
                base_query += " AND nombre_completo LIKE %s"
                params.append(f"%{filtros['nombre']}%")

            # Obtener total de registros
            count_query = f"SELECT COUNT(*) as total {base_query}"
            cursor.execute(count_query, params)
            total_records = cursor.fetchone()['total']
            total_pages = math.ceil(total_records / per_page)

            # Consulta principal con paginación
            main_query = f"""
                SELECT 
                    dni, nombre_completo, nombre_cargo, 
                    nombre_area, sucursal, estado_empleado,
                    fecha_ingreso
                {base_query}
                ORDER BY dni, nombre_completo
                LIMIT %s OFFSET %s
            """
            params.extend([per_page, (page - 1) * per_page])
            cursor.execute(main_query, params)
            trabajadores = cursor.fetchall()

            # Obtener opciones para los filtros
            cursor.execute("SELECT DISTINCT sucursal FROM trabajadores ORDER BY sucursal")
            sucursales = cursor.fetchall()
            
            cursor.execute("SELECT DISTINCT nombre_area FROM trabajadores WHERE nombre_area IS NOT NULL ORDER BY nombre_area")
            areas = cursor.fetchall()

    finally:
        connection.close()

    # Convertir fecha_ingreso a datetime.date si es necesario
    for trabajador in trabajadores:
        if trabajador['fecha_ingreso'] and isinstance(trabajador['fecha_ingreso'], datetime):
            trabajador['fecha_ingreso'] = trabajador['fecha_ingreso'].date()

    return render_template(
        'trabajadores.html', 
        trabajadores=trabajadores,
        filtros=filtros,
        opciones_filtros={
            'sucursales': sucursales,
            'areas': areas
        },
        pagination={
            'page': page,
            'per_page': per_page,
            'total': total_records,
            'total_pages': total_pages
        },
        hoy=date.today()  # Usamos date.today() en lugar de datetime.now()
    )