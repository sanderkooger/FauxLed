"""The palette, the direction and the delivery mode as lists to choose from (H2, S6)."""

from functools import lru_cache
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from fauxled.color import RGB
from fauxled.native import DIRECTIONS
from fauxled.palette import Layout, Stops, gradient

from .const import DELIVERY_MODES, PALETTE_NAMES
from .entity import StripControl
from .runtime import FauxLedConfigEntry

PARALLEL_UPDATES = 0  # nothing here waits for a device


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FauxLedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the lists of a strip."""
    async_add_entities([StripPalette(entry), StripDirection(entry), StripDeliveryMode(entry)])


class StripPalette(StripControl, SelectEntity):
    """The palette from which the effect takes its colours."""

    _attr_translation_key = "palette"
    _attr_options = PALETTE_NAMES
    _unrecorded_attributes = frozenset({"gradients"})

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

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what every palette looks like, for the card (docs/adr/0021)."""
        return {"gradients": _gradients(RGB(*self._runtime.look["color3"]))}


@lru_cache(maxsize=8)
def _gradients(third: RGB) -> dict[str, list[list[int]] | None]:
    """Return the stops of every palette, or None for one that has nothing to draw.

    A stop is its position, 0-255, and then either red, green and blue or the number of one of the
    strip's own colours, 1-3. ``third`` is the last of these.
    """
    return {name: _drawn(gradient(i, third)) for i, name in enumerate(PALETTE_NAMES)}


def _drawn(stops: Stops | Layout | None) -> list[list[int]] | None:
    if stops is None:
        return None
    return [[round(place * 255), *_channels(color)] for place, color in stops]


def _channels(color: RGB | int) -> tuple[int, ...]:
    return color if isinstance(color, RGB) else (color,)


class StripDirection(StripControl, SelectEntity):
    """Where a native effect runs. The effects of WLED do not look at it."""

    _attr_translation_key = "direction"

    def __init__(self, entry: FauxLedConfigEntry) -> None:
        """Describe the list."""
        super().__init__(entry, "direction")
        self._attr_options = list(DIRECTIONS)

    @property
    def current_option(self) -> str:
        """Return the direction that the strip has now."""
        direction: str = self._runtime.look["direction"]
        return direction

    async def async_select_option(self, option: str) -> None:
        """Give the strip another direction."""
        await self._runtime.async_set(direction=option)


class StripDeliveryMode(StripControl, SelectEntity):
    """Whether the strip waits until a light has answered (docs/adr/0011)."""

    _attr_translation_key = "delivery_mode"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = DELIVERY_MODES

    def __init__(self, entry: FauxLedConfigEntry) -> None:
        """Describe the list."""
        super().__init__(entry, "delivery_mode")

    @property
    def available(self) -> bool:
        """Return whether there is a choice: a native effect always waits for its lights."""
        return not self._runtime.fading

    @property
    def current_option(self) -> str:
        """Return the mode that is on."""
        return self._runtime.delivery_mode

    async def async_select_option(self, option: str) -> None:
        """Switch to the other mode."""
        self._runtime.async_set_delivery_mode(option)
