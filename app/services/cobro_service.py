"""CobroService: cobro persuasivo, cartera y jurídico (CU-07, ST-02)."""
from datetime import date

from flask import current_app

from app.extensions import db
from app.models import EstadoIncapacidad, EtapaCobro, GestionCobro
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.services import ErrorNegocio


class CobroService:

    def __init__(self):
        self.repositorio = IncapacidadRepository()

    def iniciarCobro(self, incapacidades, usuario):
        """Crea la gestión de cobro en etapa Persuasivo para incapacidades de una misma entidad."""
        if not incapacidades:
            raise ErrorNegocio("No hay incapacidades con pago vencido para cobrar.")
        entidades = {i.entidad_id for i in incapacidades}
        if len(entidades) > 1:
            raise ErrorNegocio("Una gestión de cobro agrupa incapacidades de una sola entidad.")
        for incapacidad in incapacidades:
            if incapacidad.estado != EstadoIncapacidad.COBRADA:
                raise ErrorNegocio(f"{incapacidad.consecutivo} no está en estado Cobrada.")
            if incapacidad.gestionCobro is not None and incapacidad.gestionCobro.abierta:
                raise ErrorNegocio(f"{incapacidad.consecutivo} ya tiene una gestión de cobro abierta.")
        gestion = GestionCobro(entidad=incapacidades[0].entidad, etapa=EtapaCobro.PERSUASIVO,
                               fechaInicio=date.today())
        for incapacidad in incapacidades:
            gestion.incapacidades.append(incapacidad)
            incapacidad.registrarHistorial("Incluida en gestión de cobro persuasivo")
        gestion.registrarActuacion(
            f"Inicio del cobro persuasivo de {len(incapacidades)} incapacidades", usuario.nombreUsuario)
        db.session.add(gestion)
        self.repositorio.confirmar()
        return gestion

    def iniciarCobroEntidad(self, entidad, usuario):
        vencidas = [i for i in self.repositorio.porEstado(EstadoIncapacidad.COBRADA)
                    if i.entidad_id == entidad.id and i.pagoVencido()
                    and (i.gestionCobro is None or not i.gestionCobro.abierta)]
        return self.iniciarCobro(vencidas, usuario)

    def registrarRequerimiento(self, gestion, usuario):
        """Requerimiento 1 y 2 del cobro persuasivo (subestados de Persuasivo en ST-02)."""
        if gestion.etapa != EtapaCobro.PERSUASIVO:
            raise ErrorNegocio("Los requerimientos se envían en la etapa de cobro persuasivo.")
        if gestion.requerimientos >= 2:
            raise ErrorNegocio("Ya se enviaron los dos requerimientos.")
        gestion.requerimientos += 1
        gestion.registrarActuacion(
            f"Envío del requerimiento {gestion.requerimientos} con fundamentos de hecho y de derecho",
            usuario.nombreUsuario)
        self.repositorio.confirmar()

    def avanzarEtapa(self, gestion, usuario, entidadInsolvente=False, motivo=""):
        diasParaCartera = current_app.config["DIAS_PASO_A_CARTERA"]
        if gestion.etapa == EtapaCobro.PERSUASIVO:
            if gestion.requerimientos < 2:
                raise ErrorNegocio("Antes de pasar a Cartera se deben enviar los dos requerimientos.")
            if entidadInsolvente:
                gestion.entidadInsolvente = True
            dias = gestion.diasEnCobro()
            if dias < diasParaCartera and not gestion.entidadInsolvente:
                raise ErrorNegocio(
                    f"Pasa a Cartera con {diasParaCartera} días de cobro sin pago (lleva {dias}) "
                    "o si la EPS es insolvente o está en liquidación.")
        elif gestion.etapa == EtapaCobro.CARTERA:
            if len((motivo or "").strip()) < 5:
                raise ErrorNegocio("Escriba por qué pasa a Jurídico (por ejemplo, la entidad se niega a pagar).")
        nueva = gestion.avanzarEtapa()
        detalle = f" — {motivo.strip()}" if motivo else ""
        insolvencia = " (entidad insolvente)" if gestion.entidadInsolvente and nueva == EtapaCobro.CARTERA else ""
        gestion.registrarActuacion(f"Traslado a {nueva.etiqueta}{insolvencia}{detalle}", usuario.nombreUsuario)
        self.repositorio.confirmar()
        return nueva

    def registrarActuacion(self, gestion, descripcion, usuario):
        if not gestion.abierta:
            raise ErrorNegocio("La gestión ya está cerrada.")
        descripcion = (descripcion or "").strip()
        if len(descripcion) < 5:
            raise ErrorNegocio("Describa la actuación.")
        gestion.registrarActuacion(descripcion, usuario.nombreUsuario)
        self.repositorio.confirmar()

    def darDeBaja(self, gestion, motivo, usuario):
        """Solo Jurídica puede dar de baja la acreencia (ST-02)."""
        if gestion.etapa != EtapaCobro.JURIDICO:
            raise ErrorNegocio("Solo se puede dar de baja desde la etapa Jurídico.")
        motivo = (motivo or "").strip()
        if len(motivo) < 5:
            raise ErrorNegocio("Escriba el motivo de la decisión de Jurídica.")
        gestion.cambiarEtapa(EtapaCobro.DADA_DE_BAJA)
        gestion.registrarActuacion(f"Acreencia dada de baja: {motivo}", usuario.nombreUsuario)
        for incapacidad in gestion.incapacidades:
            if incapacidad.estado == EstadoIncapacidad.COBRADA:
                incapacidad.cambiarEstado(EstadoIncapacidad.DADA_DE_BAJA)
        self.repositorio.confirmar()
