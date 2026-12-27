"""Palettes: a colour for every position from 0 to 1, made from WLED's colour stops.

Stops are used as WLED stores them. WLED puts a gamma of 2.2 between them and its LEDs, so what it
stores are monitor colours, and so is the ``rgb_color`` of a bulb: there is nothing to convert.
Between two stops the colour changes evenly in Oklab (S3), where WLED blends the RGB values.
"""

from bisect import bisect_right
from enum import Enum, IntEnum
from functools import cache, lru_cache

from fauxled.color import (
    BLACK,
    HSV,
    RGB,
    blend,
    crossfade,
    hsv_to_rgb,
    oklab_to_rgb,
    rgb_to_oklab,
)
from fauxled.manifest import load_palettes
from fauxled.rng import Random

type Colors = tuple[RGB, RGB, RGB]
type Stops = list[tuple[float, RGB]]
type Layout = list[tuple[float, int]]  # which of the strip's own colours is where, counted from 1


class Wrap(Enum):
    """What a palette does at its end: WLED's "Palette wrapping" setting.

    The names, their order and the default, the first, are those of WLED's LED settings page.
    """

    IF_MOVING = "Linear (wrap if moving)"
    ALWAYS = "Linear (always wrap)"
    NEVER = "Linear (never wrap)"
    NONE = "None (not recommended)"  # shows only the stops themselves, without blending


class Meta(IntEnum):
    """The WLED IDs of the palettes that are computed instead of stored."""

    DEFAULT = 0
    RANDOM_CYCLE = 1
    COLOR_1 = 2
    COLORS_1_AND_2 = 3
    COLOR_GRADIENT = 4
    COLORS_ONLY = 5


# The part of a closed palette that blends its last colour back into its first.
_SEAM = 1 / 16


class Sampler:
    """A palette that is ready to give colours."""

    __slots__ = ("_colors", "_labs", "_positions", "_wrap")

    def __init__(self, stops: Stops, wrap: Wrap) -> None:
        """Take stops in order of position, the first at 0."""
        self._positions = [position for position, _ in stops]
        self._colors = [color for _, color in stops]
        self._labs = [rgb_to_oklab(color) for color in self._colors]
        self._wrap = wrap

    def __call__(self, position: float, *, moving: bool = False) -> RGB:
        """Return the colour at a position, where 0 is the first stop and 1 the last.

        An effect that slides the palette along the strip passes ``moving``. The palette then
        repeats, so every position is valid, and the wrap mode decides how one round joins the next.
        """
        position = position % 1.0 if moving else min(max(position, 0.0), 1.0)
        closed = self._wrap is Wrap.ALWAYS or (moving and self._wrap is Wrap.IF_MOVING)
        if closed or self._wrap is Wrap.NONE:
            position /= 1 - _SEAM  # moves the last stop forward, to make room behind it
        after = bisect_right(self._positions, position)
        if self._wrap is Wrap.NONE:
            return self._colors[after - 1]
        if after < len(self._positions):
            start, end = self._positions[after - 1], self._positions[after]
            return self._between(after - 1, after, (position - start) / (end - start))
        if closed:
            return self._between(-1, 0, (position - 1) * (1 - _SEAM) / _SEAM)
        return self._colors[-1]

    def stops(self, *, moving: bool) -> Stops:
        """Return the colours that the palette is made of, and where each of them is.

        ``moving`` puts them where they are if the palette slides along the strip. There is room
        behind the last one then, unless it never wraps.
        """
        room = 1 - _SEAM if moving and self._wrap is not Wrap.NEVER else 1.0
        places = (position * room for position in self._positions)
        return [*zip(places, self._colors, strict=True)]

    def _between(self, one: int, other: int, part: float) -> RGB:
        return oklab_to_rgb(blend(self._labs[one], self._labs[other], part)).color


