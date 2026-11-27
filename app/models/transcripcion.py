"""Clases Transcripcion y Liquidacion (CL-01)."""
import json
from datetime import datetime

from app.extensions import db
from app.models.enums import CANALES


class Transcripcion(db.Model):
    __tablename__ = "transcripcion"

    id = db.Column(db.Integer, primary_key=True)
    incapacidad_id = db.Column(db.Integer, db.ForeignKey("incapacidad.id"), nullable=False)
    entidad_id = db.Column(db.Integer, db.ForeignKey("entidad.id"), nullable=False)
    radicado = db.Column(db.String(40), nullable=False)
    fecha = db.Column(db.Date, nullable=False)
    canal = db.Column(db.String(20), nullable=False)
    aceptada = db.Column(db.Boolean)  # vacío = pendiente de respuesta de la entidad
    causalRechazo = db.Column(db.String(300))
    extemporanea = db.Column(db.Boolean, default=False, nullable=False)
    fechaRespuesta = db.Column(db.Date)
    tiempoPagoDias = db.Column(db.Integer)
    fechaRegistro = db.Column(db.DateTime, default=datetime.now, nullable=False)

    incapacidad = db.relationship("Incapacidad", back_populates="transcripciones")
    entidad = db.relationship("Entidad")

    def estaDentroDePlazo(self):
        limite = self.incapacidad.fechaLimiteTranscripcion
        return limite is None or self.fecha <= limite

    @property
    def canalTexto(self):
        return CANALES.get(self.canal, self.canal)

    @property
    def resultadoTexto(self):
        if self.aceptada is None:
            return "Pendiente"
        return "Aceptada" if self.aceptada else "Rechazada"


class Liquidacion(db.Model):
    __tablename__ = "liquidacion"

    id = db.Column(db.Integer, primary_key=True)
    incapacidad_id = db.Column(db.Integer, db.ForeignKey("incapacidad.id"), unique=True, nullable=False)
    ibc = db.Column(db.Integer, nullable=False)
    dias = db.Column(db.Integer, nullable=False)
    diaInicial = db.Column(db.Integer, nullable=False, default=1)
    valorEmpresa = db.Column(db.Integer, nullable=False, default=0)
    valorEntidad = db.Column(db.Integer, nullable=False, default=0)
    valorFondo = db.Column(db.Integer, nullable=False, default=0)
    detalle = db.Column(db.Text, default="[]")

    incapacidad = db.relationship("Incapacidad", back_populates="liquidacion")

    def calcular(self, reglas):
        """Aplica los tramos de reconocimiento día por día (numeral 5.5.2).

        Valor diario = IBC / 30. Los días se cuentan acumulando las prórrogas,
        por eso el cálculo empieza en diaInicial y no siempre en el día 1.
        """
        valorDiario = self.ibc / 30
        tramos = {}
        totales = {"EMPRESA": 0.0, "ENTIDAD": 0.0, "FONDO": 0.0}
        for dia in range(self.diaInicial, self.diaInicial + self.dias):
            regla = next((r for r in reglas if r.contiene(dia)), None)
            if regla is None:
                continue
            valor = valorDiario * regla.porcentaje / 100
            totales[regla.pagador] += valor
            tramo = tramos.setdefault(regla.id, {
                "desde": dia, "hasta": dia, "dias": 0, "porcentaje": regla.porcentaje,
                "pagador": regla.pagador, "valor": 0.0})
            tramo["hasta"] = dia
            tramo["dias"] += 1
            tramo["valor"] += valor
        self.valorEmpresa = round(totales["EMPRESA"])
        self.valorEntidad = round(totales["ENTIDAD"])
        self.valorFondo = round(totales["FONDO"])
        lista = sorted(tramos.values(), key=lambda t: t["desde"])
        for t in lista:
            t["valor"] = round(t["valor"])
        self.detalle = json.dumps(lista)
        return self.valorEntidad

    def tramos(self):
        return json.loads(self.detalle or "[]")

    @property
    def total(self):
        return self.valorEmpresa + self.valorEntidad + self.valorFondo
