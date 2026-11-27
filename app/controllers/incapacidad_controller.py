"""IncapacidadController: consultar, registrar y verificar incapacidades (CU-03, CU-04, CU-10)."""
import io

from flask import (Blueprint, abort, flash, jsonify, redirect, render_template, request, send_file,
                   url_for)
from flask_login import current_user, login_required

from app.controllers import fechaFormulario, mostrarError, requierePermiso
from app.models import EstadoIncapacidad
from app.models.enums import ETIQUETAS_ESTADO
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.repositories.parametro_repository import ParametroRepository
from app.services import ErrorNegocio
from app.services.analitica_service import AnaliticaService
from app.services.archivo_service import ArchivoService
from app.services.incapacidad_service import IncapacidadService
from app.services.verificacion_service import VerificacionService

bp = Blueprint("incapacidades", __name__, url_prefix="/incapacidades")

PERMISOS_GESTION = ("incapacidades", "transcripcion", "pagos", "cobro", "conciliar",
                    "revisar_conciliacion", "reportes")


def _soloPropias():
    """El colaborador solo ve sus propias incapacidades (FA-01 de CU-10)."""
    return not any(current_user.tienePermiso(p) for p in PERMISOS_GESTION)


def _incapacidadPermitida(id_):
    incapacidad = IncapacidadRepository().buscarObligatorio(id_)
    if _soloPropias():
        colaborador = current_user.colaborador
        if colaborador is None or incapacidad.colaborador_id != colaborador.id:
            abort(404)
    return incapacidad


def _archivosDelFormulario():
    """Convierte las filas (tipo, archivo) del formulario en (tipo, nombre, contenido)."""
    tipos = request.form.getlist("soporte_tipo")
    archivos = request.files.getlist("soporte_archivo")
    resultado = []
    for tipo, archivo in zip(tipos, archivos):
        if archivo and archivo.filename:
            resultado.append((tipo, archivo.filename, archivo.read()))
    return resultado


@bp.route("/")
@login_required
def listado():
    if _soloPropias() and not current_user.tienePermiso("mis_incapacidades"):
        abort(403)
    repositorio = IncapacidadRepository()
    filtros = {k: request.args.get(k) or None for k in ("estado", "entidad_id", "periodo", "texto")}
    if filtros["estado"] and filtros["estado"] not in EstadoIncapacidad.__members__:
        filtros["estado"] = None
    colaborador_id = None
    if _soloPropias():
        colaborador_id = current_user.colaborador.id if current_user.colaborador else -1
    incapacidades = repositorio.listarFiltrado(colaborador_id=colaborador_id, **filtros)
    return render_template("incapacidades/listado.html", incapacidades=incapacidades, filtros=filtros,
                           entidades=ParametroRepository().entidades(), estados=ETIQUETAS_ESTADO,
                           soloPropias=_soloPropias())


@bp.route("/nueva", methods=["GET", "POST"])
@requierePermiso("incapacidades")
def nueva():
    repositorio = IncapacidadRepository()
    if request.method == "POST":
        datos = {
            "colaborador_id": request.form.get("colaborador_id", type=int),
            "tipoEvento": request.form.get("tipoEvento"),
            "fechaInicio": fechaFormulario("fechaInicio"),
            "fechaFin": fechaFormulario("fechaFin"),
            "fechaEntrega": fechaFormulario("fechaEntrega"),
            "fechaNacimiento": fechaFormulario("fechaNacimiento"),
            "diagnostico": request.form.get("diagnostico"),
            "entidad_id": request.form.get("entidad_id") or None,
            "prorroga_de_id": request.form.get("prorroga_de_id") or None,
            "transcritaPorEPS": request.form.get("transcritaPorEPS") == "1",
            "numeroFURAT": request.form.get("numeroFURAT"),
        }
        try:
            incapacidad, faltantes = IncapacidadService().registrarIncapacidad(
                datos, _archivosDelFormulario(), current_user)
        except ErrorNegocio as error:
            mostrarError(error)
        else:
            if faltantes:
                flash(f"Se registró {incapacidad.consecutivo} con documentos pendientes. "
                      "Se envió un correo al colaborador con lo que falta.", "aviso")
            else:
                flash(f"Se registró {incapacidad.consecutivo} y la documentación está completa.", "ok")
            return redirect(url_for("incapacidades.detalle", id_=incapacidad.id))
    return render_template("incapacidades/nueva.html", colaboradores=repositorio.colaboradores(),
                           entidades=ParametroRepository().entidades(soloActivas=True), formulario=request.form)


