"""Runner: a wave of colours runs from spot to spot.

When the front of a colour reaches a lamp, the one before it goes on to the next colour. All lamps
are in motion all the time, and each of them repeats what its neighbour did one spot earlier. A wave
shows the whole palette and then begins again.

Source: FauxLed's own
"""

from fauxled.color import RGB
from fauxled.native import Course, Edge, native


@native(
    "Runner",
    controls={
        "palette": "The colors of a wave",
        "seconds_per_spot": "How long a color takes to the next lamp",
        "direction": "Where the wave runs",
    },
    channels=("color", "brightness"),
    default_palette="Rainbow",
)
def runner(course: Course, lamp: int, phase: float) -> Edge:
    """Spread the knots of a wave evenly over the palette."""

    def color(knot: int, wave: int) -> RGB:
        return course.palette(knot / course.knots, wave, moving=True)

    return course.wave(lamp, phase, color)
