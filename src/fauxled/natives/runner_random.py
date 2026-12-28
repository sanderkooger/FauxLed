"""Runner Random: a spot of light runs from lamp to lamp, and every spot draws its own colour.

It runs like the one of Runner Dark: all other lamps are off, and a spot takes its colour along. But
the next one does not get the next colour of the palette. It draws one by chance, which never is the
one that the last spot had. So the colours of a palette that has only two take turns.

With the palette Default, a spot draws the first or the second colour of the strip, unless that is
black. Here it can have the same one as the last spot. As long as nobody has chosen any colours for
the strip, Default is a rainbow.

Source: FauxLed's own
"""

from fauxled.color import RGB
from fauxled.native import DARK, Course, Look, native
from fauxled.natives.runner_dark import spot_at


@native(
    "Runner Random",
    controls={
        "color1": "A color of the spots, with the palette Default or * Colors 1&2",
        "color2": "The other one, with the same palettes",
        "palette": "The colors that a spot can draw; Default is color 1 or 2",
        "seconds_per_spot": "How long a spot of light takes to the next lamp",
        "direction": "Where it runs",
        "intensity": "How sharply the lamps change",
    },
    default_palette="Rainbow",
    ring=6,
)
def runner_random(course: Course, lamp: int, tick: int) -> Look:
    """Light the lamp that the spot has come to, in the colour that the spot has drawn."""
    spot = spot_at(course, lamp, tick)
    return DARK if spot is None else Look(_drawn(course, spot))


def _drawn(course: Course, spot: int) -> RGB:
    """Return the colour that a spot has drawn.

    Nothing is remembered from one spot to the next. So every other spot draws from all colours, and
    those between them from what the spots before and after them have left.
    """
    colors = course.pool(spot)
    if len(colors) == 2 and course.settings.palette:
        return colors[(spot + int(2 * course.random())) % 2]
    if len(colors) > 2 and spot % 2:
        beside = _drawn(course, spot - 1), _drawn(course, spot + 1)
        colors = tuple(color for color in colors if color not in beside)
    return colors[int(course.random(spot) * len(colors))]
