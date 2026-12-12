"""PDF to text conversion helpers.

This module intentionally has no Home Assistant imports so it can be tested
without a running Home Assistant instance.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pdfplumber

PAGE_RE = re.compile(r"^\s*(\d+)\s*(?:-\s*(\d+)\s*)?$")
OVERLAP_RATIO = 0.6


class PdfConversionError(Exception):
    """Raised when a PDF cannot be converted."""


class PdfNoTextError(PdfConversionError):
    """Raised when a PDF does not contain an extractable text layer."""


class PdfPasswordError(PdfConversionError):
    """Raised when a PDF is encrypted and cannot be opened."""


def is_pdf(data: bytes) -> bool:
    """Return True when the bytes look like a PDF document."""
    return b"%PDF-" in data[:1024]


def parse_pages(spec: str | None, total_pages: int) -> list[int]:
    """Parse a page specification such as ``1-3,5`` into zero-based indexes."""
    if spec is None or not spec.strip():
        return list(range(total_pages))

    pages: set[int] = set()
    for raw_part in spec.split(","):
        part = raw_part.strip()
        if not part:
            raise ValueError("La lista de páginas contiene un elemento vacío.")

        match = PAGE_RE.match(part)
        if match is None:
            raise ValueError(f"Página no válida: {part!r}. Usa el formato 1-3,5.")

        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start or end > total_pages:
            raise ValueError(
                f"Página fuera de rango: {part!r}. El PDF tiene {total_pages} páginas."
            )
        pages.update(range(start - 1, end))

    if not pages:
        raise ValueError("No se ha seleccionado ninguna página.")

    return sorted(pages)


def _drop_overlapping_spaces(page: pdfplumber.page.Page) -> pdfplumber.page.Page:
    """Remove whitespace characters that overlap visible glyphs.

    Some PDFs contain a second, invisible text layer where spaces are written
    on top of the real characters. pdfplumber then produces output such as
    ``0 3 / 2 5 / 2 0 16`` instead of ``03/25/2016``. A space whose bounding
    box overlaps a non-whitespace character is not a real column separator, so
    it can safely be removed.
    """
    non_space = [char for char in page.chars if char["text"].strip()]
    if not non_space:
        return page

    buckets: dict[int, list[dict]] = {}
    for char in non_space:
        buckets.setdefault(round(char["top"]), []).append(char)

    def keep(obj: dict) -> bool:
        if obj.get("object_type") != "char" or not obj["text"].isspace():
            return True

        width = obj["x1"] - obj["x0"]
        if width <= 0:
            return True

        top = round(obj["top"])
        for key in range(top - 2, top + 3):
            for char in buckets.get(key, ()):
                overlap = min(obj["x1"], char["x1"]) - max(obj["x0"], char["x0"])
                if overlap > 0 and overlap / width >= OVERLAP_RATIO:
                    return False
        return True

    return page.filter(keep)


def clean_text(text: str) -> str:
    """Normalise line endings and remove extraction noise."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Keep tabs and newlines; remove other control characters.
    text = "".join(char for char in text if char in "\n\t" or ord(char) >= 32)

    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip("\n")


def extract_page_text(page: pdfplumber.page.Page) -> str:
    """Extract one page with layout preserved through spaces."""
    # Remove exact duplicate characters (some PDFs draw text twice).
    page = page.dedupe_chars(tolerance=1)
    page = _drop_overlapping_spaces(page)
    return clean_text(page.extract_text(layout=True) or "")


def convert_pdf(
    source: bytes | bytearray | Path | str,
    *,
    password: str | None = None,
    pages: str | None = None,
) -> tuple[str, int, int]:
    """Convert a PDF to text.

    ``source`` may be PDF bytes or a path to a local PDF file. Returns a tuple
    of ``(text, total_pages, converted_pages)``.
    """
    import pdfplumber
    from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect
    from pdfminer.pdfparser import PDFSyntaxError
    from pdfplumber.utils.exceptions import PdfminerException

    stream: io.BytesIO | None = None
    if isinstance(source, (bytes, bytearray)):
        stream = io.BytesIO(bytes(source))
        pdf_source: io.BytesIO | str = stream
    else:
        pdf_source = str(source)

    try:
        try:
            pdf = pdfplumber.open(pdf_source, password=password or None)
        except PdfminerException as err:
            cause = err.args[0] if err.args else None
            if isinstance(cause, (PDFPasswordIncorrect, PDFEncryptionError)):
                raise PdfPasswordError(
                    "No he podido abrir el PDF: está cifrado o la contraseña "
                    "es incorrecta."
                ) from err
            if isinstance(cause, PDFSyntaxError):
                raise PdfConversionError(
                    "No es un PDF válido: el documento no se pudo abrir o está dañado."
                ) from err
            raise PdfConversionError("No he podido abrir el PDF.") from err
        except PDFPasswordIncorrect as err:
            raise PdfPasswordError(
                "No he podido abrir el PDF: la contraseña es incorrecta."
            ) from err
        except PDFEncryptionError as err:
            raise PdfPasswordError(
                "No he podido abrir el PDF: está cifrado. Indica la "
                "contraseña en el campo 'password'."
            ) from err
        except PDFSyntaxError as err:
            raise PdfConversionError(
                "No es un PDF válido: el documento no se pudo abrir o está dañado."
            ) from err
        except OSError as err:
            raise PdfConversionError("No he podido leer el fichero PDF.") from err

        with pdf:
            total_pages = len(pdf.pages)
            selected = parse_pages(pages, total_pages)
            page_texts = []

            for page_index in selected:
                page_text = extract_page_text(pdf.pages[page_index])
                if page_text.strip():
                    page_texts.append(page_text)

            text = clean_text("\n\n".join(page_texts))
            if not text.strip():
                raise PdfNoTextError(
                    "No contiene texto: el PDF no tiene una capa de texto "
                    "extraíble. Puede ser un PDF escaneado y necesitar OCR."
                )

            return text, total_pages, len(selected)
    finally:
        if stream is not None:
            stream.close()
