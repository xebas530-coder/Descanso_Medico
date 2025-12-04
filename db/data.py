import mysql.connector
from mysql.connector import Error

def get_connection():
    try:
        connection = mysql.connector.connect(
            host='127.0.0.1',         # o la IP de tu servidor MySQL
            user='root',           # Tu usuario de MySQL
            password='', # Reemplaza esto por tu contraseña real
            database='descanso_medico',
            port=3306                # Asegúrate de que sea el puerto correcto
        )
        if connection.is_connected():
            return connection
    except Error as e:
        print("Error al conectar a la base de datos:", e)
        return None
