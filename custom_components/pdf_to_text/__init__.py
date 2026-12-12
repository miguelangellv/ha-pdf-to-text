"""The PDF to Text integration."""

from __future__ import annotations

import contextlib
import logging
import os
import tempfile
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import aiohttp

try:
    import probatio as vol
except ImportError:  # pragma: no cover - Home Assistant < 2026
    import voluptuous as vol  # type: ignore[no-redef]

import homeassistant.helpers.config_validation as cv
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_OUTPUT_FILE,
    CONF_PAGES,
    CONF_PASSWORD,
    CONF_RETURN_TEXT,
    CONF_SOURCE,
    DEFAULT_RETURN_TEXT,
    DOMAIN,
    DOWNLOAD_TIMEOUT,
    MAX_DOWNLOAD_SIZE,
    SERVICE_CONVERT,
)
from .converter import (
    PdfConversionError,
    convert_pdf,
    is_pdf,
)

_LOGGER = logging.getLogger(__name__)

CONVERT_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SOURCE): cv.string,
        vol.Optional(CONF_OUTPUT_FILE): cv.string,
        vol.Optional(CONF_RETURN_TEXT, default=DEFAULT_RETURN_TEXT): cv.boolean,
        vol.Optional(CONF_PAGES): cv.string,
        vol.Optional(CONF_PASSWORD): cv.string,
    }
)


async def async_setup_entry(hass: HomeAssistant, _entry: ConfigEntry) -> bool:
    """Set up PDF to Text from a config entry."""
    if not hass.services.has_service(DOMAIN, SERVICE_CONVERT):
        hass.services.async_register(
            DOMAIN,
            SERVICE_CONVERT,
            _async_handle_convert,
            schema=CONVERT_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )
        _LOGGER.info("PDF to Text ready: action %s.%s", DOMAIN, SERVICE_CONVERT)

    return True


