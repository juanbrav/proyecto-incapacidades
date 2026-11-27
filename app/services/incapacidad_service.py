"""IncapacidadService: registra incapacidades y carga soportes (CU-03, SD-01)."""
from datetime import date, timedelta

from flask import current_app

from app.models import (EstadoIncapacidad, IncapacidadComun, IncapacidadLaboral, Licencia)
from app.models.enums import TIPOS_DOCUMENTO, TIPOS_EVENTO
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.repositories.parametro_repository import ParametroRepository
from app.services import ErrorNegocio
from app.services.archivo_service import ArchivoService
from app.services.verificacion_service import VerificacionService

# Subclase de Incapacidad que corresponde a cada tipo de evento.
CLASE_POR_EVENTO = {
    "ENFERMEDAD_GENERAL": IncapacidadComun,
    "ACCIDENTE_TRANSITO": IncapacidadComun,
    "ACCIDENTE_LABORAL": IncapacidadLaboral,
    "LICENCIA_MATERNIDAD": Licencia,
    "LICENCIA_PATERNIDAD": Licencia,
}
DIAS_LICENCIA = {"LICENCIA_MATERNIDAD": 126, "LICENCIA_PATERNIDAD": 14}
TERMINADAS = {EstadoIncapacidad.DADA_DE_BAJA}


