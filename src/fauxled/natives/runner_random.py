"""Runner Random: a spot of light runs from lamp to lamp, and every lamp it comes to draws a colour.

It runs like the one of Runner Dark, and all other lamps are off. But a spot does not take its
colour along: every lamp that it comes to draws one by chance, and that can be the one that the last
lamp had. Only the colours of a palette that has no more than two of them take turns, and chance
decides which one begins.

With the palette Default, a lamp draws the first or the second colour of the strip, unless that is
black. These do not take turns. As long as nobody has chosen any colours for the strip, Default is a
rainbow.

Source: FauxLed's own
"""

from fauxled.color import RGB
from fauxled.native import DARK, Course, Look, native
from fauxled.natives.runner_dark import spot_at


@native(
    "Runner Random",
    controls={
        "color1": "A color of the lamps, with the palette Default or * Colors 1&2",
        "color2": "The other one, with the same palettes",
        "palette": "The colors that a lamp can draw; Default is color 1 or 2",
        "seconds_per_spot": "How long a spot of light takes to the next lamp",
        "direction": "Where it runs",
        "intensity": "How sharply the lamps change",
    },
    default_palette="Rainbow",
    ring=6,
)
def runner_random(course: Course, lamp: int, tick: int) -> Look:
    """Light the lamp that the spot has come to, in a colour that it draws by chance."""
    return DARK if spot_at(course, lamp, tick) is None else Look(_drawn(course, tick))


def _drawn(course: Course, tick: int) -> RGB:
    """Return the colour that the lamp of this tick has drawn.

    Only the tick counts, and not where the spot is. So both halves of a strip have the same colour,
    and two colours take turns in every direction, also if that changes on the way.
    """
    colors = course.pool(tick)
    if len(colors) == 2 and course.settings.palette:
        return colors[(tick + int(2 * course.random())) % 2]
    return colors[int(course.random(tick) * len(colors))]
