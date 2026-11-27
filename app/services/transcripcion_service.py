"""TranscripcionService: transcripción, rechazo y cálculo del valor a reconocer (CU-05, SD-02)."""
from datetime import date

from app.extensions import db
from app.models import Alerta, EstadoIncapacidad, Liquidacion, Transcripcion
from app.models.enums import CANALES
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.repositories.parametro_repository import ParametroRepository
from app.services import ErrorNegocio
from app.services.archivo_service import ArchivoService

ESTADOS_PARA_TRANSCRIBIR = (EstadoIncapacidad.VERIFICADA, EstadoIncapacidad.RECHAZADA)


class TranscripcionService:

    def __init__(self):
        self.repositorio = IncapacidadRepository()
        self.parametros = ParametroRepository()
        self.archivos = ArchivoService()

    def registrarTranscripcion(self, incapacidad, datos, evidencia, usuario):
        """datos: radicado, fecha, canal. evidencia: (nombre, contenido) o None."""
        if incapacidad.obtenerEstado() not in ESTADOS_PARA_TRANSCRIBIR:
            raise ErrorNegocio("La incapacidad no está lista para transcribir: debe estar verificada "
                               "o rechazada con la causal subsanada.")
        radicado = (datos.get("radicado") or "").strip()
        if not radicado:
            raise ErrorNegocio("Escriba el número de radicado de la entidad.")
        fecha = datos.get("fecha") or date.today()
        if fecha > date.today():
            raise ErrorNegocio("La fecha de radicación no puede ser futura.")
        if fecha < incapacidad.fechaInicio:
            raise ErrorNegocio("La fecha de radicación no puede ser anterior al inicio de la incapacidad.")
        canal = datos.get("canal")
        if canal not in CANALES:
            raise ErrorNegocio("Seleccione el canal de radicación.")

        transcripcion = Transcripcion(incapacidad=incapacidad, entidad=incapacidad.entidad,
                                      radicado=radicado, fecha=fecha, canal=canal)
        db.session.add(transcripcion)
        if evidencia:
            nombre, contenido = evidencia
            incapacidad.adjuntarSoportes([self.archivos.almacenar(nombre, contenido, "EVIDENCIA_RADICACION")])
        if not transcripcion.estaDentroDePlazo():
            transcripcion.extemporanea = True
            db.session.add(Alerta(
                incapacidad=incapacidad, tipo="TRANSCRIPCION_EXTEMPORANEA", destinatarioRol="COORDINADOR",
                mensaje=(f"{incapacidad.consecutivo} se radicó el {fecha} y el plazo de "
                         f"{incapacidad.entidad.nombre} vencía el {incapacidad.fechaLimiteTranscripcion}.")))

        self.calcularReconocimiento(incapacidad)
        incapacidad.cambiarEstado(EstadoIncapacidad.TRANSCRITA)
        incapacidad.registrarHistorial(f"Radicada ante {incapacidad.entidad.nombre} con el radicado {radicado}")
        db.session.add(transcripcion)
        self.repositorio.confirmar()
        return transcripcion

    def calcularReconocimiento(self, incapacidad):
        """Liquida el valor a reconocer con las reglas vigentes (numeral 5.5.2)."""
        reglas = self.parametros.obtenerReglas(incapacidad.clase)
        if not reglas:
            raise ErrorNegocio("No hay reglas de reconocimiento configuradas para este tipo de incapacidad.")
        if incapacidad.liquidacion is not None:
            db.session.delete(incapacidad.liquidacion)
            db.session.flush()
        liquidacion = Liquidacion(ibc=incapacidad.colaborador.ibc, dias=incapacidad.dias,
                                  diaInicial=incapacidad.diasAcumuladosPrevios() + 1)
        liquidacion.calcular(reglas)
        incapacidad.liquidacion = liquidacion
        return liquidacion

    def registrarRechazo(self, incapacidad, causal, fechaRespuesta, usuario):
        if incapacidad.estado != EstadoIncapacidad.TRANSCRITA:
            raise ErrorNegocio("Solo se puede rechazar una incapacidad transcrita.")
        causal = (causal or "").strip()
        if len(causal) < 5:
            raise ErrorNegocio("Escriba la causal de rechazo que informó la entidad.")
        transcripcion = incapacidad.transcripcionVigente()
        transcripcion.aceptada = False
        transcripcion.causalRechazo = causal
        transcripcion.fechaRespuesta = fechaRespuesta or date.today()
        incapacidad.cambiarEstado(EstadoIncapacidad.RECHAZADA)
        incapacidad.registrarHistorial(f"Rechazada por la entidad: {causal}")
        self.repositorio.confirmar()
