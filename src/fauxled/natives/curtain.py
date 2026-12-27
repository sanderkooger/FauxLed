"""Curtain: a front runs along the strip, and every lamp keeps the colour that it brings.

The next front has the next colour of the palette. So a lamp gets one command for each of them, and
between two fronts the whole strip has one colour. With less softness, a lamp changes later and more
quickly, which makes the front sharper.

Source: FauxLed's own
"""

from fauxled.native import Course, Edge, native


@native(
    "Curtain",
    controls={
        "palette": "The colors, one for every front",
        "seconds_per_spot": "How long a front takes to the next lamp",
        "direction": "Where the fronts run",
        "softness": "How long before a front arrives a lamp begins to change",
    },
    channels=("color", "brightness"),
    default_palette="Rainbow",
    knots=2,
    fades=1,
    passing=True,
    ramp=lambda course: course.spots * course.motion.softness / 100,
    grain=0,
)
def curtain(course: Course, lamp: int, phase: float) -> Edge:
    """Fade to the new colour just before the front is there, and stay in it."""
    last, coming = course.passes(lamp, phase)
    old, new = course.shade(last.number), course.shade(coming.number)
    front = max(coming.phase - course.ramp, last.phase)
    if phase < front:
        return Edge(last.phase, front, old, old)
    return Edge(front, coming.phase, old, new)
