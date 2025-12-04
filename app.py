from flask import Flask,redirect, url_for
from blueprints import register_blueprints
from flask import send_from_directory
import os

app = Flask(__name__)
app.secret_key = '@lexito'  # Necesario para login y sesiones

# ——— Configuración de la carpeta de uploads ———
# Ruta absoluta al directorio base (donde está app.py)
basedir = os.path.abspath(os.path.dirname(__file__))
# Definimos la carpeta documento 
upload_folder = os.path.join(basedir, 'documento')
#La creamos si no existe
os.makedirs(upload_folder, exist_ok=True)
#La asignamos a la configuración de Flask
app.config['UPLOAD_FOLDER'] = upload_folder

# Registrar todos los módulos
register_blueprints(app)

# Ruta para los archivos subidos
# Corrección: Cambiamos la ruta a '/ver_documento/' para que coincida con tus logs/HTML
@app.route('/ver_documento/<filename>')
def ver_documento(filename):
    base_folder = app.config['UPLOAD_FOLDER']
    
    # 1. Primero busca si la foto está "suelta" en la carpeta principal
    if os.path.exists(os.path.join(base_folder, filename)):
        return send_from_directory(base_folder, filename)
    
    # 2. Si no está, busca dentro de las subcarpetas (los DNI)
    # Listamos todas las carpetas (00950851, 00249240, etc.)
    subcarpetas = [f.path for f in os.scandir(base_folder) if f.is_dir()]
    
    for carpeta_dni in subcarpetas:
        ruta_posible = os.path.join(carpeta_dni, filename)
        if os.path.exists(ruta_posible):
            # ¡La encontró dentro de una carpeta de DNI!
            # send_from_directory necesita la ruta relativa o absoluta de esa subcarpeta
            return send_from_directory(carpeta_dni, filename)

    # 3. Si no la encuentra en ningún lado, error 404
    return "Archivo no encontrado en ninguna carpeta", 404

# Ruta raíz → redirige al login
@app.route('/')
def index():
    return redirect(url_for('login.login'))


if __name__ == "__main__":
    app.run(host='0.0.0.0', port=4000, debug=True)

