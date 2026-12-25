"""Fixture adapters: from a colour of the strip to what one light can be told.

An adapter speaks the best colour mode of its light, leaves out what the light was already told and
notices colours the light cannot show. It knows nothing of Home Assistant's event loop: the worker
thread of the strip uses it. docs/adr/0003 explains the choices.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from math import hypot
from typing import Any, NamedTuple, Self

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_HS_COLOR,
    ATTR_MAX_COLOR_TEMP_KELVIN,
    ATTR_MIN_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
    ATTR_RGBW_COLOR,
    ATTR_RGBWW_COLOR,
    ATTR_SUPPORTED_COLOR_MODES,
    ATTR_TRANSITION,
    ATTR_XY_COLOR,
)
from homeassistant.components.light.const import (
    DEFAULT_MAX_KELVIN,
    DEFAULT_MIN_KELVIN,
    ColorMode,
    LightEntityFeature,
)
from homeassistant.const import ATTR_SUPPORTED_FEATURES, SERVICE_TURN_OFF, SERVICE_TURN_ON
from homeassistant.util.color import color_rgb_to_rgbww, color_temperature_to_rgbww

from fauxled.color import (
    RGB,
    ColorTemperature,
    linear_to_rgb,
    rgb_to_hs,
    rgb_to_linear,
    rgb_to_oklab,
    rgb_to_rgbw,
    rgb_to_temperature,
    rgb_to_xy,
    temperature_to_rgb,
)

# Modes that show colour, best first: white LEDs make better whites than coloured ones do, and xy
# says exactly which colour is meant, while hs depends on the light.
COLOR_MODES = (ColorMode.RGBWW, ColorMode.RGBW, ColorMode.RGB, ColorMode.XY, ColorMode.HS)
# The modes FauxLed can drive. A light that can only be on or off cannot be a pixel.
DRIVEN_MODES = (*COLOR_MODES, ColorMode.COLOR_TEMP, ColorMode.BRIGHTNESS)
# The modes for plain white light, best first: a light that can be told the temperature knows its
# own LEDs. Nobody knows which white that of an rgbw light is.
WHITE_MODES = (ColorMode.COLOR_TEMP, ColorMode.RGBWW)

# The attributes of a light that tell what it can do.
ABILITIES = (
    ATTR_SUPPORTED_COLOR_MODES,
    ATTR_SUPPORTED_FEATURES,
    ATTR_MIN_COLOR_TEMP_KELVIN,
    ATTR_MAX_COLOR_TEMP_KELVIN,
)

# The largest difference per channel that is not worth sending, as in fauxled.engine (S7).
_TOLERANCE = 1
# How far a colour is from the nearest white, in Oklab at equal lightness: up to _NEAR it counts as
# a shade of white, and from _FAR on as a colour of which a white light can show nothing. WLED's
# orange is 0.03 away, pink 0.08, yellow 0.16 and green 0.35.
_NEAR, _FAR = 0.04, 0.2
# Whites that are no more mireds apart than this look the same.
_SAME = 5


@dataclass(frozen=True, slots=True)
class Capabilities:
    """What a light can do, as its attributes tell (C2)."""

    mode: ColorMode | None  # the mode FauxLed drives it in; None if it can only be on or off
    white: ColorMode | None  # the mode for plain white light, if it has whites of a temperature
    transition: bool  # it can change over a while by itself
    min_kelvin: int
    max_kelvin: int

    @property
    def white_apart(self) -> bool:
        """Whether the light makes plain white light in another way than colours (S4)."""
        return self.white is not None and self.mode in COLOR_MODES

    @classmethod
    def probe(cls, attributes: Mapping[str, Any]) -> Self:
        """Read the capabilities from the attributes of a light's state."""
        modes, features, min_kelvin, max_kelvin = map(attributes.get, ABILITIES)

        def best(known: tuple[ColorMode, ...]) -> ColorMode | None:
            return next((mode for mode in known if mode in (modes or ())), None)

        return cls(
            mode=best(DRIVEN_MODES),
            white=best(WHITE_MODES),
            transition=bool((features or 0) & LightEntityFeature.TRANSITION),
            min_kelvin=min_kelvin or DEFAULT_MIN_KELVIN,
            max_kelvin=max_kelvin or DEFAULT_MAX_KELVIN,
        )


@dataclass(frozen=True, slots=True)
class Calibration:
    """What the user corrected for one light (C5)."""

    brightness: int = 100  # percent of what the strip asks for
    transition: bool = True  # false for a light that handles transitions badly


class Command(NamedTuple):
    """A service of the light integration, and its data without the light."""

    service: str
    data: dict[str, Any]


class _Look(NamedTuple):
    """A full colour in the terms of one light."""

    data: dict[str, Any]
    level: float  # how bright the light has to be for it, 0-1
    clipped: bool  # the light cannot come near it


