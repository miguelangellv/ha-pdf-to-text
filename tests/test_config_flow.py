"""Tests for the config flow."""

from __future__ import annotations

from homeassistant import data_entry_flow
from homeassistant.core import HomeAssistant

from custom_components.pdf_to_text.const import DOMAIN


async def test_single_instance_config_flow(hass: HomeAssistant) -> None:
    """The integration can be added once and aborts on a second attempt."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "PDF to Text"

    second = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )

    assert second["type"] is data_entry_flow.FlowResultType.ABORT
    assert second["reason"] == "single_instance_allowed"
