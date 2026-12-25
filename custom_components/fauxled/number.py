"""The speeds, the intensity and the frame rate of a strip as sliders (H2, P2a, K5)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription
from homeassistant.components.number.const import NumberMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from fauxled.effect import TOPS
from fauxled.engine import MAX_SPEED, MIN_SPEED

from .const import MAX_FRAME_RATE, MIN_FRAME_RATE
from .entity import StripControl
from .runtime import FauxLedConfigEntry, Runtime

PARALLEL_UPDATES = 0  # nothing here waits for a device


@dataclass(frozen=True, kw_only=True)
class FauxLedNumberDescription(NumberEntityDescription):
    """A slider: where its value comes from, and where it goes."""

    value: Callable[[Runtime], float]
    set: Callable[[Runtime, float], Awaitable[None]]


async def _set_frame_rate(runtime: Runtime, value: float) -> None:
    runtime.async_set_frame_rate(int(value))


NUMBERS = (
    FauxLedNumberDescription(
        key="speed",
        translation_key="speed",
        native_min_value=0,
        native_max_value=TOPS["speed"],
        native_step=1,
        value=lambda runtime: runtime.look["speed"],
        set=lambda runtime, value: runtime.async_set(speed=int(value)),
    ),
    FauxLedNumberDescription(
        key="intensity",
        translation_key="intensity",
        native_min_value=0,
        native_max_value=TOPS["intensity"],
        native_step=1,
        value=lambda runtime: runtime.look["intensity"],
        set=lambda runtime, value: runtime.async_set(intensity=int(value)),
    ),
    FauxLedNumberDescription(
        key="master_speed",
        translation_key="master_speed",
        native_min_value=MIN_SPEED,
        native_max_value=MAX_SPEED,
        native_step=0.1,
        value=lambda runtime: runtime.look["master_speed"],
        set=lambda runtime, value: runtime.async_set(master_speed=value),
    ),
    FauxLedNumberDescription(
        key="frame_rate",
        translation_key="frame_rate",
        entity_category=EntityCategory.CONFIG,
        native_min_value=MIN_FRAME_RATE,
        native_max_value=MAX_FRAME_RATE,
        native_step=1,
        native_unit_of_measurement="fps",
        value=lambda runtime: runtime.frame_rate,
        set=_set_frame_rate,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FauxLedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sliders of a strip."""
    async_add_entities(StripNumber(entry, description) for description in NUMBERS)


class StripNumber(StripControl, NumberEntity):
    """A slider of a strip."""

    entity_description: FauxLedNumberDescription
    _attr_mode = NumberMode.SLIDER

    def __init__(self, entry: FauxLedConfigEntry, description: FauxLedNumberDescription) -> None:
        """Describe the slider."""
        super().__init__(entry, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float:
        """Return the value that the strip has now."""
        return self.entity_description.value(self._runtime)

    async def async_set_native_value(self, value: float) -> None:
        """Give the strip another value."""
        await self.entity_description.set(self._runtime, value)
