"""Runner Random: a spot of light runs from lamp to lamp, and every lamp it comes to draws a colour.

It runs like the one of Runner Dark: all other lamps are off, and one spot lights the lamps one
after another. But a spot does not take its colour along: every lamp that lights up draws its
colour by chance. A palette that has only two colours takes turns, so that a lamp never has the
colour of the one before it; chance only decides which one begins.

With the palette Default, a lamp draws the first or the second colour of the strip, unless that is
black. As long as nobody has chosen any colours for the strip, Default is a rainbow.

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
    return DARK if spot is None else Look(_drawn(course, tick))


def _drawn(course: Course, tick: int) -> RGB:
    """Return the colour that the lamp of this tick has drawn.

    Every tick draws anew, so the colour changes at every lamp that the spot comes to. With two
    colours they take turns, so a lamp never has the colour of the one before it.
    """
    colors = course.pool(tick)
    if len(colors) == 1:
        return colors[0]
    if len(colors) == 2 and course.settings.palette:
        return colors[(tick + int(2 * course.random())) % 2]
    return colors[min(int(course.random(tick) * len(colors)), len(colors) - 1)]
