"""Tests for the MQTT client loop, with aiomqtt replaced by a fake broker."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import aiomqtt
import pytest

from custom_components.reclaim_heatpump.api import DeviceId, ReclaimClient

from .conftest import DEVICE_ID


class FakeBroker:
    def __init__(self) -> None:
        self.published: list[tuple[str, dict]] = []
        self.subscribed: list[str] = []
        self.inbox: asyncio.Queue = asyncio.Queue()
        self.sessions = 0
        self.fail_first = False

    def client(self, **kwargs):
        broker = self

        class Client:
            async def __aenter__(self):
                broker.sessions += 1
                if broker.fail_first and broker.sessions == 1:
                    raise aiomqtt.MqttError("refused")
                return self

            async def __aexit__(self, *exc):
                return False

            async def subscribe(self, topic, qos=0):
                broker.subscribed.append(topic)

            async def publish(self, topic, payload, qos=0):
                broker.published.append((topic, json.loads(payload)))

            @property
            def messages(self):
                async def gen():
                    while True:
                        item = await broker.inbox.get()
                        if isinstance(item, Exception):
                            raise item
                        yield SimpleNamespace(payload=json.dumps(item).encode())

                return gen()

        return Client()


@pytest.fixture
def broker():
    fake = FakeBroker()
    with (
        patch(
            "custom_components.reclaim_heatpump.api.client.aiomqtt.Client",
            side_effect=fake.client,
        ),
        patch("custom_components.reclaim_heatpump.api.client.MIN_BACKOFF", 0),
    ):
        yield fake


async def _settle() -> None:
    for _ in range(20):
        await asyncio.sleep(0)


async def test_session(broker: FakeBroker) -> None:
    device = DeviceId.parse(DEVICE_ID)
    updates, states = [], []
    client = ReclaimClient(
        device, None, lambda s, c: updates.append((s, c)), states.append
    )
    client.start()
    await _settle()

    assert broker.subscribed == [device.status_topic]
    assert states == [True]
    assert broker.published == [
        (device.command_topic, {"messageId": "read", "modbusReg": 1, "modbusVal": [1]})
    ]

    broker.inbox.put_nowait(
        {"messageId": "read", "modbusReg": 1, "modbusVal": [79, 100, 40990, 0]}
    )
    broker.inbox.put_nowait(
        {"messageId": "write", "modbusReg": 40990, "modbusVal": [1]}
    )
    await _settle()
    snapshot, changed = updates[-1]
    assert snapshot.get("tank_temperature") == 50.0
    assert snapshot.get("boost") is True
    assert changed == {40990}

    await client.write("mode", "holiday")
    assert broker.published[-1] == (
        device.command_topic,
        {"messageId": "write", "modbusReg": 40964, "modbusVal": [9]},
    )
    with pytest.raises(ValueError):
        await client.write("power", 5)

    # dropped connection reconnects and asks for a refresh again
    broker.inbox.put_nowait(aiomqtt.MqttError("gone"))
    await _settle()
    assert states == [True, False, True]
    assert broker.sessions == 2

    await client.stop()
    assert states[-1] is False
    with pytest.raises(ConnectionError):
        await client.request_refresh()


async def test_retry_after_failed_connect(broker: FakeBroker) -> None:
    broker.fail_first = True
    states = []
    client = ReclaimClient(
        DeviceId.parse(DEVICE_ID), None, lambda s, c: None, states.append
    )
    client.start()
    await _settle()
    assert broker.sessions == 2
    assert states == [True]
    await client.stop()
