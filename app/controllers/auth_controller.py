"""AuthController: iniciar y cerrar sesión (CU-01)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.models import Alerta
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.services.notificacion_service import NotificacionService

bp = Blueprint("auth", __name__)


def _inicioSegunRol(usuario):
    if usuario.tienePermiso("mis_incapacidades") and not usuario.tienePermiso("incapacidades"):
        return url_for("incapacidades.listado")
    if usuario.tienePermiso("incapacidades") or usuario.tienePermiso("reportes"):
        return url_for("reportes.panel")
    if usuario.tienePermiso("cobro"):
        return url_for("pagos.cobroListado")
    return url_for("reportes.panel")


@bp.route("/")
def inicio():
    if current_user.is_authenticated:
        return redirect(_inicioSegunRol(current_user))
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(_inicioSegunRol(current_user))
    if request.method == "POST":
        nombre = (request.form.get("usuario") or "").strip()
        clave = request.form.get("clave") or ""
        repositorio = IncapacidadRepository()
        usuario = repositorio.usuarioPorNombre(nombre)

        if usuario is None or not usuario.activo:
            flash("Usuario o contraseña incorrectos.", "error")
        elif usuario.bloqueado:
            flash("La cuenta está bloqueada por intentos fallidos. Pida al coordinador que la desbloquee.", "error")
        elif not usuario.autenticar(clave):
            usuario.intentosFallidos += 1
            if usuario.bloqueado:  # FA-02: bloqueo tras 5 intentos y aviso al coordinador
                alerta = Alerta(tipo="CUENTA_BLOQUEADA", destinatarioRol="COORDINADOR",
                                mensaje=f"La cuenta «{usuario.nombreUsuario}» se bloqueó por "
                                        f"{usuario.intentosFallidos} intentos fallidos.")
                db.session.add(alerta)
                alerta.notificar(NotificacionService())
                flash("La cuenta se bloqueó por intentos fallidos. Se avisó al coordinador.", "error")
            else:
                restantes = 5 - usuario.intentosFallidos
                flash(f"Usuario o contraseña incorrectos. Le quedan {restantes} intentos.", "error")
            db.session.commit()
        else:
            usuario.intentosFallidos = 0
            db.session.commit()
            login_user(usuario)
            siguiente = request.args.get("next")
            if siguiente and siguiente.startswith("/") and not siguiente.startswith("//"):
                return redirect(siguiente)
            return redirect(_inicioSegunRol(usuario))
    return render_template("auth/login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Cerró la sesión.", "ok")
    return redirect(url_for("auth.login"))