class Adapter:
    """Turns the targets of one fixture into commands, and remembers what the light was told."""

    def __init__(self, capabilities: Capabilities, calibration: Calibration) -> None:
        """Start with a light that has not been told anything."""
        self.fades = capabilities.transition and calibration.transition
        self.clipped = False  # true once a colour came along that the light cannot show (C3)
        self._capabilities = capabilities
        self._share = calibration.brightness / 100
        self.forget()

    def forget(self) -> None:
        """Assume nothing about the light, so that the next command tells it everything."""
        self._full: RGB | None = None  # the last colour, at full value
        self._white: ColorTemperature | None = None  # and its temperature, if that was asked for
        self._look = _Look({}, 0, False)
        self._told: dict[str, Any] = {}
        self._off = False

    def command(
        self,
        color: RGB,
        level: float,
        transition: float,
        white: ColorTemperature | None = None,
    ) -> Command | None:
        """Return what to tell the light to show a colour, or None if it already does.

        ``level`` is the master level of the strip, 0-1, and ``transition`` is in seconds. The
        colour is always sent at its full value, and how dark it is goes into the brightness. Each
        of the two is left out while it stays the same, so a frame that changes only the colour does
        not touch the brightness (S5).

        ``white`` is the temperature of the colour if the strip is plain white light. Then the light
        shows it with its white LEDs, if it has some that can (ADR 0010).
        """
        value = max(color)
        if value == 0:
            if self._off:
                return None
            self.forget()
            self._off = True
            return Command(SERVICE_TURN_OFF, self._timed({}, transition))

        # A dark colour is made of small whole numbers and gives only a rough idea of its hue. The
        # colour stays while it explains the target as well as whole numbers can.
        if (
            self._full is None
            or white != self._white
            or any(
                abs(full * value / 255 - channel) > _TOLERANCE
                for full, channel in zip(self._full, color, strict=True)
            )
        ):
            self._full = RGB(*(round(channel * 255 / value) for channel in color))
            self._white = white
            self._look = _translate(self._full, white, self._capabilities)
            self.clipped |= self._look.clipped

        share = value / 255 * self._look.level * level * self._share
        wanted = {**self._look.data, ATTR_BRIGHTNESS: max(round(255 * share), 1)}
        news = {key: setting for key, setting in wanted.items() if self._told.get(key) != setting}
        if not news:
            return None
        self._told, self._off = wanted, False
        return Command(SERVICE_TURN_ON, self._timed(news, transition))

    def _timed(self, data: dict[str, Any], transition: float) -> dict[str, Any]:
        return {**data, ATTR_TRANSITION: round(transition, 3)} if self.fades else data


def _translate(color: RGB, white: ColorTemperature | None, light: Capabilities) -> _Look:
    """Put a full colour in the terms of the light, or plain white light of a temperature."""
    if white is not None and light.white is not None:
        return _by_temperature(white, light)
    match light.mode:
        case ColorMode.RGB:
            return _Look({ATTR_RGB_COLOR: tuple(color)}, 1, False)
        case ColorMode.RGBW:
            return _Look({ATTR_RGBW_COLOR: tuple(rgb_to_rgbw(color))}, 1, False)
        case ColorMode.RGBWW:
            channels = color_rgb_to_rgbww(*color, light.min_kelvin, light.max_kelvin)
            return _Look({ATTR_RGBWW_COLOR: channels}, 1, False)
        case ColorMode.XY:
            return _Look({ATTR_XY_COLOR: _rounded(rgb_to_xy(color), 4)}, 1, False)
        case ColorMode.HS:
            return _Look({ATTR_HS_COLOR: _rounded(rgb_to_hs(color), 2)}, 1, False)
        case ColorMode.BRIGHTNESS if white is not None:
            return _Look({}, 1, False)  # it has only one white, and that is what was asked for
    kelvin, level, clipped = _white(color, light)
    data = {ATTR_COLOR_TEMP_KELVIN: kelvin} if light.mode == ColorMode.COLOR_TEMP else {}
    return _Look(data, level, clipped)


def _by_temperature(white: ColorTemperature, light: Capabilities) -> _Look:
    """Put plain white light in the terms of a light that has whites of a temperature."""
    low, high = light.min_kelvin, light.max_kelvin
    nearest = ColorTemperature(min(max(white.kelvin, low), high))
    clipped = abs(nearest.mired - white.mired) > _SAME
    if light.white == ColorMode.COLOR_TEMP:
        return _Look({ATTR_COLOR_TEMP_KELVIN: nearest.kelvin}, 1, clipped)
    # Home Assistant shares the light of one LED between the two kinds of white, so white would be
    # darker than any colour. Here the brighter kind is at full, as the brightest channel always is.
    *_, cold, warm = color_temperature_to_rgbww(nearest.kelvin, 255, low, high)
    cold, warm = (round(255 * share / max(cold, warm)) for share in (cold, warm))
    return _Look({ATTR_RGBWW_COLOR: (0, 0, 0, cold, warm)}, 1, clipped)


def _rounded(values: tuple[float, ...], digits: int) -> tuple[float, ...]:
    return tuple(round(value, digits) for value in values)


def _white(color: RGB, light: Capabilities) -> tuple[int, float, bool]:
    """Return the temperature and level at which a white light comes closest to a colour.

    A shade of white keeps its temperature and its level. A colour that is no white at all is shown
    by its lightness alone, at the temperature in the middle of the light's range. Everything in
    between is a mixture of the two, so a colour that changes smoothly gives a white that does too.
    """
    kelvin = rgb_to_temperature(color).color.kelvin
    nearest = ColorTemperature(min(max(kelvin, light.min_kelvin), light.max_kelvin))
    distance = _distance(color, temperature_to_rgb(nearest).color)
    colorful = min(max((distance - _NEAR) / (_FAR - _NEAR), 0), 1)

    red, green, blue = rgb_to_linear(color)
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    lightness = linear_to_rgb(luminance, luminance, luminance).color.red / 255

    middle = (1e6 / light.min_kelvin + 1e6 / light.max_kelvin) / 2
    mired = nearest.mired + (middle - nearest.mired) * colorful
    return round(1e6 / mired), 1 + (lightness - 1) * colorful, colorful == 1


def _distance(color: RGB, white: RGB) -> float:
    """Return how much a colour differs from a white in tint, whatever their lightness."""
    lightness, a, b = rgb_to_oklab(color)
    white_lightness, white_a, white_b = rgb_to_oklab(white)
    return hypot(
        a / lightness - white_a / white_lightness, b / lightness - white_b / white_lightness
    )
