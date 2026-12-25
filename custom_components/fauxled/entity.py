"""What the entities of a strip have in common."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .runtime import FauxLedConfigEntry


class StripEntity(Entity):
    """An entity on the page of a strip."""

    _attr_has_entity_name = True

    def __init__(self, entry: FauxLedConfigEntry, key: str) -> None:
        """Put the entity on that page; ``key`` tells it from the others."""
        self._runtime = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})


class StripControl(StripEntity):
    """An entity that shows one control of the strip and changes it (H2).

    The strip holds the value. It can be changed in other ways too, such as by a service or by the
    next entry of a playlist, and then the entity follows.
    """

    _attr_should_poll = False

    async def async_added_to_hass(self) -> None:
        """Follow the strip."""
        await super().async_added_to_hass()
        self.async_on_remove(self._runtime.async_listen(self.async_write_ha_state))
