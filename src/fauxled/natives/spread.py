"""Spread: the palette lies along the strip and stands still.

Every lamp gets one command and then keeps its colour, so nothing is quieter for a network. The
first lamp has the beginning of the palette and the last one its end.

Source: FauxLed's own
"""

from math import inf

from fauxled.native import Course, Edge, native


@native(
    "Spread",
    controls={"palette": "What lies along the strip"},
    channels=("color", "brightness"),
    default_palette="Rainbow",
    directions=(),
    knots=1,
    fades=0,
    along=False,
)
def spread(course: Course, lamp: int, _phase: float) -> Edge:
    """Give every lamp its place on the palette."""
    color = course.palette(lamp / max(course.length - 1, 1))
    return Edge(-inf, inf, color, color)
