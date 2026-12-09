"""Timer lengths and temperature thresholds for the timer modes."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import ReclaimConfigEntry
from .entity import ReclaimEntity
from .helpers import command


def _hours(key: str, minimum: int) -> NumberEntityDescription:
    return NumberEntityDescription(
        key=key,
        translation_key=key,
        native_min_value=minimum,
        native_max_value=12,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.HOURS,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    )


def _temperature(key: str, minimum: float, maximum: float) -> NumberEntityDescription:
    return NumberEntityDescription(
        key=key,
        translation_key=key,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_min_value=minimum,
        native_max_value=maximum,
        native_step=0.5,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        mode=NumberMode.BOX,
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
    )


NUMBERS = (
    _hours("mode5_timer1_hours", 3),
    _hours("mode5_timer2_hours", 0),
    _temperature("mode5_timer2_on_below", 25, 45),
    _hours("mode6_timer1_hours", 3),
    _hours("mode6_timer2_hours", 0),
    _temperature("mode6_timer2_on_below", 25, 45),
    _temperature("mode6_timer2_off_above", 55, 60),
    _hours("mode7_hours", 3),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ReclaimConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the numbers."""
    async_add_entities(ReclaimNumber(entry.runtime_data, d) for d in NUMBERS)


class ReclaimNumber(ReclaimEntity, NumberEntity):
    """A numeric timer setting."""

    @property
    def native_value(self) -> float | None:
        """Return the setting."""
        return self.register_value

    async def async_set_native_value(self, value: float) -> None:
        """Change the setting."""
        await command(self.coordinator, self.entity_description.key, value)
