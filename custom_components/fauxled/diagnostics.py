"""The diagnostics of a strip, to be attached to a bug report (H6).

Such a file is often made public. So lights are given by their place in the strip instead of by
their name, which can say a lot about a home, and of an error only the type is shown.
"""

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

import fauxled

from .fixture import Fixture
from .runtime import FauxLedConfigEntry
from .self_test import milliseconds


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FauxLedConfigEntry
) -> dict[str, Any]:
    """Return everything that helps to explain what a strip does."""
    runtime = entry.runtime_data
    return {
        "version": fauxled.__version__,
        "on": runtime.on,
        "brightness": runtime.brightness,
        "strip": runtime.look,
        "delivery_mode": runtime.delivery_mode,
        "frame_rate": runtime.frame_rate,
        "tick_rate": round(runtime.tick_rate, 2),
        "lights": [_light(hass, fixture) for fixture in runtime.fixtures],
        "self_test": None if runtime.report is None else _without_names(runtime.report),
    }


def _light(hass: HomeAssistant, fixture: Fixture) -> dict[str, Any]:
    registered = er.async_get(hass).async_get(fixture.entity_id)
    capabilities = fixture.capabilities
    return {
        "integration": None if registered is None else registered.platform,
        "reachable": fixture.ready,
        "capabilities": None if capabilities is None else asdict(capabilities),
        "calibration": asdict(fixture.calibration),
        "sent": fixture.sent,
        "accepted": fixture.accepted,
        "answered": fixture.answered,
        "skipped": fixture.skipped,
        "dropped": fixture.dropped,
        "failed": fixture.failed,
        "latency_ms": milliseconds(fixture.latency),
        "max_latency_ms": milliseconds(max(fixture.latencies, default=None)),
        "all_colors_shown": not fixture.clipped,
        "last_error": _type_only(fixture.last_error),
    }


def _without_names(report: dict[str, Any]) -> dict[str, Any]:
    lights = [
        {**light, "entity_id": REDACTED, "last_error": _type_only(light["last_error"])}
        for light in report["lights"]
    ]
    return {**report, "lights": lights}


def _type_only(error: str | None) -> str | None:
    """Return an error without its message, in which there can be addresses and names."""
    return None if error is None else error.partition(":")[0]
