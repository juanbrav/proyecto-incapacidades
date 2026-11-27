"""AnaliticaService: reportes de gestión y analítica de apoyo (CU-10).

La analítica es un modelo estadístico sencillo y explicable, pensado como apoyo a
la decisión y no como decisión automática (riesgo R7 de la matriz de riesgos):
  - Probabilidad de rechazo por entidad: tasa histórica de rechazos suavizada
    hacia la tasa general, para que una entidad con pocos casos no dé 0 % o 100 %.
  - Prioridad de cobro por entidad: combina el saldo vencido, los días de mora y
    la probabilidad de rechazo, y se expresa de 0 a 100.
"""
from datetime import date

from app.extensions import db
from app.models import EstadoIncapacidad, Transcripcion
from app.models.enums import TIPOS_EVENTO
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.repositories.parametro_repository import ParametroRepository

PESO_PREVIO = 3  # casos "virtuales" con la tasa general que se suman a cada entidad


class AnaliticaService:

    def __init__(self):
        self.repositorio = IncapacidadRepository()
        self.parametros = ParametroRepository()

    # ----- Analítica -----

    def probabilidadRechazo(self):
        respondidas = db.session.scalars(
            db.select(Transcripcion).where(Transcripcion.aceptada.is_not(None))).all()
        total = len(respondidas)
        rechazos = sum(1 for t in respondidas if t.aceptada is False)
        tasaGeneral = (rechazos + 1) / (total + 2)
        resultado = []
        for entidad in self.parametros.entidades():
            propias = [t for t in respondidas if t.entidad_id == entidad.id]
            n = len(propias)
            r = sum(1 for t in propias if t.aceptada is False)
            probabilidad = (r + PESO_PREVIO * tasaGeneral) / (n + PESO_PREVIO)
            resultado.append({"entidad": entidad, "transcripciones": n, "rechazos": r,
                              "probabilidad": probabilidad})
        return sorted(resultado, key=lambda x: x["probabilidad"], reverse=True), tasaGeneral

    def probabilidadRechazoEntidad(self, entidad):
        filas, tasaGeneral = self.probabilidadRechazo()
        fila = next((f for f in filas if f["entidad"].id == entidad.id), None)
        return fila["probabilidad"] if fila else tasaGeneral

    def prioridadCobro(self, hoy=None):
        hoy = hoy or date.today()
        probabilidades = {f["entidad"].id: f["probabilidad"] for f in self.probabilidadRechazo()[0]}
        porEntidad = {}
        for inc in self.repositorio.porEstado(EstadoIncapacidad.COBRADA):
            if not inc.pagoVencido(hoy):
                continue
            datos = porEntidad.setdefault(inc.entidad, {"saldo": 0, "mora": [], "cantidad": 0})
            datos["saldo"] += inc.saldoPendiente()
            datos["mora"].append((hoy - inc.fechaPagoEsperada).days)
            datos["cantidad"] += 1
        filas = []
        for entidad, datos in porEntidad.items():
            moraPromedio = sum(datos["mora"]) / len(datos["mora"])
            bruto = datos["saldo"] * (1 + moraPromedio / 90) * (1 + probabilidades.get(entidad.id, 0))
            filas.append({"entidad": entidad, "saldo": datos["saldo"], "cantidad": datos["cantidad"],
                          "moraPromedio": round(moraPromedio), "bruto": bruto})
        maximo = max((f["bruto"] for f in filas), default=0) or 1
        for fila in filas:
            fila["puntaje"] = round(100 * fila["bruto"] / maximo)
            fila["nivel"] = "Alta" if fila["puntaje"] >= 67 else "Media" if fila["puntaje"] >= 34 else "Baja"
        return sorted(filas, key=lambda f: f["puntaje"], reverse=True)

    def indicadores(self):
        conteo = self.repositorio.conteoPorEstado()
        cobradas = self.repositorio.porEstado(EstadoIncapacidad.COBRADA)
        return {
            "conteo": conteo,
            "carteraTotal": sum(i.saldoPendiente() for i in cobradas),
            "carteraVencida": sum(i.saldoPendiente() for i in cobradas if i.pagoVencido()),
            "activas": sum(v for k, v in conteo.items()
                           if k not in (EstadoIncapacidad.CERRADA, EstadoIncapacidad.DADA_DE_BAJA)),
        }

    # ----- Reportes (CU-10) -----

    def reporteAusentismo(self, periodo):
        """Días de ausencia del mes por colaborador (informe para SG-SST, actividad 6)."""
        anio, mes = (int(x) for x in periodo.split("-"))
        inicioMes = date(anio, mes, 1)
        finMes = date(anio + (mes == 12), mes % 12 + 1, 1)
        filas = []
        for inc in self.repositorio.listarFiltrado(periodo=periodo):
            if inc.estado == EstadoIncapacidad.DADA_DE_BAJA:
                continue
            desde = max(inc.fechaInicio, inicioMes)
            hasta = min(inc.fechaFin, date.fromordinal(finMes.toordinal() - 1))
            filas.append([inc.consecutivo, inc.colaborador.documento, inc.colaborador.nombres,
                          TIPOS_EVENTO[inc.tipoEvento], inc.diagnostico, desde.isoformat(),
                          hasta.isoformat(), (hasta - desde).days + 1])
        columnas = ["Consecutivo", "Documento", "Colaborador", "Tipo de evento", "Diagnóstico",
                    "Desde", "Hasta", "Días en el mes"]
        total = sum(f[-1] for f in filas)
        return columnas, sorted(filas, key=lambda f: f[2]), ["Total", "", "", "", "", "", "", total]

    def reporteCartera(self):
        """Saldo pendiente de cobro por entidad."""
        filas = []
        hoy = date.today()
        for inc in self.repositorio.porEstado(EstadoIncapacidad.COBRADA):
            mora = (hoy - inc.fechaPagoEsperada).days if inc.pagoVencido() else 0
            etapa = inc.gestionCobro.etapa.etiqueta if inc.gestionCobro and inc.gestionCobro.abierta else "—"
            filas.append([inc.entidad.nombre, inc.consecutivo, inc.colaborador.nombres,
                          inc.fechaPagoEsperada.isoformat() if inc.fechaPagoEsperada else "",
                          mora, etapa, inc.saldoPendiente()])
        columnas = ["Entidad", "Consecutivo", "Colaborador", "Pago esperado", "Días de mora",
                    "Etapa de cobro", "Saldo pendiente"]
        filas.sort(key=lambda f: (f[0], -f[4]))
        return columnas, filas, ["Total", "", "", "", "", "", sum(f[-1] for f in filas)]

    def reportePagos(self, periodo):
        filas = []
        for pago in self.repositorio.pagosDelPeriodo(periodo):
            filas.append([pago.fecha.isoformat(), pago.referencia, pago.entidad.nombre,
                          ", ".join(i.consecutivo for i in pago.incapacidades),
                          "Sí" if pago.conciliado else "No", pago.valor])
        columnas = ["Fecha", "Referencia", "Entidad", "Incapacidades", "Conciliado", "Valor"]
        return columnas, filas, ["Total", "", "", "", "", sum(f[-1] for f in filas)]
