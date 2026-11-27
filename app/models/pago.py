"""Clases Pago y Conciliacion (CL-01).

Pago 0..* -- 1..* Incapacidad se guarda en la tabla pago_incapacidad, que además
indica cuánto del pago se aplica a cada incapacidad (sirve para pagos parciales).
"""
import json
from datetime import date, datetime

from app.extensions import db


class PagoIncapacidad(db.Model):
    __tablename__ = "pago_incapacidad"

    pago_id = db.Column(db.Integer, db.ForeignKey("pago.id"), primary_key=True)
    incapacidad_id = db.Column(db.Integer, db.ForeignKey("incapacidad.id"), primary_key=True)
    valor = db.Column(db.Integer, nullable=False)

    pago = db.relationship("Pago", back_populates="aplicaciones")
    incapacidad = db.relationship("Incapacidad", back_populates="aplicacionesPago")


class Pago(db.Model):
    __tablename__ = "pago"

    id = db.Column(db.Integer, primary_key=True)
    entidad_id = db.Column(db.Integer, db.ForeignKey("entidad.id"), nullable=False)
    fecha = db.Column(db.Date, nullable=False)
    valor = db.Column(db.Integer, nullable=False)
    referencia = db.Column(db.String(40), unique=True, nullable=False)
    conciliacion_id = db.Column(db.Integer, db.ForeignKey("conciliacion.id"))
    fechaRegistro = db.Column(db.DateTime, default=datetime.now, nullable=False)

    entidad = db.relationship("Entidad")
    aplicaciones = db.relationship("PagoIncapacidad", back_populates="pago", cascade="all, delete-orphan")
    conciliacion = db.relationship("Conciliacion", back_populates="pagos")

    @property
    def incapacidades(self):
        return [a.incapacidad for a in self.aplicaciones]

    @property
    def conciliado(self):
        return self.conciliacion is not None and self.conciliacion.cerrada


class Conciliacion(db.Model):
    __tablename__ = "conciliacion"

    id = db.Column(db.Integer, primary_key=True)
    periodo = db.Column(db.String(7), nullable=False)  # AAAA-MM
    fecha = db.Column(db.Date, nullable=False, default=date.today)
    totalExtracto = db.Column(db.Integer, nullable=False, default=0)
    totalRegistrado = db.Column(db.Integer, nullable=False, default=0)
    diferencia = db.Column(db.Integer, nullable=False, default=0)
    cerrada = db.Column(db.Boolean, default=False, nullable=False)
    conDiferencias = db.Column(db.Boolean, default=False, nullable=False)
    revisada = db.Column(db.Boolean, default=False, nullable=False)
    observacionContabilidad = db.Column(db.Text)
    detalle = db.Column(db.Text, default="[]")

    # Conciliacion 0..1 ◇— 1..* Pago (agregación).
    pagos = db.relationship("Pago", back_populates="conciliacion")

    def agregarPago(self, pago):
        if pago not in self.pagos:
            self.pagos.append(pago)

    def calcularDiferencia(self):
        self.totalRegistrado = sum(p.valor for p in self.pagos)
        self.diferencia = self.totalExtracto - self.totalRegistrado
        return self.diferencia

    def marcarConDiferencias(self):
        self.conDiferencias = True
        self.cerrada = False

    def cerrar(self):
        self.cerrada = True
        self.conDiferencias = False

    def lineas(self):
        return json.loads(self.detalle or "[]")

    @property
    def estadoTexto(self):
        if self.cerrada:
            return "Cerrada"
        if self.conDiferencias:
            return "Revisada por Contabilidad" if self.revisada else "Con diferencias"
        return "Abierta"
