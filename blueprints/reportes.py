from flask import Blueprint, render_template

reportes_bp = Blueprint('reportes', __name__, url_prefix='/reportes')

@reportes_bp.route('/')
def vista_reportes():
    return render_template('reportes.html')
