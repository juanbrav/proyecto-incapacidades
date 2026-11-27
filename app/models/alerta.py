"""Clase Alerta (CL-01)."""
from datetime import date

from app.extensions import db

TIPOS_ALERTA = {
    "SOPORTES_VENCIDOS": "Soportes vencidos",
    "TRANSCRIPCION_POR_VENCER": "Transcripción por vencer",
    "TRANSCRIPCION_VENCIDA": "Transcripción vencida",
    "TRANSCRIPCION_EXTEMPORANEA": "Transcripción extemporánea",
    "PAGO_ATRASADO": "Pago atrasado",
    "PRORROGA_120": "120 días acumulados",
    "CUENTA_BLOQUEADA": "Cuenta bloqueada",
    "CONCILIACION_CON_DIFERENCIAS": "Conciliación con diferencias",
}


class Alerta(db.Model):
    __tablename__ = "alerta"

    id = db.Column(db.Integer, primary_key=True)
    incapacidad_id = db.Column(db.Integer, db.ForeignKey("incapacidad.id"))
    tipo = db.Column(db.String(40), nullable=False)
    fecha = db.Column(db.Date, nullable=False, default=date.today)
    mensaje = db.Column(db.String(400), nullable=False)
    destinatarioRol = db.Column(db.String(40), nullable=False, default="AUXILIAR")
    atendida = db.Column(db.Boolean, default=False, nullable=False)
    notificada = db.Column(db.Boolean, default=False, nullable=False)

    incapacidad = db.relationship("Incapacidad", back_populates="alertas")

    def notificar(self, notificacionService):
        """Envía la alerta por correo a los usuarios del rol destinatario."""
        notificacionService.notificarRol(self.destinatarioRol, self.tipoTexto, self.mensaje)
        self.notificada = True

    def atender(self):
        self.atendida = True

    @property
    def tipoTexto(self):
        return TIPOS_ALERTA.get(self.tipo, self.tipo)

    @property
    def urgente(self):
        return self.tipo in {"SOPORTES_VENCIDOS", "TRANSCRIPCION_VENCIDA", "PAGO_ATRASADO",
                             "CUENTA_BLOQUEADA", "CONCILIACION_CON_DIFERENCIAS"}
