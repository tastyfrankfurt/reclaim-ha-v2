"""Parsing and validation of the 17 digit device ID printed on the controller."""

from __future__ import annotations

from dataclasses import dataclass

# The ID is a decimal number whose hexadecimal form ends in a CRC-8 checksum
# (polynomial 0x2F, initial value 0) computed over the ASCII hex digits before it.
_CRC_POLY = 0x2F
_MIN_HEX_DIGITS = 14


class InvalidDeviceId(ValueError):
    """The text is not a valid controller ID."""


def _crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ _CRC_POLY) if crc & 0x80 else (crc << 1)
            crc &= 0xFF
    return crc


@dataclass(frozen=True)
class DeviceId:
    """A validated controller ID."""

    decimal: str

    @classmethod
    def parse(cls, text: str) -> DeviceId:
        """Validate the ID as typed by the user (spaces and dashes are ignored)."""
        digits = "".join(ch for ch in text if ch not in " -")
        if len(digits) != 17 or not digits.isdigit():
            raise InvalidDeviceId("The device ID must be 17 digits")
        hex_digits = format(int(digits), "x").zfill(_MIN_HEX_DIGITS)
        body, check = hex_digits[:-2], int(hex_digits[-2:], 16)
        if _crc8(body.encode("ascii")) != check:
            raise InvalidDeviceId("The device ID checksum does not match")
        return cls(digits)

    @property
    def mqtt_name(self) -> str:
        """Name the controller uses in its MQTT topics."""
        return "dontek" + format(int(self.decimal), "x").zfill(_MIN_HEX_DIGITS)[:-2]

    @property
    def status_topic(self) -> str:
        """Topic the controller publishes register values to."""
        return f"{self.mqtt_name}/status/psw"

    @property
    def command_topic(self) -> str:
        """Topic the controller listens for commands on."""
        return f"{self.mqtt_name}/cmd/psw"
