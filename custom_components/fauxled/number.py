"""The master speed, the frame rate and other controls that are numbers (H2, P2a, K5)."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription
from homeassistant.components.number.const import NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from fauxled.catalogue import CATALOGUE
from fauxled.engine import MAX_SPEED, MIN_SPEED
from fauxled.native import LIMITS, MAX_SECONDS, MIN_SECONDS

from .const import MAX_FRAME_RATE, MIN_FRAME_RATE
from .entity import StripControl
from .runtime import FauxLedConfigEntry, Runtime

PARALLEL_UPDATES = 0  # nothing here waits for a device


@dataclass(frozen=True, kw_only=True)
class FauxLedNumberDescription(NumberEntityDescription):
    """A number: where its value comes from, and where it goes."""

    value: Callable[[Runtime], float]
    set: Callable[[Runtime, float], Awaitable[None]]
    for_frames: bool = False  # it means nothing while a native effect is on
    control: str | None = None  # it means nothing for an effect that does not list this one
    mode: NumberMode = NumberMode.SLIDER


async def _set_frame_rate(runtime: Runtime, value: float) -> None:
    runtime.async_set_frame_rate(int(value))


def _of_native_effects(
    name: str,
    unit: str | None = None,
    mode: NumberMode = NumberMode.SLIDER,
    key: str | None = None,
) -> FauxLedNumberDescription:
    """Return a control that only native effects have, or only some of them."""
    low, high = LIMITS[name]
    return FauxLedNumberDescription(
        key=key or name,
        translation_key=name,
        native_min_value=low,
        native_max_value=high,
        native_step=1,
        native_unit_of_measurement=unit,
        mode=mode,
        control=name,
        value=lambda runtime: runtime.look[name],
        set=lambda runtime, value: runtime.async_set(**{name: value}),
    )


NUMBERS = (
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
        key="seconds_per_spot",
        translation_key="seconds_per_spot",
        native_min_value=MIN_SECONDS,
        native_max_value=MAX_SECONDS,
        native_step=0.1,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        mode=NumberMode.BOX,  # half of a slider would be for paces that hardly move
        value=lambda runtime: runtime.look["seconds_per_spot"],
        set=lambda runtime, value: runtime.async_set(seconds_per_spot=value),
    ),
    # Up to 0.6.0, there was a slider with this key for the effects of WLED. It is removed, and
    # whoever had set it up for one of them must not find it on this.
    _of_native_effects("intensity", key="native_intensity"),
    _of_native_effects("softness", PERCENTAGE),
    _of_native_effects("depth", PERCENTAGE),
    _of_native_effects("width", "spots", NumberMode.BOX),
    FauxLedNumberDescription(
        key="frame_rate",
        translation_key="frame_rate",
        entity_category=EntityCategory.CONFIG,
        native_min_value=MIN_FRAME_RATE,
        native_max_value=MAX_FRAME_RATE,
        native_step=1,
        native_unit_of_measurement="fps",
        for_frames=True,
        value=lambda runtime: runtime.frame_rate,
        set=_set_frame_rate,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FauxLedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the numbers of a strip."""
    async_add_entities(StripNumber(entry, description) for description in NUMBERS)


class StripNumber(StripControl, NumberEntity):
    """A number of a strip, which most often is a slider."""

    entity_description: FauxLedNumberDescription

    def __init__(self, entry: FauxLedConfigEntry, description: FauxLedNumberDescription) -> None:
        """Describe the number."""
        super().__init__(entry, description.key)
        self.entity_description = description
        self._attr_mode = description.mode

    @property
    def available(self) -> bool:
        """Return whether the number means something for the effect that was chosen."""
        description, runtime = self.entity_description, self._runtime
        if description.for_frames and runtime.fading:
            return False
        controls = CATALOGUE[runtime.look["effect"]].controls
        return description.control is None or description.control in controls

    @property
    def native_value(self) -> float:
        """Return the value that the strip has now."""
        return self.entity_description.value(self._runtime)

    async def async_set_native_value(self, value: float) -> None:
        """Give the strip another value."""
        await self.entity_description.set(self._runtime, value)
