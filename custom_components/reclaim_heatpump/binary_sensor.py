"""Whether the compressor is running."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ReclaimConfigEntry
from .entity import ReclaimEntity

RUNNING = BinarySensorEntityDescription(
    key="compressor_running",
    translation_key="compressor_running",
    device_class=BinarySensorDeviceClass.RUNNING,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ReclaimConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensor."""
    async_add_entities([ReclaimBinarySensor(entry.runtime_data, RUNNING)])


class ReclaimBinarySensor(ReclaimEntity, BinarySensorEntity):
    """On while the heat pump is heating."""

    @property
    def is_on(self) -> bool | None:
        """Return whether the compressor runs."""
        return self.register_value
