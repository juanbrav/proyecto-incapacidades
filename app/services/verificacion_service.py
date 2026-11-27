"""VerificacionService: verifica los documentos de una incapacidad (CU-04, SD-01)."""
from datetime import date

from flask import current_app

from app.models import EstadoIncapacidad
from app.models.fechas import sumarDiasHabiles
from app.repositories.parametro_repository import ParametroRepository
from app.services.notificacion_service import NotificacionService


class VerificacionService:

    def __init__(self):
        self.parametros = ParametroRepository()
        self.notificaciones = NotificacionService()

    def requisitosAplicables(self, incapacidad):
        """Requisitos obligatorios del tipo de evento; la epicrisis solo si se exige."""
        requisitos = self.parametros.obtenerRequisitos(incapacidad.tipoEvento)
        exigeEpicrisis = incapacidad.requiereEpicrisis()
        return [r.documento for r in requisitos
                if r.obligatorio and (r.documento != "EPICRISIS" or exigeEpicrisis)]

    def compararSoportes(self, requisitos, soportes):
        return [documento for documento in requisitos if documento not in soportes]

    def verificar(self, incapacidad, hoy=None):
        """Devuelve la lista de documentos faltantes y cambia el estado (ST-01)."""
        hoy = hoy or date.today()
        faltantes = self.compararSoportes(self.requisitosAplicables(incapacidad),
                                          incapacidad.tiposSoporte())
        if not faltantes:
            incapacidad.cambiarEstado(EstadoIncapacidad.VERIFICADA)
            incapacidad.fechaLimiteSoportes = None
            return faltantes

        dias = current_app.config["DIAS_HABILES_SOPORTES"]
        primeraVez = incapacidad.estado == EstadoIncapacidad.RECIBIDA
        incapacidad.cambiarEstado(EstadoIncapacidad.DOC_INCOMPLETA)
        if primeraVez:
            incapacidad.fechaLimiteSoportes = sumarDiasHabiles(hoy, dias)
            self.notificaciones.notificarFaltantes(incapacidad, faltantes)
        return faltantes
