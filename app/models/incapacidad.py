"""Clases Incapacidad, IncapacidadComun, IncapacidadLaboral, Licencia y DocumentoSoporte (CL-01).

Incapacidad es abstracta: nunca se crea directamente, siempre se crea una de sus
tres subclases. Cada subclase decide si exige epicrisis (polimorfismo).
"""
from datetime import date, datetime

from app.extensions import db
from app.models.enums import (DOCUMENTOS_MEDICOS, TIPOS_DOCUMENTO, TIPOS_EVENTO,
                              TRANSICIONES_INCAPACIDAD, EstadoIncapacidad)
from app.models.fechas import sumarPlazo


class TransicionInvalida(Exception):
    """Se intenta un cambio de estado que no existe en ST-01."""


class Incapacidad(db.Model):
    __tablename__ = "incapacidad"

    id = db.Column(db.Integer, primary_key=True)
    consecutivo = db.Column(db.String(20), unique=True, nullable=False)
    clase = db.Column(db.String(10), nullable=False)  # COMUN, LABORAL o LICENCIA
    tipoEvento = db.Column(db.String(30), nullable=False)
    colaborador_id = db.Column(db.Integer, db.ForeignKey("colaborador.id"), nullable=False)
    entidad_id = db.Column(db.Integer, db.ForeignKey("entidad.id"), nullable=False)
    fechaInicio = db.Column(db.Date, nullable=False)
    fechaFin = db.Column(db.Date, nullable=False)
    dias = db.Column(db.Integer, nullable=False, default=0)
    diagnostico = db.Column(db.String(200), nullable=False)
    estado = db.Column(db.Enum(EstadoIncapacidad), nullable=False, default=EstadoIncapacidad.RECIBIDA)
    fechaLimiteTranscripcion = db.Column(db.Date)
    fechaEntrega = db.Column(db.Date, nullable=False, default=date.today)
    entregaExtemporanea = db.Column(db.Boolean, default=False, nullable=False)
    transcritaPorEPS = db.Column(db.Boolean, default=False, nullable=False)
    fechaLimiteSoportes = db.Column(db.Date)
    segundoLlamado = db.Column(db.Boolean, default=False, nullable=False)
    fechaPagoEsperada = db.Column(db.Date)
    observaciones = db.Column(db.Text, default="")
    historial = db.Column(db.Text, default="")
    fechaRegistro = db.Column(db.DateTime, default=datetime.now, nullable=False)
    registrada_por_id = db.Column(db.Integer, db.ForeignKey("usuario.id"))
    # Asociación reflexiva «prórroga de»: Incapacidad 0..1 -- 0..* Incapacidad.
    prorroga_de_id = db.Column(db.Integer, db.ForeignKey("incapacidad.id"))
    # GestionCobro 0..1 ◇— 1..* Incapacidad (agregación).
    gestion_cobro_id = db.Column(db.Integer, db.ForeignKey("gestion_cobro.id"))

    colaborador = db.relationship("Colaborador", back_populates="incapacidades")
    entidad = db.relationship("Entidad")
    registradaPor = db.relationship("Usuario")
    prorrogaDe = db.relationship("Incapacidad", remote_side=[id], backref="prorrogas")
    # Composición: los soportes y la liquidación no existen sin la incapacidad.
    soportes = db.relationship("DocumentoSoporte", back_populates="incapacidad",
                               cascade="all, delete-orphan", order_by="DocumentoSoporte.fechaCarga")
    liquidacion = db.relationship("Liquidacion", back_populates="incapacidad", uselist=False,
                                  cascade="all, delete-orphan")
    transcripciones = db.relationship("Transcripcion", back_populates="incapacidad",
                                      order_by="Transcripcion.fecha", cascade="all, delete-orphan")
    alertas = db.relationship("Alerta", back_populates="incapacidad", cascade="all, delete-orphan")
    gestionCobro = db.relationship("GestionCobro", back_populates="incapacidades")
    aplicacionesPago = db.relationship("PagoIncapacidad", back_populates="incapacidad",
                                       cascade="all, delete-orphan")

    __mapper_args__ = {"polymorphic_on": clase}

    # ----- Métodos del diagrama de clases -----

    def calcularDias(self):
        self.dias = (self.fechaFin - self.fechaInicio).days + 1
        return self.dias

    def obtenerEstado(self):
        return self.estado

    def calcularFechaLimite(self, plazo):
        """Fecha límite para transcribir, según el plazo de la entidad."""
        if plazo is None:
            self.fechaLimiteTranscripcion = None
            return None
        referencia = self.fechaReferenciaPlazo(plazo.fechaReferencia)
        self.fechaLimiteTranscripcion = sumarPlazo(referencia, plazo.valor, plazo.unidad)
        return self.fechaLimiteTranscripcion

    def fechaReferenciaPlazo(self, tipoReferencia):
        return self.fechaInicio

    def requiereEpicrisis(self):
        """Cada subclase define cuándo exige epicrisis (numeral 5.1.2)."""
        raise NotImplementedError

    def adjuntarSoportes(self, soportes):
        for soporte in soportes:
            self.soportes.append(soporte)

    def cambiarEstado(self, nuevo):
        """Cambia el estado solo si la transición existe en ST-01."""
        nuevo = EstadoIncapacidad(nuevo)
        if nuevo not in TRANSICIONES_INCAPACIDAD[self.estado]:
            raise TransicionInvalida(
                f"No se puede pasar de {self.estado.etiqueta} a {nuevo.etiqueta}.")
        anterior = self.estado
        self.estado = nuevo
        self.registrarHistorial(f"{anterior.etiqueta} → {nuevo.etiqueta}")

    # ----- Apoyo -----

    def registrarHistorial(self, texto):
        marca = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.historial = (self.historial or "") + f"{marca}|{texto}\n"

    def lineasHistorial(self):
        lineas = []
        for linea in (self.historial or "").strip().splitlines():
            fecha, _, texto = linea.partition("|")
            lineas.append((fecha, texto))
        return list(reversed(lineas))

    def diasAcumuladosPrevios(self):
        """Días de las incapacidades anteriores de la cadena de prórrogas."""
        total, actual, vistos = 0, self.prorrogaDe, set()
        while actual is not None and actual.id not in vistos:
            vistos.add(actual.id)
            total += actual.dias
            actual = actual.prorrogaDe
        return total

    def diasAcumulados(self):
        return self.diasAcumuladosPrevios() + self.dias

    def tiposSoporte(self):
        return {s.tipo for s in self.soportes if not s.destruido}

    def soportesVigentes(self):
        return [s for s in self.soportes if s.tipo != "EVIDENCIA_RADICACION"]

    def valorEntidad(self):
        return self.liquidacion.valorEntidad if self.liquidacion else 0

    def valorPagado(self):
        return sum(a.valor for a in self.aplicacionesPago)

    def saldoPendiente(self):
        return max(self.valorEntidad() - self.valorPagado(), 0)

    def transcripcionVigente(self):
        return self.transcripciones[-1] if self.transcripciones else None

    def pagoVencido(self, hoy=None):
        hoy = hoy or date.today()
        return (self.estado == EstadoIncapacidad.COBRADA and self.fechaPagoEsperada is not None
                and self.fechaPagoEsperada < hoy)

    @property
    def tipoEventoTexto(self):
        return TIPOS_EVENTO.get(self.tipoEvento, self.tipoEvento)

    def __repr__(self):
        return f"<Incapacidad {self.consecutivo} {self.estado.value}>"


