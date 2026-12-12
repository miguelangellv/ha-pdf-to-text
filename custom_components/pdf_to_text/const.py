"""Constants for the PDF to Text integration."""

from __future__ import annotations

DOMAIN = "pdf_to_text"
NAME = "PDF to Text"

SERVICE_CONVERT = "convert"

CONF_SOURCE = "source"
CONF_OUTPUT_FILE = "output_file"
CONF_RETURN_TEXT = "return_text"
CONF_PAGES = "pages"
CONF_PASSWORD = "password"

DEFAULT_RETURN_TEXT = False

DOWNLOAD_TIMEOUT = 60
MAX_DOWNLOAD_SIZE = 50 * 1024 * 1024
