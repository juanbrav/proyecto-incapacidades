"""Clases Usuario y Rol (CL-01)."""
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db

# Permisos que puede tener un rol.
PERMISOS = {
    "admin": "Administrar usuarios y parámetros",
    "incapacidades": "Registrar y verificar incapacidades",
    "transcripcion": "Registrar transcripciones",
    "pagos": "Registrar aceptaciones y pagos",
    "cobro": "Gestionar cobro",
    "conciliar": "Conciliar pagos",
    "revisar_conciliacion": "Revisar diferencias de conciliación",
    "alertas": "Ver y atender alertas",
    "reportes": "Consultar y generar reportes",
    "analitica": "Ver analítica",
    "mis_incapacidades": "Consultar sus propias incapacidades",
}


class Rol(db.Model):
    __tablename__ = "rol"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(40), unique=True, nullable=False)
    descripcion = db.Column(db.String(120))
    permisos = db.Column(db.Text, default="")  # lista separada por comas

    def listaPermisos(self):
        return [p for p in (self.permisos or "").split(",") if p]

    def __repr__(self):
        return f"<Rol {self.nombre}>"


class Usuario(UserMixin, db.Model):
    __tablename__ = "usuario"

    id = db.Column(db.Integer, primary_key=True)
    nombreUsuario = db.Column(db.String(40), unique=True, nullable=False)
    correo = db.Column(db.String(120), unique=True, nullable=False)
    contrasenaHash = db.Column(db.String(255), nullable=False)
    activo = db.Column(db.Boolean, default=True, nullable=False)
    intentosFallidos = db.Column(db.Integer, default=0, nullable=False)
    rol_id = db.Column(db.Integer, db.ForeignKey("rol.id"), nullable=False)

    # Asociación dirigida Usuario 0..* -> 1 Rol.
    rol = db.relationship("Rol")
    # Colaborador 1 -- 0..1 Usuario.
    colaborador = db.relationship("Colaborador", back_populates="usuario", uselist=False)

    def definirContrasena(self, clave):
        self.contrasenaHash = generate_password_hash(clave)

    def autenticar(self, clave):
        """Verifica la contraseña contra el hash almacenado."""
        return check_password_hash(self.contrasenaHash, clave)

    def tienePermiso(self, permiso):
        return permiso in self.rol.listaPermisos()

    @property
    def bloqueado(self):
        from flask import current_app
        return self.intentosFallidos >= current_app.config["INTENTOS_MAXIMOS_LOGIN"]

    # Flask-Login usa is_active para impedir el ingreso de usuarios inactivos.
    @property
    def is_active(self):
        return self.activo

    @property
    def nombreVisible(self):
        return self.colaborador.nombres if self.colaborador else self.nombreUsuario

    def __repr__(self):
        return f"<Usuario {self.nombreUsuario}>"
