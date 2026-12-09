"""Tests for the Home Assistant independent client package."""

from __future__ import annotations

import json

import pytest

from custom_components.reclaim_heatpump.api import DeviceId, InvalidDeviceId, Snapshot
from custom_components.reclaim_heatpump.api.client import parse_message
from custom_components.reclaim_heatpump.api.registers import REGISTERS

from .conftest import DEVICE_ID


def test_device_id_valid_and_topics() -> None:
    device = DeviceId.parse(f" {DEVICE_ID[:5]}-{DEVICE_ID[5:]} ")
    assert device.decimal == DEVICE_ID
    body = format(int(DEVICE_ID), "x").zfill(14)[:-2]
    assert device.status_topic == f"dontek{body}/status/psw"
    assert device.command_topic == f"dontek{body}/cmd/psw"


@pytest.mark.parametrize(
    "text",
    ["", "1234", "1234567890123456a", str(int(DEVICE_ID) + 1), "123456789012345678"],
)
def test_device_id_invalid(text: str) -> None:
    with pytest.raises(InvalidDeviceId):
        DeviceId.parse(text)


def test_register_decoding() -> None:
    snap = Snapshot(
        {
            79: 110,  # 55.0 C in half degrees
            218: 0xFFFE,  # -2 C
            50: 0xFFFF,  # -0.5 C
            40964: 2,  # mode 1
            40971: 7 << 8,  # 7 am
            41000: 1,  # Sunday
            240: 99,  # unknown status reads as off
            226: 2500,  # 2.5 A
        }
    )
    assert snap.get("tank_temperature") == 55.0
    assert snap.get("ambient_temperature") == -2
    assert snap.get("case_temperature") == -0.5
    assert snap.get("mode") == "always_on"
    assert snap.get("mode5_timer1_start") == 7
    assert snap.get("holiday_return_day") == "sunday"
    assert snap.get("run_status") == "off"
    assert snap.get("current") == 2.5
    assert snap.get("power") is None
    assert "power" not in snap


@pytest.mark.parametrize("raw", [0, 1, 10, 0xFFFF])
def test_unexpected_mode_is_unknown(raw: int) -> None:
    assert Snapshot({40964: raw}).get("mode") is None


def test_register_encoding() -> None:
    assert REGISTERS["mode"].encode("holiday") == 9
    assert REGISTERS["boost"].encode(True) == 1
    assert REGISTERS["mode5_timer1_start"].encode(7) == 7 << 8
    assert REGISTERS["mode6_timer2_off_above"].encode(57.5) == 115
    assert REGISTERS["holiday_return_day"].encode("saturday") == 7
    assert not REGISTERS["power"].writable


def test_snapshot_merge_keeps_other_values() -> None:
    snap = Snapshot({225: 1500, 40990: 0}).merged({40990: 1})
    assert snap.get("power") == 1500
    assert snap.get("boost") is True


def test_parse_messages() -> None:
    full = json.dumps(
        {"messageId": "read", "modbusReg": 1, "modbusVal": [79, 110, 225, 900]}
    )
    assert parse_message(full) == {79: 110, 225: 900}
    ack = json.dumps({"messageId": "write", "modbusReg": 40990, "modbusVal": [1]})
    assert parse_message(ack.encode()) == {40990: 1}
    assert parse_message("not json") is None
    assert parse_message(json.dumps({"messageId": "other"})) is None
