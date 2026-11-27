"""AdminController: usuarios, colaboradores y parámetros del procedimiento (CU-02)."""
import re

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app.controllers import enteroFormulario, requierePermiso
from app.extensions import db
from app.models import (ARL, EPS, Colaborador, PlazoTranscripcion, ReglaReconocimiento,
                        RequisitoDocumental, Rol, Usuario)
from app.models.enums import CANALES, PAGADORES, TIPOS_DOCUMENTO, TIPOS_EVENTO, UNIDADES_PLAZO
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.repositories.parametro_repository import ParametroRepository

bp = Blueprint("admin", __name__, url_prefix="/admin")

PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _guardar(mensajeOk, mensajeDuplicado):
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(mensajeDuplicado, "error")
        return False
    flash(mensajeOk, "ok")
    return True


# ----- Usuarios -----

@bp.route("/usuarios")
@requierePermiso("admin")
def usuarios():
    return render_template("admin/usuarios.html", usuarios=IncapacidadRepository().usuarios())


@bp.route("/usuarios/nuevo", methods=["GET", "POST"])
@bp.route("/usuarios/<int:id_>", methods=["GET", "POST"])
@requierePermiso("admin")
def usuarioFormulario(id_=None):
    repositorio = IncapacidadRepository()
    usuario = repositorio.buscarUsuario(id_) if id_ else None
    if id_ and usuario is None:
        abort(404)
    if request.method == "POST":
        nombre = (request.form.get("nombreUsuario") or "").strip().lower()
        correo = (request.form.get("correo") or "").strip().lower()
        rol = db.session.get(Rol, request.form.get("rol_id", type=int))
        clave = request.form.get("clave") or ""
        colaborador = repositorio.buscarColaborador(request.form.get("colaborador_id", type=int))
        errores = []
        if not re.match(r"^[a-z0-9._-]{3,40}$", nombre):
            errores.append("El usuario debe tener de 3 a 40 letras, números, puntos o guiones, sin espacios.")
        if not PATRON_CORREO.match(correo):
            errores.append("Escriba un correo válido.")
        if rol is None:
            errores.append("Seleccione el rol.")
        if usuario is None and len(clave) < 8:
            errores.append("La contraseña debe tener al menos 8 caracteres.")
        if usuario is not None and clave and len(clave) < 8:
            errores.append("La nueva contraseña debe tener al menos 8 caracteres.")
        if usuario is not None and usuario.id == current_user.id and request.form.get("activo") != "1":
            errores.append("No puede inactivar su propio usuario.")
        if colaborador and colaborador.usuario and colaborador.usuario is not usuario:
            errores.append("Ese colaborador ya tiene otro usuario.")
        if errores:
            for e in errores:
                flash(e, "error")
        else:
            if usuario is None:
                usuario = Usuario()
                db.session.add(usuario)
            usuario.nombreUsuario, usuario.correo, usuario.rol = nombre, correo, rol
            usuario.activo = request.form.get("activo", "1") == "1"
            if clave:
                usuario.definirContrasena(clave)
            if usuario.colaborador and usuario.colaborador is not colaborador:
                usuario.colaborador.usuario = None
            if colaborador:
                colaborador.usuario = usuario
            if _guardar("Usuario guardado.", "El usuario o el correo ya están registrados."):
                return redirect(url_for("admin.usuarios"))
    roles = db.session.scalars(db.select(Rol).order_by(Rol.id)).all()
    return render_template("admin/usuario_form.html", usuario=usuario, roles=roles,
                           colaboradores=repositorio.colaboradores(), formulario=request.form)


@bp.route("/usuarios/<int:id_>/desbloquear", methods=["POST"])
@requierePermiso("admin")
def desbloquear(id_):
    usuario = IncapacidadRepository().buscarUsuario(id_)
    if usuario is None:
        abort(404)
    usuario.intentosFallidos = 0
    db.session.commit()
    flash(f"Se desbloqueó la cuenta «{usuario.nombreUsuario}».", "ok")
    return redirect(url_for("admin.usuarios"))


