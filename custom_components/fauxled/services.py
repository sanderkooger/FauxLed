"""The services of FauxLed. Each one acts on the light entities of the strips it is given."""

from datetime import timedelta
from typing import Any

import voluptuous as vol
from homeassistant.components.light.const import DOMAIN as LIGHT_DOMAIN
from homeassistant.core import HomeAssistant, SupportsResponse, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_platform_entity_service

from fauxled.effect import TOPS
from fauxled.engine import MAX_SPEED, MIN_SPEED
from fauxled.native import DIRECTIONS, MAX_SECONDS, MIN_SECONDS
from fauxled.playlist import MAX_ENTRIES, MAX_MS, MIN_MS

from .const import DOMAIN
from .self_test import SWEEP_SECONDS


def _whole(low: int, high: int) -> vol.All:
    return vol.All(vol.Coerce(int), vol.Range(min=low, max=high))


def _number(low: float, high: float) -> vol.All:
    return vol.All(vol.Coerce(float), vol.Range(min=low, max=high))


# The controls of an effect, with the names and the scales of WLED. The sliders go up to 255, except
# the third custom one, which goes up to 31.
_SLIDERS = {name: _whole(0, TOPS[name]) for name in ("speed", "intensity")}
_CUSTOM_SLIDERS = {
    vol.Optional(name): _whole(0, TOPS[name]) for name in ("custom1", "custom2", "custom3")
}
_CHECKBOXES = {vol.Optional(name): cv.boolean for name in ("check1", "check2", "check3")}
_COLOR = vol.All(vol.Coerce(tuple), vol.ExactSequence((cv.byte,) * 3))
_COLORS = {vol.Optional(name): _COLOR for name in ("color1", "color2", "color3")}
_DURATION = vol.All(
    cv.positive_time_period,
    vol.Range(min=timedelta(milliseconds=MIN_MS), max=timedelta(milliseconds=MAX_MS)),
)

_ENTRY = vol.Schema(
    {
        vol.Required("effect"): cv.string,
        vol.Optional("duration", default=timedelta(seconds=10)): _DURATION,  # WLED's default
        vol.Optional("palette"): cv.string,
        **{vol.Optional(name): slider for name, slider in _SLIDERS.items()},
        **_CUSTOM_SLIDERS,
        **_CHECKBOXES,
        **_COLORS,
        vol.Optional("seconds_per_spot"): _number(MIN_SECONDS, MAX_SECONDS),
        vol.Optional("direction"): vol.In(DIRECTIONS),
    }
)

# The fields of every service; `set_effect` calls `StripLight.async_set_effect`, and so on.
_SERVICES: dict[str, dict[Any, Any]] = {
    "set_effect": {vol.Required("effect"): cv.string},
    "next_effect": {},
    "previous_effect": {},
    "set_speed": {
        vol.Optional("speed"): _SLIDERS["speed"],
        vol.Optional("master_speed"): _number(MIN_SPEED, MAX_SPEED),
    },
    "set_intensity": {vol.Required("intensity"): _SLIDERS["intensity"]},
    "set_palette": {vol.Required("palette"): cv.string},
    "set_colors": _COLORS,
    "set_custom_sliders": _CUSTOM_SLIDERS,
    "set_checkboxes": _CHECKBOXES,
    "start_playlist": {
        vol.Required("entries"): vol.All(
            cv.ensure_list, vol.Length(min=1, max=MAX_ENTRIES), [_ENTRY]
        ),
        vol.Optional("repeat", default=0): _whole(0, 1000),
        vol.Optional("transition"): _number(0, 3600),
    },
    "stop_playlist": {},
    "self_test": {
        vol.Optional("effects"): vol.All(cv.ensure_list, vol.Length(min=1), [cv.string]),
        vol.Optional("duration", default=timedelta(seconds=SWEEP_SECONDS)): _DURATION,
    },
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
