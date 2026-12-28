"""Palettes: the colours that each of them is made of, and where they are, from 0 to 1.

The colours are used as WLED stores them. WLED puts a gamma of 2.2 between them and its LEDs, so
what it stores are monitor colours, and so is the ``rgb_color`` of a bulb: there is nothing to
convert. ``fauxled.ring`` makes colours of them that are equally far apart.
"""

from enum import IntEnum
from functools import cache

from fauxled.color import BLACK, HSV, RGB, hsv_to_rgb
from fauxled.manifest import load_palettes
from fauxled.rng import Random

type Colors = tuple[RGB, RGB, RGB]
type Stops = list[tuple[float, RGB]]
type Layout = list[tuple[float, int]]  # which of the strip's own colours is where, counted from 1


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


def stops_of(palette: int, colors: Colors, random: Random, cycle: int, *, closed: bool) -> Stops:
    """Return the stops of a palette, which is given by its number.

    The colours of the strip matter only to the palettes that are made of them, and chance only to
    "* Random Cycle", which has other colours in every ``cycle``. "Default" is the first colour
    here; an effect that wants another default asks for that one.

    A ``closed`` palette runs past a lamp again and again. So it has room behind its last colour, in
    which that blends into the first one.
    """
    if palette == Meta.RANDOM_CYCLE:
        found = _by_chance(random, cycle)
    elif palette <= Meta.COLORS_ONLY:
        layout = _layout(Meta(palette), colors[2])
        found = [(position, colors[number - 1]) for position, number in layout]
    else:
        found = _stored(palette)
    room = 1 - _SEAM if closed else 1.0
    return [(position * room, color) for position, color in found]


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
    return [*_stored(palette)]


@cache
def _stored(palette: int) -> Stops:
    palettes = load_palettes()
    if palette >= len(palettes):
        raise ValueError(f"there is no palette {palette}; the last one is {len(palettes) - 1}")
    return [
        # Sixteen-colour palettes have no positions; their colours are spread evenly.
        (i / 15 if stop.position is None else stop.position / 255, RGB(*stop.rgb))
        for i, stop in enumerate(palettes[palette].stops or ())
    ]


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

# WLED's default is to pick "colors that go together": here, four hues with these distances.
_HARMONIES = (
    (0, 30, 60, 90),  # neighbours on the colour circle
    (0, 30, 180, 210),  # two pairs of neighbours, opposite each other
    (0, 150, 210, 0),  # a colour and the two beside its opposite
    (0, 120, 240, 0),  # three at equal distances
    (0, 90, 180, 270),  # four at equal distances
)


def _by_chance(random: Random, cycle: int) -> Stops:
    base = 360 * random(cycle)
    steps = _HARMONIES[int(random(cycle, 0) * len(_HARMONIES))]
    colors = [
        hsv_to_rgb(HSV(base + step, 70 + 30 * random(cycle, 1, i), 60 + 40 * random(cycle, 2, i)))
        for i, step in enumerate(steps)
    ]
    return [(i / 3, color) for i, color in enumerate(colors)]
