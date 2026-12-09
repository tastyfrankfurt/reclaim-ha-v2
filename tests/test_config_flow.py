"""Tests for the config flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.reclaim_heatpump.api import Credentials, ProvisioningError
from custom_components.reclaim_heatpump.const import DOMAIN

from .conftest import DEVICE_ID

CREDS = Credentials("cert-pem", "key-pem", "cert-id")
FLOW = "custom_components.reclaim_heatpump.config_flow"


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def test_success(hass: HomeAssistant) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    with (
        patch(
            f"{FLOW}.provision_credentials", AsyncMock(return_value=CREDS)
        ) as provision,
        patch(f"{FLOW}.probe_device", AsyncMock(return_value=True)),
        patch(
            "custom_components.reclaim_heatpump.async_setup_entry", return_value=True
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_id": DEVICE_ID}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "device_id": DEVICE_ID,
        "certificate": "cert-pem",
        "private_key": "key-pem",
        "certificate_id": "cert-id",
    }
    assert result["result"].unique_id == DEVICE_ID
    provision.assert_awaited_once()


async def test_invalid_id(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": "12345678901234567"}
    )
    assert result["errors"] == {"device_id": "invalid_device_id"}


async def test_no_response_then_retry_reuses_certificate(hass: HomeAssistant) -> None:
    result = await _start(hass)
    with (
        patch(
            f"{FLOW}.provision_credentials", AsyncMock(return_value=CREDS)
        ) as provision,
        patch(f"{FLOW}.probe_device", AsyncMock(side_effect=[False, True])),
        patch(
            "custom_components.reclaim_heatpump.async_setup_entry", return_value=True
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_id": DEVICE_ID}
        )
        assert result["errors"] == {"base": "no_response"}
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_id": DEVICE_ID}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    provision.assert_awaited_once()


async def test_provisioning_fails(hass: HomeAssistant) -> None:
    result = await _start(hass)
    with patch(
        f"{FLOW}.provision_credentials", AsyncMock(side_effect=ProvisioningError("x"))
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"device_id": DEVICE_ID}
        )
    assert result["errors"] == {"base": "cannot_provision"}


async def test_already_configured(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id=DEVICE_ID, data={}).add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": DEVICE_ID}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
