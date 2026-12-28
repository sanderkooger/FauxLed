"""Aurora (native): soft swells of light drift along the strip and fade away, like northern lights.

Two swells run through each other from both sides, so what drifts along the strip lights up and
fades away again. The colours go to and fro through the palette, and pass from lamp to lamp. In
every tick, a lamp looks at this sky and fades to what it sees there. The sky changes slowly, so
nobody can tell that from a picture with sixty frames a second (docs/adr/0019).

Source: FauxLed's own
"""

from math import sin, tau
from typing import NamedTuple

from fauxled.native import ONE_WAY, Course, Look, native

ROUND = 240  # ticks, after which the sky is as it was
_WIDTH = 5  # the spots of the narrowest swell, if nobody asks for another width
_LEAST_SOFTNESS = 0.5  # a steeper swell would jump from tick to tick


class Swell(NamedTuple):
    """How a swell of light drifts."""

    often: int  # it comes by so often in a round
    wide: float  # so many times as wide as the narrowest swell; below 0, it runs the other way
    begin: float  # where it is at first

    def at(self, course: Course, lamp: int, tick: int) -> float:
        """Return its height at a lamp, from -1 to 1."""
        width = (course.motion.width or _WIDTH) * self.wide
        return sin(tau * (self.often * tick / ROUND - course.place(lamp) / width) + self.begin)


class Sky(NamedTuple):
    """Two swells of light, and how often the colours go to and fro in a round."""

    one: Swell
    other: Swell
    colors: int


CALM = Sky(Swell(5, 1, 0), Swell(7, -1.6, 1), 4)


def drifting(course: Course, sky: Sky, lamp: int, tick: int) -> Look:
    """Return what a lamp sees of the sky."""
    softness = max(course.motion.softness / 100, _LEAST_SOFTNESS)
    height = (sky.one.at(course, lamp, tick) + sky.other.at(course, lamp, tick)) / 4 / softness
    light = 1 - course.motion.depth / 100 * (1 - min(max(0.5 + height, 0), 1))
    hue = sin(tau * sky.colors * course.passed(lamp, tick) / ROUND)
    _, color, own = course.along(0.5 + hue / 2)
    return Look(color, own * light)


CONTROLS = {
    "palette": "The colors of the sky",
    "seconds_per_spot": "How long a lamp takes for a step",
    "direction": "Where the light drifts",
    "intensity": "How sharply a lamp changes",
    "softness": "How gently the light comes and goes",
    "depth": "How dark it gets between two swells",
    "width": "How many lamps a swell covers",
}


@native(
    "Aurora (native)",
    controls=CONTROLS,
    default_palette="Aurora",
    directions=ONE_WAY,
    closed=False,
)
def aurora(course: Course, lamp: int, tick: int) -> Look:
    """Drift slowly through greens."""
    return drifting(course, CALM, lamp, tick)
