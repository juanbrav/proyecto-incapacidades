"""PagoService: aceptación de la entidad, seguimiento y registro de pagos (CU-06, SD-03)."""
from collections import OrderedDict
from datetime import date, timedelta

from app.extensions import db
from app.models import EstadoIncapacidad, EtapaCobro, Pago, PagoIncapacidad
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.services import ErrorNegocio


class PagoService:

    def __init__(self):
        self.repositorio = IncapacidadRepository()

    def registrarAceptacion(self, incapacidad, tiempoPagoDias, fechaRespuesta, usuario):
        if incapacidad.estado != EstadoIncapacidad.TRANSCRITA:
            raise ErrorNegocio("Solo se registra la aceptación de una incapacidad transcrita.")
        if tiempoPagoDias is None or tiempoPagoDias < 1 or tiempoPagoDias > 365:
            raise ErrorNegocio("Indique el tiempo de pago informado por la entidad, en días (1 a 365).")
        fechaRespuesta = fechaRespuesta or date.today()
        transcripcion = incapacidad.transcripcionVigente()
        transcripcion.aceptada = True
        transcripcion.fechaRespuesta = fechaRespuesta
        transcripcion.tiempoPagoDias = tiempoPagoDias
        incapacidad.fechaPagoEsperada = fechaRespuesta + timedelta(days=tiempoPagoDias)
        incapacidad.cambiarEstado(EstadoIncapacidad.COBRADA)
        incapacidad.registrarHistorial(
            f"Aceptada por {incapacidad.entidad.nombre}; pago esperado el {incapacidad.fechaPagoEsperada}")
        self.repositorio.confirmar()

    def registrarPago(self, entidad, fecha, valor, referencia, aplicaciones, usuario):
        """Registra un pago de la entidad y lo aplica a una o varias incapacidades.

        aplicaciones: lista de (incapacidad, valor aplicado).
        """
        referencia = (referencia or "").strip().upper()
        if not referencia:
            raise ErrorNegocio("Escriba la referencia de la transferencia.")
        if self.repositorio.pagoPorReferencia(referencia):
            raise ErrorNegocio(f"Ya existe un pago con la referencia {referencia}.")
        if not fecha or fecha > date.today():
            raise ErrorNegocio("La fecha del pago no puede ser futura.")
        if not valor or valor <= 0:
            raise ErrorNegocio("El valor del pago debe ser mayor que cero.")
        if not aplicaciones:
            raise ErrorNegocio("Indique a qué incapacidad corresponde el pago.")
        if sum(v for _, v in aplicaciones) != valor:
            raise ErrorNegocio("La suma aplicada a las incapacidades debe ser igual al valor del pago.")

        pago = Pago(entidad=entidad, fecha=fecha, valor=valor, referencia=referencia)
        for incapacidad, valorAplicado in aplicaciones:
            if incapacidad.estado != EstadoIncapacidad.COBRADA:
                raise ErrorNegocio(f"{incapacidad.consecutivo} no está en estado Cobrada.")
            if incapacidad.entidad_id != entidad.id:
                raise ErrorNegocio(f"{incapacidad.consecutivo} es de otra entidad.")
            if valorAplicado > incapacidad.saldoPendiente():
                raise ErrorNegocio(
                    f"El valor aplicado a {incapacidad.consecutivo} supera su saldo pendiente "
                    f"(${incapacidad.saldoPendiente():,}).".replace(",", "."))
            pago.aplicaciones.append(PagoIncapacidad(incapacidad=incapacidad, valor=valorAplicado))
        db.session.add(pago)
        db.session.flush()

        for incapacidad, valorAplicado in aplicaciones:
            if incapacidad.saldoPendiente() == 0:
                incapacidad.cambiarEstado(EstadoIncapacidad.PAGADA)
                incapacidad.registrarHistorial(f"Pago completo con la referencia {referencia}")
            else:
                incapacidad.registrarHistorial(
                    f"Pago parcial con la referencia {referencia}; saldo pendiente "
                    f"${incapacidad.saldoPendiente():,}".replace(",", "."))
            self._actualizarCobro(incapacidad, referencia, valorAplicado, usuario)
        self.repositorio.confirmar()
        return pago

    def registrarSeguimiento(self, incapacidad, datosPago, usuario):
        """Seguimiento semanal (SD-03): registra el pago o, si venció el plazo, inicia el cobro."""
        if datosPago:
            return self.registrarPago(incapacidad.entidad, datosPago["fecha"], datosPago["valor"],
                                      datosPago["referencia"], [(incapacidad, datosPago["valor"])], usuario)
        if incapacidad.pagoVencido() and incapacidad.gestionCobro is None:
            from app.services.cobro_service import CobroService
            return CobroService().iniciarCobro([incapacidad], usuario)
        raise ErrorNegocio("El tiempo de pago aún no vence; no se puede iniciar el cobro.")

    def solicitudSemanal(self):
        """Incapacidades cobradas con saldo, agrupadas por entidad (actividad 9)."""
        grupos = OrderedDict()
        for incapacidad in self.repositorio.porEstado(EstadoIncapacidad.COBRADA):
            grupos.setdefault(incapacidad.entidad, []).append(incapacidad)
        return grupos

    def _actualizarCobro(self, incapacidad, referencia, valor, usuario):
        gestion = incapacidad.gestionCobro
        if gestion is None or not gestion.abierta:
            return
        texto = f"Pago recibido {referencia} por ${valor:,}".replace(",", ".")
        gestion.registrarActuacion(f"{texto} ({incapacidad.consecutivo})", usuario.nombreUsuario)
        if gestion.saldo == 0:
            gestion.cambiarEtapa(EtapaCobro.RECAUDADA)
            gestion.registrarActuacion("Gestión cerrada como recaudada", "sistema")
