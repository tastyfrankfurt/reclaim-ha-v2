"""Config flow: enter the device ID, get a certificate, check the device answers."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .api import (
    Credentials,
    DeviceId,
    InvalidDeviceId,
    ProvisioningError,
    ReclaimClient,
    provision_credentials,
)
from .const import (
    CONF_CERTIFICATE,
    CONF_CERTIFICATE_ID,
    CONF_DEVICE_ID,
    CONF_PRIVATE_KEY,
    DOMAIN,
)
from .coordinator import build_ssl_context

_LOGGER = logging.getLogger(__name__)

PROBE_TIMEOUT = 30


async def probe_device(
    device: DeviceId, credentials: Credentials, ssl_context_factory
) -> bool:
    """Connect and wait for the controller to report its registers."""
    answered = asyncio.Event()
    client = ReclaimClient(
        device,
        await ssl_context_factory(),
        lambda snapshot, changed: answered.set(),
        lambda connected: None,
    )
    client.start()
    try:
        async with asyncio.timeout(PROBE_TIMEOUT):
            await answered.wait()
    except TimeoutError:
        return False
    finally:
        await client.stop()
    return True


class ReclaimConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a Reclaim heat pump."""

    VERSION = 1

    def __init__(self) -> None:
        """Keep a certificate between retries so we don't request a new one each time."""
        self._credentials: Credentials | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the device ID."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                device = DeviceId.parse(user_input[CONF_DEVICE_ID])
            except InvalidDeviceId:
                errors[CONF_DEVICE_ID] = "invalid_device_id"
            else:
                await self.async_set_unique_id(device.decimal)
                self._abort_if_unique_id_configured()
                errors = await self._async_connect(device)
                if not errors:
                    assert self._credentials
                    return self.async_create_entry(
                        title=f"Reclaim heat pump {device.decimal[-4:]}",
                        data={
                            CONF_DEVICE_ID: device.decimal,
                            CONF_CERTIFICATE: self._credentials.certificate_pem,
                            CONF_PRIVATE_KEY: self._credentials.private_key_pem,
                            CONF_CERTIFICATE_ID: self._credentials.certificate_id,
                        },
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_DEVICE_ID): str}), user_input
            ),
            errors=errors,
        )

    async def _async_connect(self, device: DeviceId) -> dict[str, str]:
        if self._credentials is None:
            try:
                self._credentials = await provision_credentials(
                    async_get_clientsession(self.hass)
                )
            except ProvisioningError as err:
                _LOGGER.warning("Could not get a certificate: %s", err)
                return {"base": "cannot_provision"}

        credentials = self._credentials

        async def ssl_context():
            return await self.hass.async_add_executor_job(
                build_ssl_context,
                credentials.certificate_pem,
                credentials.private_key_pem,
            )

        if not await probe_device(device, credentials, ssl_context):
            return {"base": "no_response"}
        return {}
