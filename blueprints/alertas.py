from flask import Blueprint, render_template

alertas_bp = Blueprint('alertas', __name__, url_prefix='/alertas')

@alertas_bp.route('/')
def vista_alertas():
    return render_template('alertas.html')
