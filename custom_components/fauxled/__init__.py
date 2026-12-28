"""FauxLed for Home Assistant: a group of ordinary lights that behaves as one WLED strip."""

from . import _core  # noqa: F401 - makes `fauxled` importable, so it has to come first

# isort: split

from typing import Any

from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_registry import EventEntityRegistryUpdatedData
from homeassistant.helpers.event import async_track_entity_registry_updated_event
from homeassistant.helpers.typing import ConfigType

from .card import async_setup_card
from .const import CONF_CALIBRATION, CONF_FIXTURES, DOMAIN
from .runtime import FauxLedConfigEntry, Runtime
from .services import async_setup_services

PLATFORMS = [Platform.LIGHT, Platform.NUMBER, Platform.SELECT, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up what all strips share: the services and the card."""
    async_setup_services(hass)
    await async_setup_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FauxLedConfigEntry) -> bool:
    """Set up one strip."""
    entry.runtime_data = Runtime(hass, entry)
    entry.runtime_data.async_start()
    _follow_new_names(hass, entry)
    _forget_old_numbers(hass, entry)
    # The light comes first: it brings back what the strip showed before a restart, and the others
    # must not say anything else.
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS[:1])
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS[1:])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FauxLedConfigEntry) -> bool:
    """Stop a strip; its lights stay as they are."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_close()
    return True


def _follow_new_names(hass: HomeAssistant, entry: FauxLedConfigEntry) -> None:
    """Keep a light in the strip when the user gives it another entity ID."""

    @callback
    def renamed(event: Event[EventEntityRegistryUpdatedData]) -> None:
        if event.data["action"] != "update" or "entity_id" not in event.data["changes"]:
            return
        old, new = event.data["changes"]["entity_id"], event.data["entity_id"]
        fixtures = [new if entity_id == old else entity_id for entity_id in _fixtures(entry)]
        calibration: dict[str, Any] = dict(entry.options.get(CONF_CALIBRATION, {}))
        if old in calibration:
            calibration[new] = calibration.pop(old)
        changes = {CONF_FIXTURES: fixtures, CONF_CALIBRATION: calibration}
        hass.config_entries.async_update_entry(entry, options={**entry.options, **changes})
        hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(
        async_track_entity_registry_updated_event(hass, _fixtures(entry), renamed)
    )


def _forget_old_numbers(hass: HomeAssistant, entry: FauxLedConfigEntry) -> None:
    """Remove the two sliders that only the effects of WLED had (docs/adr/0024).

    Home Assistant would otherwise keep them for ever, and call them unavailable.
    """
    registry = er.async_get(hass)
    for name in ("speed", "intensity"):
        unique_id = f"{entry.entry_id}_{name}"
        if entity_id := registry.async_get_entity_id(Platform.NUMBER, DOMAIN, unique_id):
            registry.async_remove(entity_id)


def _fixtures(entry: FauxLedConfigEntry) -> list[str]:
    fixtures: list[str] = entry.options[CONF_FIXTURES]
    return fixtures
