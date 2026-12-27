"""Swell: a wave of light runs along the strip, and no colour changes.

The palette lies along the strip as in Spread, and only the brightness goes up and down. The eye
sees motion in brightness far better than motion in colour.

Source: FauxLed's own
"""

from collections.abc import Callable

from fauxled.native import STEPS, Course, Edge, Tint, dimmed, native


def width(course: Course) -> float:
    """Return how many spots a swell covers: the whole wave, or what the user wants."""
    return min(course.motion.width or course.period, course.period)


def ramp(course: Course) -> float:
    """Return how long the light takes to the crest. With all softness, it has no rest there."""
    return width(course) / 2 * course.motion.softness / 100


def swell(course: Course, lamp: int, phase: float, shade: Callable[[float], Tint]) -> Edge:
    """Return the edge of a lamp on a swell, which has a ramp on each side of its crest.

    ``shade`` returns what the lamp shows at a height from 0, between two swells, to 1 on the crest.
    """
    up = course.ramp
    end = max(round(width(course) * STEPS) / STEPS, 2 * up)
    heights = {0.0: 0.0, up: 1.0, end - up: 1.0, end: 0.0}
    heights.pop(course.period, None)  # there, the next swell begins
    places = [*heights]
    return course.wave(lamp, phase, places, lambda knot, _: shade(heights[places[knot]]))


@native(
    "Swell",
    controls={
        "color1": "The light that swells",
        "palette": "What lies along the strip",
        "seconds_per_spot": "How long a swell takes to the next lamp",
        "direction": "Where the swells run",
        "softness": "How gently the light comes and goes",
        "depth": "How dark it gets between two swells",
        "width": "How many lamps a swell covers",
    },
    channels=("brightness",),
    knots=2,
    fades=2,
    ramp=ramp,
)
def brightness(course: Course, lamp: int, phase: float) -> Edge:
    """Let the light of a lamp go up and down in its own colour."""
    color, depth = course.palette(lamp / max(course.length - 1, 1)), course.motion.depth / 100
    return swell(course, lamp, phase, lambda height: dimmed(color, 1 - depth * (1 - height)))
