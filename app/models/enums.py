"""Enumeraciones del diagrama de clases CL-01 y valores fijos del dominio."""
import enum


class EstadoIncapacidad(str, enum.Enum):
    """Estados de la clase Incapacidad (diagrama de estados ST-01)."""
    RECIBIDA = "RECIBIDA"
    DOC_INCOMPLETA = "DOC_INCOMPLETA"
    VERIFICADA = "VERIFICADA"
    TRANSCRITA = "TRANSCRITA"
    RECHAZADA = "RECHAZADA"
    COBRADA = "COBRADA"
    PAGADA = "PAGADA"
    CERRADA = "CERRADA"
    DADA_DE_BAJA = "DADA_DE_BAJA"

    @property
    def etiqueta(self):
        return ETIQUETAS_ESTADO[self]


ETIQUETAS_ESTADO = {
    EstadoIncapacidad.RECIBIDA: "Recibida",
    EstadoIncapacidad.DOC_INCOMPLETA: "Documentación incompleta",
    EstadoIncapacidad.VERIFICADA: "Verificada",
    EstadoIncapacidad.TRANSCRITA: "Transcrita",
    EstadoIncapacidad.RECHAZADA: "Rechazada",
    EstadoIncapacidad.COBRADA: "Cobrada",
    EstadoIncapacidad.PAGADA: "Pagada",
    EstadoIncapacidad.CERRADA: "Cerrada",
    EstadoIncapacidad.DADA_DE_BAJA: "Dada de baja",
}

# Transiciones permitidas, tal como están en ST-01.
TRANSICIONES_INCAPACIDAD = {
    EstadoIncapacidad.RECIBIDA: {EstadoIncapacidad.VERIFICADA, EstadoIncapacidad.DOC_INCOMPLETA},
    EstadoIncapacidad.DOC_INCOMPLETA: {EstadoIncapacidad.VERIFICADA, EstadoIncapacidad.DOC_INCOMPLETA},
    EstadoIncapacidad.VERIFICADA: {EstadoIncapacidad.TRANSCRITA},
    EstadoIncapacidad.TRANSCRITA: {EstadoIncapacidad.COBRADA, EstadoIncapacidad.RECHAZADA},
    EstadoIncapacidad.RECHAZADA: {EstadoIncapacidad.TRANSCRITA},
    EstadoIncapacidad.COBRADA: {EstadoIncapacidad.PAGADA, EstadoIncapacidad.DADA_DE_BAJA},
    EstadoIncapacidad.PAGADA: {EstadoIncapacidad.CERRADA},
    EstadoIncapacidad.CERRADA: set(),
    EstadoIncapacidad.DADA_DE_BAJA: set(),
}

# Camino principal de ST-01 (el que se dibuja en el riel de estados).
CAMINO_PRINCIPAL = [
    EstadoIncapacidad.RECIBIDA,
    EstadoIncapacidad.VERIFICADA,
    EstadoIncapacidad.TRANSCRITA,
    EstadoIncapacidad.COBRADA,
    EstadoIncapacidad.PAGADA,
    EstadoIncapacidad.CERRADA,
]
# Estados alternos y el paso del camino principal del que se desprenden.
DESVIOS = {
    EstadoIncapacidad.DOC_INCOMPLETA: EstadoIncapacidad.RECIBIDA,
    EstadoIncapacidad.RECHAZADA: EstadoIncapacidad.TRANSCRITA,
    EstadoIncapacidad.DADA_DE_BAJA: EstadoIncapacidad.COBRADA,
}


class EtapaCobro(str, enum.Enum):
    """Etapas de la clase GestionCobro (diagrama de estados ST-02)."""
    PERSUASIVO = "PERSUASIVO"
    CARTERA = "CARTERA"
    JURIDICO = "JURIDICO"
    RECAUDADA = "RECAUDADA"
    DADA_DE_BAJA = "DADA_DE_BAJA"

    @property
    def etiqueta(self):
        return {
            "PERSUASIVO": "Cobro persuasivo",
            "CARTERA": "Cartera",
            "JURIDICO": "Jurídico",
            "RECAUDADA": "Recaudada",
            "DADA_DE_BAJA": "Dada de baja",
        }[self.value]


TRANSICIONES_COBRO = {
    EtapaCobro.PERSUASIVO: {EtapaCobro.CARTERA, EtapaCobro.RECAUDADA},
    EtapaCobro.CARTERA: {EtapaCobro.JURIDICO, EtapaCobro.RECAUDADA},
    EtapaCobro.JURIDICO: {EtapaCobro.RECAUDADA, EtapaCobro.DADA_DE_BAJA},
    EtapaCobro.RECAUDADA: set(),
    EtapaCobro.DADA_DE_BAJA: set(),
}

# Tipos de evento del procedimiento (numeral 5.1.2).
TIPOS_EVENTO = {
    "ENFERMEDAD_GENERAL": "Enfermedad general",
    "ACCIDENTE_TRANSITO": "Accidente de tránsito",
    "ACCIDENTE_LABORAL": "Accidente laboral",
    "LICENCIA_MATERNIDAD": "Licencia de maternidad",
    "LICENCIA_PATERNIDAD": "Licencia de paternidad",
}

# Tipos de documento soporte.
TIPOS_DOCUMENTO = {
    "CERTIFICADO": "Certificado de incapacidad",
    "EPICRISIS": "Epicrisis o documento soporte",
    "HISTORIA_CLINICA": "Historia clínica",
    "FURIPS": "FURIPS",
    "NACIDO_VIVO": "Certificado de nacido vivo",
    "REGISTRO_CIVIL": "Registro civil",
    "DOC_IDENTIDAD": "Documento de identidad",
    "EVIDENCIA_RADICACION": "Evidencia de radicación",
    "OTRO": "Otro",
}
# Documentos con información médica que se destruyen al cerrar el expediente.
DOCUMENTOS_MEDICOS = {"EPICRISIS", "HISTORIA_CLINICA"}

CANALES = {
    "PORTAL_WEB": "Portal web",
    "CORREO": "Correo electrónico",
    "OFICINA": "Oficina de la entidad",
}

UNIDADES_PLAZO = {"DIAS": "días", "MESES": "meses", "ANIOS": "años"}

PAGADORES = {"EMPRESA": "Empresa", "ENTIDAD": "EPS / ARL", "FONDO": "Fondo de pensiones"}
