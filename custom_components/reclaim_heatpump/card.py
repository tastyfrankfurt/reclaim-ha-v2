"""Serve the dashboard card and load it into the Home Assistant frontend."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

CARD_FILE = "reclaim-heatpump-card.js"
CARD_URL_BASE = f"/{DOMAIN}/frontend"
DATA_CARD_REGISTERED = f"{DOMAIN}_card_registered"


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the card's JavaScript and ask the frontend to load it.

    Runs once per Home Assistant start. Skipped when the web server or the
    frontend isn't running, such as in tests or a headless setup.
    """
    if hass.data.get(DATA_CARD_REGISTERED):
        return
    if hass.http is None or "frontend" not in hass.config.components:
        _LOGGER.debug("Frontend not loaded, not registering the dashboard card")
        return
    hass.data[DATA_CARD_REGISTERED] = True

    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL_BASE, str(Path(__file__).parent / "frontend"), True)]
    )
    # The version in the URL makes browsers fetch the new file after an update.
    version = (await async_get_integration(hass, DOMAIN)).version
    add_extra_js_url(hass, f"{CARD_URL_BASE}/{CARD_FILE}?v={version}")
