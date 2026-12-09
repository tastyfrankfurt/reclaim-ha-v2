"""Shared fixtures."""

from __future__ import annotations

from collections.abc import Callable
from unittest.mock import patch

import pytest

from custom_components.reclaim_heatpump.api import Snapshot
from custom_components.reclaim_heatpump.api.device_id import _crc8

pytest_plugins = "pytest_homeassistant_custom_component"


def make_device_id(seed: int = 0x1234567890AB) -> str:
    """Build a valid 17 digit device ID with the right checksum."""
    while True:
        body = format(seed, "x").zfill(12)
        value = int(body + format(_crc8(body.encode()), "02x"), 16)
        if len(str(value)) == 17:
            return str(value)
        seed += 0x10000000000


DEVICE_ID = make_device_id(0x0E1234567890)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow loading the integration from custom_components."""
    return


class FakeClient:
    """Stands in for ReclaimClient without any network."""

    instances: list[FakeClient] = []

    def __init__(self, device, ssl_context, on_update, on_connection) -> None:
        self.device = device
        self.on_update: Callable = on_update
        self.on_connection: Callable = on_connection
        self.snapshot = Snapshot()
        self.connected = False
        self.writes: list[tuple[str, object]] = []
        self.refreshes = 0
        self.stopped = False
        FakeClient.instances.append(self)

    def start(self) -> None:
        pass

    async def stop(self) -> None:
        self.stopped = True

    async def request_refresh(self) -> None:
        self.refreshes += 1

    async def write(self, key, value) -> None:
        self.writes.append((key, value))

    # test helpers
    def connect(self, connected: bool = True) -> None:
        self.connected = connected
        self.on_connection(connected)

    def push(self, raw: dict[int, int]) -> None:
        self.snapshot = self.snapshot.merged(raw)
        self.on_update(self.snapshot, frozenset(raw))


@pytest.fixture
def fake_client():
    """Patch the MQTT client and the TLS context."""
    FakeClient.instances.clear()
    with (
        patch(
            "custom_components.reclaim_heatpump.coordinator.ReclaimClient", FakeClient
        ),
        patch(
            "custom_components.reclaim_heatpump.coordinator.build_ssl_context",
            return_value=None,
        ),
    ):
        yield FakeClient
