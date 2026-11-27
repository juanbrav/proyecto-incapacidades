"""Recorre el procedimiento completo por la interfaz web, como lo haría un usuario."""
import io
from datetime import date, timedelta

from app.extensions import db
from app.models import Colaborador, EstadoIncapacidad, EtapaCobro, GestionCobro, Incapacidad
from tests.conftest import ingresar


def _ultima():
    return db.session.scalar(db.select(Incapacidad).order_by(Incapacidad.id.desc()))


def test_flujo_completo_de_una_incapacidad(cliente, pdf):
    ingresar(cliente, "coordinador")
    colaborador = db.session.scalar(db.select(Colaborador).where(Colaborador.nombres.like("Pedro%")))
    hoy = date.today()

    # CU-03 y CU-04: se registra solo con el certificado; falta la epicrisis
    respuesta = cliente.post("/incapacidades/nueva", data={
        "colaborador_id": colaborador.id, "tipoEvento": "ENFERMEDAD_GENERAL",
        "fechaInicio": (hoy - timedelta(days=12)).isoformat(), "fechaFin": (hoy - timedelta(days=3)).isoformat(),
        "diagnostico": "J45.9 Asma", "fechaEntrega": (hoy - timedelta(days=11)).isoformat(),
        "soporte_tipo": ["CERTIFICADO"], "soporte_archivo": [(io.BytesIO(pdf), "certificado.pdf")],
    }, content_type="multipart/form-data", follow_redirects=True)
    assert "documentos pendientes" in respuesta.get_data(as_text=True)
    inc = _ultima()
    assert inc.estado == EstadoIncapacidad.DOC_INCOMPLETA and inc.dias == 10

    # FA-03: se carga la epicrisis y queda verificada
    cliente.post(f"/incapacidades/{inc.id}/soportes", data={
        "soporte_tipo": ["EPICRISIS"], "soporte_archivo": [(io.BytesIO(pdf), "epicrisis.pdf")],
    }, content_type="multipart/form-data")
    assert inc.estado == EstadoIncapacidad.VERIFICADA

    # CU-05: transcripción y liquidación (IBC 2.400.000, 10 días)
    cliente.post(f"/incapacidades/{inc.id}/transcripcion", data={
        "radicado": "ST-1", "fecha": hoy.isoformat(), "canal": "PORTAL_WEB",
        "evidencia": (io.BytesIO(pdf), "radicado.pdf")}, content_type="multipart/form-data")
    assert inc.estado == EstadoIncapacidad.TRANSCRITA
    assert inc.liquidacion.valorEmpresa == 160_000
    assert inc.liquidacion.valorEntidad == 428_800

    # Rechazo y nueva transcripción
    cliente.post(f"/incapacidades/{inc.id}/rechazo", data={"causal": "Certificado ilegible", "fechaRespuesta": hoy.isoformat()})
    assert inc.estado == EstadoIncapacidad.RECHAZADA
    cliente.post(f"/incapacidades/{inc.id}/transcripcion", data={
        "radicado": "ST-2", "fecha": hoy.isoformat(), "canal": "PORTAL_WEB"}, content_type="multipart/form-data")
    assert inc.estado == EstadoIncapacidad.TRANSCRITA and len(inc.transcripciones) == 2

    # CU-06: aceptación, pago parcial y pago completo
    cliente.post(f"/incapacidades/{inc.id}/aceptacion", data={"tiempoPagoDias": 30, "fechaRespuesta": hoy.isoformat()})
    assert inc.estado == EstadoIncapacidad.COBRADA
    cliente.post(f"/incapacidades/{inc.id}/pago", data={"valor": "200.000", "fecha": hoy.isoformat(), "referencia": "trx-1"})
    assert inc.estado == EstadoIncapacidad.COBRADA and inc.saldoPendiente() == 228_800
    cliente.post(f"/incapacidades/{inc.id}/pago", data={"valor": "228800", "fecha": hoy.isoformat(), "referencia": "TRX-2"})
    assert inc.estado == EstadoIncapacidad.PAGADA

    # CU-08: conciliación con diferencia, luego conciliación correcta y cierre
    extractoMalo = "fecha;referencia;valor\n{0};TRX-1;200000\n{0};TRX-2;228000\n".format(hoy.isoformat())
    respuesta = cliente.post("/conciliacion/", data={"periodo": hoy.strftime("%Y-%m"),
        "extracto": (io.BytesIO(extractoMalo.encode()), "extracto.csv")},
        content_type="multipart/form-data", follow_redirects=True)
    assert "diferencias" in respuesta.get_data(as_text=True)
    assert inc.estado == EstadoIncapacidad.PAGADA

    extracto = cliente.get(f"/conciliacion/extracto-ejemplo?periodo={hoy.strftime('%Y-%m')}").data
    respuesta = cliente.post("/conciliacion/", data={"periodo": hoy.strftime("%Y-%m"),
        "extracto": (io.BytesIO(extracto), "extracto.csv")}, content_type="multipart/form-data", follow_redirects=True)
    assert "sin diferencias" in respuesta.get_data(as_text=True)
    assert inc.estado == EstadoIncapacidad.CERRADA
    epicrisis = next(s for s in inc.soportes if s.tipo == "EPICRISIS")
    certificado = next(s for s in inc.soportes if s.tipo == "CERTIFICADO")
    assert epicrisis.destruido and not certificado.destruido


def test_cobro_persuasivo_cartera_juridico(cliente):
    ingresar(cliente, "coordinador")
    gestion = db.session.scalar(db.select(GestionCobro))
    assert gestion.etapa == EtapaCobro.PERSUASIVO and gestion.requerimientos == 2
    cliente.post(f"/cobro/{gestion.id}/avanzar")
    assert gestion.etapa == EtapaCobro.CARTERA
    respuesta = cliente.post(f"/cobro/{gestion.id}/baja", data={"motivo": "No procede"}, follow_redirects=True)
    assert "Solo se puede dar de baja desde la etapa Jurídico" in respuesta.get_data(as_text=True)
    cliente.post(f"/cobro/{gestion.id}/avanzar", data={"motivo": "La EPS se niega a pagar"})
    assert gestion.etapa == EtapaCobro.JURIDICO
    cliente.post(f"/cobro/{gestion.id}/baja", data={"motivo": "Decisión de Jurídica: no recuperable"})
    assert gestion.etapa == EtapaCobro.DADA_DE_BAJA
    assert all(i.estado == EstadoIncapacidad.DADA_DE_BAJA for i in gestion.incapacidades)


def test_bloqueo_tras_cinco_intentos(cliente):
    for _ in range(5):
        ingresar(cliente, "auxiliar", "mala")
    respuesta = ingresar(cliente, "auxiliar")
    assert "bloqueada" in respuesta.get_data(as_text=True)


def test_colaborador_solo_ve_lo_suyo(cliente):
    ingresar(cliente, "colaborador")
    ajena = db.session.scalar(db.select(Incapacidad).join(Colaborador).where(Colaborador.nombres.like("Laura%")))
    assert cliente.get(f"/incapacidades/{ajena.id}").status_code == 404
    assert cliente.get("/admin/usuarios").status_code == 403
    assert "Mis incapacidades" in cliente.get("/incapacidades/").get_data(as_text=True)
