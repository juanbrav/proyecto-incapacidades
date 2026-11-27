"""ArchivoService: guarda los soportes cifrados, los lee, los destruye y exporta reportes."""
import io
import uuid
from pathlib import Path

from cryptography.fernet import Fernet
from flask import current_app

from app.models import DocumentoSoporte
from app.models.enums import DOCUMENTOS_MEDICOS
from app.services import ErrorNegocio

# Primeros bytes de cada tipo de archivo permitido, para no confiar solo en la extensión.
FIRMAS = {
    "pdf": [b"%PDF"],
    "png": [b"\x89PNG"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
}


class ArchivoService:

    def _carpeta(self):
        carpeta = Path(current_app.config["CARPETA_SOPORTES"])
        carpeta.mkdir(parents=True, exist_ok=True)
        return carpeta

    def _fernet(self):
        clave = current_app.config.get("CLAVE_SOPORTES")
        if not clave:
            archivoClave = Path(current_app.instance_path) / "clave_soportes.key"
            if not archivoClave.exists():
                archivoClave.write_bytes(Fernet.generate_key())
            clave = archivoClave.read_bytes()
        return Fernet(clave)

    # ----- Soportes -----

    def validar(self, nombre, contenido):
        extension = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""
        if extension not in current_app.config["EXTENSIONES_PERMITIDAS"]:
            raise ErrorNegocio(f"El archivo «{nombre}» debe ser PDF, PNG o JPG.")
        if not contenido:
            raise ErrorNegocio(f"El archivo «{nombre}» está vacío.")
        if not any(contenido.startswith(f) for f in FIRMAS[extension]):
            raise ErrorNegocio(f"El archivo «{nombre}» no es un {extension.upper()} válido.")

    def almacenar(self, nombre, contenido, tipo):
        """Cifra el archivo, lo guarda y devuelve el DocumentoSoporte (aún sin incapacidad)."""
        self.validar(nombre, contenido)
        rutaRelativa = f"{uuid.uuid4().hex}.bin"
        (self._carpeta() / rutaRelativa).write_bytes(self._fernet().encrypt(contenido))
        return DocumentoSoporte(tipo=tipo, nombreArchivo=Path(nombre).name, ruta=rutaRelativa)

    def almacenarCarga(self, archivo, tipo):
        """Recibe un archivo subido desde un formulario (FileStorage)."""
        return self.almacenar(archivo.filename or "archivo", archivo.read(), tipo)

    def leer(self, documento):
        if documento.destruido or not documento.ruta:
            raise ErrorNegocio("Este soporte fue destruido al cerrar el expediente.")
        ruta = self._carpeta() / documento.ruta
        if not ruta.exists():
            raise ErrorNegocio("No se encontró el archivo del soporte.")
        return self._fernet().decrypt(ruta.read_bytes())

    def destruirInformacionMedica(self, incapacidad):
        """Borra la historia clínica y la epicrisis (cierre del expediente, CU-08)."""
        destruidos = 0
        for documento in incapacidad.soportes:
            if documento.tipo in DOCUMENTOS_MEDICOS and not documento.destruido:
                if documento.ruta:
                    (self._carpeta() / documento.ruta).unlink(missing_ok=True)
                documento.destruir()
                destruidos += 1
        if destruidos:
            incapacidad.registrarHistorial(f"Se destruyeron {destruidos} documentos con información médica")
        return destruidos

    # ----- Exportación de reportes -----

    def exportarExcel(self, titulo, columnas, filas):
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        libro = Workbook()
        hoja = libro.active
        hoja.title = titulo[:31]
        hoja.append([titulo])
        hoja["A1"].font = Font(bold=True, size=13)
        hoja.append([])
        hoja.append(columnas)
        for celda in hoja[3]:
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = PatternFill("solid", fgColor="0E6E64")
        for fila in filas:
            hoja.append(list(fila))
        for i, columna in enumerate(columnas, start=1):
            ancho = max([len(str(columna))] + [len(str(f[i - 1])) for f in filas] + [8])
            hoja.column_dimensions[hoja.cell(row=3, column=i).column_letter].width = min(ancho + 2, 50)
        salida = io.BytesIO()
        libro.save(salida)
        salida.seek(0)
        return salida

    def exportarPDF(self, titulo, subtitulo, columnas, filas, totales=None):
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import landscape, letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        salida = io.BytesIO()
        documento = SimpleDocTemplate(salida, pagesize=landscape(letter), leftMargin=1.5 * cm,
                                      rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                                      title=titulo)
        estilos = getSampleStyleSheet()
        contenido = [Paragraph(titulo, estilos["Title"]), Paragraph(subtitulo, estilos["Normal"]),
                     Spacer(1, 0.4 * cm)]
        datos = [columnas] + [[str(c) for c in f] for f in filas]
        if totales:
            datos.append([str(c) for c in totales])
        if len(datos) == 1:
            datos.append(["Sin datos para este periodo."] + [""] * (len(columnas) - 1))
        tabla = Table(datos, repeatRows=1)
        estilo = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0E6E64")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9D3D6")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6F6")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]
        if totales:
            estilo.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
        tabla.setStyle(TableStyle(estilo))
        contenido.append(tabla)
        documento.build(contenido)
        salida.seek(0)
        return salida
