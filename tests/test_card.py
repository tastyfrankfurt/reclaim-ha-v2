"""Tests for serving the dashboard card."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.reclaim_heatpump.card import (
    CARD_FILE,
    CARD_URL_BASE,
    async_register_card,
)
from custom_components.reclaim_heatpump.const import DOMAIN

ADD_JS = "custom_components.reclaim_heatpump.card.add_extra_js_url"


async def test_card_served_and_loaded(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    assert await async_setup_component(hass, "http", {})
    # The real frontend needs the frontend package, which tests don't install.
    hass.config.components.add("frontend")

    with patch(ADD_JS) as add_js:
        assert await async_setup_component(hass, DOMAIN, {})
        await async_register_card(hass)  # a second call does nothing

    add_js.assert_called_once()
    url = add_js.call_args.args[1]
    assert url.startswith(f"{CARD_URL_BASE}/{CARD_FILE}?v=")

    client = await hass_client()
    response = await client.get(url)
    assert response.status == 200
    body = await response.text()
    assert "customElements.define(CARD_TYPE" in body
    assert "window.customCards" in body


async def test_card_skipped_without_frontend(hass: HomeAssistant) -> None:
    with patch(ADD_JS) as add_js:
        assert await async_setup_component(hass, DOMAIN, {})
    add_js.assert_not_called()
