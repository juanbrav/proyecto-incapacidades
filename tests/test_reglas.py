"""Pruebas de las reglas del procedimiento en el modelo y los servicios."""
from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import (Colaborador, EstadoIncapacidad, IncapacidadComun, IncapacidadLaboral, Liquidacion,
                        Licencia, TransicionInvalida, Usuario)
from app.models.fechas import sumarDiasHabiles, sumarPlazo
from app.repositories.parametro_repository import ParametroRepository
from app.services import ErrorNegocio
from app.services.incapacidad_service import IncapacidadService

pytestmark = pytest.mark.usefixtures("app")


def test_liquidacion_ejemplo_del_procedimiento():
    """IBC $3.000.000 y 10 días: 2 × $100.000 + 8 × $67.000 = $736.000 (numeral 5.5.2)."""
    reglas = ParametroRepository().obtenerReglas("COMUN")
    liquidacion = Liquidacion(ibc=3_000_000, dias=10, diaInicial=1)
    liquidacion.calcular(reglas)
    assert liquidacion.valorEmpresa == 200_000
    assert liquidacion.valorEntidad == 536_000
    assert liquidacion.total == 736_000


def test_liquidacion_de_prorroga_empieza_en_dia_acumulado():
    reglas = ParametroRepository().obtenerReglas("COMUN")
    liquidacion = Liquidacion(ibc=3_000_000, dias=10, diaInicial=86)  # días 86 a 95
    liquidacion.calcular(reglas)
    assert liquidacion.valorEmpresa == 0
    assert liquidacion.valorEntidad == 5 * 67_000 + 5 * 50_000


def test_dia_181_en_adelante_lo_tramita_el_fondo():
    reglas = ParametroRepository().obtenerReglas("COMUN")
    liquidacion = Liquidacion(ibc=3_000_000, dias=5, diaInicial=179)
    liquidacion.calcular(reglas)
    assert liquidacion.valorEntidad == 2 * 50_000
    assert liquidacion.valorFondo == 3 * 50_000


def test_epicrisis_segun_tipo_de_incapacidad():
    corta = IncapacidadComun(tipoEvento="ENFERMEDAD_GENERAL", dias=2, transcritaPorEPS=False)
    larga = IncapacidadComun(tipoEvento="ENFERMEDAD_GENERAL", dias=3, transcritaPorEPS=False)
    transcrita = IncapacidadComun(tipoEvento="ENFERMEDAD_GENERAL", dias=10, transcritaPorEPS=True)
    transito = IncapacidadComun(tipoEvento="ACCIDENTE_TRANSITO", dias=1, transcritaPorEPS=False)
    laboral = IncapacidadLaboral(tipoEvento="ACCIDENTE_LABORAL", dias=1, transcritaPorEPS=False)
    licencia = Licencia(tipoEvento="LICENCIA_PATERNIDAD", dias=14)
    assert not corta.requiereEpicrisis()
    assert larga.requiereEpicrisis()
    assert not transcrita.requiereEpicrisis()
    assert transito.requiereEpicrisis()
    assert laboral.requiereEpicrisis()
    assert licencia.requiereEpicrisis()


def test_transiciones_de_ST01():
    inc = IncapacidadComun(estado=EstadoIncapacidad.RECIBIDA, historial="")
    inc.cambiarEstado(EstadoIncapacidad.VERIFICADA)
    with pytest.raises(TransicionInvalida):
        inc.cambiarEstado(EstadoIncapacidad.PAGADA)


def test_fechas():
    assert sumarPlazo(date(2026, 1, 31), 1, "MESES") == date(2026, 2, 28)
    assert sumarPlazo(date(2026, 1, 10), 3, "ANIOS") == date(2029, 1, 10)
    assert sumarDiasHabiles(date(2026, 11, 20), 3) == date(2026, 11, 25)  # viernes + 3 hábiles


def test_no_se_cruzan_fechas_del_mismo_colaborador(pdf):
    colaborador = db.session.scalar(db.select(Colaborador).where(Colaborador.nombres.like("Carlos%")))
    auxiliar = db.session.scalar(db.select(Usuario).where(Usuario.nombreUsuario == "auxiliar"))
    existente = colaborador.incapacidades[0]
    datos = {"colaborador_id": colaborador.id, "tipoEvento": "ENFERMEDAD_GENERAL",
             "fechaInicio": existente.fechaInicio, "fechaFin": existente.fechaFin, "diagnostico": "Prueba"}
    with pytest.raises(ErrorNegocio, match="se cruzan"):
        IncapacidadService().registrarIncapacidad(datos, [("CERTIFICADO", "c.pdf", pdf)], auxiliar)


def test_rechaza_archivo_que_no_es_pdf():
    colaborador = db.session.scalar(db.select(Colaborador).where(Colaborador.nombres.like("Pedro%")))
    auxiliar = db.session.scalar(db.select(Usuario).where(Usuario.nombreUsuario == "auxiliar"))
    hoy = date.today()
    datos = {"colaborador_id": colaborador.id, "tipoEvento": "ENFERMEDAD_GENERAL",
             "fechaInicio": hoy, "fechaFin": hoy + timedelta(days=1), "diagnostico": "Prueba"}
    with pytest.raises(ErrorNegocio, match="no es un PDF"):
        IncapacidadService().registrarIncapacidad(datos, [("CERTIFICADO", "c.pdf", b"texto")], auxiliar)
