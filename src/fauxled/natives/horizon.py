"""Horizon: the sun comes up once, slowly, from one end of the strip to the other.

Every lamp goes through the palette from its first colour to its last, and then stays there. It gets
five or six commands for all of that, because each fade takes fifteen spots, up to a minute. The
lamps follow each other, one spot apart. Whoever chooses the effect again sees another sunrise.

Source: FauxLed's own
"""

from bisect import bisect_right
from math import inf

from fauxled.native import ONE_WAY, STEPS, Course, Edge, native


@native(
    "Horizon",
    controls={
        "palette": "The colors of the sky, from night to day",
        "seconds_per_spot": "How much later the next lamp is",
        "direction": "Where the sun comes up",
    },
    channels=("color", "brightness"),
    default_palette="Fire",
    directions=ONE_WAY,
    knots=3,
    fades=5,
    along=False,
    once=True,
    slow=15,
    follows=True,
    closed=False,
)
def horizon(course: Course, lamp: int, phase: float) -> Edge:
    """Go through the palette once, as soon as the sun has reached the lamp."""
    place, count = course.place(lamp), len(course.knots)
    knots = [place + knot.place / STEPS for knot in course.knots]
    ahead = bisect_right(knots, phase)
    start, end = knots[ahead - 1] if ahead else 0.0, knots[ahead] if ahead < count else inf
    return Edge(start, end, course.color(max(ahead - 1, 0)), course.color(min(ahead, count - 1)))
