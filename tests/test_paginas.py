"""Todas las pantallas abren sin errores para cada rol, y cada rol ve solo lo suyo."""
import pytest

from app.extensions import db
from app.models import Conciliacion, GestionCobro, Incapacidad
from tests.conftest import ingresar

PAGINAS = {
    "coordinador": ["/panel", "/incapacidades/", "/incapacidades/nueva", "/pagos", "/cobro", "/conciliacion/",
                    "/alertas", "/correos", "/reportes", "/analitica", "/admin/usuarios", "/admin/usuarios/nuevo",
                    "/admin/colaboradores", "/admin/colaboradores/nuevo", "/admin/parametros"],
    "auxiliar": ["/panel", "/incapacidades/", "/incapacidades/nueva", "/pagos", "/conciliacion/", "/alertas", "/reportes"],
    "cartera": ["/cobro", "/reportes"],
    "contabilidad": ["/panel", "/conciliacion/", "/reportes", "/alertas"],
    "colaborador": ["/incapacidades/"],
}
PROHIBIDAS = {
    "auxiliar": ["/admin/usuarios", "/analitica", "/cobro"],
    "cartera": ["/incapacidades/nueva", "/admin/parametros", "/conciliacion/"],
    "contabilidad": ["/incapacidades/nueva", "/cobro", "/admin/usuarios"],
    "colaborador": ["/incapacidades/nueva", "/pagos", "/reportes", "/alertas"],
}


@pytest.mark.parametrize("usuario", list(PAGINAS))
def test_paginas_por_rol(cliente, usuario):
    ingresar(cliente, usuario)
    for url in PAGINAS[usuario]:
        assert cliente.get(url).status_code == 200, url
    for url in PROHIBIDAS.get(usuario, []):
        assert cliente.get(url).status_code == 403, url


def test_detalles_y_reportes(cliente):
    ingresar(cliente, "coordinador")
    for inc in db.session.scalars(db.select(Incapacidad)):
        assert cliente.get(f"/incapacidades/{inc.id}").status_code == 200, inc.consecutivo
        for soporte in inc.soportes:
            esperado = 302 if soporte.destruido else 200
            assert cliente.get(f"/incapacidades/soportes/{soporte.id}").status_code == esperado
    for gestion in db.session.scalars(db.select(GestionCobro)):
        assert cliente.get(f"/cobro/{gestion.id}").status_code == 200
    for conciliacion in db.session.scalars(db.select(Conciliacion)):
        assert cliente.get(f"/conciliacion/{conciliacion.id}").status_code == 200
    for tipo in ("ausentismo", "cartera", "pagos"):
        for formato in ("pdf", "xlsx"):
            respuesta = cliente.get(f"/reportes/generar?tipo={tipo}&formato={formato}&periodo=2026-11")
            assert respuesta.status_code == 200 and len(respuesta.data) > 1000, (tipo, formato)
    assert cliente.get("/pagos/solicitud-semanal").status_code == 200
    verificada = db.session.scalar(db.select(Incapacidad).where(Incapacidad.estado == "VERIFICADA"))
    assert cliente.get(f"/incapacidades/{verificada.id}/transcripcion").status_code == 200
