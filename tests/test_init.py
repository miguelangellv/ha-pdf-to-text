"""Tests for the Home Assistant service."""

from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pdf_to_text.const import (
    CONF_OUTPUT_FILE,
    CONF_PAGES,
    CONF_PASSWORD,
    CONF_RETURN_TEXT,
    CONF_SOURCE,
    DOMAIN,
    SERVICE_CONVERT,
)


async def _setup_integration(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_response_and_output_file(
    hass: HomeAssistant, pdf_factory, tmp_path: Path
) -> None:
    """The action returns text and writes it to a file."""
    await _setup_integration(hass)

    config_dir = Path(hass.config.config_dir)
    pdf_path = pdf_factory(config_dir, "input.pdf")
    output_path = config_dir / "out" / "result.txt"

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: str(pdf_path),
            CONF_OUTPUT_FILE: "out/result.txt",
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "Alice" in response["text"]
    assert response["pages"] == 1
    assert response["total_pages"] == 1
    assert response["output_file"] == str(output_path)
    assert "Alice" in output_path.read_text(encoding="utf-8")


async def test_response_metadata_without_text(hass: HomeAssistant, pdf_factory) -> None:
    """Asking for a response returns metadata even if the text is not wanted."""
    await _setup_integration(hass)

    config_dir = Path(hass.config.config_dir)
    pdf_path = pdf_factory(config_dir, "meta.pdf")

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: str(pdf_path),
            CONF_OUTPUT_FILE: "out/meta.txt",
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "text" not in response
    assert "error" not in response
    assert response["pages"] == 1
    assert response["output_file"] == str(config_dir / "out" / "meta.txt")


async def test_page_selection(hass: HomeAssistant, pdf_factory, tmp_path: Path) -> None:
    """Only selected pages are converted."""
    await _setup_integration(hass)

    config_dir = Path(hass.config.config_dir)
    pdf_path = pdf_factory(config_dir, "pages.pdf", pages=2)

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: str(pdf_path),
            CONF_PAGES: "2",
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "Page 2" in response["text"]
    assert "Hello from PDF" not in response["text"]
    assert response["pages"] == 1
    assert response["total_pages"] == 2


async def test_url_download(
    hass: HomeAssistant, pdf_factory, tmp_path: Path, aioclient_mock
) -> None:
    """A PDF can be downloaded from a URL."""
    await _setup_integration(hass)

    pdf_path = pdf_factory(tmp_path)
    aioclient_mock.get(
        "https://example.com/document.pdf",
        content=pdf_path.read_bytes(),
        headers={"Content-Type": "application/pdf"},
    )

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: "https://example.com/document.pdf",
            CONF_OUTPUT_FILE: "url/result.txt",
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "Alice" in response["text"]

    output_path = Path(hass.config.config_dir) / "url" / "result.txt"
    assert response["output_file"] == str(output_path)
    assert "Alice" in output_path.read_text(encoding="utf-8")


async def test_url_download_rejects_non_pdf(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """URLs returning something other than a PDF return an error."""
    await _setup_integration(hass)

    aioclient_mock.get(
        "https://example.com/document.pdf",
        text="<html>not a PDF</html>",
        headers={"Content-Type": "text/html"},
    )

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: "https://example.com/document.pdf",
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert response["error"].startswith("No es un PDF")
    assert "text" not in response


async def test_url_download_http_error(hass: HomeAssistant, aioclient_mock) -> None:
    """HTTP errors are returned as an error message."""
    await _setup_integration(hass)

    aioclient_mock.get("https://example.com/document.pdf", status=404, text="Not found")

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: "https://example.com/document.pdf",
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "No he podido obtener el fichero" in response["error"]
    assert "404" in response["error"]


async def test_invalid_url_scheme_returns_error(hass: HomeAssistant) -> None:
    """Unsupported URL schemes return an error response."""
    await _setup_integration(hass)

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: "ftp://example.com/document.pdf",
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "Solo se admiten URLs http o https" in response["error"]


async def test_no_text_pdf_returns_error(hass: HomeAssistant, pdf_factory) -> None:
    """A PDF without a text layer returns a clear error."""
    await _setup_integration(hass)

    config_dir = Path(hass.config.config_dir)
    pdf_path = pdf_factory(config_dir, "scanned.pdf", with_text=False)

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: str(pdf_path),
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert response["error"].startswith("No contiene texto")


async def test_requires_output_or_response(hass: HomeAssistant) -> None:
    """At least one result must be requested."""
    await _setup_integration(hass)

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {CONF_SOURCE: "/config/missing.pdf"},
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "output_file" in response["error"]
    assert "return_text" in response["error"]


async def test_rejects_path_outside_allowed_dirs(hass: HomeAssistant) -> None:
    """Paths outside the allowed directories return an error."""
    await _setup_integration(hass)

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: "/etc/passwd",
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "no está permitida" in response["error"]


async def test_rejects_source_as_output(hass: HomeAssistant, pdf_factory) -> None:
    """The output file cannot overwrite the source PDF."""
    await _setup_integration(hass)

    config_dir = Path(hass.config.config_dir)
    pdf_path = pdf_factory(config_dir, "same.pdf")

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: str(pdf_path),
            CONF_OUTPUT_FILE: str(pdf_path),
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "el mismo fichero" in response["error"]


async def test_error_raises_without_requested_response(
    hass: HomeAssistant,
) -> None:
    """Errors still raise when the caller does not ask for a response."""
    await _setup_integration(hass)

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_CONVERT,
            {
                CONF_SOURCE: "/config/missing.pdf",
                CONF_RETURN_TEXT: True,
            },
            blocking=True,
        )


async def test_encrypted_pdf_password(hass: HomeAssistant, pdf_factory) -> None:
    """The password field unlocks encrypted PDFs."""
    await _setup_integration(hass)

    config_dir = Path(hass.config.config_dir)
    pdf_path = pdf_factory(config_dir, "secret.pdf", encrypt="secret")

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: str(pdf_path),
            CONF_PASSWORD: "secret",
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "Alice" in response["text"]

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_CONVERT,
        {
            CONF_SOURCE: str(pdf_path),
            CONF_PASSWORD: "wrong",
            CONF_RETURN_TEXT: True,
        },
        blocking=True,
        return_response=True,
    )

    assert response is not None
    assert "contraseña" in response["error"]


async def test_service_is_removed_on_unload(hass: HomeAssistant) -> None:
    """The service is unregistered when the entry is unloaded."""
    entry = await _setup_integration(hass)
    assert hass.services.has_service(DOMAIN, SERVICE_CONVERT)

    await hass.config_entries.async_unload(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, SERVICE_CONVERT)
