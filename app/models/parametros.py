"""Parámetros del procedimiento: RequisitoDocumental y ReglaReconocimiento (CL-01).

Se guardan en la base de datos para que un cambio normativo no exija tocar el código
(riesgo R1 de la matriz de riesgos).
"""
from app.extensions import db


class RequisitoDocumental(db.Model):
    __tablename__ = "requisito_documental"

    id = db.Column(db.Integer, primary_key=True)
    tipoEvento = db.Column(db.String(30), nullable=False)
    documento = db.Column(db.String(30), nullable=False)
    obligatorio = db.Column(db.Boolean, default=True, nullable=False)

    __table_args__ = (db.UniqueConstraint("tipoEvento", "documento"),)


class ReglaReconocimiento(db.Model):
    """Tramo de reconocimiento económico (numeral 5.5.2)."""
    __tablename__ = "regla_reconocimiento"

    id = db.Column(db.Integer, primary_key=True)
    tipoIncapacidad = db.Column(db.String(10), nullable=False)  # COMUN, LABORAL o LICENCIA
    diaDesde = db.Column(db.Integer, nullable=False)
    diaHasta = db.Column(db.Integer)  # vacío = sin límite
    porcentaje = db.Column(db.Integer, nullable=False)
    pagador = db.Column(db.String(10), nullable=False)  # EMPRESA, ENTIDAD o FONDO

    def contiene(self, dia):
        return dia >= self.diaDesde and (self.diaHasta is None or dia <= self.diaHasta)
