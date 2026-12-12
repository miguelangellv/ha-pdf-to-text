"""Shared test fixtures."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas as rl_canvas

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in all tests."""
    yield


@pytest.fixture
def pdf_factory() -> Callable[..., Path]:
    """Return a factory that writes small PDF fixtures."""

    def create(
        directory: Path,
        filename: str = "sample.pdf",
        *,
        pages: int = 1,
        with_text: bool = True,
        encrypt: str | None = None,
    ) -> Path:
        path = directory / filename
        pdf = rl_canvas.Canvas(str(path), encrypt=encrypt)

        for page_number in range(1, pages + 1):
            if with_text:
                pdf.setFont("Helvetica", 12)
                if page_number == 1:
                    pdf.drawString(72, 720, "Hello from PDF")
                    pdf.drawString(72, 700, "Name")
                    pdf.drawString(200, 700, "Age")
                    pdf.drawString(72, 680, "Alice")
                    pdf.drawString(200, 680, "30")
                    pdf.drawString(72, 660, "Bob")
                    pdf.drawString(200, 660, "25")
                else:
                    pdf.drawString(72, 720, f"Page {page_number}")
            pdf.showPage()

        pdf.save()
        return path

    return create
