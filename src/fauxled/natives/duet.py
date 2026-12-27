"""Duet: every other lamp has one of two colours, and then they swap.

All lamps change at the same moment. So this is for a few lamps that one sees together: from two to
eight. With a palette, the two colours are those of it that differ the most.

Source: FauxLed's own
"""

from fauxled.color import RGB
from fauxled.compiler import most_different
from fauxled.native import Course, Edge, native


@native(
    "Duet",
    controls={
        "color1": "One color",
        "color2": "The other one",
        "palette": "Where both come from",
        "seconds_per_spot": "How long until they swap",
        "softness": "How gently they swap",
    },
    channels=("color", "brightness"),
    default_palette="* Colors 1&2",
    directions=(),
    knots=2,
    fades=2,
    along=False,
    ramp=lambda course: course.spots * course.motion.softness / 100,
    grain=0,
    least=2,
    most=8,
)
def duet(course: Course, lamp: int, phase: float) -> Edge:
    """Fade to the colour of the neighbours, and rest until they come back."""
    both = most_different(course.knots)

    def color(swap: int) -> RGB:
        return course.color(both[(swap + lamp) % 2], swap)

    swap = int(phase // course.spots)
    begin, old, new = swap * course.spots, color(swap - 1), color(swap)
    there = begin + course.ramp
    if phase < there:
        return Edge(begin, there, old, new)
    return Edge(there, begin + course.spots, new, new)
