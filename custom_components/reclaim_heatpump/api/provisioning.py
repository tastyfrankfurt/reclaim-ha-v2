"""Obtain an AWS IoT client certificate for talking to the controller.

The vendor's mobile app uses an unauthenticated Amazon Cognito identity, which
is allowed to create an AWS IoT certificate and attach the vendor's policy to
it. We do the same with plain HTTPS calls, signed with AWS Signature V4, so no
AWS SDK is needed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import hmac
import json
from typing import Any
from urllib.parse import quote

import aiohttp

REGION = "ap-southeast-2"
IDENTITY_POOL_ID = "ap-southeast-2:e04c5d62-0c40-4eac-a343-27d5f76c4920"
IOT_POLICY = "pswpolicy"
COGNITO_URL = f"https://cognito-identity.{REGION}.amazonaws.com/"
IOT_HOST = f"iot.{REGION}.amazonaws.com"
TIMEOUT = aiohttp.ClientTimeout(total=30)


class ProvisioningError(Exception):
    """Could not obtain a certificate."""


@dataclass(frozen=True)
class Credentials:
    """Client certificate and private key for the MQTT connection."""

    certificate_pem: str
    private_key_pem: str
    certificate_id: str


@dataclass(frozen=True)
class _AwsKeys:
    access_key: str
    secret_key: str
    session_token: str


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def sign_request(
    method: str,
    host: str,
    path: str,
    query: dict[str, str],
    body: bytes,
    keys: _AwsKeys,
    service: str,
    now: datetime,
) -> dict[str, str]:
    """Return the headers for an AWS Signature V4 signed request."""
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date = amz_date[:8]
    payload_hash = hashlib.sha256(body).hexdigest()
    headers = {
        "host": host,
        "x-amz-date": amz_date,
        "x-amz-security-token": keys.session_token,
    }
    signed_names = ";".join(sorted(headers))
    canonical_headers = "".join(f"{k}:{headers[k]}\n" for k in sorted(headers))
    canonical_query = "&".join(
        f"{quote(k, safe='-_.~')}={quote(v, safe='-_.~')}"
        for k, v in sorted(query.items())
    )
    canonical_request = "\n".join(
        [
            method,
            quote(path, safe="/-_.~"),
            canonical_query,
            canonical_headers,
            signed_names,
            payload_hash,
        ]
    )
    scope = f"{date}/{REGION}/{service}/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical_request.encode()).hexdigest(),
        ]
    )
    key = _hmac(f"AWS4{keys.secret_key}".encode(), date)
    for part in (REGION, service, "aws4_request"):
        key = _hmac(key, part)
    signature = hmac.new(key, string_to_sign.encode(), hashlib.sha256).hexdigest()
    return {
        "X-Amz-Date": amz_date,
        "X-Amz-Security-Token": keys.session_token,
        "Authorization": (
            f"AWS4-HMAC-SHA256 Credential={keys.access_key}/{scope}, "
            f"SignedHeaders={signed_names}, Signature={signature}"
        ),
    }


async def _cognito(session: aiohttp.ClientSession, action: str, body: dict) -> Any:
    async with session.post(
        COGNITO_URL,
        data=json.dumps(body),
        headers={
            "Content-Type": "application/x-amz-json-1.1",
            "X-Amz-Target": f"AWSCognitoIdentityService.{action}",
        },
        timeout=TIMEOUT,
    ) as resp:
        if resp.status != 200:
            raise ProvisioningError(f"Cognito {action} failed: HTTP {resp.status}")
        return await resp.json(content_type=None)


async def _iot(
    session: aiohttp.ClientSession,
    keys: _AwsKeys,
    method: str,
    path: str,
    query: dict[str, str],
    body: dict | None,
) -> Any:
    payload = json.dumps(body).encode() if body is not None else b""
    headers = sign_request(
        method, IOT_HOST, path, query, payload, keys, "iot", datetime.now(UTC)
    )
    headers["Content-Type"] = "application/json"
    async with session.request(
        method,
        f"https://{IOT_HOST}{path}",
        params=query,
        data=payload,
        headers=headers,
        timeout=TIMEOUT,
    ) as resp:
        if resp.status != 200:
            raise ProvisioningError(f"AWS IoT {path} failed: HTTP {resp.status}")
        return await resp.json(content_type=None)


async def provision_credentials(session: aiohttp.ClientSession) -> Credentials:
    """Create and activate a new client certificate."""
    try:
        identity = await _cognito(
            session, "GetId", {"IdentityPoolId": IDENTITY_POOL_ID}
        )
        creds = (
            await _cognito(
                session,
                "GetCredentialsForIdentity",
                {"IdentityId": identity["IdentityId"]},
            )
        )["Credentials"]
        keys = _AwsKeys(creds["AccessKeyId"], creds["SecretKey"], creds["SessionToken"])

        cert = await _iot(
            session,
            keys,
            "POST",
            "/keys-and-certificate",
            {"setAsActive": "true"},
            None,
        )
        await _iot(
            session,
            keys,
            "PUT",
            f"/target-policies/{IOT_POLICY}",
            {},
            {"target": cert["certificateArn"]},
        )
    except (aiohttp.ClientError, TimeoutError, KeyError) as err:
        raise ProvisioningError(str(err) or type(err).__name__) from err

    return Credentials(
        certificate_pem=cert["certificatePem"],
        private_key_pem=cert["keyPair"]["PrivateKey"],
        certificate_id=cert["certificateId"],
    )
