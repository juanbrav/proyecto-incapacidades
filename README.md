# SGI · Sistema de Gestión de Incapacidades

Aplicación web que sistematiza el procedimiento de incapacidades de Gestión Humana: registro y
verificación de documentos, transcripción ante la EPS o ARL, cálculo del valor a reconocer,
aceptación y pago, cobro, conciliación, cierre del expediente, alertas de plazos, reportes y
analítica.

Autores: Cristhian Galvis Ossa y Juan David Cubillos Bravo.

## Cómo ejecutarlo

Necesita **Python 3.10 o superior** ([descargar](https://www.python.org/downloads/); en Windows marque
*Add Python to PATH* al instalar).

**Forma rápida (Windows):** doble clic en `iniciar.bat`. La primera vez crea el entorno virtual e
instala todo (tarda un par de minutos).
En macOS o Linux: `./iniciar.sh`.

**Desde Visual Studio Code:**

1. Abra la carpeta `sgi` con *Archivo › Abrir carpeta*.
2. Abra una terminal (*Terminal › Nueva terminal*) y cree el entorno virtual:
   ```
   python -m venv .venv
   ```
3. Actívelo:
   - Windows (PowerShell): `.venv\Scripts\Activate.ps1`
     (si sale un error de permisos: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`)
   - macOS o Linux: `source .venv/bin/activate`
4. Instale las dependencias:
   ```
   pip install -r requirements.txt
   ```
5. Ejecute:
   ```
   python run.py
   ```
   o presione **F5** y elija *Ejecutar SGI*.
6. Abra **http://127.0.0.1:5000** en el navegador.

La primera vez se crea la base de datos (`instance/sgi.db`) con datos de demostración.

## Usuarios de prueba

Todos con la contraseña `Sgi2026*`.

| Usuario | Rol | Qué puede hacer |
| --- | --- | --- |
| `coordinador` | Coordinador de Administración de Personal | Todo, incluida la administración y la analítica |
| `auxiliar` | Auxiliar de Administración de Personal | Registrar, verificar, transcribir, pagos y conciliación |
| `cartera` | Cartera / Jurídica | Gestión de cobro |
| `contabilidad` | Contabilidad | Revisar conciliaciones con diferencias y reportes |
| `colaborador` | Colaborador (Carlos Restrepo) | Ver sus incapacidades y cargar documentos faltantes |

Para volver a los datos iniciales: `flask --app run init-db` (o *F5 › Reiniciar base de datos*).
Sin datos de demostración: `flask --app run init-db --sin-demo` (queda solo el usuario `coordinador`).

## Recorrido sugerido para la sustentación

Los datos de demostración dejan una incapacidad en cada punto del proceso:

1. **Panel** (`coordinador`): el riel muestra cuántas incapacidades hay en cada estado del diagrama ST-01.
2. **Registrar incapacidad** (CU-03): elija un colaborador, enfermedad general de 5 días y adjunte
   solo el certificado. Queda con *documentación incompleta* y en *Correos enviados* aparece el aviso
   al colaborador (CU-04).
3. En el detalle, cargue la epicrisis: queda *verificada*.
4. **Registrar transcripción** (CU-05): al guardar se calcula el valor a reconocer por tramos.
5. Registre la **aceptación** y luego el **pago** (CU-06).
6. **Conciliación** (CU-08): descargue el *extracto de prueba* del mes y súbalo. El expediente se
   cierra y la epicrisis se destruye.
7. **Gestión de cobro** (CU-07): la gestión a Sanitas ya tiene 200 días y los dos requerimientos;
   trasládela a Cartera, luego a Jurídica.
8. **Alertas** (CU-09) y **Analítica** (CU-10).
9. Ingrese como `colaborador`: solo ve sus propias incapacidades.

## Estructura del proyecto (patrón MVC, diagrama PKG-01)

```
sgi/
├── app/
│   ├── views/          VISTA: plantillas HTML (Jinja2)
│   ├── controllers/    CONTROLADOR: un controlador por grupo de casos de uso
│   ├── services/       SERVICIOS: reglas del procedimiento
│   ├── models/         MODELO: clases del diagrama de clases CL-01
│   ├── repositories/   PERSISTENCIA: acceso a la base de datos y datos iniciales
│   ├── static/         RECURSOS: estilos, scripts, imágenes y fuentes
│   ├── config.py       Configuración
│   └── __init__.py     Crea la aplicación
├── storage/soportes/   Soportes cifrados (se crea al ejecutar)
├── instance/           Base de datos SQLite y bitácora de correos (se crea al ejecutar)
├── tests/              Pruebas automáticas
├── run.py              Punto de entrada
└── requirements.txt    Dependencias
```

### Correspondencia con los diagramas

| Diagrama | Dónde está en el código |
| --- | --- |
| CL-01 Clases | `app/models/`: mismos nombres de clases, atributos y métodos (por eso usan camelCase) |
| ST-01 Estados de Incapacidad | `TRANSICIONES_INCAPACIDAD` en `models/enums.py` y `Incapacidad.cambiarEstado()` |
| ST-02 Estados de GestionCobro | `TRANSICIONES_COBRO` y `GestionCobro.avanzarEtapa()`; las guardas, en `CobroService` |
| SD-01 / COM-01 Registrar y verificar | `IncapacidadController.nueva` → `IncapacidadService` → `VerificacionService` → `NotificacionService` |
| SD-02 / COM-02 Transcripción | `TranscripcionController.registrar` → `TranscripcionService` → `Liquidacion.calcular()` |
| SD-03 Aceptación, pago y cobro | `PagoController` → `PagoService.registrarSeguimiento()` → `CobroService.iniciarCobro()` |
| SD-04 Conciliación | `ConciliacionController` → `ConciliacionService.conciliar()` → `ArchivoService.destruirInformacionMedica()` |
| CMP-01 Componentes | Una carpeta por capa; `repositories/` es la interfaz IRepositorio |

### Reglas del procedimiento implementadas

- Requisitos documentales por tipo de evento; epicrisis solo si la incapacidad supera 2 días
  (enfermedad general) y no se exige si la EPS ya la transcribió (numeral 5.1.2).
- Plazo de 3 días hábiles para documentos faltantes, segundo llamado y citación.
- Plazos de transcripción por entidad (tabla 5.2.1), incluida la licencia de paternidad desde el nacimiento.
- Valor diario = IBC ÷ 30; días 1-2 empresa 100 %, 3-90 EPS 67 %, 91-180 EPS 50 %, desde el 181 fondo
  de pensiones; las prórrogas acumulan días (numeral 5.5.2).
- Alerta a los 120 días acumulados para el concepto de rehabilitación.
- Cobro: dos requerimientos y 180 días (o EPS insolvente) para pasar a Cartera; solo Jurídica da de baja.
- Bloqueo de la cuenta tras 5 intentos fallidos.
- Los soportes se guardan cifrados (Fernet/AES) y la historia clínica y la epicrisis se destruyen al
  cerrar el expediente.

Las entidades, plazos, requisitos y porcentajes se cambian en *Administración › Parámetros* sin tocar
el código. Los NIT de las entidades son de ejemplo. Los días hábiles no descuentan festivos.

## Configuración

Por variables de entorno (opcionales):

| Variable | Para qué |
| --- | --- |
| `SGI_SECRET_KEY` | Clave de las sesiones. Obligatoria en producción. |
| `SGI_DATABASE_URL` | Base de datos. Por defecto SQLite; en producción, PostgreSQL. |
| `SGI_MAIL_SERVER`, `SGI_MAIL_PORT`, `SGI_MAIL_USERNAME`, `SGI_MAIL_PASSWORD`, `SGI_MAIL_REMITENTE` | Envío real de correos por SMTP. Sin esto, los correos quedan en *Correos enviados*. |
| `SGI_CLAVE_SOPORTES` | Clave de cifrado de los soportes. Sin ella se genera en `instance/`. **No la pierda**: sin la clave los soportes no se pueden abrir. |
| `SGI_MODO_DEMO` | `0` oculta los usuarios de prueba en la pantalla de ingreso. |

### Despliegue (diagrama DEP-01)

`python run.py` usa el servidor de desarrollo de Flask, apto solo para pruebas. En producción:
PostgreSQL en su propio servidor (`SGI_DATABASE_URL=postgresql://usuario:clave@servidor:5432/sgi_db`,
con `pip install psycopg[binary]`), la aplicación con Gunicorn (`gunicorn -w 4 "run:app"`) detrás de
Nginx con HTTPS, y la revisión diaria de alertas con una tarea programada (`flask --app run alertas`).

## Pruebas

```
pytest
```

Cubren las reglas del procedimiento, el recorrido completo de una incapacidad por la interfaz web, el
cobro hasta la baja, el bloqueo de cuentas y los permisos de cada rol.
