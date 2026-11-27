"""Clases Entidad, EPS, ARL y PlazoTranscripcion (CL-01)."""
from app.extensions import db
from app.models.enums import UNIDADES_PLAZO


class Entidad(db.Model):
    """Clase abstracta: toda entidad es una EPS o una ARL."""
    __tablename__ = "entidad"

    id = db.Column(db.Integer, primary_key=True)
    nit = db.Column(db.String(20), unique=True, nullable=False)
    nombre = db.Column(db.String(80), unique=True, nullable=False)
    canalTranscripcion = db.Column(db.String(20), nullable=False, default="PORTAL_WEB")
    tipo = db.Column(db.String(10), nullable=False)
    activa = db.Column(db.Boolean, default=True, nullable=False)

    # Composición Entidad 1 ◆— 1..* PlazoTranscripcion.
    plazos = db.relationship("PlazoTranscripcion", back_populates="entidad",
                             cascade="all, delete-orphan")

    __mapper_args__ = {"polymorphic_on": tipo}

    def obtenerPlazo(self, tipoEvento):
        """Plazo para el tipo de evento; si no hay uno propio, el plazo general."""
        especifico = next((p for p in self.plazos if p.tipoIncapacidad == tipoEvento), None)
        general = next((p for p in self.plazos if p.tipoIncapacidad == "GENERAL"), None)
        return especifico or general

    def __repr__(self):
        return f"<{self.tipo} {self.nombre}>"


class EPS(Entidad):
    __mapper_args__ = {"polymorphic_identity": "EPS"}


class ARL(Entidad):
    __mapper_args__ = {"polymorphic_identity": "ARL"}


class PlazoTranscripcion(db.Model):
    __tablename__ = "plazo_transcripcion"

    id = db.Column(db.Integer, primary_key=True)
    entidad_id = db.Column(db.Integer, db.ForeignKey("entidad.id"), nullable=False)
    tipoIncapacidad = db.Column(db.String(30), nullable=False, default="GENERAL")
    valor = db.Column(db.Integer, nullable=False)
    unidad = db.Column(db.String(10), nullable=False, default="MESES")
    # Desde cuándo se cuenta: inicio de la incapacidad o fecha de nacimiento (paternidad).
    fechaReferencia = db.Column(db.String(12), nullable=False, default="INICIO")

    entidad = db.relationship("Entidad", back_populates="plazos")

    @property
    def descripcion(self):
        desde = "desde el nacimiento" if self.fechaReferencia == "NACIMIENTO" else "desde el inicio"
        return f"{self.valor} {UNIDADES_PLAZO[self.unidad]} {desde}"
