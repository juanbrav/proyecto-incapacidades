"""AlertaService: revisión diaria de plazos (CU-09). La ejecuta el temporizador."""
from datetime import date, timedelta
from pathlib import Path

from flask import current_app

from app.extensions import db
from app.models import Alerta, EstadoIncapacidad
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.services.notificacion_service import NotificacionService

ACTIVAS = (EstadoIncapacidad.RECIBIDA, EstadoIncapacidad.DOC_INCOMPLETA, EstadoIncapacidad.VERIFICADA,
           EstadoIncapacidad.TRANSCRITA, EstadoIncapacidad.RECHAZADA, EstadoIncapacidad.COBRADA)


class AlertaService:

    def __init__(self):
        self.repositorio = IncapacidadRepository()
        self.notificaciones = NotificacionService()

    def generarAlertas(self, hoy=None):
        """Busca plazos vencidos o por vencer y crea las alertas. Devuelve cuántas creó."""
        hoy = hoy or date.today()
        config = current_app.config
        nuevas = []

        # 1. Soportes vencidos (3 días hábiles): segundo llamado y citación.
        for inc in self.repositorio.porEstado(EstadoIncapacidad.DOC_INCOMPLETA):
            if inc.fechaLimiteSoportes and inc.fechaLimiteSoportes < hoy and not inc.segundoLlamado:
                inc.segundoLlamado = True
                inc.registrarHistorial("Segundo llamado por documentos pendientes")
                self.notificaciones.notificarSegundoLlamado(inc)
                nuevas.append(self._crear(inc, "SOPORTES_VENCIDOS", "COORDINADOR",
                    f"{inc.colaborador.nombres} no entregó los documentos de {inc.consecutivo} "
                    f"(vencieron el {inc.fechaLimiteSoportes}). Se envió el segundo llamado; "
                    "corresponde citarlo con la coordinación."))

        # 2. Transcripciones por vencer o vencidas.
        limiteAviso = hoy + timedelta(days=config["DIAS_ALERTA_TRANSCRIPCION"])
        for inc in self.repositorio.porEstado(EstadoIncapacidad.VERIFICADA, EstadoIncapacidad.RECHAZADA):
            limite = inc.fechaLimiteTranscripcion
            if not limite:
                continue
            if limite < hoy:
                nuevas.append(self._crear(inc, "TRANSCRIPCION_VENCIDA", "AUXILIAR",
                    f"El plazo para transcribir {inc.consecutivo} ante {inc.entidad.nombre} venció el {limite}."))
            elif limite <= limiteAviso:
                nuevas.append(self._crear(inc, "TRANSCRIPCION_POR_VENCER", "AUXILIAR",
                    f"Quedan {(limite - hoy).days} días para transcribir {inc.consecutivo} "
                    f"ante {inc.entidad.nombre} (vence el {limite})."))

        # 3. Pagos atrasados sin gestión de cobro.
        for inc in self.repositorio.porEstado(EstadoIncapacidad.COBRADA):
            if inc.pagoVencido(hoy) and (inc.gestionCobro is None or not inc.gestionCobro.abierta):
                nuevas.append(self._crear(inc, "PAGO_ATRASADO", "COORDINADOR",
                    f"{inc.entidad.nombre} no ha pagado {inc.consecutivo}: el pago se esperaba el "
                    f"{inc.fechaPagoEsperada}. Saldo pendiente ${inc.saldoPendiente():,}.".replace(",", ".")))

        # 4. Incapacidades que llegan a 120 días acumulados (concepto de rehabilitación).
        for inc in self.repositorio.porEstado(*ACTIVAS):
            # Concepto de rehabilitación: solo incapacidades de origen común (numeral 5.5.3).
            # Se evalúa solo la última de la cadena de prórrogas.
            if inc.clase != "COMUN" or inc.prorrogas:
                continue
            acumulados = inc.diasAcumulados()
            yaAvisada = any(a.tipo == "PRORROGA_120" for a in inc.alertas)
            if acumulados >= config["DIAS_ALERTA_PRORROGA"] and not yaAvisada:
                nuevas.append(self._crear(inc, "PRORROGA_120", "COORDINADOR",
                    f"{inc.colaborador.nombres} acumula {acumulados} días de incapacidad ({inc.consecutivo}). "
                    "Solicite a la EPS el concepto de rehabilitación antes del día 180."))

        nuevas = [a for a in nuevas if a is not None]
        for alerta in nuevas:
            alerta.notificar(self.notificaciones)
        db.session.commit()
        self._marcarRevision(hoy)
        return len(nuevas)

    def _crear(self, incapacidad, tipo, rol, mensaje):
        if self.repositorio.alertaPendiente(tipo, incapacidad.id):
            return None
        alerta = Alerta(incapacidad=incapacidad, tipo=tipo, destinatarioRol=rol, mensaje=mensaje,
                        fecha=date.today())
        db.session.add(alerta)
        db.session.flush()
        return alerta

    # ----- Temporizador -----

    def _archivoRevision(self):
        return Path(current_app.instance_path) / "ultima_revision_alertas.txt"

    def _marcarRevision(self, hoy):
        if not current_app.config.get("TESTING"):
            self._archivoRevision().write_text(hoy.isoformat())

    def ejecutarSiCorresponde(self):
        """Ejecuta la revisión una vez al día (equivale al temporizador de CU-09)."""
        archivo = self._archivoRevision()
        hoy = date.today()
        if archivo.exists() and archivo.read_text().strip() == hoy.isoformat():
            return 0
        return self.generarAlertas(hoy)

    def atender(self, alerta):
        alerta.atender()
        db.session.commit()
