"""Colour types, the conversions between them, and blending.

Ranges are those of Home Assistant's light services, so a value can go into a service call as it
is: channels 0-255, hue 0-360, saturation 0-100, temperature in whole kelvins. The conversions
follow Home Assistant's own colour helpers. RGB is sRGB, gamma-encoded as on a monitor.

A conversion that cannot hold every colour returns a ``Fitted`` one, which says whether the colour
had to be clipped.
"""

import colorsys
from bisect import bisect_left
from functools import cache
from math import atan2, cbrt, cos, degrees, hypot, pi, sin, tau
from typing import NamedTuple, Self


class RGB(NamedTuple):
    """An sRGB colour, 0-255 per channel."""

    red: int
    green: int
    blue: int


class RGBW(NamedTuple):
    """The channels of a light with a separate white LED, 0-255 each."""

    red: int
    green: int
    blue: int
    white: int


class HS(NamedTuple):
    """Hue 0-360 and saturation 0-100: a colour without its brightness."""

    hue: float
    saturation: float


class HSV(NamedTuple):
    """Hue 0-360, saturation 0-100 and value 0-100."""

    hue: float
    saturation: float
    value: float


class XY(NamedTuple):
    """A CIE 1931 chromaticity: a colour without its brightness."""

    x: float
    y: float


class Oklab(NamedTuple):
    """A colour in Oklab, a space in which equal distances look equally large.

    Lightness runs from 0 to 1. ``a`` goes from green to red and ``b`` from blue to yellow; both are
    0 for grey. Defined at https://bottosson.github.io/posts/oklab/.
    """

    lightness: float
    a: float
    b: float


class ColorTemperature(NamedTuple):
    """The colour of white light, in kelvins."""

    kelvin: int

    @classmethod
    def from_mired(cls, mired: float) -> Self:
        """Return the temperature for a mired value."""
        return cls(round(1e6 / mired))

    @property
    def mired(self) -> float:
        """The temperature in mireds, a scale on which equal steps look about equal."""
        return 1e6 / self.kelvin


class Fitted[ColorT](NamedTuple):
    """The result of a conversion, and whether the colour had to be clipped to fit."""

    color: ColorT
    clipped: bool


BLACK = RGB(0, 0, 0)
WHITE = RGB(255, 255, 255)


def pure(color: RGB) -> RGB:
    """Return a colour at its full value: its hue and saturation, whatever its brightness was.

    Black has neither of the two, so white takes its place.
    """
    top = max(color)
    return RGB(*(round(channel * 255 / top) for channel in color)) if top else WHITE


def dimmed(color: RGB, light: float) -> RGB:
    """Return a colour with a part of its light, 0-1, and in the same hue. It never goes dark.

    A lamp that is told to go dark switches off.
    """
    top = max(color)
    level = max(round(top * light), 1) if top else 0
    return RGB(*(round(channel * level / top) for channel in color)) if top else RGB(1, 1, 1)


# --- sRGB, linear light and Oklab -----------------------------------------------------------------

_LINEAR = tuple(
    i / 255 / 12.92 if i / 255 <= 0.04045 else ((i / 255 + 0.055) / 1.055) ** 2.4
    for i in range(256)
)


def rgb_to_linear(rgb: RGB) -> tuple[float, float, float]:
    """Return the amount of light in each channel, 0-1."""
    red, green, blue = rgb
    return _LINEAR[red], _LINEAR[green], _LINEAR[blue]


def linear_to_rgb(red: float, green: float, blue: float) -> Fitted[RGB]:
    """Return the sRGB colour for an amount of light per channel."""
    channels = _encoded(red), _encoded(green), _encoded(blue)
    if min(channels) >= 0 and max(channels) <= 255:
        return Fitted(RGB(*channels), False)
    return Fitted(RGB(*(min(max(channel, 0), 255) for channel in channels)), True)


def _encoded(light: float) -> int:
    """Return the nearest channel value, below 0 or above 255 if sRGB cannot hold the light."""
    encoded = light * 12.92 if light <= 0.0031308 else 1.055 * light ** (1 / 2.4) - 0.055
    return int(encoded * 255 + 256.5) - 256  # rounds to nearest; int() alone cuts towards zero


