from flask import Blueprint, render_template

ficha_social_bp = Blueprint('ficha_social', __name__, url_prefix='/ficha_social')

@ficha_social_bp.route('/')
def vista_ficha_social():
    return render_template('ficha_social.html')