class IncapacidadComun(Incapacidad):
    """Enfermedad general o accidente de tránsito."""
    __mapper_args__ = {"polymorphic_identity": "COMUN"}

    def requiereEpicrisis(self):
        if self.tipoEvento == "ACCIDENTE_TRANSITO":
            return True
        return self.dias > 2 and not self.transcritaPorEPS


class IncapacidadLaboral(Incapacidad):
    __mapper_args__ = {"polymorphic_identity": "LABORAL"}

    numeroFURAT = db.Column(db.String(30))

    def requiereEpicrisis(self):
        return not self.transcritaPorEPS


class Licencia(Incapacidad):
    """Licencia de maternidad o de paternidad."""
    __mapper_args__ = {"polymorphic_identity": "LICENCIA"}

    tipoLicencia = db.Column(db.String(12))  # MATERNIDAD o PATERNIDAD
    fechaNacimiento = db.Column(db.Date)

    def requiereEpicrisis(self):
        return True

    def fechaReferenciaPlazo(self, tipoReferencia):
        if tipoReferencia == "NACIMIENTO" and self.fechaNacimiento:
            return self.fechaNacimiento
        return self.fechaInicio


class DocumentoSoporte(db.Model):
    __tablename__ = "documento_soporte"

    id = db.Column(db.Integer, primary_key=True)
    incapacidad_id = db.Column(db.Integer, db.ForeignKey("incapacidad.id"), nullable=False)
    tipo = db.Column(db.String(30), nullable=False)
    nombreArchivo = db.Column(db.String(200), nullable=False)
    ruta = db.Column(db.String(300))
    fechaCarga = db.Column(db.DateTime, default=datetime.now, nullable=False)
    destruido = db.Column(db.Boolean, default=False, nullable=False)
    fechaDestruccion = db.Column(db.DateTime)

    incapacidad = db.relationship("Incapacidad", back_populates="soportes")

    def destruir(self):
        """Marca el soporte como destruido. El archivo lo borra ArchivoService."""
        self.destruido = True
        self.fechaDestruccion = datetime.now()
        self.ruta = None

    @property
    def esMedico(self):
        return self.tipo in DOCUMENTOS_MEDICOS

    @property
    def tipoTexto(self):
        return TIPOS_DOCUMENTO.get(self.tipo, self.tipo)
