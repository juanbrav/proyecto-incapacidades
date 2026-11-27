"""ReporteController: panel, alertas, reportes y analítica (CU-09, CU-10)."""
import re
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required

from app.controllers import periodoActual, requierePermiso
from app.models import EstadoIncapacidad
from app.models.enums import CAMINO_PRINCIPAL, DESVIOS
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.services.alerta_service import AlertaService
from app.services.analitica_service import AnaliticaService
from app.services.archivo_service import ArchivoService
from app.services.notificacion_service import NotificacionService

bp = Blueprint("reportes", __name__)

REPORTES = {
    "ausentismo": "Ausentismo del mes (informe para SG-SST)",
    "cartera": "Cartera por entidad",
    "pagos": "Pagos recibidos del mes",
}


def _rolesAlertas():
    return None if current_user.rol.nombre == "COORDINADOR" else [current_user.rol.nombre]


@bp.route("/panel")
@login_required
def panel():
    if not (current_user.tienePermiso("incapacidades") or current_user.tienePermiso("reportes")):
        return redirect(url_for("incapacidades.listado"))
    repositorio = IncapacidadRepository()
    analitica = AnaliticaService()
    indicadores = analitica.indicadores()
    hoy = date.today()
    porVencer = [i for i in repositorio.porEstado(EstadoIncapacidad.VERIFICADA, EstadoIncapacidad.RECHAZADA)
                 if i.fechaLimiteTranscripcion]
    porVencer.sort(key=lambda i: i.fechaLimiteTranscripcion)
    alertas = repositorio.alertas(roles=_rolesAlertas())[:6] if current_user.tienePermiso("alertas") else []
    return render_template("reportes/panel.html", indicadores=indicadores, camino=CAMINO_PRINCIPAL,
                           desvios=DESVIOS, porVencer=porVencer[:6], alertas=alertas, hoy=hoy)


@bp.route("/alertas")
@requierePermiso("alertas")
def alertas():
    repositorio = IncapacidadRepository()
    verTodas = request.args.get("todas") == "1"
    return render_template("reportes/alertas.html", verTodas=verTodas,
                           alertas=repositorio.alertas(soloPendientes=not verTodas, roles=_rolesAlertas()))


@bp.route("/alertas/revisar", methods=["POST"])
@requierePermiso("alertas")
def revisarAlertas():
    total = AlertaService().generarAlertas()
    flash(f"Revisión de plazos terminada: {total} alertas nuevas." if total
          else "Revisión de plazos terminada: no hay alertas nuevas.", "ok")
    return redirect(url_for("reportes.alertas"))


@bp.route("/alertas/<int:id_>/atender", methods=["POST"])
@requierePermiso("alertas")
def atenderAlerta(id_):
    alerta = IncapacidadRepository().buscarAlerta(id_)
    if alerta is None:
        abort(404)
    AlertaService().atender(alerta)
    flash("Alerta marcada como atendida.", "ok")
    return redirect(request.form.get("volver") or url_for("reportes.alertas"))


@bp.route("/correos")
@requierePermiso("alertas")
def correos():
    return render_template("reportes/correos.html", correos=NotificacionService().correosEnviados())


@bp.route("/reportes")
@requierePermiso("reportes")
def reportes():
    return render_template("reportes/reportes.html", reportes=REPORTES, periodo=periodoActual())


@bp.route("/reportes/generar")
@requierePermiso("reportes")
def generarReporte():
    tipo = request.args.get("tipo")
    formato = request.args.get("formato", "pdf")
    periodo = request.args.get("periodo") or periodoActual()
    if tipo not in REPORTES or formato not in ("pdf", "xlsx") or not re.match(r"^\d{4}-\d{2}$", periodo):
        flash("Seleccione el reporte, el periodo (AAAA-MM) y el formato.", "error")
        return redirect(url_for("reportes.reportes"))
    analitica = AnaliticaService()
    if tipo == "ausentismo":
        columnas, filas, totales = analitica.reporteAusentismo(periodo)
        subtitulo = f"Periodo {periodo}"
    elif tipo == "cartera":
        columnas, filas, totales = analitica.reporteCartera()
        subtitulo = f"Corte al {date.today()}"
    else:
        columnas, filas, totales = analitica.reportePagos(periodo)
        subtitulo = f"Periodo {periodo}"
    archivos = ArchivoService()
    nombre = f"{tipo}_{periodo if tipo != 'cartera' else date.today()}"
    if formato == "xlsx":
        salida = archivos.exportarExcel(REPORTES[tipo], columnas, filas + ([totales] if filas else []))
        return send_file(salida, download_name=nombre + ".xlsx", as_attachment=True,
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    titulo = REPORTES[tipo]
    salida = archivos.exportarPDF(titulo, f"SGI · {subtitulo} · generado por {current_user.nombreUsuario}",
                                  columnas, filas, totales if filas else None)
    return send_file(salida, download_name=nombre + ".pdf", as_attachment=True, mimetype="application/pdf")


@bp.route("/analitica")
@requierePermiso("analitica")
def analitica():
    servicio = AnaliticaService()
    rechazo, tasaGeneral = servicio.probabilidadRechazo()
    return render_template("reportes/analitica.html", rechazo=rechazo, tasaGeneral=tasaGeneral,
                           prioridad=servicio.prioridadCobro())
