"""CONTROLADOR: reciben las peticiones, llaman a los servicios y devuelven la vista.

Hay un controlador por cada grupo de casos de uso (PKG-01).
"""
from datetime import date, datetime
from functools import wraps

from flask import abort, flash, request
from flask_login import current_user


def requierePermiso(*permisos):
    """Permite el acceso si el usuario tiene al menos uno de los permisos."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            if not current_user.is_authenticated:
                from app.extensions import login_manager
                return login_manager.unauthorized()
            if not any(current_user.tienePermiso(p) for p in permisos):
                abort(403)
            return vista(*args, **kwargs)
        return envoltura
    return decorador


def fechaFormulario(nombre, obligatoria=False):
    valor = (request.form.get(nombre) or "").strip()
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except ValueError:
        return None


def enteroFormulario(nombre):
    valor = (request.form.get(nombre) or "").strip().replace(".", "").replace("$", "").replace(" ", "")
    try:
        return int(valor)
    except ValueError:
        return None


def periodoActual():
    return date.today().strftime("%Y-%m")


def mostrarError(error):
    flash(str(error), "error")


def registrarControladores(app):
    from app.controllers.admin_controller import bp as admin
    from app.controllers.auth_controller import bp as auth
    from app.controllers.conciliacion_controller import bp as conciliacion
    from app.controllers.incapacidad_controller import bp as incapacidades
    from app.controllers.pago_controller import bp as pagos
    from app.controllers.reporte_controller import bp as reportes
    from app.controllers.transcripcion_controller import bp as transcripcion

    for blueprint in (auth, admin, incapacidades, transcripcion, pagos, conciliacion, reportes):
        app.register_blueprint(blueprint)

    @app.before_request
    def temporizador():
        """Revisión diaria de alertas (CU-09): se ejecuta con la primera petición del día."""
        if request.endpoint in (None, "static") or not current_user.is_authenticated:
            return
        if app.config.get("TESTING"):
            return
        from app.services.alerta_service import AlertaService
        AlertaService().ejecutarSiCorresponde()

    @app.context_processor
    def alertasPendientes():
        if not current_user.is_authenticated or not current_user.tienePermiso("alertas"):
            return {"totalAlertas": 0}
        from app.repositories.incapacidad_repository import IncapacidadRepository
        roles = None if current_user.rol.nombre == "COORDINADOR" else [current_user.rol.nombre]
        return {"totalAlertas": len(IncapacidadRepository().alertas(roles=roles))}
