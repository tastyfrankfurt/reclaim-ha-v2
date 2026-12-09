"""Operating mode and holiday return day."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.registers import MODES, WEEKDAYS
from .coordinator import ReclaimConfigEntry
from .entity import ReclaimEntity
from .helpers import command

SELECTS = (
    SelectEntityDescription(key="mode", translation_key="mode", options=list(MODES)),
    SelectEntityDescription(
        key="holiday_return_day",
        translation_key="holiday_return_day",
        options=list(WEEKDAYS),
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ReclaimConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the selects."""
    async_add_entities(ReclaimSelect(entry.runtime_data, d) for d in SELECTS)


class ReclaimSelect(ReclaimEntity, SelectEntity):
    """A setting with a fixed list of choices."""

    @property
    def current_option(self) -> str | None:
        """Return the current choice."""
        return self.register_value

    async def async_select_option(self, option: str) -> None:
        """Change the choice."""
        await command(self.coordinator, self.entity_description.key, option)
