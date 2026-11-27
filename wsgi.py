"""Punto de entrada para el servidor de producción (Render u otro).

Gunicorn carga este archivo: prepara la base de datos si está vacía y expone la aplicación.
"""
from werkzeug.middleware.proxy_fix import ProxyFix

from run import app, prepararBaseDeDatos

prepararBaseDeDatos()

# Render atiende por HTTPS y reenvía las peticiones a la aplicación.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
