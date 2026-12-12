# PDF to Text para Home Assistant

Integración personalizada que añade la acción `pdf_to_text.convert` para
descargar o leer un PDF y convertirlo a texto.

- Acepta una **ruta local** o una **URL HTTP/HTTPS**.
- Puede guardar el resultado en un **fichero de texto**.
- Puede devolver el texto en la **respuesta de la acción** para usarlo con
  `response_variable` en scripts y automatizaciones.
- Permite seleccionar páginas concretas y abrir PDFs cifrados.
- Conserva el formato mediante espacios: las tablas mantienen las columnas
  separadas y el texto mantiene la disposición aproximada del documento.

## Instalación

### HACS (recomendado)

1. En HACS, abre el menú de tres puntos y elige **Repositorios personalizados**.
   En Home Assistant 2026.11 o superior, HACS forma parte del **Marketplace** y
   la opción está en **Marketplace → Repositorios personalizados**.
2. Añade la URL de este repositorio como categoría **Integración**.
3. Instala **PDF to Text**.
4. Reinicia Home Assistant.
5. Ve a **Ajustes → Dispositivos y servicios → Añadir integración** y busca
   **PDF to Text**.

### Manual

Copia la carpeta `custom_components/pdf_to_text` dentro de la carpeta
`custom_components` de tu configuración de Home Assistant:

```text
/config/custom_components/pdf_to_text/
```

Reinicia Home Assistant y añade la integración desde la interfaz.

> La primera vez que arranque, Home Assistant instalará la dependencia
> `pdfplumber==0.11.9`. Puede tardar un poco; revisa los logs si la integración
> no aparece.

## Acción

### Campos

| Campo | Obligatorio | Descripción |
|---|---|---|
| `source` | Sí | Ruta local o URL HTTP/HTTPS del PDF. |
| `output_file` | No | Fichero donde guardar el texto. Si es relativo, se resuelve contra `/config`. |
| `return_text` | No | Si es `true`, el texto se devuelve en la respuesta. Por defecto `false`. |
| `pages` | No | Páginas a convertir, por ejemplo `1-3,5`. Si se omite, se convierten todas. |
| `password` | No | Contraseña del PDF si está cifrado. |

Debes indicar al menos `output_file` o `return_text: true`.

### Respuesta

Cuando `return_text` es `true`, la acción devuelve:

```json
{
  "text": "Contenido del PDF...",
  "pages": 2,
  "total_pages": 5,
  "characters": 3456,
  "source": "/config/facturas/factura.pdf",
  "output_file": "/config/pdf_texto/factura.txt"
}
```

- `pages` es el número de páginas convertidas.
- `total_pages` es el número total de páginas del PDF.
- `output_file` es `null` si no se pidió guardar el texto.

Si la llamada pide respuesta pero `return_text` es `false`, se devuelven los
mismos metadatos sin el campo `text`.

### Errores

Cuando la llamada solicita respuesta (`response_variable` en un script o
`?return_response` en la API), los fallos esperados **no lanzan una excepción**:
devuelven un objeto con el campo `error`.

```json
{
  "error": "No he podido obtener el fichero: HTTP 404."
}
```

Algunos mensajes posibles:

| Situación | Mensaje |
|---|---|
| URL inaccesible, timeout o HTTP 4xx/5xx | `No he podido obtener el fichero: ...` |
| La URL no devuelve un PDF | `No es un PDF: el contenido descargado no es un documento PDF válido.` |
| PDF escaneado sin capa de texto | `No contiene texto: el PDF no tiene una capa de texto extraíble...` |
| PDF cifrado o contraseña incorrecta | `No he podido abrir el PDF: ... contraseña ...` |
| Fichero local inexistente o ruta no permitida | `No he podido leer el fichero: ...` / `La ruta no está permitida...` |

Si la llamada **no** solicita respuesta, el error sigue lanzándose como
excepción para que aparezca en el log y en la traza de la automatización.

> `response_variable` incluye el texto solo si pones `return_text: true`. Sin
> ese campo recibirás los metadatos (páginas, caracteres y fichero de salida),
> suficiente para comprobar si hay `error`.

Ejemplo comprobando el error en un script:

```yaml
- action: pdf_to_text.convert
  data:
    source: "https://ejemplo.com/factura.pdf"
    return_text: true
  response_variable: pdf

- action: persistent_notification.create
  data:
    title: "Conversión PDF"
    message: >-
      {% if pdf.error is defined %}
        Error: {{ pdf.error }}
      {% else %}
        {{ pdf.text }}
      {% endif %}
```

## Ejemplos

### URL a fichero y a variable

```yaml
script:
  convertir_factura:
    sequence:
      - action: pdf_to_text.convert
        data:
          source: "https://ejemplo.com/factura.pdf"
          output_file: "pdf_texto/factura.txt"
          return_text: true
        response_variable: resultado

      - action: persistent_notification.create
        data:
          title: "Factura convertida"
          message: "{{ resultado.text }}"
```

### Ruta local, solo respuesta

```yaml
script:
  leer_pdf_local:
    sequence:
      - action: pdf_to_text.convert
        data:
          source: "/config/facturas/factura.pdf"
          return_text: true
        response_variable: resultado

      - action: persistent_notification.create
        data:
          message: "{{ resultado.text }}"
```

### Solo algunas páginas

```yaml
- action: pdf_to_text.convert
  data:
    source: "https://ejemplo.com/libro.pdf"
    pages: "1-3,7"
    output_file: "pdf_texto/libro.txt"
```

### PDF cifrado

```yaml
- action: pdf_to_text.convert
  data:
    source: "/config/facturas/cifrada.pdf"
    password: "mi-contraseña"
    output_file: "pdf_texto/cifrada.txt"
```

