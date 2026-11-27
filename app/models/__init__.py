"""MODELO: clases del dominio del diagrama de clases CL-01.

Los nombres de clases, atributos y métodos son los mismos del diagrama
(por eso usan camelCase, como en CL-01).
"""
from app.models.alerta import Alerta
from app.models.cobro import GestionCobro, TransicionCobroInvalida
from app.models.colaborador import Colaborador
from app.models.entidad import ARL, EPS, Entidad, PlazoTranscripcion
from app.models.enums import EstadoIncapacidad, EtapaCobro
from app.models.incapacidad import (DocumentoSoporte, Incapacidad, IncapacidadComun,
                                    IncapacidadLaboral, Licencia, TransicionInvalida)
from app.models.pago import Conciliacion, Pago, PagoIncapacidad
from app.models.parametros import ReglaReconocimiento, RequisitoDocumental
from app.models.transcripcion import Liquidacion, Transcripcion
from app.models.usuario import Rol, Usuario

__all__ = [
    "Alerta", "GestionCobro", "TransicionCobroInvalida", "Colaborador", "ARL", "EPS", "Entidad",
    "PlazoTranscripcion", "EstadoIncapacidad", "EtapaCobro", "DocumentoSoporte", "Incapacidad",
    "IncapacidadComun", "IncapacidadLaboral", "Licencia", "TransicionInvalida", "Conciliacion",
    "Pago", "PagoIncapacidad", "ReglaReconocimiento", "RequisitoDocumental", "Liquidacion",
    "Transcripcion", "Rol", "Usuario",
]
