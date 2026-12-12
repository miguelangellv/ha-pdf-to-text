# PDF to Text for Home Assistant

Custom integration that adds the `pdf_to_text.convert` action to
download or read a PDF and convert it to text.

- Accepts a **local path** or an **HTTP/HTTPS URL**.
- Can save the result to a **text file**.
- Can return the text in the **action response** so you can use it with
  `response_variable` in scripts and automations.
- Lets you select specific pages and open encrypted PDFs.
- Preserves formatting through spaces: tables keep their columns separated
  and text keeps the document's approximate layout.

## Installation

### HACS (recommended)

1. In HACS, open the three-dot menu and choose **Custom repositories**.
   In Home Assistant 2026.11 and later, HACS is part of the **Marketplace**
   and the option is under **Marketplace → Custom repositories**.
2. Add this repository's URL as category **Integration**.
3. Install **PDF to Text**.
4. Restart Home Assistant.
5. Go to **Settings → Devices & services → Add integration** and search
   for **PDF to Text**.

### Manual

Copy the `custom_components/pdf_to_text` folder into the `custom_components`
folder of your Home Assistant configuration:

```text
/config/custom_components/pdf_to_text/
```

Restart Home Assistant and add the integration from the UI.

> The first time it starts, Home Assistant will install the dependency
> `pdfplumber==0.11.9`. It may take a while; check the logs if the integration
> does not appear.

## Action

### Fields

| Field | Required | Description |
|---|---|---|
| `source` | Yes | Local path or HTTP/HTTPS URL of the PDF. |
| `output_file` | No | File where the text will be saved. If relative, it is resolved against `/config`. |
| `return_text` | No | If `true`, the text is returned in the response. Defaults to `false`. |
| `pages` | No | Pages to convert, for example `1-3,5`. If omitted, all pages are converted. |
| `password` | No | Password for the PDF if it is encrypted. |

You must provide at least `output_file` or `return_text: true`.

### Response

When `return_text` is `true`, the action returns:

```json
{
  "text": "Text from the PDF...",
  "pages": 2,
  "total_pages": 5,
  "characters": 3456,
  "source": "/config/invoices/invoice.pdf",
  "output_file": "/config/pdf_text/invoice.txt"
}
```

- `pages` is the number of converted pages.
- `total_pages` is the total number of pages in the PDF.
- `output_file` is `null` if saving the text was not requested.

If the call requests a response but `return_text` is `false`, the same
metadata is returned without the `text` field.

### Errors

When the call requests a response (`response_variable` in a script or
`?return_response` in the API), expected failures **do not raise an
exception**: they return an object with an `error` field.

```json
{
  "error": "Could not fetch the file: HTTP 404."
}
```

Some possible messages:

| Situation | Message |
|---|---|
| Inaccessible URL, timeout or HTTP 4xx/5xx | `Could not fetch the file: ...` |
| The URL does not return a PDF | `Not a PDF: the downloaded content is not a valid PDF document.` |
| Scanned PDF without a text layer | `Contains no text: the PDF has no extractable text layer...` |
| Encrypted PDF or wrong password | `Could not open the PDF: ... password ...` |
| Local file does not exist or path not allowed | `Could not read the file: ...` / `Path not allowed...` |

If the call does **not** request a response, the error is still raised as an
exception so it appears in the log and in the automation trace.

> `response_variable` includes the text only if you set `return_text: true`.
> Without that field you will receive the metadata (pages, characters and
> output file), which is enough to check for an `error`.

Example checking the error in a script:

```yaml
- action: pdf_to_text.convert
  data:
    source: "https://example.com/invoice.pdf"
    return_text: true
  response_variable: pdf

- action: persistent_notification.create
  data:
    title: "PDF conversion"
    message: >-
      {% if pdf.error is defined %}
        Error: {{ pdf.error }}
      {% else %}
        {{ pdf.text }}
      {% endif %}
```

## Examples

### URL to file and variable

```yaml
script:
  convert_invoice:
    sequence:
      - action: pdf_to_text.convert
        data:
          source: "https://example.com/invoice.pdf"
          output_file: "pdf_text/invoice.txt"
          return_text: true
        response_variable: result

      - action: persistent_notification.create
        data:
          title: "Invoice converted"
          message: "{{ result.text }}"
```

### Local path, response only

```yaml
script:
  read_local_pdf:
    sequence:
      - action: pdf_to_text.convert
        data:
          source: "/config/invoices/invoice.pdf"
          return_text: true
        response_variable: result

      - action: persistent_notification.create
        data:
          message: "{{ result.text }}"
```

### Only some pages

```yaml
- action: pdf_to_text.convert
  data:
    source: "https://example.com/book.pdf"
    pages: "1-3,7"
    output_file: "pdf_text/book.txt"
```