## Rutas y seguridad

- Las rutas relativas se resuelven contra la carpeta de configuración de Home
  Assistant (`/config`).
- Se permite leer y escribir dentro de `/config` y dentro de los directorios
  incluidos en `allowlist_external_dirs` de Home Assistant.
- Para usar rutas fuera de `/config`, añade el directorio a la configuración de
  Home Assistant:

```yaml
homeassistant:
  allowlist_external_dirs:
    - /config
    - /media
    - /mnt/datos
```

- Se resuelven los enlaces simbólicos y se rechazan las rutas que escapan de
  los directorios permitidos.
- La escritura del fichero de salida es atómica y nunca sobrescribe el PDF de
  origen.
- La acción está disponible para **cualquier usuario autenticado** de Home
  Assistant, tal como se solicitó.

> **Aviso:** al permitir cualquier usuario y aceptar rutas locales, cualquier
> usuario que pueda llamar servicios podría leer o escribir en `/config` y en
> los directorios permitidos. Si tu instalación tiene usuarios que no deberían
> acceder a esos ficheros, conviene restringir el acceso a administradores o
> limitar los directorios permitidos.

> **Aviso:** las URLs no se validan contra una lista de destinos permitidos.
> Cualquier usuario autenticado podría pedir a Home Assistant que descargue una
> URL accesible desde tu red local. Si eso supone un riesgo, revisa qué usuarios
> pueden llamar a la acción.

## Descarga de URLs

- Solo se admiten `http://` y `https://`.
- Tiempo máximo de descarga: 60 segundos.
- Tamaño máximo: 50 MB.
- Se comprueba que el contenido descargado sea realmente un PDF.
- El PDF se procesa en memoria; no se guarda un fichero temporal.

## Limitaciones

- No incluye OCR. Los PDFs escaneados sin capa de texto devuelven un error.
- En tablas muy complejas, con celdas combinadas o texto girado, la alineación
  puede no ser perfecta.
- El texto se extrae con `pdfplumber` y `layout=True`; las tablas se representan
  con espacios, no con tabuladores ni Markdown.
- Los PDFs muy grandes pueden tardar; usa el campo `pages` para limitar el
  trabajo.

## Publicar este repositorio

El repositorio ya incluye la estructura que espera HACS
(`custom_components/pdf_to_text/`, `hacs.json`, `LICENSE` y `README.md`) y los
flujos de trabajo de GitHub Actions:

| Workflow | Cuándo se ejecuta | Qué hace |
|---|---|---|
| `main.yml` | push, PR y diario | `hassfest` y validación de HACS |
| `tests.yml` | push y PR | `pytest` |
| `ruff.yaml` | PR | linter y formateador `ruff` |
| `pylint.yaml` | PR | `pylint` |
| `create-release-pr.yml` | manual | crea la rama y la PR de release |
| `validate-release-pr.yml` | PR con etiqueta `release` | comprueba versión y ficheros |
| `create-release.yml` | PR de release mergeada | crea tag, release y ZIP |

Antes de publicarlo:

1. Sustituye `TU_USUARIO` en `custom_components/pdf_to_text/manifest.json` por
   tu usuario de GitHub en `codeowners`, `documentation` e `issue_tracker`.
2. Revisa `.github/project.env`: contiene el nombre del proyecto, el dominio, la
   rama principal, la etiqueta de release y la versión de Python que usan los
   workflows. GitHub no permite variables en `on:` ni en el `if:` de un job, por
   eso `main` y `release` aparecen también como literales en los workflows; si
   los cambias, actualízalos en ambos sitios.
3. Añade los temas (topics) **`home-assistant`**, **`hacs`** y
   **`integration`** al repositorio de GitHub. La validación de HACS los exige.
4. Comprueba que la licencia MIT aparece detectada por GitHub.

### Releases por fecha

Las releases usan el esquema **`YY.MM.PATCH`**, calculado con el año y el mes
actuales en UTC:

- La primera release de un mes es `YY.MM.0` (por ejemplo `26.12.0`).
- Si ya existe un tag o una rama `release/vYY.MM.*` de ese mes, se incrementa
  el patch (`26.12.1`, `26.12.2`, …).

Para publicar una versión:

1. Ejecuta manualmente **Create Release PR** (`workflow_dispatch`).
2. El workflow calcula la versión, actualiza `manifest.json` y `pyproject.toml`,
   crea la rama `release/vYY.MM.PATCH` y abre una PR con la etiqueta `release`.
3. **Validate Release PR** comprueba el formato del título, que las dos versiones
   coincidan, que la versión no sea de un mes futuro ni menor que la última, y
   que se hayan modificado los ficheros de versión.
4. Al mergear la PR, **Create Release and Tag** crea el tag `vYY.MM.PATCH`, la
   release de GitHub y el asset `pdf_to_text.zip` para instalación manual.

Los recursos de marca (`brand/icon.png` e `icon@2x.png`) ya están incluidos,
por lo que HACS no necesita recurrir al repositorio de marcas de Home
Assistant.

## Desarrollo

Requisitos: Python 3.14 y [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check .
uv run pylint custom_components/pdf_to_text
```

Los tests de integración usan `pytest-homeassistant-custom-component`. El
repositorio incluye `.pre-commit-config.yaml` con `ruff` y `pylint`; instálalo
con `uv run pre-commit install`.

## Créditos

La extracción de texto se realiza con
[pdfplumber](https://github.com/jsvine/pdfplumber), publicado bajo licencia MIT.

## Licencia

MIT. Consulta el fichero [LICENSE](LICENSE).
