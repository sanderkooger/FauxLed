"""The palette of a strip as a list to choose from (H2)."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PALETTE_NAMES
from .entity import StripControl
from .runtime import FauxLedConfigEntry

PARALLEL_UPDATES = 0  # nothing here waits for a device


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FauxLedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the list of palettes of a strip."""
    async_add_entities([StripPalette(entry)])


class StripPalette(StripControl, SelectEntity):
    """The palette from which the effect takes its colours."""

    _attr_translation_key = "palette"
    _attr_options = PALETTE_NAMES

    def __init__(self, entry: FauxLedConfigEntry) -> None:
        """Describe the list."""
        super().__init__(entry, "palette")

    @property
    def current_option(self) -> str:
        """Return the palette that the strip has now."""
        palette: int = self._runtime.look["palette"]
        return PALETTE_NAMES[palette]

    async def async_select_option(self, option: str) -> None:
        """Give the strip another palette."""
        await self._runtime.async_set(palette=PALETTE_NAMES.index(option))
