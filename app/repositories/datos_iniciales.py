"""Scripts de base de datos: datos iniciales del procedimiento y datos de demostración.

Los parámetros (entidades, plazos, requisitos y reglas) salen del procedimiento
INCAPACIDADES de Gestión Humana (numerales 5.1.2, 5.2.1 y 5.5.2). Los NIT de las
entidades son de ejemplo: actualícelos en Administración › Parámetros.
"""
import io
from datetime import date, timedelta

from app.extensions import db
from app.models import (ARL, EPS, Colaborador, PlazoTranscripcion, ReglaReconocimiento,
                        RequisitoDocumental, Rol, Usuario)

ROLES = {
    "COORDINADOR": ("Coordinador de Administración de Personal",
                    "admin,incapacidades,transcripcion,pagos,cobro,conciliar,revisar_conciliacion,"
                    "alertas,reportes,analitica"),
    "AUXILIAR": ("Auxiliar de Administración de Personal",
                 "incapacidades,transcripcion,pagos,conciliar,alertas,reportes"),
    "CARTERA_JURIDICA": ("Cartera / Jurídica", "cobro,reportes"),
    "CONTABILIDAD": ("Contabilidad", "revisar_conciliacion,reportes,alertas"),
    "COLABORADOR": ("Colaborador", "mis_incapacidades"),
}

# Entidades y plazos de transcripción (tabla 5.2.1).
ENTIDADES = [
    # (clase, nombre, nit, canal, [(tipo, valor, unidad, referencia)])
    (EPS, "Salud Total", "800130907-4", "PORTAL_WEB",
     [("GENERAL", 12, "MESES", "INICIO"), ("ACCIDENTE_TRANSITO", 15, "DIAS", "INICIO")]),
    (EPS, "Nueva EPS", "900156264-2", "PORTAL_WEB", [("GENERAL", 12, "MESES", "INICIO")]),
    (EPS, "SOS", "805001157-2", "CORREO", [("GENERAL", 12, "MESES", "INICIO")]),
    (EPS, "Sanitas", "800251440-6", "CORREO", [("GENERAL", 3, "ANIOS", "INICIO")]),
    (EPS, "SURA EPS", "800088702-2", "PORTAL_WEB", [("GENERAL", 150, "DIAS", "INICIO")]),
    (EPS, "Asmet Salud", "901066396-5", "PORTAL_WEB", [("GENERAL", 12, "MESES", "INICIO")]),
    (EPS, "Famisanar", "830003564-7", "CORREO", [("GENERAL", 12, "MESES", "INICIO")]),
    (ARL, "ARL SURA", "800256161-9", "PORTAL_WEB", [("GENERAL", 12, "MESES", "INICIO")]),
]

# Requisitos documentales por tipo de evento (numeral 5.1.2).
REQUISITOS = {
    "ENFERMEDAD_GENERAL": ["CERTIFICADO", "EPICRISIS"],
    "ACCIDENTE_TRANSITO": ["CERTIFICADO", "EPICRISIS", "FURIPS"],
    "ACCIDENTE_LABORAL": ["CERTIFICADO", "EPICRISIS"],
    "LICENCIA_MATERNIDAD": ["CERTIFICADO", "EPICRISIS", "NACIDO_VIVO", "REGISTRO_CIVIL", "DOC_IDENTIDAD"],
    "LICENCIA_PATERNIDAD": ["EPICRISIS", "NACIDO_VIVO", "REGISTRO_CIVIL", "DOC_IDENTIDAD"],
}

# Tramos de reconocimiento económico (numeral 5.5.2).
REGLAS = [
    ("COMUN", 1, 2, 100, "EMPRESA"),
    ("COMUN", 3, 90, 67, "ENTIDAD"),
    ("COMUN", 91, 180, 50, "ENTIDAD"),
    ("COMUN", 181, None, 50, "FONDO"),
    ("LABORAL", 1, None, 100, "ENTIDAD"),
    ("LICENCIA", 1, None, 100, "ENTIDAD"),
]

CLAVE_DEMO = "Sgi2026*"


