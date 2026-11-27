"""ConciliacionService: concilia los pagos y cierra los expedientes (CU-08, SD-04)."""
import csv
import io
import json
import re
from datetime import date, datetime

from app.extensions import db
from app.models import Alerta, Conciliacion, EstadoIncapacidad
from app.repositories.incapacidad_repository import IncapacidadRepository
from app.services import ErrorNegocio
from app.services.archivo_service import ArchivoService
from app.services.notificacion_service import NotificacionService

PATRON_PERIODO = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class ConciliacionService:

    def __init__(self):
        self.repositorio = IncapacidadRepository()
        self.archivos = ArchivoService()
        self.notificaciones = NotificacionService()

    # ----- Lectura del extracto -----

    def leerExtracto(self, nombre, contenido):
        """Lee un extracto CSV o Excel con las columnas fecha, referencia y valor."""
        nombre = (nombre or "").lower()
        if nombre.endswith(".xlsx"):
            filas = self._filasExcel(contenido)
        elif nombre.endswith(".csv"):
            filas = self._filasCsv(contenido)
        else:
            raise ErrorNegocio("El extracto debe ser un archivo .csv o .xlsx.")
        lineas = []
        for numero, fila in enumerate(filas, start=2):
            if not any(str(c).strip() for c in fila if c is not None):
                continue
            if len(fila) < 3:
                raise ErrorNegocio(f"La fila {numero} del extracto no tiene fecha, referencia y valor.")
            fecha, referencia, valor = fila[0], fila[1], fila[2]
            lineas.append({"fecha": self._fecha(fecha, numero),
                           "referencia": str(referencia).strip().upper(),
                           "valor": self._valor(valor, numero)})
        if not lineas:
            raise ErrorNegocio("El extracto no tiene movimientos.")
        return lineas

    def _filasCsv(self, contenido):
        texto = contenido.decode("utf-8-sig", errors="replace")
        separador = ";" if texto.count(";") > texto.count(",") else ","
        filas = list(csv.reader(io.StringIO(texto), delimiter=separador))
        return filas[1:]

    def _filasExcel(self, contenido):
        from openpyxl import load_workbook
        hoja = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True).active
        return [list(f) for f in hoja.iter_rows(min_row=2, values_only=True)]

    def _fecha(self, valor, numero):
        if isinstance(valor, datetime):
            return valor.date().isoformat()
        if isinstance(valor, date):
            return valor.isoformat()
        texto = str(valor).strip()
        for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(texto, formato).date().isoformat()
            except ValueError:
                continue
        raise ErrorNegocio(f"La fecha de la fila {numero} no es válida: «{texto}». Use AAAA-MM-DD.")

    def _valor(self, valor, numero):
        if isinstance(valor, (int, float)):
            return int(round(valor))
        digitos = re.sub(r"[^\d-]", "", str(valor).split(",")[0])
        if not digitos or digitos == "-":
            raise ErrorNegocio(f"El valor de la fila {numero} no es válido.")
        return int(digitos)

    # ----- Conciliación -----

    def conciliar(self, periodo, lineas, usuario):
        if not PATRON_PERIODO.match(periodo or ""):
            raise ErrorNegocio("Indique el periodo en formato AAAA-MM.")
        conciliacion = Conciliacion(periodo=periodo, fecha=date.today())
        db.session.add(conciliacion)
        detalle = []
        referenciasExtracto = set()
        for linea in lineas:
            referenciasExtracto.add(linea["referencia"])
            pago = self.repositorio.pagoPorReferencia(linea["referencia"])
            if pago is None:
                estado = "NO_IDENTIFICADO"
            elif pago.conciliado:
                estado = "YA_CONCILIADO"
            else:
                conciliacion.agregarPago(pago)
                estado = "OK" if pago.valor == linea["valor"] else "VALOR_DIFERENTE"
            detalle.append({**linea, "estado": estado,
                            "valorRegistrado": pago.valor if pago else None,
                            "incapacidades": [i.consecutivo for i in pago.incapacidades] if pago else []})

        for pago in self.repositorio.pagosDelPeriodo(periodo):
            if pago.referencia not in referenciasExtracto and not pago.conciliado:
                detalle.append({"fecha": pago.fecha.isoformat(), "referencia": pago.referencia,
                                "valor": 0, "valorRegistrado": pago.valor, "estado": "NO_EN_EXTRACTO",
                                "incapacidades": [i.consecutivo for i in pago.incapacidades]})

        conciliacion.totalExtracto = sum(linea["valor"] for linea in lineas)
        conciliacion.calcularDiferencia()
        conciliacion.detalle = json.dumps(detalle, ensure_ascii=False)
        db.session.add(conciliacion)

        hayDiferencias = conciliacion.diferencia != 0 or any(d["estado"] != "OK" for d in detalle)
        if hayDiferencias:
            conciliacion.marcarConDiferencias()
            db.session.flush()
            mensaje = (f"La conciliación del periodo {periodo} tiene diferencias por "
                       f"${abs(conciliacion.diferencia):,}".replace(",", ".") + ". Revise el detalle.")
            alerta = Alerta(tipo="CONCILIACION_CON_DIFERENCIAS", destinatarioRol="CONTABILIDAD", mensaje=mensaje)
            db.session.add(alerta)
            alerta.notificar(self.notificaciones)
        else:
            conciliacion.cerrar()
            self._cerrarExpedientes(conciliacion)
        self.repositorio.confirmar()
        return conciliacion

    def _cerrarExpedientes(self, conciliacion):
        """Cierra las incapacidades pagadas y destruye su información médica."""
        cerradas = 0
        for pago in conciliacion.pagos:
            for incapacidad in pago.incapacidades:
                if incapacidad.estado != EstadoIncapacidad.PAGADA:
                    continue
                if all(a.pago.conciliado for a in incapacidad.aplicacionesPago):
                    incapacidad.cambiarEstado(EstadoIncapacidad.CERRADA)
                    self.archivos.destruirInformacionMedica(incapacidad)
                    cerradas += 1
        return cerradas

    def revisar(self, conciliacion, observacion, usuario):
        """Contabilidad revisa las diferencias (FA-01 de CU-08)."""
        if not conciliacion.conDiferencias:
            raise ErrorNegocio("Esta conciliación no tiene diferencias por revisar.")
        observacion = (observacion or "").strip()
        if len(observacion) < 5:
            raise ErrorNegocio("Escriba la observación de Contabilidad.")
        conciliacion.revisada = True
        conciliacion.observacionContabilidad = f"{usuario.nombreUsuario}: {observacion}"
        for alerta in self.repositorio.alertas(roles=["CONTABILIDAD"]):
            if alerta.tipo == "CONCILIACION_CON_DIFERENCIAS" and conciliacion.periodo in alerta.mensaje:
                alerta.atender()
        self.repositorio.confirmar()

    def extractoEjemplo(self, periodo):
        """CSV con los pagos registrados del periodo, para probar la conciliación."""
        if not PATRON_PERIODO.match(periodo or ""):
            raise ErrorNegocio("Indique el periodo en formato AAAA-MM.")
        salida = io.StringIO()
        escritor = csv.writer(salida, delimiter=";")
        escritor.writerow(["fecha", "referencia", "valor"])
        for pago in self.repositorio.pagosDelPeriodo(periodo):
            if not pago.conciliado:
                escritor.writerow([pago.fecha.isoformat(), pago.referencia, pago.valor])
        return salida.getvalue().encode("utf-8-sig")
