import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from app.config import ConfigPruebas  # noqa: E402
from app.extensions import db  # noqa: E402


@pytest.fixture()
def app():
    class Config(ConfigPruebas):
        CARPETA_SOPORTES = Path(tempfile.mkdtemp())

    aplicacion = create_app(Config)
    with aplicacion.app_context():
        from app.repositories.datos_iniciales import cargarDatosIniciales
        cargarDatosIniciales(demo=True)
        yield aplicacion
        db.session.remove()


@pytest.fixture()
def cliente(app):
    return app.test_client()


def ingresar(cliente, usuario, clave="Sgi2026*"):
    return cliente.post("/login", data={"usuario": usuario, "clave": clave}, follow_redirects=True)


@pytest.fixture()
def pdf():
    from app.repositories.datos_iniciales import pdfDePrueba
    return pdfDePrueba("Prueba", ["Documento de prueba"])