class IncapacidadService:

    def __init__(self):
        self.repositorio = IncapacidadRepository()
        self.parametros = ParametroRepository()
        self.archivos = ArchivoService()
        self.verificacion = VerificacionService()

    def registrarIncapacidad(self, datos, archivos, usuario):
        """Registra la incapacidad, guarda los soportes y ejecuta la verificación.

        datos: diccionario con los campos del formulario.
        archivos: lista de (tipo de documento, nombre, contenido en bytes).
        """
        colaborador = self.repositorio.buscarColaborador(datos.get("colaborador_id"))
        if colaborador is None:
            raise ErrorNegocio("Seleccione el colaborador.")
        tipoEvento = datos.get("tipoEvento")
        if tipoEvento not in TIPOS_EVENTO:
            raise ErrorNegocio("Seleccione el tipo de evento.")
        fechaInicio, fechaFin = datos.get("fechaInicio"), datos.get("fechaFin")
        if not fechaInicio:
            raise ErrorNegocio("Indique la fecha de inicio.")
        if not fechaFin and tipoEvento in DIAS_LICENCIA:
            fechaFin = fechaInicio + timedelta(days=DIAS_LICENCIA[tipoEvento] - 1)
        if not fechaFin:
            raise ErrorNegocio("Indique la fecha de fin.")
        if fechaFin < fechaInicio:
            raise ErrorNegocio("La fecha de fin no puede ser anterior a la fecha de inicio.")
        diagnostico = (datos.get("diagnostico") or "").strip()
        if not diagnostico:
            raise ErrorNegocio("Escriba el diagnóstico.")
        fechaEntrega = datos.get("fechaEntrega") or date.today()
        if fechaEntrega < fechaInicio - timedelta(days=1):
            raise ErrorNegocio("La fecha de entrega no puede ser anterior a la fecha de inicio.")

        self._validarCruce(colaborador.id, fechaInicio, fechaFin)
        entidad = self._entidadPara(colaborador, tipoEvento, datos.get("entidad_id"))
        prorrogaDe = self._validarProrroga(colaborador.id, datos.get("prorroga_de_id"), fechaInicio)

        clase = CLASE_POR_EVENTO[tipoEvento]
        incapacidad = clase(
            consecutivo=self.repositorio.siguienteConsecutivo(fechaEntrega.year),
            tipoEvento=tipoEvento, colaborador=colaborador, entidad=entidad,
            fechaInicio=fechaInicio, fechaFin=fechaFin, diagnostico=diagnostico,
            fechaEntrega=fechaEntrega, transcritaPorEPS=bool(datos.get("transcritaPorEPS")),
            prorrogaDe=prorrogaDe, registradaPor=usuario, estado=EstadoIncapacidad.RECIBIDA,
            observaciones="")
        self.repositorio.guardar(incapacidad)
        if isinstance(incapacidad, IncapacidadLaboral):
            incapacidad.numeroFURAT = (datos.get("numeroFURAT") or "").strip() or None
        if isinstance(incapacidad, Licencia):
            incapacidad.tipoLicencia = "MATERNIDAD" if tipoEvento == "LICENCIA_MATERNIDAD" else "PATERNIDAD"
            incapacidad.fechaNacimiento = datos.get("fechaNacimiento")
            if tipoEvento == "LICENCIA_PATERNIDAD" and not incapacidad.fechaNacimiento:
                self.repositorio.deshacer()
                raise ErrorNegocio("Indique la fecha de nacimiento del bebé (el plazo se cuenta desde ahí).")

        incapacidad.calcularDias()
        if isinstance(incapacidad, Licencia) and incapacidad.dias != DIAS_LICENCIA[tipoEvento]:
            esperado = DIAS_LICENCIA[tipoEvento]
            incapacidad.observaciones += (f"La licencia tiene {incapacidad.dias} días; la norma general "
                                          f"es de {esperado} días. ")
        plazo = self.parametros.obtenerPlazo(entidad, tipoEvento)
        incapacidad.calcularFechaLimite(plazo)

        limiteEntrega = current_app.config["DIAS_MAXIMOS_ENTREGA"]
        if (fechaEntrega - fechaInicio).days > limiteEntrega:
            incapacidad.entregaExtemporanea = True
            incapacidad.observaciones += (f"Entregada {(fechaEntrega - fechaInicio).days} días después "
                                          f"de conferida (máximo {limiteEntrega}). ")
        incapacidad.registrarHistorial(f"Registrada por {usuario.nombreUsuario if usuario else 'sistema'}")
        try:
            incapacidad.adjuntarSoportes(self._almacenarSoportes(archivos))
        except ErrorNegocio:
            self.repositorio.deshacer()
            raise
        faltantes = self.verificacion.verificar(incapacidad, hoy=fechaEntrega)
        self.repositorio.confirmar()
        return incapacidad, faltantes

    def cargarSoportes(self, incapacidad, archivos, usuario):
        """El colaborador o el auxiliar carga los soportes que faltaban (FA-03 de CU-04)."""
        if incapacidad.estado not in (EstadoIncapacidad.DOC_INCOMPLETA, EstadoIncapacidad.RECIBIDA):
            raise ErrorNegocio("Esta incapacidad no tiene documentos pendientes.")
        if not archivos:
            raise ErrorNegocio("Seleccione al menos un archivo.")
        incapacidad.adjuntarSoportes(self._almacenarSoportes(archivos))
        nombres = ", ".join(TIPOS_DOCUMENTO.get(t, t) for t, _, _ in archivos)
        incapacidad.registrarHistorial(f"{usuario.nombreUsuario} cargó: {nombres}")
        faltantes = self.verificacion.verificar(incapacidad)
        self.repositorio.confirmar()
        return faltantes

    # ----- Validaciones -----

    def _almacenarSoportes(self, archivos):
        # Primero se validan todos, para no dejar archivos sueltos si uno falla.
        for tipo, nombre, contenido in archivos:
            if tipo not in TIPOS_DOCUMENTO:
                raise ErrorNegocio(f"Tipo de documento no válido: {tipo}")
            self.archivos.validar(nombre, contenido)
        return [self.archivos.almacenar(nombre, contenido, tipo) for tipo, nombre, contenido in archivos]

    def _entidadPara(self, colaborador, tipoEvento, entidad_id):
        if entidad_id:
            entidad = self.parametros.buscar(int(entidad_id))
            if entidad is None:
                raise ErrorNegocio("La entidad seleccionada no existe.")
            return entidad
        entidad = colaborador.arl if tipoEvento == "ACCIDENTE_LABORAL" else colaborador.eps
        if entidad is None:
            tipo = "ARL" if tipoEvento == "ACCIDENTE_LABORAL" else "EPS"
            raise ErrorNegocio(f"El colaborador no tiene {tipo} registrada. Actualícela en Administración.")
        return entidad

    def _validarCruce(self, colaborador_id, inicio, fin, excluir_id=None):
        for otra in self.repositorio.anterioresDelColaborador(colaborador_id, excluir_id):
            if otra.estado in TERMINADAS:
                continue
            if otra.fechaInicio <= fin and inicio <= otra.fechaFin:
                raise ErrorNegocio(
                    f"Las fechas se cruzan con la incapacidad {otra.consecutivo} "
                    f"({otra.fechaInicio} a {otra.fechaFin}).")

    def _validarProrroga(self, colaborador_id, prorroga_id, fechaInicio):
        if not prorroga_id:
            return None
        anterior = self.repositorio.buscar(int(prorroga_id))
        if anterior is None or anterior.colaborador_id != colaborador_id:
            raise ErrorNegocio("La incapacidad inicial debe ser del mismo colaborador.")
        separacion = (fechaInicio - anterior.fechaFin).days
        if separacion < 1:
            raise ErrorNegocio("La prórroga debe empezar después de la incapacidad inicial.")
        if separacion > 31:
            raise ErrorNegocio("Para ser prórroga no pueden pasar más de 30 días entre una y otra.")
        return anterior