# ----- Colaboradores -----

@bp.route("/colaboradores")
@requierePermiso("admin")
def colaboradores():
    return render_template("admin/colaboradores.html", colaboradores=IncapacidadRepository().colaboradores())


@bp.route("/colaboradores/nuevo", methods=["GET", "POST"])
@bp.route("/colaboradores/<int:id_>", methods=["GET", "POST"])
@requierePermiso("admin")
def colaboradorFormulario(id_=None):
    repositorio = IncapacidadRepository()
    parametros = ParametroRepository()
    colaborador = repositorio.buscarColaborador(id_) if id_ else None
    if id_ and colaborador is None:
        abort(404)
    if request.method == "POST":
        documento = re.sub(r"\D", "", request.form.get("documento") or "")
        nombres = (request.form.get("nombres") or "").strip()
        ibc = enteroFormulario("ibc")
        correo = (request.form.get("correo") or "").strip().lower()
        eps = parametros.buscar(request.form.get("eps_id", type=int))
        arl = parametros.buscar(request.form.get("arl_id", type=int))
        errores = []
        if not 5 <= len(documento) <= 15:
            errores.append("El documento debe tener entre 5 y 15 dígitos.")
        if len(nombres) < 5:
            errores.append("Escriba los nombres y apellidos.")
        if ibc is None or ibc < 1_000_000 or ibc > 200_000_000:
            errores.append("El IBC debe estar entre $1.000.000 y $200.000.000.")
        if correo and not PATRON_CORREO.match(correo):
            errores.append("Escriba un correo válido.")
        if eps is None or eps.tipo != "EPS":
            errores.append("Seleccione la EPS.")
        if arl is None or arl.tipo != "ARL":
            errores.append("Seleccione la ARL.")
        if errores:
            for e in errores:
                flash(e, "error")
        else:
            if colaborador is None:
                colaborador = Colaborador()
                db.session.add(colaborador)
            colaborador.documento, colaborador.nombres, colaborador.ibc = documento, nombres, ibc
            colaborador.cargo = (request.form.get("cargo") or "").strip()
            colaborador.correo, colaborador.eps, colaborador.arl = correo, eps, arl
            if _guardar("Colaborador guardado.", "Ya existe un colaborador con ese documento."):
                return redirect(url_for("admin.colaboradores"))
    return render_template("admin/colaborador_form.html", colaborador=colaborador,
                           eps=parametros.entidades("EPS", soloActivas=True),
                           arl=parametros.entidades("ARL", soloActivas=True), formulario=request.form)


# ----- Parámetros del procedimiento -----

@bp.route("/parametros")
@requierePermiso("admin")
def parametros():
    repositorio = ParametroRepository()
    return render_template("admin/parametros.html", entidades=repositorio.entidades(),
                           requisitos=repositorio.todosLosRequisitos(), reglas=repositorio.todasLasReglas(),
                           unidades=UNIDADES_PLAZO, pagadores=PAGADORES)


@bp.route("/entidades", methods=["POST"])
@bp.route("/entidades/<int:id_>", methods=["POST"])
@requierePermiso("admin")
def entidadGuardar(id_=None):
    repositorio = ParametroRepository()
    nombre = (request.form.get("nombre") or "").strip()
    nit = (request.form.get("nit") or "").strip()
    canal = request.form.get("canalTranscripcion")
    if len(nombre) < 2 or not re.match(r"^[\d.-]{6,20}$", nit) or canal not in CANALES:
        flash("Revise el nombre, el NIT (solo números y guion) y el canal.", "error")
        return redirect(url_for("admin.parametros"))
    if id_:
        entidad = repositorio.buscar(id_)
        if entidad is None:
            abort(404)
        entidad.activa = request.form.get("activa") == "1"
    else:
        entidad = (ARL if request.form.get("tipo") == "ARL" else EPS)()
        db.session.add(entidad)
    entidad.nombre, entidad.nit, entidad.canalTranscripcion = nombre, nit, canal
    _guardar("Entidad guardada.", "Ya existe una entidad con ese nombre o NIT.")
    return redirect(url_for("admin.parametros") + "#entidades")