def sampler(palette: int, colors: Colors, random: Random, strip_ms: float, wrap: Wrap) -> Sampler:
    """Return the sampler for a WLED palette ID.

    The colour selectors, the random numbers and the time matter only to the palettes made of them.
    "Default" is the primary colour here; an effect that wants another default asks for that one.
    """
    if palette == Meta.RANDOM_CYCLE:
        return Sampler(_random_stops(random, strip_ms), wrap)
    if palette <= Meta.COLORS_ONLY:
        return _from_colors(Meta(palette), colors, wrap)
    return _stored(palette, wrap)


def gradient(palette: int, third: RGB) -> Stops | Layout | None:
    """Return the stops of a palette for somebody who wants to draw it.

    One that is made of the strip's own colours has their numbers, so that the drawing can follow
    them. ``third`` is the last of them, which "* Colors Only" leaves out while it is black. There
    is nothing to draw if a palette changes by itself or depends on the effect.
    """
    if palette in (Meta.DEFAULT, Meta.RANDOM_CYCLE):
        return None
    if palette <= Meta.COLORS_ONLY:
        return _layout(Meta(palette), third)
    return _stored(palette, Wrap.NEVER).stops(moving=False)


@cache
def _stored(palette: int, wrap: Wrap) -> Sampler:
    palettes = load_palettes()
    if palette >= len(palettes):
        raise ValueError(f"there is no palette {palette}; the last one is {len(palettes) - 1}")
    stops = palettes[palette].stops or ()
    return Sampler(
        [
            # Sixteen-colour palettes have no positions; their colours are spread evenly.
            (i / 15 if stop.position is None else stop.position / 255, RGB(*stop.rgb))
            for i, stop in enumerate(stops)
        ],
        wrap,
    )


@lru_cache(maxsize=32)
def _from_colors(palette: Meta, colors: Colors, wrap: Wrap) -> Sampler:
    layout = _layout(palette, colors[2])
    return Sampler([(place, colors[number - 1]) for place, number in layout], wrap)


def _layout(palette: Meta, third: RGB) -> Layout:
    """Lay out the colour selectors the way the previews in WLED's documentation show them."""
    match palette:
        case Meta.COLORS_1_AND_2:
            return [(0.0, 1), (1 / 3, 1), (2 / 3, 2), (1.0, 2)]
        case Meta.COLOR_GRADIENT:
            return [(0.0, 3), (0.5, 2), (1.0, 1)]
        case Meta.COLORS_ONLY:
            return _bands(2 if third == BLACK else 3)
        case _:
            return [(0.0, 1)]


def _bands(count: int) -> Layout:
    """Give each colour an equal part, with a blend of one sixteenth between two of them."""
    layout: Layout = [(0.0, 1)]
    for number in range(1, count):
        border = number / count
        layout += [(border - 1 / 32, number), (border + 1 / 32, number + 1)]
    return [*layout, (1.0, count)]


# --- "* Random Cycle" -----------------------------------------------------------------------------

CYCLE_MS = 5000  # WLED's default "Random Palette Cycle Time"
_CHANGE_MS = 750  # WLED's default transition time
# WLED's default is to pick "colors that go together": here, four hues with these distances.
_HARMONIES = (
    (0, 30, 60, 90),  # neighbours on the colour circle
    (0, 30, 180, 210),  # two pairs of neighbours, opposite each other
    (0, 150, 210, 0),  # a colour and the two beside its opposite
    (0, 120, 240, 0),  # three at equal distances
    (0, 90, 180, 270),  # four at equal distances
)


def _random_stops(random: Random, strip_ms: float) -> Stops:
    cycle, into = divmod(strip_ms, CYCLE_MS)
    change = min(into / _CHANGE_MS, 1.0)
    old, new = _harmony(random, int(cycle) - 1), _harmony(random, int(cycle))
    pairs = zip(old, new, strict=True)
    return [(i / 3, crossfade(before, after, change)) for i, (before, after) in enumerate(pairs)]


def _harmony(random: Random, cycle: int) -> list[RGB]:
    base = 360 * random(cycle)
    steps = _HARMONIES[int(random(cycle, 0) * len(_HARMONIES))]
    return [
        hsv_to_rgb(HSV(base + step, 70 + 30 * random(cycle, 1, i), 60 + 40 * random(cycle, 2, i)))
        for i, step in enumerate(steps)
    ]