def cargarDatosIniciales(demo=True):
    roles = {}
    for nombre, (descripcion, permisos) in ROLES.items():
        roles[nombre] = Rol(nombre=nombre, descripcion=descripcion, permisos=permisos)
        db.session.add(roles[nombre])

    entidades = {}
    for clase, nombre, nit, canal, plazos in ENTIDADES:
        entidad = clase(nombre=nombre, nit=nit, canalTranscripcion=canal)
        for tipo, valor, unidad, referencia in plazos:
            entidad.plazos.append(PlazoTranscripcion(tipoIncapacidad=tipo, valor=valor, unidad=unidad,
                                                     fechaReferencia=referencia))
        if clase is EPS:  # licencia de paternidad: 30 días desde el nacimiento, todas las EPS
            entidad.plazos.append(PlazoTranscripcion(tipoIncapacidad="LICENCIA_PATERNIDAD", valor=30,
                                                     unidad="DIAS", fechaReferencia="NACIMIENTO"))
        entidades[nombre] = entidad
        db.session.add(entidad)

    for tipoEvento, documentos in REQUISITOS.items():
        for documento in documentos:
            db.session.add(RequisitoDocumental(tipoEvento=tipoEvento, documento=documento, obligatorio=True))
    for tipo, desde, hasta, porcentaje, pagador in REGLAS:
        db.session.add(ReglaReconocimiento(tipoIncapacidad=tipo, diaDesde=desde, diaHasta=hasta,
                                           porcentaje=porcentaje, pagador=pagador))

    # Usuario administrador inicial (cambie la contraseña al primer ingreso).
    _crearUsuario("coordinador", "coordinacion.personal@empresa.com", roles["COORDINADOR"])
    db.session.commit()
    if demo:
        cargarDemostracion(roles, entidades)


def _crearUsuario(nombre, correo, rol, colaborador=None):
    usuario = Usuario(nombreUsuario=nombre, correo=correo, rol=rol)
    usuario.definirContrasena(CLAVE_DEMO)
    db.session.add(usuario)
    if colaborador:
        colaborador.usuario = usuario
    return usuario


