"""Serves the card, and lets every page of Home Assistant load it (docs/adr/0021)."""

from hashlib import sha256
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

import fauxled

from .const import DOMAIN

_MODULE = Path(__file__).parent / "www" / "fauxled-card.js"
# The frontend keeps copies of its own of most of what it gets, but not of what is below /api. Up to
# 2026.10, it does so for ever if there is a directory called static, whatever version it asks for.
URL = f"/api/{DOMAIN}/{_MODULE.name}"


async def async_setup_card(hass: HomeAssistant) -> None:
    """Serve the card and announce it, if Home Assistant has a frontend. A strip works without."""
    if "frontend" not in hass.config.components:
        return
    await hass.http.async_register_static_paths([StaticPathConfig(URL, str(_MODULE), True)])
    content = await hass.async_add_executor_job(_MODULE.read_bytes)
    add_extra_js_url(hass, f"{URL}?v={fauxled.__version__}-{checksum(content)}")


def checksum(content: bytes) -> str:
    """Return what tells two files of the same version apart, as in a checkout.

    Browsers keep the card for a month, or until it has another address.
    """
    return sha256(content).hexdigest()[:8]