def rgb_to_oklab(rgb: RGB) -> Oklab:
    """Return the colour in Oklab."""
    red, green, blue = _LINEAR[rgb[0]], _LINEAR[rgb[1]], _LINEAR[rgb[2]]
    long = cbrt(0.4122214708 * red + 0.5363325363 * green + 0.0514459929 * blue)
    medium = cbrt(0.2119034982 * red + 0.6806995451 * green + 0.1073969566 * blue)
    short = cbrt(0.0883024619 * red + 0.2817188376 * green + 0.6299787005 * blue)
    return Oklab(
        0.2104542553 * long + 0.7936177850 * medium - 0.0040720468 * short,
        1.9779984951 * long - 2.4285922050 * medium + 0.4505937099 * short,
        0.0259040371 * long + 0.7827717662 * medium - 0.8086757660 * short,
    )


def oklab_to_rgb(lab: Oklab) -> Fitted[RGB]:
    """Return the sRGB colour nearest to an Oklab one."""
    lightness, a, b = lab
    long = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    medium = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return linear_to_rgb(
        4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
        -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
        -0.0041960863 * long - 0.7034186147 * medium + 1.7076147010 * short,
    )


# --- hue, saturation and white channel ------------------------------------------------------------


def rgb_to_hsv(rgb: RGB) -> HSV:
    """Return hue, saturation and value."""
    hue, saturation, value = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb))
    return HSV(hue * 360, saturation * 100, value * 100)


def hsv_to_rgb(hsv: HSV) -> RGB:
    """Return the colour with this hue, saturation and value."""
    channels = colorsys.hsv_to_rgb(hsv.hue / 360, hsv.saturation / 100, hsv.value / 100)
    return RGB(*(round(channel * 255) for channel in channels))


def rgb_to_hs(rgb: RGB) -> HS:
    """Return hue and saturation, leaving out how bright the colour is."""
    hue, saturation, _ = rgb_to_hsv(rgb)
    return HS(hue, saturation)


def rgb_to_rgbw(rgb: RGB) -> RGBW:
    """Move the white in a colour to the white channel, keeping its brightest channel as bright."""
    white = min(rgb)
    red, green, blue = (channel - white for channel in rgb)
    return RGBW(*_rescaled((red, green, blue, white), max(rgb)))


def rgbw_to_rgb(rgbw: RGBW) -> RGB:
    """Return the colour that the four channels make together."""
    red, green, blue, white = rgbw
    return RGB(*_rescaled((red + white, green + white, blue + white), max(rgbw)))


def _rescaled(channels: tuple[int, ...], top: int) -> list[int]:
    factor = top / max(channels) if max(channels) else 0
    return [round(channel * factor) for channel in channels]


# --- chromaticity and colour temperature ----------------------------------------------------------


class _Primaries:
    """The chromaticities behind R, G and B, and that of all three together: white.

    The chromaticity of a mixture is the average of its primaries, weighted by the light of each.
    """

    def __init__(self, red: XY, green: XY, blue: XY, white: XY) -> None:
        self._corners = red, green, blue
        self._white = white
        self._balance = self._shares(white)

    def xy(self, rgb: RGB) -> XY:
        """Return the chromaticity of a colour; black has none and is given that of white."""
        light = zip(rgb_to_linear(rgb), self._balance, strict=True)
        weights = [channel * balance for channel, balance in light]
        total = sum(weights)
        if not total:
            return self._white
        weighted = list(zip(weights, self._corners, strict=True))
        return XY(
            sum(weight * corner.x for weight, corner in weighted) / total,
            sum(weight * corner.y for weight, corner in weighted) / total,
        )

    def rgb(self, xy: XY) -> Fitted[RGB]:
        """Return the brightest colour with a chromaticity."""
        shares = zip(self._shares(xy), self._balance, strict=True)
        light = [share / balance for share, balance in shares]
        return linear_to_rgb(*(channel / max(light) for channel in light))

    def _shares(self, xy: XY) -> tuple[float, float, float]:
        """Return how much of each primary makes a chromaticity; negative if none can."""
        red, green, blue = self._corners
        area = (green.y - blue.y) * (red.x - blue.x) + (blue.x - green.x) * (red.y - blue.y)
        x, y = xy.x - blue.x, xy.y - blue.y
        red_share = ((green.y - blue.y) * x + (blue.x - green.x) * y) / area
        green_share = ((blue.y - red.y) * x + (red.x - blue.x) * y) / area
        return red_share, green_share, 1 - red_share - green_share


