import pyodbc
from mysql.connector import Error
from data import get_connection  # Importa tu conexión MySQL desde data.py

def get_sqlserver_connection():
    try:
        connection = pyodbc.connect(
            'DRIVER={ODBC Driver 17 for SQL Server};'
            'SERVER=192.168.1.12,53299;'  # Asegúrate de que el puerto sea correcto
            'DATABASE=Spring;'
            'UID=sa;'
            'PWD=Tejidos2023;'
        )
        print("✅ Conectado a SQL Server")
        return connection
    except Exception as e:
        print("❌ Error al conectar a SQL Server:", e)
        return None

def sync_trabajadores():
    print("🔄 Iniciando sincronización de trabajadores...")

    sql_conn = get_sqlserver_connection()
    mysql_conn = get_connection()

    if not sql_conn or not mysql_conn:
        print("❌ Fallo en las conexiones.")
        return

    try:
        sql_cursor = sql_conn.cursor()
        mysql_cursor = mysql_conn.cursor()

        # Usamos los nombres exactos de la vista
        sql_cursor.execute("""
            SELECT
                Dni,
                Nombre_Completo,
                Fecha_Ingreso,
                Fecha_Cese,
                Cargo,
                Area,
                Sucursal,
                Tipo_Trabajador
            FROM dbo.VW_HR_RU_ListaTrabajadorBS
        """)

        rows = sql_cursor.fetchall()
        print(f"📥 Registros obtenidos desde SQL Server: {len(rows)}")

        # Borra los registros actuales (si deseas un "sincronizado completo")
        mysql_cursor.execute("DELETE FROM trabajadores")

        for row in rows:
            # Añadimos estado_empleado = 'Activo' por defecto
            mysql_cursor.execute("""
                INSERT INTO trabajadores (
                    dni, nombre_completo, fecha_ingreso, fecha_cese,
                    nombre_cargo, nombre_area, sucursal, tipo_trabajador, estado_empleado
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                row[0],  # dni
                row[1],  # nombre_completo
                row[2],  # fecha_ingreso
                row[3],  # fecha_cese
                row[4],  # nombre_cargo
                row[5],  # nombre_area
                row[6],  # sucursal
                row[7],  # tipo_trabajador
                'Activo' # estado_empleado por defecto
            ))

        mysql_conn.commit()
        print("✅ Sincronización completada exitosamente.")

    except Exception as e:
        print("❌ Error durante la sincronización:", e)

    finally:
        sql_cursor.close()
        sql_conn.close()
        mysql_cursor.close()
        mysql_conn.close()
        print("🔚 Conexiones cerradas.")

if __name__ == "__main__":
    sync_trabajadores()
