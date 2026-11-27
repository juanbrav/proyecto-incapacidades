"""NotificacionService: envía los correos del sistema.

Si hay un servidor SMTP configurado (SGI_MAIL_SERVER), envía el correo de verdad.
Siempre guarda una copia en instance/correos_enviados.log, que se puede ver en
la opción «Correos enviados» del sistema.
"""
import json
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

from flask import current_app

from app.extensions import db
from app.models import Rol, Usuario
from app.models.enums import TIPOS_DOCUMENTO


class NotificacionService:

    def _bitacora(self):
        return Path(current_app.instance_path) / "correos_enviados.log"

    def enviarCorreo(self, destinatario, asunto, cuerpo):
        if not destinatario:
            return False
        registro = {"fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), "para": destinatario,
                    "asunto": asunto, "cuerpo": cuerpo, "enviado": False}
        servidor = current_app.config.get("MAIL_SERVER")
        if servidor:
            try:
                mensaje = EmailMessage()
                mensaje["From"] = current_app.config["MAIL_REMITENTE"]
                mensaje["To"] = destinatario
                mensaje["Subject"] = f"[SGI] {asunto}"
                mensaje.set_content(cuerpo)
                with smtplib.SMTP(servidor, current_app.config["MAIL_PORT"], timeout=10) as smtp:
                    smtp.starttls()
                    if current_app.config.get("MAIL_USERNAME"):
                        smtp.login(current_app.config["MAIL_USERNAME"], current_app.config["MAIL_PASSWORD"])
                    smtp.send_message(mensaje)
                registro["enviado"] = True
            except (OSError, smtplib.SMTPException) as error:
                # Si el correo falla, la alerta queda en el panel (riesgo R8).
                registro["error"] = str(error)
                current_app.logger.warning("No se pudo enviar el correo a %s: %s", destinatario, error)
        if not current_app.config.get("TESTING"):
            with self._bitacora().open("a", encoding="utf-8") as archivo:
                archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
        return registro["enviado"]

    def notificarFaltantes(self, incapacidad, faltantes):
        lista = "\n".join(f"  - {TIPOS_DOCUMENTO.get(f, f)}" for f in faltantes)
        cuerpo = (
            f"Hola, {incapacidad.colaborador.nombres}.\n\n"
            f"Para tramitar su incapacidad {incapacidad.consecutivo} "
            f"({incapacidad.tipoEventoTexto}, del {incapacidad.fechaInicio} al {incapacidad.fechaFin}) "
            f"faltan estos documentos:\n{lista}\n\n"
            f"Tiene plazo hasta el {incapacidad.fechaLimiteSoportes} (3 días hábiles) para entregarlos "
            "en Administración de Personal o cargarlos en el SGI.\n\nAdministración de Personal")
        return self.enviarCorreo(incapacidad.colaborador.correo,
                                 f"Documentos pendientes de la incapacidad {incapacidad.consecutivo}", cuerpo)

    def notificarSegundoLlamado(self, incapacidad):
        cuerpo = (
            f"Hola, {incapacidad.colaborador.nombres}.\n\n"
            f"Venció el plazo para entregar los documentos de la incapacidad {incapacidad.consecutivo}. "
            "Este es el segundo llamado: si no los entrega, será citado por la coordinación de "
            "Administración de Personal.\n\nAdministración de Personal")
        return self.enviarCorreo(incapacidad.colaborador.correo,
                                 f"Segundo llamado: incapacidad {incapacidad.consecutivo}", cuerpo)

    def notificarRol(self, nombreRol, asunto, mensaje):
        """Envía el mensaje a todos los usuarios activos de un rol."""
        usuarios = db.session.scalars(
            db.select(Usuario).join(Rol).where(Rol.nombre == nombreRol, Usuario.activo.is_(True))).all()
        for usuario in usuarios:
            self.enviarCorreo(usuario.correo, asunto, mensaje)
        return len(usuarios)

    def correosEnviados(self, limite=60):
        bitacora = self._bitacora()
        if not bitacora.exists():
            return []
        lineas = bitacora.read_text(encoding="utf-8").strip().splitlines()
        correos = []
        for linea in reversed(lineas[-limite:]):
            try:
                correos.append(json.loads(linea))
            except json.JSONDecodeError:
                continue
        return correos
