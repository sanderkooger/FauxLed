"""Runner: a wave of colours runs from spot to spot.

When the front of a colour reaches a lamp, the one before it goes on to the next colour. All lamps
are in motion all the time, and each of them repeats what its neighbour did one spot earlier. A wave
shows the whole palette and then begins again. Its knots are those of the palette, at their places,
as far as there is time for them.

Source: FauxLed's own
"""

from fauxled.native import STEPS, Course, Edge, native


@native(
    "Runner",
    controls={
        "palette": "The colors of a wave",
        "seconds_per_spot": "How long a color takes to the next lamp",
        "direction": "Where the wave runs",
    },
    channels=("color", "brightness"),
    default_palette="Rainbow",
    follows=True,
)
def runner(course: Course, lamp: int, phase: float) -> Edge:
    """Let the palette slide past the lamp."""
    places = [knot.place / STEPS for knot in course.knots]
    return course.wave(lamp, phase, places, course.color)
