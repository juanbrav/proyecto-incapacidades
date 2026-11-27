"""Configuración del SGI.

Los valores se pueden cambiar con variables de entorno sin tocar el código.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


class Config:
    # Clave para firmar las sesiones. En producción se debe definir SGI_SECRET_KEY.
    SECRET_KEY = os.environ.get("SGI_SECRET_KEY", "cambie-esta-clave-en-produccion")

    # Base de datos: SQLite para desarrollo; en producción, PostgreSQL (DEP-01), por ejemplo:
    # SGI_DATABASE_URL=postgresql://usuario:clave@servidor-bd:5432/sgi_db
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "SGI_DATABASE_URL", "sqlite:///" + str(BASE_DIR / "instance" / "sgi.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Carpeta de soportes cifrados (paquete Recursos de PKG-01).
    CARPETA_SOPORTES = Path(os.environ.get("SGI_CARPETA_SOPORTES", BASE_DIR / "storage" / "soportes"))
    # Clave de cifrado de los soportes. Si no se define, se genera una en instance/.
    CLAVE_SOPORTES = os.environ.get("SGI_CLAVE_SOPORTES")

    # Tamaño máximo de cada carga de archivos (10 MB).
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024

    # Protección CSRF de los formularios: el token vale mientras dure la sesión,
    # así un formulario que se deja abierto más de una hora sigue funcionando.
    WTF_CSRF_TIME_LIMIT = None
    EXTENSIONES_PERMITIDAS = {"pdf", "png", "jpg", "jpeg"}

    # Correo (SMTP). Si SGI_MAIL_SERVER no está definido, los correos se guardan
    # en instance/correos_enviados.log y se pueden ver en el sistema.
    MAIL_SERVER = os.environ.get("SGI_MAIL_SERVER")
    MAIL_PORT = int(os.environ.get("SGI_MAIL_PORT", "587"))
    MAIL_USERNAME = os.environ.get("SGI_MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("SGI_MAIL_PASSWORD")
    MAIL_REMITENTE = os.environ.get("SGI_MAIL_REMITENTE", "sgi@empresa.com")

    # Muestra los usuarios de prueba en la pantalla de inicio de sesión.
    MODO_DEMO = os.environ.get("SGI_MODO_DEMO", "1") == "1"

    # Reglas del procedimiento.
    INTENTOS_MAXIMOS_LOGIN = 5
    DIAS_HABILES_SOPORTES = 3
    DIAS_MAXIMOS_ENTREGA = 2
    DIAS_ALERTA_TRANSCRIPCION = 15
    DIAS_ALERTA_PRORROGA = 120
    DIAS_PASO_A_CARTERA = 180


class ConfigPruebas(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    MODO_DEMO = False