_SRGB = _Primaries(XY(0.64, 0.33), XY(0.30, 0.60), XY(0.15, 0.06), XY(0.3127, 0.3290))
# Home Assistant's xy conversion takes R, G and B for the primaries of a wide-gamut lamp. These are
# the chromaticities it gives for pure red, green, blue and white.
_LAMP = _Primaries(XY(0.701, 0.299), XY(0.172, 0.747), XY(0.136, 0.040), XY(0.323, 0.329))


def rgb_to_xy(rgb: RGB) -> XY:
    """Return the chromaticity Home Assistant sends to an xy light for this colour."""
    return _LAMP.xy(rgb)


def xy_to_rgb(xy: XY) -> Fitted[RGB]:
    """Return the colour Home Assistant shows for a chromaticity, at full brightness."""
    return _LAMP.rgb(xy)


# The black-body curve below is accurate between these temperatures.
_MIN_KELVIN, _MAX_KELVIN = 1000, 15000
# CIE 15: a light further than this from the black-body curve has no meaningful temperature.
_MAX_TINT = 0.05


def temperature_to_rgb(temperature: ColorTemperature) -> Fitted[RGB]:
    """Return the colour of white light of a temperature, at full brightness."""
    kelvin = min(max(temperature.kelvin, _MIN_KELVIN), _MAX_KELVIN)
    u, v = _black_body(kelvin)
    scale = 2 * u - 8 * v + 4
    color, clipped = _SRGB.rgb(XY(3 * u / scale, 2 * v / scale))
    return Fitted(color, clipped or kelvin != temperature.kelvin)


def rgb_to_temperature(rgb: RGB) -> Fitted[ColorTemperature]:
    """Return the nearest colour temperature; clipped if the colour is no shade of white."""
    x, y = _SRGB.xy(rgb)
    scale = -2 * x + 12 * y + 3
    own_u, own_v = 4 * x / scale, 6 * y / scale

    def past(point: _CurvePoint) -> float:
        """Return how far the curve has gone past the colour here; negative if it still comes."""
        _, u, v, along_u, along_v = point
        return (u - own_u) * along_u + (v - own_v) * along_v

    curve = _curve()
    place = bisect_left(curve, 0.0, key=past)
    beyond = not 0 < place < len(curve)  # the curve ran out before it came nearest
    if beyond:
        mired = curve[max(place - 1, 0)].mired
    else:
        before, after = curve[place - 1], curve[place]
        way = past(before) / (past(before) - past(after))
        mired = before.mired + (after.mired - before.mired) * way
    u, v = _black_body(1e6 / mired)
    tint = hypot(u - own_u, v - own_v)
    return Fitted(ColorTemperature.from_mired(mired), beyond or tint > _MAX_TINT)


class _CurvePoint(NamedTuple):
    """A point of the black-body curve, and the way that the curve goes there."""

    mired: float
    u: float
    v: float
    along_u: float
    along_v: float


@cache
def _curve() -> list[_CurvePoint]:
    """Return the curve in equal steps of 1.8 mired, from cold to warm."""
    steps = 512
    coldest, warmest = 1e6 / _MAX_KELVIN, 1e6 / _MIN_KELVIN
    mireds = [coldest + (warmest - coldest) * step / steps for step in range(steps + 1)]
    places = [_black_body(1e6 / mired) for mired in mireds]
    neighbours = zip([places[0], *places], [*places[1:], places[-1]], strict=False)
    ways = ((after[0] - before[0], after[1] - before[1]) for before, after in neighbours)
    points = zip(mireds, places, ways, strict=True)
    return [_CurvePoint(mired, *place, *way) for mired, place, way in points]


def _black_body(kelvin: float) -> tuple[float, float]:
    """Return the CIE 1960 u and v of a black body.

    M. Krystek, "An algorithm to calculate correlated colour temperature", 1985.
    """
    return (
        (0.860117757 + 1.54118254e-4 * kelvin + 1.28641212e-7 * kelvin**2)
        / (1 + 8.42420235e-4 * kelvin + 7.08145163e-7 * kelvin**2),
        (0.317398726 + 4.22806245e-5 * kelvin + 4.20481691e-8 * kelvin**2)
        / (1 - 2.89741816e-5 * kelvin + 1.61456053e-7 * kelvin**2),
    )


