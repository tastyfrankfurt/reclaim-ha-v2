"""Modbus register map of the Reclaim v2 controller.

Each register holds a 16 bit value. Temperatures are signed; some are stored in
half degrees. Timer start times and durations are stored as hours in the high
byte.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

# Values are translation keys; display names live in translations/en.json.
MODES: tuple[str, ...] = (
    "always_on",  # mode 1, 24 hours
    "off_peak_1",  # mode 2
    "off_peak_2",  # mode 3
    "solar_pv",  # mode 4
    "user_timers",  # mode 5
    "user_timers_temperature",  # mode 6
    "solar_pv_default_timer",  # mode 7
    "holiday",  # mode 8
)
MODE_OFFSET = 2  # mode 1 is stored as 2

WEEKDAYS: tuple[str, ...] = (
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
)

RUN_STATUS: dict[int, str] = {
    0: "off",
    1: "on",
    2: "boost",
    3: "legionella",
    4: "purging",
    5: "on_inactive",
    6: "boost_inactive",
    7: "legionella_inactive",
    8: "purging_inactive",
}


def _signed(raw: int) -> int:
    return raw - 0x10000 if raw & 0x8000 else raw


def _half_degrees(raw: int) -> float:
    return _signed(raw) / 2


def _to_half_degrees(value: float) -> int:
    return round(value * 2)


def _hours(raw: int) -> int:
    return raw >> 8


def _to_hours(value: int) -> int:
    return int(value) << 8


def _choice(options: tuple[str, ...], offset: int) -> Callable[[int], str]:
    def decode(raw: int) -> str:
        index = raw - offset
        if not 0 <= index < len(options):
            raise ValueError(f"unexpected value {raw}")
        return options[index]

    return decode


def _to_choice(options: tuple[str, ...], offset: int) -> Callable[[str], int]:
    return lambda value: options.index(value) + offset


def _identity(raw: int) -> int:
    return raw


@dataclass(frozen=True, slots=True)
class Register:
    """One value the controller exposes."""

    key: str
    address: int
    decode: Callable[[int], Any] = _identity
    encode: Callable[[Any], int] | None = None

    @property
    def writable(self) -> bool:
        """Whether the value can be changed."""
        return self.encode is not None


_ALL = (
    # live readings
    Register("run_status", 240, lambda raw: RUN_STATUS.get(raw, "off")),
    Register("compressor_running", 200, bool),
    Register("tank_temperature", 79, _half_degrees),
    Register("case_temperature", 50, _half_degrees),
    Register("water_outlet_temperature", 213, _signed),
    Register("water_inlet_temperature", 214, _signed),
    Register("discharge_temperature", 215, _signed),
    Register("suction_temperature", 216, _signed),
    Register("evaporator_temperature", 217, _signed),
    Register("ambient_temperature", 218, _signed),
    Register("compressor_speed", 219),
    Register("water_pump_speed", 220),
    Register("fan_speed", 221),
    Register("compressor_hours", 222),
    Register("compressor_starts", 223),
    Register("power", 225),
    Register("current", 226, lambda raw: raw / 1000),
    # settings
    Register(
        "mode",
        40964,
        _choice(MODES, MODE_OFFSET),
        _to_choice(MODES, MODE_OFFSET),
    ),
    Register("boost", 40990, bool, int),
    Register("mode5_timer1_start", 40971, _hours, _to_hours),
    Register("mode5_timer1_hours", 40972, _hours, _to_hours),
    Register("mode5_timer2_start", 40973, _hours, _to_hours),
    Register("mode5_timer2_hours", 40974, _hours, _to_hours),
    Register("mode5_timer2_on_below", 40975, _half_degrees, _to_half_degrees),
    Register("mode6_timer1_start", 40976, _hours, _to_hours),
    Register("mode6_timer1_hours", 40977, _hours, _to_hours),
    Register("mode6_timer2_start", 40991, _hours, _to_hours),
    Register("mode6_timer2_hours", 40992, _hours, _to_hours),
    Register("mode6_timer2_on_below", 40978, _half_degrees, _to_half_degrees),
    Register("mode6_timer2_off_above", 40979, _half_degrees, _to_half_degrees),
    Register("mode7_start", 40980, _hours, _to_hours),
    Register("mode7_hours", 40981, _hours, _to_hours),
    Register(
        "holiday_return_day", 41000, _choice(WEEKDAYS, 1), _to_choice(WEEKDAYS, 1)
    ),
    Register("holiday_return_hour", 41001, _hours, _to_hours),
)

REGISTERS: Mapping[str, Register] = MappingProxyType({r.key: r for r in _ALL})


class Snapshot:
    """Latest raw register values, decoded on access."""

    __slots__ = ("_raw",)

    def __init__(self, raw: Mapping[int, int] | None = None) -> None:
        """Wrap raw values keyed by register address."""
        self._raw: Mapping[int, int] = MappingProxyType(dict(raw or {}))

    def merged(self, changes: Mapping[int, int]) -> Snapshot:
        """Return a new snapshot with some registers updated."""
        return Snapshot({**self._raw, **changes})

    def get(self, key: str) -> Any:
        """Decoded value, or None if unknown or out of range."""
        register = REGISTERS[key]
        raw = self._raw.get(register.address)
        if raw is None:
            return None
        try:
            return register.decode(raw)
        except ValueError:
            return None

    def raw(self) -> dict[int, int]:
        """Copy of the raw values (for diagnostics)."""
        return dict(self._raw)

    def __contains__(self, key: str) -> bool:
        return REGISTERS[key].address in self._raw
