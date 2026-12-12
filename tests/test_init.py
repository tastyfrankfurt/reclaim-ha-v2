"""Tests for setup, entities, commands and the energy total."""

from __future__ import annotations

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.reclaim_heatpump.const import DOMAIN

from .conftest import DEVICE_ID

ENTRY_DATA = {
    "device_id": DEVICE_ID,
    "certificate": "cert",
    "private_key": "key",
    "certificate_id": "abc",
}

FULL = {
    240: 1,  # on
    200: 1,  # compressor running
    79: 104,  # 52.0 C
    218: 18,
    225: 2000,
    40964: 2,  # mode 1
    40990: 0,
    40971: 9 << 8,
}

ENERGY = "sensor.reclaim_heat_pump_energy"
TANK = "sensor.reclaim_heat_pump_tank_temperature"
HEATER = "water_heater.reclaim_heat_pump"


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, data=ENTRY_DATA, unique_id=DEVICE_ID, title="Reclaim heat pump"
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_entities_and_availability(hass: HomeAssistant, fake_client) -> None:
    entry = await _setup(hass)
    client = fake_client.instances[-1]
    assert hass.states.get(TANK).state == STATE_UNAVAILABLE
    assert hass.states.get(ENERGY).state == "0.0"

    client.connect()
    client.push(FULL)
    await hass.async_block_till_done()

    assert hass.states.get(TANK).state == "52.0"
    assert hass.states.get("sensor.reclaim_heat_pump_run_status").state == "on"
    assert hass.states.get("binary_sensor.reclaim_heat_pump_heating").state == "on"
    assert (
        hass.states.get("select.reclaim_heat_pump_operating_mode").state == "always_on"
    )
    heater = hass.states.get(HEATER)
    assert heater.state == "always_on"
    assert heater.attributes["current_temperature"] == 52.0

    # a write acknowledgement only updates its own register
    client.push({40990: 1})
    await hass.async_block_till_done()
    assert hass.states.get("switch.reclaim_heat_pump_boost").state == "on"
    assert hass.states.get(TANK).state == "52.0"

    client.connect(False)
    await hass.async_block_till_done()
    assert hass.states.get(TANK).state == STATE_UNAVAILABLE
    assert hass.states.get(ENERGY).state != STATE_UNAVAILABLE

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert client.stopped


async def test_commands(
    hass: HomeAssistant, fake_client, entity_registry: er.EntityRegistry
) -> None:
    await _setup(hass)
    client = fake_client.instances[-1]
    client.connect()
    client.push(FULL)
    await hass.async_block_till_done()

    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.reclaim_heat_pump_boost"},
        blocking=True,
    )
    await hass.services.async_call(
        "water_heater",
        "set_operation_mode",
        {"entity_id": HEATER, "operation_mode": "holiday"},
        blocking=True,
    )
    assert client.writes == [("boost", True), ("mode", "holiday")]

    # timer entities are disabled by default
    entry = entity_registry.async_get("time.reclaim_heat_pump_mode_5_timer_1_start")
    assert entry is not None and entry.disabled


async def test_command_when_disconnected(hass: HomeAssistant, fake_client) -> None:
    await _setup(hass)
    client = fake_client.instances[-1]
    client.connect()
    client.push(FULL)
    await hass.async_block_till_done()

    async def fail(key, value):
        raise ConnectionError

    client.write = fail
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "switch",
            "turn_off",
            {"entity_id": "switch.reclaim_heat_pump_boost"},
            blocking=True,
        )


async def test_energy_total(
    hass: HomeAssistant, fake_client, freezer: FrozenDateTimeFactory
) -> None:
    entry = await _setup(hass)
    client = fake_client.instances[-1]
    client.connect()
    client.push(FULL)

    # one hour at a steady 2 kW, reported every 30 s
    for _ in range(120):
        freezer.tick(timedelta(seconds=30))
        client.push({225: 2000})
    await hass.async_block_till_done()
    assert float(hass.states.get(ENERGY).state) == pytest.approx(2.0, abs=1e-3)

    # ramp down from 2 kW to 0 over 30 s counts half
    freezer.tick(timedelta(seconds=30))
    client.push({225: 0})
    await hass.async_block_till_done()
    expected = 2.0 + 1000 * 30 / 3_600_000
    assert float(hass.states.get(ENERGY).state) == pytest.approx(expected, abs=1e-3)

    # an outage is not counted
    client.connect(False)
    freezer.tick(timedelta(hours=3))
    client.connect()
    client.push({225: 3000})
    await hass.async_block_till_done()
    assert float(hass.states.get(ENERGY).state) == pytest.approx(expected, abs=1e-3)

    # nor is a long gap without readings
    freezer.tick(timedelta(minutes=20))
    client.push({225: 3000})
    await hass.async_block_till_done()
    assert float(hass.states.get(ENERGY).state) == pytest.approx(expected, abs=1e-3)

    # the total survives a reload
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert float(hass.states.get(ENERGY).state) == pytest.approx(expected, abs=1e-3)


async def test_poll_interval_follows_compressor(
    hass: HomeAssistant, fake_client, freezer: FrozenDateTimeFactory
) -> None:
    await _setup(hass)
    client = fake_client.instances[-1]
    client.connect()
    client.push({**FULL, 200: 0, 225: 0})

    freezer.tick(timedelta(seconds=301))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert client.refreshes == 1

    client.push({200: 1, 225: 2000})
    for _ in range(4):
        freezer.tick(timedelta(seconds=31))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert client.refreshes == 5


async def test_time_entity_rejects_minutes(
    hass: HomeAssistant, fake_client, entity_registry
) -> None:
    entity_id = "time.reclaim_heat_pump_mode_5_timer_1_start"
    entity_registry.async_get_or_create(
        "time",
        DOMAIN,
        f"{DEVICE_ID}_mode5_timer1_start",
        suggested_object_id="reclaim_heat_pump_mode_5_timer_1_start",
    )
    await _setup(hass)
    client = fake_client.instances[-1]
    client.connect()
    client.push(FULL)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "09:00:00"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "time",
            "set_value",
            {"entity_id": entity_id, "time": "09:30:00"},
            blocking=True,
        )
    await hass.services.async_call(
        "time", "set_value", {"entity_id": entity_id, "time": "06:00:00"}, blocking=True
    )
    assert client.writes == [("mode5_timer1_start", 6)]


def test_water_heater_uses_native_temperature_api() -> None:
    """Newer Home Assistant warns unless the native names are on the class itself.

    It only skips the deprecation warning when the class that provides the old
    name also provides the native one, so both must live on ReclaimWaterHeater.
    """
    from custom_components.reclaim_heatpump.water_heater import ReclaimWaterHeater

    members = vars(ReclaimWaterHeater)
    assert "_attr_native_temperature_unit" in members
    assert "native_current_temperature" in members
