"""Coordinator that owns the controller connection, polling and energy total."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import os
import ssl
import tempfile

import certifi
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .api import REGISTERS, DeviceId, ReclaimClient, Snapshot
from .const import (
    CONF_CERTIFICATE,
    CONF_DEVICE_ID,
    CONF_PRIVATE_KEY,
    DOMAIN,
    ENERGY_MAX_GAP_SECONDS,
    POLL_IDLE_SECONDS,
    POLL_RUNNING_SECONDS,
)

_LOGGER = logging.getLogger(__name__)

type ReclaimConfigEntry = ConfigEntry[ReclaimCoordinator]

POWER_ADDRESS = REGISTERS["power"].address
STORAGE_VERSION = 1


def build_ssl_context(certificate_pem: str, private_key_pem: str) -> ssl.SSLContext:
    """Create a TLS context with the client certificate (run in an executor).

    Python can only load a certificate from files, so the PEMs are written to a
    private temporary directory and removed again straight away.
    """
    context = ssl.create_default_context(cafile=certifi.where())
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    with tempfile.TemporaryDirectory(prefix="reclaim-") as tmp:
        cert_path = os.path.join(tmp, "cert.pem")
        key_path = os.path.join(tmp, "key.pem")
        for path, content in (
            (cert_path, certificate_pem),
            (key_path, private_key_pem),
        ):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf8") as file:
                file.write(content)
        context.load_cert_chain(cert_path, key_path)
    return context


class ReclaimCoordinator(DataUpdateCoordinator[Snapshot]):
    """Pushes controller updates to entities."""

    config_entry: ReclaimConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ReclaimConfigEntry) -> None:
        """Set up; call async_start() to connect."""
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN)
        self.device = DeviceId.parse(entry.data[CONF_DEVICE_ID])
        self.client: ReclaimClient | None = None
        self.energy_kwh = 0.0
        self._last_power: tuple[datetime, float] | None = None
        self._store: Store[dict] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._poll_seconds: int | None = None
        self._cancel_poll: CALLBACK_TYPE | None = None

    @property
    def connected(self) -> bool:
        """Whether the cloud connection is up."""
        return self.client is not None and self.client.connected

    async def async_start(self) -> None:
        """Load the energy total, connect and start polling."""
        if stored := await self._store.async_load():
            self.energy_kwh = float(stored.get("energy_kwh", 0.0))
        context = await self.hass.async_add_executor_job(
            build_ssl_context,
            self.config_entry.data[CONF_CERTIFICATE],
            self.config_entry.data[CONF_PRIVATE_KEY],
        )
        self.client = ReclaimClient(
            self.device, context, self._handle_update, self._handle_connection
        )
        self.client.start()
        self._set_poll_interval(POLL_IDLE_SECONDS)

    async def async_stop(self) -> None:
        """Disconnect and save the energy total."""
        if self._cancel_poll:
            self._cancel_poll()
            self._cancel_poll = None
        if self.client:
            await self.client.stop()
        await self._store.async_save(self._stored())

    async def async_write(self, key: str, value) -> None:
        """Change a controller setting."""
        if self.client is None:
            raise ConnectionError("Not connected")
        await self.client.write(key, value)

    def _stored(self) -> dict:
        return {"energy_kwh": self.energy_kwh}

    @callback
    def _set_poll_interval(self, seconds: int) -> None:
        if seconds == self._poll_seconds and self._cancel_poll:
            return
        if self._cancel_poll:
            self._cancel_poll()
        self._poll_seconds = seconds
        self._cancel_poll = async_track_time_interval(
            self.hass,
            self._async_poll,
            timedelta(seconds=seconds),
            cancel_on_shutdown=True,
        )

    async def _async_poll(self, _now: datetime) -> None:
        if self.connected:
            try:
                await self.client.request_refresh()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Refresh request failed: %s", err)

    @callback
    def _handle_connection(self, connected: bool) -> None:
        if not connected:
            # don't count energy across an outage
            self._last_power = None
        self.async_update_listeners()

    @callback
    def _handle_update(self, snapshot: Snapshot, changed: frozenset[int]) -> None:
        if POWER_ADDRESS in changed:
            self._add_energy(float(snapshot.get("power") or 0))
        running = bool(snapshot.get("compressor_running")) or bool(
            snapshot.get("power")
        )
        self._set_poll_interval(POLL_RUNNING_SECONDS if running else POLL_IDLE_SECONDS)
        self.async_set_updated_data(snapshot)

    def _add_energy(self, watts: float) -> None:
        now = dt_util.utcnow()
        if self._last_power is not None:
            then, previous = self._last_power
            elapsed = (now - then).total_seconds()
            if 0 < elapsed <= ENERGY_MAX_GAP_SECONDS:
                # trapezoidal rule between the two readings
                self.energy_kwh += (previous + watts) / 2 * elapsed / 3_600_000
                self._store.async_delay_save(self._stored, 60)
        self._last_power = (now, watts)
