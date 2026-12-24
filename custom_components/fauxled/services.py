"""The services of FauxLed. Each one acts on the light entities of the strips it is given."""

from typing import Any

import voluptuous as vol
from homeassistant.components.light.const import DOMAIN as LIGHT_DOMAIN
from homeassistant.core import HomeAssistant, SupportsResponse, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_platform_entity_service

from fauxled.engine import MAX_SPEED, MIN_SPEED

from .const import DOMAIN

_SLIDER = vol.All(vol.Coerce(int), vol.Range(min=0, max=255))  # the scale of WLED's sliders

# The fields of every service; `set_effect` calls `StripLight.async_set_effect`, and so on.
_SERVICES: dict[str, dict[Any, Any]] = {
    "set_effect": {vol.Required("effect"): cv.string},
    "next_effect": {},
    "set_speed": {
        vol.Optional("speed"): _SLIDER,
        vol.Optional("master_speed"): vol.All(
            vol.Coerce(float), vol.Range(min=MIN_SPEED, max=MAX_SPEED)
        ),
    },
    "set_intensity": {vol.Required("intensity"): _SLIDER},
    "set_palette": {vol.Required("palette"): cv.string},
    "self_test": {},
}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the services, once for all strips."""
    for name, fields in _SERVICES.items():
        async_register_platform_entity_service(
            hass,
            DOMAIN,
            name,
            entity_domain=LIGHT_DOMAIN,
            func=f"async_{name}",
            schema=fields,
            supports_response=(
                SupportsResponse.OPTIONAL if name == "self_test" else SupportsResponse.NONE
            ),
        )
