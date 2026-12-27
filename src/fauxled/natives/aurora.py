"""Aurora (native): soft swells of light drift along the strip and fade away, like northern lights.

Two swells run through each other from both sides, so what drifts along the strip lights up and
fades away again. A third and slower one leads the colours to and fro through the palette. A lamp
looks at this sky once per fade, and goes evenly to what it will see next. The sky is so slow that
this comes very close to a picture with sixty frames a second (docs/adr/0019).

Source: FauxLed's own
"""

from math import floor, sin, tau
from typing import NamedTuple

from fauxled.color import RGB
from fauxled.native import ONE_WAY, Course, Edge, dimmed, native, stagger

KNOTS = 64  # that a lamp passes until the sky is as it was
_WIDTH = 5  # the spots of the narrowest swell, if nobody asks for another width
_LEAST_SOFTNESS = 0.5  # steeper swells would need more knots


class Drift(NamedTuple):
    """How a swell drifts."""

    often: int  # it comes by so often until the sky is as it was
    wide: float  # so many times as wide as the narrowest swell; below 0, it runs the other way
    begin: float  # where it is at first

    def at(self, course: Course, lamp: int, knot: float) -> float:
        """Return its height at a lamp and a time, which is counted in knots: from -1 to 1."""
        width = (course.motion.width or _WIDTH) * self.wide
        return sin(tau * (self.often * knot / KNOTS - course.place(lamp) / width) + self.begin)


type Sky = tuple[Drift, Drift, Drift]  # two swells of light, and that of the colours

CALM: Sky = (Drift(5, 1, 0), Drift(7, -1.6, 1), Drift(3, 2.6, 2))


def look(course: Course, sky: Sky, lamp: int, knot: float) -> RGB:
    """Return what a lamp sees of the sky at a time, which is counted in knots."""
    one, other, hue = (drift.at(course, lamp, knot) for drift in sky)
    softness = max(course.motion.softness / 100, _LEAST_SOFTNESS)
    height = min(max(0.5 + (one + other) / 4 / softness, 0), 1)
    return dimmed(course.along(0.5 + hue / 2), 1 - course.motion.depth / 100 * (1 - height))


def drifting(course: Course, sky: Sky, lamp: int, phase: float) -> Edge:
    """Fade from what a lamp sees at one knot to what it sees at the next one."""
    spots, own = course.spots, stagger(lamp)
    knot = floor(phase / spots - own)
    start = (knot + own) * spots
    colors = (look(course, sky, lamp, which + own) for which in (knot, knot + 1))
    return Edge(start, start + spots, *colors)


CONTROLS = {
    "palette": "The colors of the sky",
    "seconds_per_spot": "How long a lamp takes for a step",
    "direction": "Where the light drifts",
    "softness": "How gently the light comes and goes",
    "depth": "How dark it gets between two swells",
    "width": "How many lamps a swell covers",
}


@native(
    "Aurora (native)",
    controls=CONTROLS,
    channels=("color", "brightness"),
    default_palette="Aurora",
    directions=ONE_WAY,
    knots=KNOTS,
    fades=KNOTS,
    along=False,
    closed=False,
    grain=1 / 8,
)
def aurora(course: Course, lamp: int, phase: float) -> Edge:
    """Drift slowly through greens."""
    return drifting(course, CALM, lamp, phase)
