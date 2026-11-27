"""PagoController: aceptación, pagos y gestión de cobro (CU-06, CU-07)."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from app.controllers import enteroFormulario, fechaFormulario, mostrarError, requierePermiso
from app.models import EstadoIncapacidad
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.repositories.parametro_repository import ParametroRepository
from app.services import ErrorNegocio
from app.services.archivo_service import ArchivoService
from app.services.cobro_service import CobroService
from app.services.pago_service import PagoService

bp = Blueprint("pagos", __name__)


# ----- Aceptación y pagos (CU-06) -----

@bp.route("/pagos")
@requierePermiso("pagos", "cobro")
def bandeja():
    repositorio = IncapacidadRepository()
    transcritas = repositorio.porEstado(EstadoIncapacidad.TRANSCRITA)
    cobradas = repositorio.porEstado(EstadoIncapacidad.COBRADA)
    vencidas = [i for i in cobradas if i.pagoVencido()]
    alDia = [i for i in cobradas if not i.pagoVencido()]
    return render_template("pagos/bandeja.html", transcritas=transcritas, vencidas=vencidas, alDia=alDia,
                           pagos=repositorio.pagos()[:15])


@bp.route("/incapacidades/<int:id_>/aceptacion", methods=["POST"])
@requierePermiso("pagos")
def aceptacion(id_):
    incapacidad = IncapacidadRepository().buscarObligatorio(id_)
    try:
        PagoService().registrarAceptacion(incapacidad, request.form.get("tiempoPagoDias", type=int),
                                          fechaFormulario("fechaRespuesta"), current_user)
    except ErrorNegocio as error:
        mostrarError(error)
    else:
        flash(f"Aceptación registrada. Pago esperado el {incapacidad.fechaPagoEsperada}.", "ok")
    return redirect(request.form.get("volver") or url_for("incapacidades.detalle", id_=id_))


@bp.route("/incapacidades/<int:id_>/pago", methods=["POST"])
@requierePermiso("pagos")
def pago(id_):
    incapacidad = IncapacidadRepository().buscarObligatorio(id_)
    datosPago = {"fecha": fechaFormulario("fecha"), "valor": enteroFormulario("valor"),
                 "referencia": request.form.get("referencia")}
    try:
        PagoService().registrarSeguimiento(incapacidad, datosPago, current_user)
    except ErrorNegocio as error:
        mostrarError(error)
    else:
        if incapacidad.estado == EstadoIncapacidad.PAGADA:
            flash("Pago registrado: la incapacidad quedó pagada.", "ok")
        else:
            flash("Pago parcial registrado. Queda saldo pendiente.", "aviso")
    return redirect(request.form.get("volver") or url_for("incapacidades.detalle", id_=id_))


@bp.route("/pagos/solicitud-semanal")
@requierePermiso("pagos")
def solicitudSemanal():
    grupos = PagoService().solicitudSemanal()
    filas = []
    for entidad, incapacidades in grupos.items():
        for inc in incapacidades:
            filas.append([entidad.nombre, inc.consecutivo, inc.colaborador.documento, inc.colaborador.nombres,
                          inc.fechaInicio.isoformat(), inc.fechaFin.isoformat(), inc.dias,
                          inc.fechaPagoEsperada.isoformat() if inc.fechaPagoEsperada else "",
                          inc.saldoPendiente()])
    columnas = ["Entidad", "Consecutivo", "Documento", "Colaborador", "Inicio", "Fin", "Días",
                "Pago esperado", "Saldo pendiente"]
    archivo = ArchivoService().exportarExcel(f"Solicitud de pago {date.today()}", columnas, filas)
    return send_file(archivo, download_name=f"solicitud_pago_{date.today()}.xlsx", as_attachment=True,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ----- Gestión de cobro (CU-07) -----

@bp.route("/cobro")
@requierePermiso("cobro")
def cobroListado():
    repositorio = IncapacidadRepository()
    vencidasSinGestion = {}
    for inc in repositorio.porEstado(EstadoIncapacidad.COBRADA):
        if inc.pagoVencido() and (inc.gestionCobro is None or not inc.gestionCobro.abierta):
            vencidasSinGestion.setdefault(inc.entidad, []).append(inc)
    return render_template("pagos/cobro_listado.html", abiertas=repositorio.gestionesCobro(abiertas=True),
                           cerradas=repositorio.gestionesCobro(abiertas=False),
                           vencidasSinGestion=vencidasSinGestion)


@bp.route("/cobro/iniciar", methods=["POST"])
@requierePermiso("cobro")
def iniciarCobro():
    entidad = ParametroRepository().buscar(request.form.get("entidad_id", type=int))
    if entidad is None:
        abort(404)
    try:
        gestion = CobroService().iniciarCobroEntidad(entidad, current_user)
    except ErrorNegocio as error:
        mostrarError(error)
        return redirect(url_for("pagos.cobroListado"))
    flash(f"Se inició el cobro persuasivo a {entidad.nombre}.", "ok")
    return redirect(url_for("pagos.cobroDetalle", id_=gestion.id))


@bp.route("/incapacidades/<int:id_>/iniciar-cobro", methods=["POST"])
@requierePermiso("cobro")
def iniciarCobroIncapacidad(id_):
    incapacidad = IncapacidadRepository().buscarObligatorio(id_)
    try:
        gestion = PagoService().registrarSeguimiento(incapacidad, None, current_user)
    except ErrorNegocio as error:
        mostrarError(error)
        return redirect(url_for("incapacidades.detalle", id_=id_))
    flash("Se inició el cobro persuasivo.", "ok")
    return redirect(url_for("pagos.cobroDetalle", id_=gestion.id))


@bp.route("/cobro/<int:id_>")
@requierePermiso("cobro")
def cobroDetalle(id_):
    gestion = IncapacidadRepository().buscarGestion(id_)
    if gestion is None:
        abort(404)
    return render_template("pagos/cobro_detalle.html", g=gestion)


@bp.route("/cobro/<int:id_>/<accion>", methods=["POST"])
@requierePermiso("cobro")
def cobroAccion(id_, accion):
    gestion = IncapacidadRepository().buscarGestion(id_)
    if gestion is None:
        abort(404)
    servicio = CobroService()
    try:
        if accion == "requerimiento":
            servicio.registrarRequerimiento(gestion, current_user)
            flash(f"Se registró el requerimiento {gestion.requerimientos}.", "ok")
        elif accion == "avanzar":
            nueva = servicio.avanzarEtapa(gestion, current_user,
                                          entidadInsolvente=request.form.get("insolvente") == "1",
                                          motivo=request.form.get("motivo", ""))
            flash(f"La gestión pasó a {nueva.etiqueta}.", "ok")
        elif accion == "actuacion":
            servicio.registrarActuacion(gestion, request.form.get("descripcion"), current_user)
            flash("Actuación registrada.", "ok")
        elif accion == "baja":
            servicio.darDeBaja(gestion, request.form.get("motivo"), current_user)
            flash("La acreencia se dio de baja.", "aviso")
        else:
            abort(404)
    except ErrorNegocio as error:
        mostrarError(error)
    return redirect(url_for("pagos.cobroDetalle", id_=id_))
