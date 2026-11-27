"""Clase Colaborador (CL-01)."""
from app.extensions import db
from app.models.enums import EstadoIncapacidad


class Colaborador(db.Model):
    __tablename__ = "colaborador"

    id = db.Column(db.Integer, primary_key=True)
    documento = db.Column(db.String(20), unique=True, nullable=False)
    nombres = db.Column(db.String(120), nullable=False)
    cargo = db.Column(db.String(80))
    ibc = db.Column(db.Integer, nullable=False)  # Ingreso base de cotización, en pesos
    correo = db.Column(db.String(120))
    eps_id = db.Column(db.Integer, db.ForeignKey("entidad.id"))
    arl_id = db.Column(db.Integer, db.ForeignKey("entidad.id"))
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuario.id"), unique=True)

    # Colaborador 0..* --> 1..* Entidad (afiliado a su EPS y a su ARL).
    eps = db.relationship("Entidad", foreign_keys=[eps_id])
    arl = db.relationship("Entidad", foreign_keys=[arl_id])
    usuario = db.relationship("Usuario", back_populates="colaborador")
    # Colaborador 1 -- 0..* Incapacidad.
    incapacidades = db.relationship("Incapacidad", back_populates="colaborador",
                                    order_by="Incapacidad.fechaInicio.desc()")

    def incapacidadesActivas(self):
        terminadas = {EstadoIncapacidad.CERRADA, EstadoIncapacidad.DADA_DE_BAJA}
        return [i for i in self.incapacidades if i.estado not in terminadas]

    def __repr__(self):
        return f"<Colaborador {self.documento} {self.nombres}>"
