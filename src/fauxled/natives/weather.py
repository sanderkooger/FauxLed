"""Weather: every lamp wanders slowly through the palette, and mostly looks like its neighbours.

There is no wave and no direction. Each lamp goes from one colour to another, back and forth along
the palette, as chance decides. Lamps that are close to each other have much the same weather.

Source: FauxLed's own
"""

from math import floor

from fauxled.color import RGB
from fauxled.native import Course, Edge, native, stagger

# How far the weather is from one lamp to the next, and from one knot to the next. Two that are one
# apart have hardly anything to do with each other. At this pace, no fade cuts a corner of any
# palette so that one could see it.
APART, PACE = 0.4, 0.15


@native(
    "Weather",
    controls={
        "palette": "The colors through which the lamps wander",
        "seconds_per_spot": "Half the time that a lamp takes for a step",
    },
    channels=("color", "brightness"),
    default_palette="Cloud",
    directions=(),
    knots=1,
    fades=1,
    along=False,
    slow=2,
    closed=False,
    grain=1 / 8,
)
def weather(course: Course, lamp: int, phase: float) -> Edge:
    """Fade to the colour that the lamp will have at its next knot."""
    spots, own = course.spots, stagger(lamp)

    def color(knot: int) -> RGB:
        return course.along(course.random.noise(0, lamp * APART, (knot + own) * PACE))

    knot = floor(phase / spots - own)
    start = (knot + own) * spots
    return Edge(start, start + spots, color(knot), color(knot + 1))
