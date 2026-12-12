"""Water heater entity: tank temperature and operating mode in one card."""

from __future__ import annotations

from homeassistant.components.water_heater import (
    WaterHeaterEntity,
    WaterHeaterEntityDescription,
    WaterHeaterEntityFeature,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.registers import MODES
from .coordinator import ReclaimConfigEntry
from .entity import ReclaimEntity
from .helpers import command

WATER_HEATER = WaterHeaterEntityDescription(
    key="water_heater", translation_key="water_heater"
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ReclaimConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the water heater."""
    async_add_entities([ReclaimWaterHeater(entry.runtime_data, WATER_HEATER)])


class ReclaimWaterHeater(ReclaimEntity, WaterHeaterEntity):
    """The hot water tank."""

    _attr_name = None  # use the device name
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    # Older Home Assistant versions read the old name instead. Because this
    # class defines the native name too, newer versions use the native one
    # and log no deprecation warning.
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = WaterHeaterEntityFeature.OPERATION_MODE
    _attr_operation_list = list(MODES)

    @property
    def available(self) -> bool:
        """Available once the tank temperature is known."""
        data = self.coordinator.data
        return (
            self.coordinator.connected
            and data is not None
            and "tank_temperature" in data
        )

    @property
    def native_current_temperature(self) -> float | None:
        """Temperature at the tank sensor."""
        data = self.coordinator.data
        return data.get("tank_temperature") if data else None

    @property
    def current_temperature(self) -> float | None:
        """Same value, for Home Assistant versions before the native API."""
        return self.native_current_temperature

    @property
    def current_operation(self) -> str | None:
        """Current operating mode."""
        return self.coordinator.data.get("mode") if self.coordinator.data else None

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        """Change the operating mode."""
        await command(self.coordinator, "mode", operation_mode)
