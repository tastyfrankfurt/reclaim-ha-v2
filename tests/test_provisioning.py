"""Tests for certificate provisioning."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMockResponse,
)

from custom_components.reclaim_heatpump.api import (
    ProvisioningError,
    provision_credentials,
)
from custom_components.reclaim_heatpump.api.provisioning import COGNITO_URL, IOT_HOST

CERT = {
    "certificateArn": "arn:aws:iot:ap-southeast-2:1:cert/abc",
    "certificateId": "abc",
    "certificatePem": "-----BEGIN CERTIFICATE-----",
    "keyPair": {"PrivateKey": "-----BEGIN RSA PRIVATE KEY-----"},
}


async def test_provision(hass: HomeAssistant, aioclient_mock) -> None:
    # both Cognito calls go to the same URL; answer the second with credentials
    calls = []

    async def cognito(method, url, data):
        calls.append(data)
        if len(calls) == 1:
            return AiohttpClientMockResponse(method, url, json={"IdentityId": "id-1"})
        return AiohttpClientMockResponse(
            method,
            url,
            json={
                "Credentials": {
                    "AccessKeyId": "AK",
                    "SecretKey": "SK",
                    "SessionToken": "TOKEN",
                }
            },
        )

    aioclient_mock.post(COGNITO_URL, side_effect=cognito)
    aioclient_mock.post(f"https://{IOT_HOST}/keys-and-certificate", json=CERT)
    aioclient_mock.put(f"https://{IOT_HOST}/target-policies/pswpolicy", json={})

    creds = await provision_credentials(async_get_clientsession(hass))
    assert creds.certificate_id == "abc"
    assert creds.private_key_pem.startswith("-----BEGIN RSA")
    assert aioclient_mock.call_count == 4
    method, url, data, headers = aioclient_mock.mock_calls[2]
    assert url.query["setAsActive"] == "true"
    assert headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=AK/")
    assert headers["X-Amz-Security-Token"] == "TOKEN"
    method, url, data, headers = aioclient_mock.mock_calls[3]
    assert method == "PUT"
    assert b"arn:aws:iot:ap-southeast-2:1:cert/abc" in data


async def test_provision_failure(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.post(COGNITO_URL, status=400)
    with pytest.raises(ProvisioningError):
        await provision_credentials(async_get_clientsession(hass))