### Encrypted PDF

```yaml
- action: pdf_to_text.convert
  data:
    source: "/config/invoices/encrypted.pdf"
    password: "my-password"
    output_file: "pdf_text/encrypted.txt"
```

## Paths and security

- Relative paths are resolved against the Home Assistant configuration
  folder (`/config`).
- Reading and writing is allowed inside `/config` and inside the directories
  listed in Home Assistant's `allowlist_external_dirs`.
- To use paths outside `/config`, add the directory to your Home Assistant
  configuration:

```yaml
homeassistant:
  allowlist_external_dirs:
    - /config
    - /media
    - /mnt/data
```

- Symlinks are resolved and paths that escape the allowed directories are
  rejected.
- Writing the output file is atomic and it never overwrites the source PDF.
- The action is available to **any authenticated Home Assistant user**.

> **Warning:** since any user is allowed and local paths are accepted, any
> user who can call services could read or write inside `/config` and the
> allowed directories. If your installation has users who should not access
> those files, consider restricting access to administrators or limiting the
> allowed directories.

> **Warning:** URLs are not validated against a list of allowed destinations.
> Any authenticated user could ask Home Assistant to download a URL reachable
> from your local network. If that is a risk, review which users can call the
> action.

## URL downloads

- Only `http://` and `https://` are supported.
- Maximum download time: 60 seconds.
- Maximum size: 50 MB.
- The downloaded content is checked to make sure it is really a PDF.
- The PDF is processed in memory; no temporary file is saved.

## Limitations

- No OCR is included. Scanned PDFs without a text layer return an error.
- In very complex tables, with merged cells or rotated text, alignment may
  not be perfect.
- Text is extracted with `pdfplumber` and `layout=True`; tables are
  represented with spaces, not tabs or Markdown.
- Very large PDFs can take a while; use the `pages` field to limit the
  work.

## Publishing this repository

The repository already includes the structure HACS expects
(`custom_components/pdf_to_text/`, `hacs.json`, `LICENSE` and `README.md`)
and the GitHub Actions workflows:

| Workflow | When it runs | What it does |
|---|---|---|
| `main.yml` | push, PR and daily | `hassfest` and HACS validation |
| `tests.yml` | push and PR | `pytest` |
| `ruff.yaml` | PR | `ruff` linter and formatter |
| `pylint.yaml` | PR | `pylint` |
| `create-release-pr.yml` | manual | creates the release branch and PR |
| `validate-release-pr.yml` | PR labeled `release` | checks version and files |
| `create-release.yml` | merged release PR | creates tag, release and ZIP |

Before publishing it:

1. Replace `TU_USUARIO` in `custom_components/pdf_to_text/manifest.json`
   with your GitHub username in `codeowners`, `documentation` and
   `issue_tracker`.
2. Review `.github/project.env`: it contains the project name, the domain,
   the main branch, the release label and the Python version used by the
   workflows. GitHub does not allow variables in `on:` or in a job's `if:`,
   so `main` and `release` also appear as literals in the workflows; if you
   change them, update both places.
3. Add the topics **`home-assistant`**, **`hacs`** and **`integration`** to
   the GitHub repository. HACS validation requires them.
4. Check that the MIT license is detected by GitHub.

### Date-based releases

Releases use the **`YY.MM.PATCH`** scheme, calculated with the current year
and month in UTC:

- The first release of a month is `YY.MM.0` (for example `26.12.0`).
- If a tag or a `release/vYY.MM.*` branch for that month already exists, the
  patch is incremented (`26.12.1`, `26.12.2`, …).

To publish a version:

1. Run **Create Release PR** manually (`workflow_dispatch`).
2. The workflow calculates the version, updates `manifest.json` and
   `pyproject.toml`, creates the `release/vYY.MM.PATCH` branch and opens a
   PR with the `release` label.
3. **Validate Release PR** checks the title format, that the two versions
   match, that the version is not from a future month nor lower than the
   latest one, and that the version files were modified.
4. When the PR is merged, **Create Release and Tag** creates the
   `vYY.MM.PATCH` tag, the GitHub release and the `pdf_to_text.zip` asset
   for manual installation.

The brand assets (`brand/icon.png` and `icon@2x.png`) are already included,
so HACS does not need to fall back to the Home Assistant brands repository.

## Development

Requirements: Python 3.14 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest
uv run ruff check .
uv run pylint custom_components/pdf_to_text
```

Integration tests use `pytest-homeassistant-custom-component`. The
repository includes `.pre-commit-config.yaml` with `ruff` and `pylint`;
install it with `uv run pre-commit install`.

## Credits

Text extraction is performed with
[pdfplumber](https://github.com/jsvine/pdfplumber), published under the MIT
license.

## License

MIT. See the [LICENSE](LICENSE) file.
