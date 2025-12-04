from flask import Blueprint

# Importamos cada módulo de negocio
from .trabajadores import trabajadores_bp
from .descansos import descansos_bp
from .lista_descansos import lista_descansos_bp
from .subsidios_lista import subsidios_lista_bp
from .subsidios import subsidios_bp
from .ficha_social import ficha_social_bp
from .alertas import alertas_bp
from .dashboard import dashboard_bp
from .reportes import reportes_bp
from .login import login_bp  # login debe ir aquí también

def register_blueprints(app):
    """Función que registra todos los módulos (blueprints) en la app Flask"""

    app.register_blueprint(login_bp)
    app.register_blueprint(trabajadores_bp)
    app.register_blueprint(descansos_bp)
    app.register_blueprint(lista_descansos_bp)
    app.register_blueprint(subsidios_bp)
    app.register_blueprint(ficha_social_bp)
    app.register_blueprint(alertas_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(reportes_bp)
    app.register_blueprint(subsidios_lista_bp)
