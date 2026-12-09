"""Timer start times (whole hours only)."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity, TimeEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import ReclaimConfigEntry
from .entity import ReclaimEntity
from .helpers import command

TIMES = tuple(
    TimeEntityDescription(
        key=key,
        translation_key=key,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    )
    for key in (
        "mode5_timer1_start",
        "mode5_timer2_start",
        "mode6_timer1_start",
        "mode6_timer2_start",
        "mode7_start",
        "holiday_return_hour",
    )
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ReclaimConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the time entities."""
    async_add_entities(ReclaimTime(entry.runtime_data, d) for d in TIMES)


class ReclaimTime(ReclaimEntity, TimeEntity):
    """A timer start time."""

    @property
    def native_value(self) -> time | None:
        """Return the start time."""
        hour = self.register_value
        return None if hour is None or not 0 <= hour <= 23 else time(hour=hour)

    async def async_set_value(self, value: time) -> None:
        """Change the start time."""
        if value.minute or value.second:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="whole_hours_only"
            )
        await command(self.coordinator, self.entity_description.key, value.hour)
