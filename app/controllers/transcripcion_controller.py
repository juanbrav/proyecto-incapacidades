"""TranscripcionController: registrar transcripción y rechazo (CU-05)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.controllers import fechaFormulario, mostrarError, requierePermiso
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.services import ErrorNegocio
from app.services.analitica_service import AnaliticaService
from app.services.transcripcion_service import ESTADOS_PARA_TRANSCRIBIR, TranscripcionService

bp = Blueprint("transcripcion", __name__, url_prefix="/incapacidades")


@bp.route("/<int:id_>/transcripcion", methods=["GET", "POST"])
@requierePermiso("transcripcion")
def registrar(id_):
    incapacidad = IncapacidadRepository().buscarObligatorio(id_)
    if request.method == "POST":
        evidencia = request.files.get("evidencia")
        datosEvidencia = (evidencia.filename, evidencia.read()) if evidencia and evidencia.filename else None
        datos = {"radicado": request.form.get("radicado"), "fecha": fechaFormulario("fecha"),
                 "canal": request.form.get("canal")}
        try:
            transcripcion = TranscripcionService().registrarTranscripcion(
                incapacidad, datos, datosEvidencia, current_user)
        except ErrorNegocio as error:
            mostrarError(error)
        else:
            if transcripcion.extemporanea:
                flash("Transcripción registrada fuera del plazo de la entidad. Se avisó al coordinador.", "aviso")
            else:
                flash("Transcripción registrada y valor a reconocer calculado.", "ok")
            return redirect(url_for("incapacidades.detalle", id_=id_))
    elif incapacidad.estado not in ESTADOS_PARA_TRANSCRIBIR:
        flash("La incapacidad no está lista para transcribir.", "aviso")
        return redirect(url_for("incapacidades.detalle", id_=id_))
    probabilidad = AnaliticaService().probabilidadRechazoEntidad(incapacidad.entidad)
    return render_template("transcripciones/registrar.html", inc=incapacidad, formulario=request.form,
                           probabilidad=probabilidad)


@bp.route("/<int:id_>/rechazo", methods=["POST"])
@requierePermiso("transcripcion")
def rechazo(id_):
    incapacidad = IncapacidadRepository().buscarObligatorio(id_)
    try:
        TranscripcionService().registrarRechazo(incapacidad, request.form.get("causal"),
                                                fechaFormulario("fechaRespuesta"), current_user)
    except ErrorNegocio as error:
        mostrarError(error)
    else:
        flash("Rechazo registrado. Subsane la causal y vuelva a radicar.", "aviso")
    return redirect(url_for("incapacidades.detalle", id_=id_))
