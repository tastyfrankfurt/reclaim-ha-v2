"""MQTT connection to a Reclaim v2 controller through AWS IoT."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import contextlib
import json
import logging
import ssl
from typing import Any

import aiomqtt

from .device_id import DeviceId
from .registers import REGISTERS, Snapshot

_LOGGER = logging.getLogger(__name__)

MQTT_HOST = "a254daig9zo2wn-ats.iot.ap-southeast-2.amazonaws.com"
MQTT_PORT = 8883
READ_ALL = {"messageId": "read", "modbusReg": 1, "modbusVal": [1]}
MIN_BACKOFF = 5
MAX_BACKOFF = 300


def parse_message(payload: bytes | str) -> dict[int, int] | None:
    """Turn a controller message into {register address: raw value}."""
    try:
        message = json.loads(payload)
        kind = message["messageId"]
        values = message["modbusVal"]
        if kind == "read" and message["modbusReg"] == 1:
            # a full dump: [address, value, address, value, ...]
            return {
                int(values[i]): int(values[i + 1]) for i in range(0, len(values) - 1, 2)
            }
        if kind == "write" and len(values) == 1:
            # acknowledgement of a single register write
            return {int(message["modbusReg"]): int(values[0])}
    except (ValueError, KeyError, TypeError, IndexError):
        pass
    _LOGGER.debug("Ignoring message: %s", payload)
    return None


class ReclaimClient:
    """Keeps an MQTT session open and tracks the controller's registers."""

    def __init__(
        self,
        device: DeviceId,
        ssl_context: ssl.SSLContext,
        on_update: Callable[[Snapshot, frozenset[int]], None],
        on_connection: Callable[[bool], None],
    ) -> None:
        """Set up the client; call start() to connect."""
        self._device = device
        self._ssl_context = ssl_context
        self._on_update = on_update
        self._on_connection = on_connection
        self._mqtt: aiomqtt.Client | None = None
        self._task: asyncio.Task | None = None
        self.snapshot = Snapshot()
        self.connected = False

    def start(self) -> None:
        """Start connecting in the background."""
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="reclaim mqtt")

    async def stop(self) -> None:
        """Disconnect and stop reconnecting."""
        if self._task is None:
            return
        self._task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    async def request_refresh(self) -> None:
        """Ask the controller to send all register values."""
        await self._publish(READ_ALL)

    async def write(self, key: str, value: Any) -> None:
        """Change a setting. The new value arrives as an acknowledgement."""
        register = REGISTERS[key]
        if register.encode is None:
            raise ValueError(f"{key} is read-only")
        await self._publish(
            {
                "messageId": "write",
                "modbusReg": register.address,
                "modbusVal": [register.encode(value)],
            }
        )

    async def _publish(self, message: dict) -> None:
        if self._mqtt is None or not self.connected:
            raise ConnectionError("Not connected to the Reclaim cloud service")
        await self._mqtt.publish(self._device.command_topic, json.dumps(message), qos=1)

    def _set_connected(self, connected: bool) -> None:
        if connected != self.connected:
            self.connected = connected
            self._on_connection(connected)

    async def _run(self) -> None:
        backoff = MIN_BACKOFF
        while True:
            try:
                async with aiomqtt.Client(
                    hostname=MQTT_HOST,
                    port=MQTT_PORT,
                    tls_context=self._ssl_context,
                    keepalive=60,
                ) as mqtt:
                    self._mqtt = mqtt
                    await mqtt.subscribe(self._device.status_topic, qos=1)
                    self._set_connected(True)
                    backoff = MIN_BACKOFF
                    await self.request_refresh()
                    async for message in mqtt.messages:
                        self._handle(message.payload)
            except aiomqtt.MqttError as err:
                _LOGGER.info(
                    "Reclaim connection lost (%s); retrying in %ss", err, backoff
                )
            finally:
                self._mqtt = None
                self._set_connected(False)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF)

    def _handle(self, payload: Any) -> None:
        changes = parse_message(payload)
        if changes:
            self.snapshot = self.snapshot.merged(changes)
            self._on_update(self.snapshot, frozenset(changes))
