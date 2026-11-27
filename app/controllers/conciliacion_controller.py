"""ConciliacionController: conciliar pagos y cerrar expedientes (CU-08)."""
import io

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from app.controllers import mostrarError, periodoActual, requierePermiso
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.services import ErrorNegocio
from app.services.conciliacion_service import ConciliacionService

bp = Blueprint("conciliacion", __name__, url_prefix="/conciliacion")


@bp.route("/", methods=["GET", "POST"])
@requierePermiso("conciliar", "revisar_conciliacion")
def listado():
    if request.method == "POST":
        if not current_user.tienePermiso("conciliar"):
            abort(403)
        servicio = ConciliacionService()
        archivo = request.files.get("extracto")
        try:
            if not archivo or not archivo.filename:
                raise ErrorNegocio("Seleccione el extracto de la entidad o del banco.")
            lineas = servicio.leerExtracto(archivo.filename, archivo.read())
            conciliacion = servicio.conciliar(request.form.get("periodo"), lineas, current_user)
        except ErrorNegocio as error:
            mostrarError(error)
        else:
            if conciliacion.cerrada:
                flash("Conciliación cerrada sin diferencias. Los expedientes pagados quedaron cerrados.", "ok")
            else:
                flash("La conciliación tiene diferencias. Se avisó a Contabilidad.", "aviso")
            return redirect(url_for("conciliacion.detalle", id_=conciliacion.id))
    repositorio = IncapacidadRepository()
    periodo = request.values.get("periodo") or periodoActual()
    return render_template("conciliacion/listado.html", conciliaciones=repositorio.conciliaciones(),
                           periodo=periodo, pagosPeriodo=repositorio.pagosDelPeriodo(periodo))


@bp.route("/<int:id_>")
@requierePermiso("conciliar", "revisar_conciliacion")
def detalle(id_):
    conciliacion = IncapacidadRepository().buscarConciliacion(id_)
    if conciliacion is None:
        abort(404)
    return render_template("conciliacion/detalle.html", c=conciliacion)


@bp.route("/<int:id_>/revisar", methods=["POST"])
@requierePermiso("revisar_conciliacion")
def revisar(id_):
    conciliacion = IncapacidadRepository().buscarConciliacion(id_)
    if conciliacion is None:
        abort(404)
    try:
        ConciliacionService().revisar(conciliacion, request.form.get("observacion"), current_user)
    except ErrorNegocio as error:
        mostrarError(error)
    else:
        flash("Revisión de Contabilidad registrada.", "ok")
    return redirect(url_for("conciliacion.detalle", id_=id_))


@bp.route("/extracto-ejemplo")
@requierePermiso("conciliar")
def extractoEjemplo():
    periodo = request.args.get("periodo") or periodoActual()
    try:
        contenido = ConciliacionService().extractoEjemplo(periodo)
    except ErrorNegocio as error:
        mostrarError(error)
        return redirect(url_for("conciliacion.listado"))
    return send_file(io.BytesIO(contenido), download_name=f"extracto_{periodo}.csv", as_attachment=True,
                     mimetype="text/csv")
