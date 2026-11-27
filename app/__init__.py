"""Fábrica de la aplicación SGI (Sistema de Gestión de Incapacidades).

Arquitectura MVC por capas (CMP-01 y PKG-01):
  views/          VISTA: plantillas HTML
  controllers/    CONTROLADOR: reciben las peticiones y devuelven la vista
  services/       Lógica de negocio: reglas del procedimiento
  models/         MODELO: clases del diagrama de clases CL-01
  repositories/   PERSISTENCIA: acceso a la base de datos
  static/         RECURSOS: estilos, scripts, imágenes y fuentes
"""
from datetime import date

import click
from flask import Flask, render_template

from app.config import BASE_DIR, Config
from app.extensions import csrf, db, login_manager


def create_app(config_class=Config):
    app = Flask(__name__, template_folder="views", static_folder="static",
                instance_path=str(BASE_DIR / "instance"))
    app.config.from_object(config_class)
    (BASE_DIR / "instance").mkdir(exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from app import models  # noqa: F401  registra las tablas

    @login_manager.user_loader
    def cargarUsuario(usuario_id):
        return db.session.get(models.Usuario, int(usuario_id))

    from app.controllers import registrarControladores
    registrarControladores(app)

    _registrarFiltros(app)
    _registrarErrores(app)
    _registrarComandos(app)

    with app.app_context():
        db.create_all()
    return app


def _registrarFiltros(app):
    from app.models.enums import (CANALES, PAGADORES, TIPOS_DOCUMENTO, TIPOS_EVENTO,
                                  EstadoIncapacidad)

    @app.template_filter("pesos")
    def pesos(valor):
        return "$" + f"{int(valor or 0):,}".replace(",", ".")

    @app.template_filter("fecha")
    def fecha(valor):
        if not valor:
            return "—"
        meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
        return f"{valor.day} {meses[valor.month - 1]} {valor.year}"

    @app.template_filter("fechahora")
    def fechahora(valor):
        return valor.strftime("%Y-%m-%d %H:%M") if valor else "—"

    @app.context_processor
    def variablesGlobales():
        return {
            "hoy": date.today(),
            "TIPOS_EVENTO": TIPOS_EVENTO,
            "TIPOS_DOCUMENTO": TIPOS_DOCUMENTO,
            "CANALES": CANALES,
            "PAGADORES": PAGADORES,
            "Estado": EstadoIncapacidad,
        }


def _registrarErrores(app):
    @app.errorhandler(403)
    def prohibido(_):
        return render_template("errores/error.html", codigo=403,
                               mensaje="Su rol no tiene permiso para esta opción."), 403

    @app.errorhandler(404)
    def noEncontrado(_):
        return render_template("errores/error.html", codigo=404,
                               mensaje="La página o el registro que busca no existe."), 404

    from flask import flash, redirect, request, url_for
    from flask_wtf.csrf import CSRFError

    @app.errorhandler(CSRFError)
    def formularioVencido(_):
        flash("La página llevaba mucho tiempo abierta. Intente de nuevo.", "aviso")
        return redirect(request.referrer or url_for("auth.inicio"))

    @app.route("/favicon.ico")
    def favicon():
        return redirect(url_for("static", filename="img/icono.svg"))

    @app.errorhandler(413)
    def muyGrande(_):
        return render_template("errores/error.html", codigo=413,
                               mensaje="El archivo supera el tamaño máximo de 10 MB."), 413


def _registrarComandos(app):
    @app.cli.command("init-db")
    @click.option("--demo/--sin-demo", default=True, help="Cargar datos de demostración.")
    def initDb(demo):
        """Borra y crea de nuevo la base de datos con los datos iniciales."""
        from app.repositories.datos_iniciales import cargarDatosIniciales
        db.drop_all()
        db.create_all()
        cargarDatosIniciales(demo=demo)
        click.echo("Base de datos creada" + (" con datos de demostración." if demo else "."))

    @app.cli.command("alertas")
    def alertas():
        """Ejecuta la revisión diaria de alertas (temporizador de CU-09)."""
        from app.services.alerta_service import AlertaService
        total = AlertaService().generarAlertas()
        click.echo(f"Revisión terminada: {total} alertas nuevas.")
