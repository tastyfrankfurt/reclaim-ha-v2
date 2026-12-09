"""Diagnostics download (secrets and the device ID are redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import (
    CONF_CERTIFICATE,
    CONF_CERTIFICATE_ID,
    CONF_DEVICE_ID,
    CONF_PRIVATE_KEY,
)
from .coordinator import ReclaimConfigEntry

TO_REDACT = {CONF_CERTIFICATE, CONF_PRIVATE_KEY, CONF_CERTIFICATE_ID, CONF_DEVICE_ID}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ReclaimConfigEntry
) -> dict[str, Any]:
    """Return connection state and raw register values."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "connected": coordinator.connected,
        "energy_kwh": coordinator.energy_kwh,
        "registers": coordinator.data.raw() if coordinator.data else {},
    }
