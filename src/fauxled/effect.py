"""What a user can set on every strip, and what is known of an effect that is made of frames.

Solid is the only one of those. All others are native effects, which ``fauxled.native`` describes
together with the controls that only they have (docs/adr/0024).
"""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from fauxled.color import BLACK, RGB, ColorTemperature, temperature_to_rgb
from fauxled.manifest import load_palettes

SOLID = "FX_MODE_STATIC"  # the effect that a new strip starts with; the code is WLED's
WARM_WHITE = ColorTemperature(2000)  # and its light, for which nobody has to choose a colour
LAST_PALETTE = len(load_palettes()) - 1


@dataclass(frozen=True, slots=True)
class Settings:
    """The colours of a strip: a palette, and three that the palettes can be made of.

    A new strip is plain warm white (ADR 0010). Raises ``ValueError`` for a value that does not
    exist, so settings are valid once they exist.
    """

    palette: int = 0  # its number, which is WLED's ID if it is one of WLED's
    color1: RGB | ColorTemperature = WARM_WHITE  # a temperature is a white, and no colour
    color2: RGB = BLACK
    color3: RGB = BLACK

    @property
    def colors(self) -> tuple[RGB, RGB, RGB]:
        """The three colours as an effect is given them. It knows nothing of temperatures."""
        first = self.color1
        if isinstance(first, ColorTemperature):
            first = temperature_to_rgb(first).color
        return first, self.color2, self.color3

    def __post_init__(self) -> None:
        """Check every value."""
        if not _is_whole(self.palette, LAST_PALETTE):
            raise ValueError(f"palette must be a whole number from 0 to {LAST_PALETTE}")
        for name in ("color1", "color2", "color3"):
            color = getattr(self, name)
            if not _is_color(color) and not (name == "color1" and _is_white(color)):
                other = " or a temperature in whole kelvins" if name == "color1" else ""
                raise ValueError(f"{name} must be an RGB colour with channels from 0 to 255{other}")


def _is_color(value: object) -> bool:
    return isinstance(value, RGB) and all(_is_whole(channel, 255) for channel in value)


def _is_white(value: object) -> bool:
    return isinstance(value, ColorTemperature) and _is_whole(value.kelvin, math.inf, 1)


def _is_whole(value: object, top: float, least: int = 0) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and least <= value <= top


def plain_white(effect: str, color1: RGB | ColorTemperature) -> ColorTemperature | None:
    """Return the temperature of a look that is plain white light, or None for any other look.

    That is Solid in a white that was chosen by its temperature, and white LEDs can show it. All
    other looks are made of colours, also where these happen to be white (ADR 0010).
    """
    return color1 if effect == SOLID and isinstance(color1, ColorTemperature) else None


def to_json(setting: Any) -> Any:
    """Return a setting as plain JSON: a colour is a list, and a temperature has its unit."""
    if isinstance(setting, ColorTemperature):
        return {"kelvin": setting.kelvin}
    return list(setting) if isinstance(setting, RGB) else setting


def from_json(value: Any) -> Any:
    """Turn what ``to_json`` returned back into a setting; ``Settings`` checks the rest."""
    match value:
        case {"kelvin": kelvin}:
            return ColorTemperature(kelvin)
        case [red, green, blue]:
            return RGB(red, green, blue)
    return value


@dataclass(frozen=True, slots=True)
class EffectSpec:
    """An effect that is made of frames: the function that draws them, and what it declares."""

    code: str
    name: str
    controls: Mapping[str, str]  # those that matter to it, and what each of them is for
    draw: Callable[[Settings, int], tuple[RGB, ...]]  # the colours of so many lights