# --- blending -------------------------------------------------------------------------------------


def blend(start: Oklab, end: Oklab, amount: float) -> Oklab:
    """Return the colour part of the way (0-1) along the straight line between two others."""
    rest = 1 - amount
    return Oklab(
        start.lightness * rest + end.lightness * amount,
        start.a * rest + end.a * amount,
        start.b * rest + end.b * amount,
    )


def mix(start: RGB, end: RGB, amount: float) -> RGB:
    """Blend two colours evenly to the eye: 0 gives the first, 1 the second.

    The line between two sRGB colours can leave sRGB, most of all from green to blue. Such a colour
    is clipped without a report: both ends fit, and nobody asked for this exact colour between them.
    """
    if amount <= 0:
        return start
    if amount >= 1:
        return end
    return oklab_to_rgb(blend(rgb_to_oklab(start), rgb_to_oklab(end), amount)).color


def crossfade(start: RGB, end: RGB, progress: float) -> RGB:
    """Fade from one strip colour to another without passing through white.

    ``mix`` takes the straight line, which for opposite colours runs through grey, and a bulb shows
    grey as white. This goes round the colour circle instead, the shorter way, and never gets whiter
    than the whiter of the two ends.
    """
    if progress <= 0:
        return start
    if progress >= 1:
        return end
    from_, to = rgb_to_oklab(start), rgb_to_oklab(end)
    from_chroma, to_chroma = hypot(from_.a, from_.b), hypot(to.a, to.b)
    from_hue, to_hue = atan2(from_.b, from_.a), atan2(to.b, to.a)
    if from_chroma < _GREY:
        from_hue = to_hue
    elif to_chroma < _GREY:
        to_hue = from_hue
    turn = (to_hue - from_hue + pi) % tau - pi
    hue = from_hue + turn * progress
    chroma = from_chroma + (to_chroma - from_chroma) * progress
    lightness = from_.lightness + (to.lightness - from_.lightness) * progress
    faded = oklab_to_rgb(Oklab(lightness, chroma * cos(hue), chroma * sin(hue))).color
    return _saturated(faded, min(_saturation(start), _saturation(end)))


# Exact greys come out below this chroma because of rounding; every other 8-bit colour is above it.
_GREY = 1e-4


def turned(start: RGB, end: RGB, amount: float) -> RGB:
    """Go part of the way (0-1) from one colour at full value to another, round the colour circle.

    The hue turns evenly, and the shorter way: half of the way from red to green is yellow. A white
    has no hue, so it only gains or loses saturation, in the hue of the other one.
    """
    if amount <= 0:
        return start
    if amount >= 1:
        return end
    hue, saturation = _way(start, end)
    begin = rgb_to_hsv(end if start == WHITE else start).hue
    whole = rgb_to_hsv(start).saturation + saturation * amount
    return hsv_to_rgb(HSV((begin + hue * amount) % 360, whole, 100))


def apart(start: RGB, end: RGB) -> float:
    """Return how far apart two colours at full value are on the colour circle, in degrees.

    The full colours are on the circle, and white is in the middle of it. So a pale colour turns a
    shorter way, and from a full colour to white it is as far as the radius of the circle.
    """
    hue, saturation = _way(start, end)
    outside = (rgb_to_hsv(start).saturation + saturation / 2) / 100
    return hypot(hue * outside, degrees(saturation / 100))


def _way(start: RGB, end: RGB) -> tuple[float, float]:
    """Return by how many degrees the hue changes, the shorter way, and by how much saturation."""
    one, other = rgb_to_hsv(start), rgb_to_hsv(end)
    if WHITE in (start, end):
        return 0.0, other.saturation - one.saturation
    return (other.hue - one.hue + 180) % 360 - 180, other.saturation - one.saturation


def _saturation(rgb: RGB) -> float:
    return 1 - min(rgb) / max(rgb) if max(rgb) else 0.0


def _saturated(rgb: RGB, least: float) -> RGB:
    """Take white out of a colour until its saturation, 0-1, is at least ``least``."""
    saturation = _saturation(rgb)
    if saturation >= least or saturation == 0:
        return rgb
    top = max(rgb)
    return RGB(*(round(top - (top - channel) * least / saturation) for channel in rgb))