@bp.route("/colaborador/<int:colaborador_id>")
@requierePermiso("incapacidades")
def datosColaborador(colaborador_id):
    """Datos para el formulario de registro: EPS, ARL e incapacidades anteriores (prórrogas)."""
    repositorio = IncapacidadRepository()
    colaborador = repositorio.buscarColaborador(colaborador_id)
    if colaborador is None:
        abort(404)
    anteriores = [{"id": i.id, "texto": f"{i.consecutivo} · {i.fechaInicio} a {i.fechaFin} · {i.diagnostico}"}
                  for i in repositorio.anterioresDelColaborador(colaborador.id)
                  if i.estado != EstadoIncapacidad.DADA_DE_BAJA][:10]
    return jsonify({
        "eps": colaborador.eps.nombre if colaborador.eps else None,
        "eps_id": colaborador.eps_id,
        "arl": colaborador.arl.nombre if colaborador.arl else None,
        "arl_id": colaborador.arl_id,
        "anteriores": anteriores,
    })


@bp.route("/<int:id_>")
@login_required
def detalle(id_):
    incapacidad = _incapacidadPermitida(id_)
    verificacion = VerificacionService()
    faltantes = []
    if incapacidad.estado in (EstadoIncapacidad.DOC_INCOMPLETA, EstadoIncapacidad.RECIBIDA):
        faltantes = verificacion.compararSoportes(verificacion.requisitosAplicables(incapacidad),
                                                  incapacidad.tiposSoporte())
    probabilidad = None
    if current_user.tienePermiso("analitica") and incapacidad.estado in (
            EstadoIncapacidad.VERIFICADA, EstadoIncapacidad.RECHAZADA):
        probabilidad = AnaliticaService().probabilidadRechazoEntidad(incapacidad.entidad)
    return render_template("incapacidades/detalle.html", inc=incapacidad, faltantes=faltantes,
                           probabilidad=probabilidad, soloPropias=_soloPropias())


@bp.route("/<int:id_>/soportes", methods=["POST"])
@login_required
def cargarSoportes(id_):
    incapacidad = _incapacidadPermitida(id_)
    if not (current_user.tienePermiso("incapacidades") or current_user.tienePermiso("mis_incapacidades")):
        abort(403)
    try:
        faltantes = IncapacidadService().cargarSoportes(incapacidad, _archivosDelFormulario(), current_user)
    except ErrorNegocio as error:
        mostrarError(error)
    else:
        if faltantes:
            flash("Se cargaron los documentos, pero todavía falta: "
                  + ", ".join(faltantes).replace("_", " ").lower() + ".", "aviso")
        else:
            flash("Documentación completa: la incapacidad quedó verificada.", "ok")
    return redirect(url_for("incapacidades.detalle", id_=id_))


@bp.route("/soportes/<int:documento_id>")
@login_required
def descargarSoporte(documento_id):
    from app.extensions import db
    from app.models import DocumentoSoporte
    documento = db.session.get(DocumentoSoporte, documento_id)
    if documento is None:
        abort(404)
    _incapacidadPermitida(documento.incapacidad_id)
    try:
        contenido = ArchivoService().leer(documento)
    except ErrorNegocio as error:
        mostrarError(error)
        return redirect(url_for("incapacidades.detalle", id_=documento.incapacidad_id))
    extension = documento.nombreArchivo.rsplit(".", 1)[-1].lower()
    tipos = {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}
    return send_file(io.BytesIO(contenido), mimetype=tipos.get(extension, "application/octet-stream"),
                     download_name=documento.nombreArchivo, as_attachment=False)
