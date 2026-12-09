"""Shared helpers."""

from __future__ import annotations

from typing import Any

import aiomqtt
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .coordinator import ReclaimCoordinator


async def command(coordinator: ReclaimCoordinator, key: str, value: Any) -> None:
    """Send a setting to the controller, turning failures into a clear error."""
    try:
        await coordinator.async_write(key, value)
    except (ConnectionError, OSError, aiomqtt.MqttError) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="not_connected"
        ) from err
