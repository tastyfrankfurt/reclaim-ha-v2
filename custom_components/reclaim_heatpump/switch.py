"""Boost switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ReclaimConfigEntry
from .entity import ReclaimEntity
from .helpers import command

BOOST = SwitchEntityDescription(key="boost", translation_key="boost")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ReclaimConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the boost switch."""
    async_add_entities([ReclaimSwitch(entry.runtime_data, BOOST)])


class ReclaimSwitch(ReclaimEntity, SwitchEntity):
    """Heat the tank now, whatever the mode says."""

    @property
    def is_on(self) -> bool | None:
        """Return whether boost is on."""
        return self.register_value

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start boost."""
        await command(self.coordinator, self.entity_description.key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop boost."""
        await command(self.coordinator, self.entity_description.key, False)
