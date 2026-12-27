"""Tide: a wave of cooler white runs through warm white.

It is made of whites and of nothing else, so it needs lamps whose white can be adjusted. On the
crest, they have the coolest white that all of them can show. Depth is how far they go from there to
the warmest one between two crests. Their brightness stays as it is.

Source: FauxLed's own
"""

from fauxled.color import ColorTemperature
from fauxled.native import Course, Edge, native
from fauxled.natives.swell import ramp, swell


@native(
    "Tide",
    controls={
        "seconds_per_spot": "How long the tide takes to the next lamp",
        "direction": "Where the tide runs",
        "softness": "How gently the white changes",
        "depth": "How much warmer it gets between two crests",
        "width": "How many lamps a crest covers",
    },
    channels=("temperature",),
    knots=2,
    fades=2,
    ramp=ramp,
)
def tide(course: Course, lamp: int, phase: float) -> Edge:
    """Let the white of a lamp get cooler and warmer again."""
    warmest, coolest = (ColorTemperature(kelvin).mired for kelvin in course.whites)
    down = (warmest - coolest) * course.motion.depth / 100

    def white(height: float) -> ColorTemperature:
        return ColorTemperature.from_mired(coolest + down * (1 - height))

    return swell(course, lamp, phase, white)