@bp.route("/plazos", methods=["POST"])
@requierePermiso("admin")
def plazoAgregar():
    repositorio = ParametroRepository()
    entidad = repositorio.buscar(request.form.get("entidad_id", type=int))
    tipo = request.form.get("tipoIncapacidad")
    valor = request.form.get("valor", type=int)
    unidad = request.form.get("unidad")
    referencia = request.form.get("fechaReferencia", "INICIO")
    if (entidad is None or tipo not in list(TIPOS_EVENTO) + ["GENERAL"] or not valor or valor < 1
            or unidad not in UNIDADES_PLAZO or referencia not in ("INICIO", "NACIMIENTO")):
        flash("Revise los datos del plazo.", "error")
        return redirect(url_for("admin.parametros"))
    existente = next((p for p in entidad.plazos if p.tipoIncapacidad == tipo), None)
    if existente:
        existente.valor, existente.unidad, existente.fechaReferencia = valor, unidad, referencia
    else:
        entidad.plazos.append(PlazoTranscripcion(tipoIncapacidad=tipo, valor=valor, unidad=unidad,
                                                 fechaReferencia=referencia))
    _guardar("Plazo guardado.", "No se pudo guardar el plazo.")
    return redirect(url_for("admin.parametros") + "#entidades")


@bp.route("/plazos/<int:id_>/eliminar", methods=["POST"])
@requierePermiso("admin")
def plazoEliminar(id_):
    plazo = ParametroRepository().buscarPlazo(id_)
    if plazo is None:
        abort(404)
    if plazo.tipoIncapacidad == "GENERAL":
        flash("El plazo general no se elimina; cámbielo con un nuevo valor.", "error")
    else:
        db.session.delete(plazo)
        _guardar("Plazo eliminado.", "No se pudo eliminar el plazo.")
    return redirect(url_for("admin.parametros") + "#entidades")


@bp.route("/requisitos", methods=["POST"])
@requierePermiso("admin")
def requisitoAgregar():
    tipo = request.form.get("tipoEvento")
    documento = request.form.get("documento")
    if tipo not in TIPOS_EVENTO or documento not in TIPOS_DOCUMENTO:
        flash("Seleccione el tipo de evento y el documento.", "error")
    else:
        db.session.add(RequisitoDocumental(tipoEvento=tipo, documento=documento, obligatorio=True))
        _guardar("Requisito agregado.", "Ese documento ya es requisito de ese tipo de evento.")
    return redirect(url_for("admin.parametros") + "#requisitos")


@bp.route("/requisitos/<int:id_>/eliminar", methods=["POST"])
@requierePermiso("admin")
def requisitoEliminar(id_):
    requisito = ParametroRepository().buscarRequisito(id_)
    if requisito is None:
        abort(404)
    db.session.delete(requisito)
    _guardar("Requisito eliminado.", "No se pudo eliminar el requisito.")
    return redirect(url_for("admin.parametros") + "#requisitos")


@bp.route("/reglas/<int:id_>", methods=["POST"])
@requierePermiso("admin")
def reglaGuardar(id_):
    regla = ParametroRepository().buscarRegla(id_)
    if regla is None:
        abort(404)
    desde = request.form.get("diaDesde", type=int)
    hasta = request.form.get("diaHasta", type=int)
    porcentaje = request.form.get("porcentaje", type=int)
    pagador = request.form.get("pagador")
    if (not desde or desde < 1 or (hasta is not None and hasta < desde) or porcentaje is None
            or not 0 <= porcentaje <= 100 or pagador not in PAGADORES):
        flash("Revise el tramo: días válidos, porcentaje de 0 a 100 y pagador.", "error")
    else:
        regla.diaDesde, regla.diaHasta, regla.porcentaje, regla.pagador = desde, hasta, porcentaje, pagador
        _guardar("Tramo de reconocimiento actualizado. Aplica a las próximas transcripciones.",
                 "No se pudo guardar el tramo.")
    return redirect(url_for("admin.parametros") + "#reglas")