async def async_unload_entry(hass: HomeAssistant, _entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if hass.services.has_service(DOMAIN, SERVICE_CONVERT):
        hass.services.async_remove(DOMAIN, SERVICE_CONVERT)

    return True


async def _async_handle_convert(call: ServiceCall) -> ServiceResponse | None:
    """Handle the pdf_to_text.convert action.

    When the caller asks for a response, expected failures are returned as
    ``{"error": "..."}`` instead of raising, so scripts can inspect the result.
    Without a requested response the action fails normally and the error is
    logged.
    """
    try:
        return await _async_convert(call)
    except ServiceValidationError as err:
        if not call.return_response:
            raise
        _LOGGER.warning("pdf_to_text.convert failed: %s", err)
        return {"error": str(err)}
    except Exception as err:
        _LOGGER.exception("Unexpected error converting PDF")
        if not call.return_response:
            raise ServiceValidationError("No se pudo convertir el PDF.") from err
        return {"error": "No se pudo convertir el PDF."}


async def _async_convert(call: ServiceCall) -> ServiceResponse | None:
    """Run the conversion and return its result."""
    source = call.data[CONF_SOURCE].strip()
    output_file = call.data.get(CONF_OUTPUT_FILE)
    return_text = bool(call.data.get(CONF_RETURN_TEXT, DEFAULT_RETURN_TEXT))
    password = call.data.get(CONF_PASSWORD) or None
    pages = call.data.get(CONF_PAGES) or None

    if not source:
        raise ServiceValidationError("El campo 'source' no puede estar vacío.")

    if isinstance(output_file, str):
        output_file = output_file.strip() or None

    if not output_file and not return_text:
        raise ServiceValidationError(
            "Indica 'output_file' o 'return_text: true' para obtener algún resultado."
        )

    parsed_url = urlsplit(source)
    is_url = parsed_url.scheme.lower() in {"http", "https"}
    if not is_url and "://" in source:
        raise ServiceValidationError(
            "Solo se admiten URLs http o https, o rutas de fichero locales."
        )

    source_path: Path | None = None
    pdf_source: bytes | Path
    resolved_source: str

    if is_url:
        pdf_source = await _async_download_pdf(call.hass, source)
        resolved_source = source
    else:
        source_path = await _async_resolve_path(call.hass, source, must_exist=True)
        pdf_source = source_path
        resolved_source = str(source_path)

    output_path: Path | None = None
    if output_file:
        output_path = await _async_resolve_path(
            call.hass, output_file, must_exist=False
        )
        if source_path is not None and output_path == source_path:
            raise ServiceValidationError(
                "'output_file' no puede ser el mismo fichero que 'source'."
            )
        if await call.hass.async_add_executor_job(output_path.is_dir):
            raise ServiceValidationError(
                "'output_file' apunta a un directorio, no a un fichero."
            )

    try:
        text, total_pages, converted_pages = await call.hass.async_add_executor_job(
            partial(
                convert_pdf,
                pdf_source,
                password=password,
                pages=pages,
            )
        )
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    except PdfConversionError as err:
        raise ServiceValidationError(str(err)) from err

    if output_path is not None:
        try:
            await call.hass.async_add_executor_job(_write_text_file, output_path, text)
        except OSError as err:
            raise ServiceValidationError(
                f"No he podido escribir el fichero: {err}"
            ) from err

    _LOGGER.info(
        "Converted %s (%s/%s pages, %s characters)%s",
        resolved_source,
        converted_pages,
        total_pages,
        len(text),
        f" to {output_path}" if output_path else "",
    )

    if not return_text and not call.return_response:
        return None

    response: dict[str, Any] = {
        "pages": converted_pages,
        "total_pages": total_pages,
        "characters": len(text),
        "source": resolved_source,
        "output_file": str(output_path) if output_path else None,
    }
    if return_text:
        response["text"] = text
    return response


async def _async_download_pdf(hass: HomeAssistant, url: str) -> bytes:
    """Download a PDF from an HTTP(S) URL."""
    session = async_get_clientsession(hass)
    timeout = aiohttp.ClientTimeout(total=DOWNLOAD_TIMEOUT)
    headers = {"Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8"}

    try:
        async with session.get(url, headers=headers, timeout=timeout) as response:
            if response.status >= 400:
                raise ServiceValidationError(
                    f"No he podido obtener el fichero: HTTP {response.status}."
                )

            content_length = getattr(response, "content_length", None)
            if content_length is not None and content_length > MAX_DOWNLOAD_SIZE:
                raise ServiceValidationError(
                    "No he podido obtener el fichero: supera el tamaño "
                    "máximo permitido de 50 MB."
                )

            data = bytearray()
            async for chunk in response.content.iter_chunked(64 * 1024):
                data.extend(chunk)
                if len(data) > MAX_DOWNLOAD_SIZE:
                    raise ServiceValidationError(
                        "No he podido obtener el fichero: supera el tamaño "
                        "máximo permitido de 50 MB."
                    )
    except TimeoutError as err:
        raise ServiceValidationError(
            "No he podido obtener el fichero: la descarga tardó demasiado."
        ) from err
    except aiohttp.ClientError as err:
        raise ServiceValidationError(f"No he podido obtener el fichero: {err}") from err

    if not is_pdf(bytes(data)):
        raise ServiceValidationError(
            "No es un PDF: el contenido descargado no es un documento PDF válido."
        )

    return bytes(data)


async def _async_resolve_path(
    hass: HomeAssistant, raw_path: str, *, must_exist: bool
) -> Path:
    """Resolve and validate a local path."""
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        path = Path(hass.config.config_dir) / path

    try:
        resolved = await hass.async_add_executor_job(_resolve_path, path)
    except (OSError, RuntimeError) as err:
        raise ServiceValidationError(f"La ruta no es válida: {raw_path}") from err

    allowed = await hass.async_add_executor_job(_is_path_allowed, hass.config, resolved)
    if not allowed:
        raise ServiceValidationError(
            f"La ruta no está permitida: {resolved}. Debe estar dentro de "
            "la carpeta de configuración o en 'allowlist_external_dirs'."
        )

    if must_exist:
        exists, is_file = await hass.async_add_executor_job(_check_file, resolved)
        if not exists:
            raise ServiceValidationError(
                f"No he podido leer el fichero: no existe {resolved}"
            )
        if not is_file:
            raise ServiceValidationError(
                f"No he podido leer el fichero: {resolved} no es un fichero"
            )

    return resolved


def _resolve_path(path: Path) -> Path:
    """Resolve a path, including symlinks."""
    return path.resolve()


def _is_path_allowed(config: Any, path: Path) -> bool:
    """Return whether the path may be accessed by the action."""
    config_dir = Path(config.config_dir).resolve()
    try:
        path.relative_to(config_dir)
        return True
    except ValueError:
        return config.is_allowed_path(str(path))


def _check_file(path: Path) -> tuple[bool, bool]:
    """Return ``(exists, is_file)`` for a path."""
    return path.exists(), path.is_file()


def _write_text_file(path: Path, text: str) -> None:
    """Write text atomically as UTF-8."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="\n",
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as tmp_file:
        tmp_name = tmp_file.name
        tmp_file.write(text)
        if not text.endswith("\n"):
            tmp_file.write("\n")

    try:
        os.replace(tmp_name, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp_name)