def pdfDePrueba(titulo, lineas):
    """Genera un PDF pequeño que simula un soporte escaneado."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    salida = io.BytesIO()
    hoja = canvas.Canvas(salida, pagesize=letter)
    hoja.setFont("Helvetica-Bold", 15)
    hoja.drawString(72, 720, titulo)
    hoja.setFont("Helvetica", 11)
    for i, linea in enumerate(lineas):
        hoja.drawString(72, 690 - i * 18, linea)
    hoja.setFont("Helvetica-Oblique", 9)
    hoja.drawString(72, 72, "Documento de prueba.")
    hoja.save()
    return salida.getvalue()


def cargarDemostracion(roles, entidades):
    """Crea colaboradores, usuarios e incapacidades en distintos estados usando los servicios."""
    from app.models.enums import TIPOS_DOCUMENTO
    from app.services.alerta_service import AlertaService
    from app.services.cobro_service import CobroService
    from app.services.conciliacion_service import ConciliacionService
    from app.services.incapacidad_service import IncapacidadService
    from app.services.pago_service import PagoService
    from app.services.transcripcion_service import TranscripcionService

    E = entidades
    personas = [
        ("1094887123", "Carlos Andrés Restrepo", "Analista de nómina", 3000000, "Salud Total"),
        ("1053770456", "Laura Marcela Giraldo", "Asesora comercial", 2200000, "Nueva EPS"),
        ("1088245789", "Andrés Felipe Ospina", "Operario de bodega", 1750000, "Sanitas"),
        ("1094912321", "María Camila Arango", "Contadora", 4500000, "SURA EPS"),
        ("75082654", "Jorge Iván Castaño", "Conductor", 2000000, "Nueva EPS"),
        ("1053801987", "Sofía Valencia Toro", "Recepcionista", 1600000, "SOS"),
        ("1088301456", "Pedro Pablo Henao", "Auxiliar contable", 2400000, "Salud Total"),
        ("30405678", "Diana Patricia Quintero", "Coordinadora de ventas", 3800000, "Sanitas"),
        ("1094765432", "Luis Fernando Gómez", "Técnico de mantenimiento", 2600000, "Asmet Salud"),
        ("1053845612", "Valentina Ríos Mejía", "Diseñadora gráfica", 2900000, "Famisanar"),
        ("1088456123", "Julián David Zuluaga", "Vendedor externo", 1900000, "Sanitas"),
    ]
    col = {}
    for documento, nombres, cargo, ibc, eps in personas:
        usuarioCorreo = nombres.split()[0].lower() + "." + nombres.split()[-2].lower()
        usuarioCorreo = (usuarioCorreo.replace("á", "a").replace("é", "e").replace("í", "i")
                         .replace("ó", "o").replace("ú", "u"))
        c = Colaborador(documento=documento, nombres=nombres, cargo=cargo, ibc=ibc,
                        correo=f"{usuarioCorreo}@empresa.com", eps=E[eps], arl=E["ARL SURA"])
        db.session.add(c)
        col[nombres.split()[0]] = c

    auxiliar = _crearUsuario("auxiliar", "auxiliar.personal@empresa.com", roles["AUXILIAR"])
    _crearUsuario("contabilidad", "contabilidad@empresa.com", roles["CONTABILIDAD"])
    _crearUsuario("cartera", "cartera.juridica@empresa.com", roles["CARTERA_JURIDICA"])
    _crearUsuario("colaborador", col["Carlos"].correo, roles["COLABORADOR"], col["Carlos"])
    db.session.commit()

    hoy = date.today()

    def d(n):
        return hoy - timedelta(days=n)

    def soportes(colaborador, *tipos):
        return [(t, f"{t.lower()}_{colaborador.documento}.pdf",
                 pdfDePrueba(TIPOS_DOCUMENTO[t], [f"Paciente: {colaborador.nombres}",
                                                   f"Documento: {colaborador.documento}"]))
                for t in tipos]

    servicioInc, servicioTr = IncapacidadService(), TranscripcionService()
    servicioPago, servicioCobro = PagoService(), CobroService()

    def registrar(clave, tipoEvento, inicio, fin, diagnostico, entrega, tipos, **extra):
        c = col[clave]
        datos = {"colaborador_id": c.id, "tipoEvento": tipoEvento, "fechaInicio": inicio, "fechaFin": fin,
                 "diagnostico": diagnostico, "fechaEntrega": entrega, **extra}
        incapacidad, _ = servicioInc.registrarIncapacidad(datos, soportes(c, *tipos), auxiliar)
        return incapacidad

    def transcribir(inc, fecha, radicado, canal="PORTAL_WEB"):
        servicioTr.registrarTranscripcion(inc, {"radicado": radicado, "fecha": fecha, "canal": canal},
                                          (f"radicado_{radicado}.pdf",
                                           pdfDePrueba("Evidencia de radicación", [f"Radicado {radicado}"])),
                                          auxiliar)

    # 1. Verificada, lista para transcribir.
    registrar("Carlos", "ENFERMEDAD_GENERAL", d(3), d(2), "J06.9 Infección respiratoria aguda", d(2),
              ["CERTIFICADO"])
    # 2. Documentación incompleta con el plazo vencido (genera el segundo llamado).
    registrar("Laura", "ENFERMEDAD_GENERAL", d(12), d(3), "M54.5 Lumbago", d(11), ["CERTIFICADO"])
    # 3. Accidente laboral transcrito, esperando respuesta de la ARL.
    andres = registrar("Andrés", "ACCIDENTE_LABORAL", d(25), d(11), "S62.6 Fractura de dedo de la mano",
                       d(24), ["CERTIFICADO", "EPICRISIS"], numeroFURAT="FURAT-2026-0381")
    transcribir(andres, d(20), "ARL-58412")
    # 4. Licencia de maternidad aceptada, pago aún en plazo.
    maria = registrar("María", "LICENCIA_MATERNIDAD", d(60), None, "Z39.0 Atención posparto", d(59),
                      ["CERTIFICADO", "EPICRISIS", "NACIDO_VIVO", "REGISTRO_CIVIL", "DOC_IDENTIDAD"],
                      fechaNacimiento=d(60))
    transcribir(maria, d(55), "SURA-77120")
    servicioPago.registrarAceptacion(maria, 60, d(40), auxiliar)
    # 5. Cobrada con el pago vencido (genera alerta de pago atrasado).
    jorge = registrar("Jorge", "ENFERMEDAD_GENERAL", d(100), d(71), "K35.8 Apendicitis aguda", d(99),
                      ["CERTIFICADO", "EPICRISIS"])
    transcribir(jorge, d(95), "NEPS-339201")
    servicioPago.registrarAceptacion(jorge, 30, d(85), auxiliar)
    # 6. Rechazada por la entidad, pendiente de subsanar.
    sofia = registrar("Sofía", "ENFERMEDAD_GENERAL", d(30), d(26), "A09.0 Gastroenteritis", d(29),
                      ["CERTIFICADO", "EPICRISIS"])
    transcribir(sofia, d(27), "SOS-1185", "CORREO")
    servicioTr.registrarRechazo(sofia, "El certificado está ilegible; se requiere una copia legible.", d(20),
                                auxiliar)
    # 7 y 8. Pagadas este mes, listas para conciliar.
    diaPago = hoy - timedelta(days=min(5, hoy.day - 1))
    pedro = registrar("Pedro", "ENFERMEDAD_GENERAL", d(70), d(63), "J18.9 Neumonía", d(69),
                      ["CERTIFICADO", "EPICRISIS"])
    transcribir(pedro, d(66), "ST-902114")
    servicioPago.registrarAceptacion(pedro, 30, d(50), auxiliar)
    servicioPago.registrarPago(pedro.entidad, diaPago, pedro.valorEntidad(), "TRX-ST-1001",
                               [(pedro, pedro.valorEntidad())], auxiliar)
    valentina = registrar("Valentina", "ENFERMEDAD_GENERAL", d(80), d(77), "H10.3 Conjuntivitis aguda", d(79),
                          ["CERTIFICADO", "EPICRISIS"])
    transcribir(valentina, d(75), "FAM-44021", "CORREO")
    servicioPago.registrarAceptacion(valentina, 30, d(60), auxiliar)
    servicioPago.registrarPago(valentina.entidad, diaPago, valentina.valorEntidad(), "TRX-FA-2210",
                               [(valentina, valentina.valorEntidad())], auxiliar)
    # 9. Pagada y conciliada: expediente cerrado e información médica destruida.
    diana = registrar("Diana", "ENFERMEDAD_GENERAL", d(150), d(131), "F43.2 Trastorno de adaptación", d(149),
                      ["CERTIFICADO", "EPICRISIS", "HISTORIA_CLINICA"])
    transcribir(diana, d(140), "SAN-60331", "CORREO")
    servicioPago.registrarAceptacion(diana, 30, d(120), auxiliar)
    servicioPago.registrarPago(diana.entidad, d(85), diana.valorEntidad(), "TRX-SA-0870",
                               [(diana, diana.valorEntidad())], auxiliar)
    ConciliacionService().conciliar(d(85).strftime("%Y-%m"), [
        {"fecha": d(85).isoformat(), "referencia": "TRX-SA-0870", "valor": diana.valorEntidad()}], auxiliar)
    # 10. Gestión de cobro con 200 días y los dos requerimientos: lista para pasar a Cartera.
    julian1 = registrar("Julián", "ENFERMEDAD_GENERAL", d(320), d(309), "S93.4 Esguince de tobillo", d(319),
                        ["CERTIFICADO", "EPICRISIS"])
    transcribir(julian1, d(305), "SAN-51022", "CORREO")
    servicioPago.registrarAceptacion(julian1, 30, d(290), auxiliar)
    julian2 = registrar("Julián", "ENFERMEDAD_GENERAL", d(280), d(275), "J20.9 Bronquitis aguda", d(279),
                        ["CERTIFICADO", "EPICRISIS"])
    transcribir(julian2, d(270), "SAN-52870", "CORREO")
    servicioPago.registrarAceptacion(julian2, 30, d(262), auxiliar)
    coordinador = db.session.scalar(db.select(Usuario).where(Usuario.nombreUsuario == "coordinador"))
    gestion = servicioCobro.iniciarCobro([julian1, julian2], coordinador)
    gestion.fechaInicio = d(200)
    servicioCobro.registrarRequerimiento(gestion, coordinador)
    servicioCobro.registrarRequerimiento(gestion, coordinador)
    # 11. Prórroga que llega a 120 días acumulados (alerta del concepto de rehabilitación).
    luis1 = registrar("Luis", "ENFERMEDAD_GENERAL", d(130), d(41), "M51.1 Hernia discal lumbar", d(129),
                      ["CERTIFICADO", "EPICRISIS"])
    transcribir(luis1, d(120), "ASM-20817")
    servicioPago.registrarAceptacion(luis1, 60, d(100), auxiliar)
    servicioPago.registrarPago(luis1.entidad, d(30), luis1.valorEntidad(), "TRX-AS-3301",
                               [(luis1, luis1.valorEntidad())], auxiliar)
    registrar("Luis", "ENFERMEDAD_GENERAL", d(40), d(6), "M51.1 Hernia discal lumbar", d(39),
              ["CERTIFICADO", "EPICRISIS"], prorroga_de_id=luis1.id)
    # 12. Verificada con el plazo de SURA EPS (150 días) a punto de vencer.
    registrar("María", "ENFERMEDAD_GENERAL", d(140), d(136), "J01.9 Sinusitis aguda", d(139),
              ["CERTIFICADO", "EPICRISIS"])

    db.session.commit()
    AlertaService().generarAlertas()
