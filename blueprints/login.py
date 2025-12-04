from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import check_password_hash
from db.data import get_connection

# Blueprint con prefijo /login
login_bp = Blueprint('login', __name__, url_prefix='/login')

# Ruta accesible desde /login
@login_bp.route('', methods=['GET', 'POST'])  # sin la barra final
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM usuarios WHERE username = %s", (username,))
        usuario = cursor.fetchone()
        cursor.close()
        conn.close()

        if usuario and check_password_hash(usuario['password'], password):
            session['usuario'] = usuario['username']
            return redirect(url_for('dashboard.dashboard_view'))
        else:
            flash('Usuario o contraseña incorrectos', 'danger')

    return render_template('login.html')
# Ruta para cerrar sesión
@login_bp.route('/logout')
def logout():
    session.pop('usuario', None)  # Elimina la sesión del usuario
    flash('Has cerrado sesión', 'success')  # Puedes agregar un mensaje de éxito si quieres
    return redirect(url_for('login.login'))  # Redirige al login
