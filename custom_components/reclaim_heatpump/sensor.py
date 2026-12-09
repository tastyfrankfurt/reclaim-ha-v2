"""Sensors: temperatures, power, energy and run status."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    REVOLUTIONS_PER_MINUTE,
    UnitOfElectricCurrent,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.registers import RUN_STATUS
from .coordinator import ReclaimConfigEntry
from .entity import ReclaimEntity


def _temperature(key: str, enabled: bool = False) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=enabled,
    )


def _speed(key: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        translation_key=key,
        native_unit_of_measurement=REVOLUTIONS_PER_MINUTE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    )


SENSORS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="run_status",
        translation_key="run_status",
        device_class=SensorDeviceClass.ENUM,
        options=sorted(set(RUN_STATUS.values())),
    ),
    _temperature("tank_temperature", enabled=True),
    _temperature("ambient_temperature", enabled=True),
    _temperature("water_inlet_temperature"),
    _temperature("water_outlet_temperature"),
    _temperature("discharge_temperature"),
    _temperature("suction_temperature"),
    _temperature("evaporator_temperature"),
    _temperature("case_temperature"),
    SensorEntityDescription(
        key="power",
        translation_key="power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="current",
        translation_key="current",
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="compressor_hours",
        translation_key="compressor_hours",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="compressor_starts",
        translation_key="compressor_starts",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    _speed("compressor_speed"),
    _speed("water_pump_speed"),
    _speed("fan_speed"),
)

ENERGY = SensorEntityDescription(
    key="energy",
    translation_key="energy",
    device_class=SensorDeviceClass.ENERGY,
    native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    state_class=SensorStateClass.TOTAL_INCREASING,
    suggested_display_precision=2,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ReclaimConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(ReclaimSensor(coordinator, description) for description in SENSORS),
            ReclaimEnergySensor(coordinator, ENERGY),
        ]
    )


class ReclaimSensor(ReclaimEntity, SensorEntity):
    """A value read from the controller."""

    @property
    def native_value(self):
        """Return the register value."""
        return self.register_value


class ReclaimEnergySensor(ReclaimEntity, SensorEntity):
    """Energy used, worked out from the power readings."""

    @property
    def available(self) -> bool:
        """The running total is always known."""
        return True

    @property
    def native_value(self) -> float:
        """Total kWh since the device was added."""
        return round(self.coordinator.energy_kwh, 4)
