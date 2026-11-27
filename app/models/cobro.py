"""Clase GestionCobro (CL-01, estados en ST-02)."""
from datetime import date, datetime

from app.extensions import db
from app.models.enums import TRANSICIONES_COBRO, EtapaCobro


class TransicionCobroInvalida(Exception):
    """Se intenta un cambio de etapa que no existe en ST-02."""


class GestionCobro(db.Model):
    __tablename__ = "gestion_cobro"

    id = db.Column(db.Integer, primary_key=True)
    entidad_id = db.Column(db.Integer, db.ForeignKey("entidad.id"), nullable=False)
    etapa = db.Column(db.Enum(EtapaCobro), nullable=False, default=EtapaCobro.PERSUASIVO)
    fechaInicio = db.Column(db.Date, nullable=False, default=date.today)
    fechaCierre = db.Column(db.Date)
    # Subestados de Persuasivo en ST-02: Requerimiento1 y Requerimiento2.
    requerimientos = db.Column(db.Integer, nullable=False, default=0)
    entidadInsolvente = db.Column(db.Boolean, default=False, nullable=False)
    actuaciones = db.Column(db.Text, default="")

    entidad = db.relationship("Entidad")
    # Agregación: las incapacidades existen antes y después del cobro.
    incapacidades = db.relationship("Incapacidad", back_populates="gestionCobro")

    @property
    def saldo(self):
        return sum(i.saldoPendiente() for i in self.incapacidades)

    def registrarActuacion(self, descripcion, autor=""):
        marca = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.actuaciones = (self.actuaciones or "") + f"{marca}|{autor}|{descripcion}\n"

    def listaActuaciones(self):
        filas = []
        for linea in (self.actuaciones or "").strip().splitlines():
            partes = linea.split("|", 2)
            if len(partes) == 3:
                filas.append(tuple(partes))
        return list(reversed(filas))

    def cambiarEtapa(self, nueva):
        nueva = EtapaCobro(nueva)
        if nueva not in TRANSICIONES_COBRO[self.etapa]:
            raise TransicionCobroInvalida(
                f"No se puede pasar de {self.etapa.etiqueta} a {nueva.etiqueta}.")
        self.etapa = nueva
        if nueva in (EtapaCobro.RECAUDADA, EtapaCobro.DADA_DE_BAJA):
            self.fechaCierre = date.today()

    def avanzarEtapa(self):
        """Persuasivo → Cartera → Jurídico (las guardas las valida CobroService)."""
        siguiente = {EtapaCobro.PERSUASIVO: EtapaCobro.CARTERA,
                     EtapaCobro.CARTERA: EtapaCobro.JURIDICO}.get(self.etapa)
        if siguiente is None:
            raise TransicionCobroInvalida(f"La etapa {self.etapa.etiqueta} no tiene etapa siguiente.")
        self.cambiarEtapa(siguiente)
        return siguiente

    @property
    def abierta(self):
        return self.etapa in (EtapaCobro.PERSUASIVO, EtapaCobro.CARTERA, EtapaCobro.JURIDICO)

    def diasEnCobro(self, hoy=None):
        return ((hoy or date.today()) - self.fechaInicio).days
