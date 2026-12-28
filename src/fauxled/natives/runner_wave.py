"""Runner Wave: a wave of colours runs from spot to spot.

In every tick, each lamp takes over the colour that the lamp before it had, and the first one gets
the next colour of the palette. All of them fade at the same time, so the colours seem to glide
along the strip. The brightness is that of the strip, and never changes.

Source: FauxLed's own
"""

from fauxled.native import Course, Look, native


@native(
    "Runner Wave",
    controls={
        "palette": "The colors of the wave",
        "seconds_per_spot": "How long a color takes to the next lamp",
        "direction": "Where the wave runs",
        "intensity": "How sharply the colors change",
    },
    default_palette="Rainbow",
    ring=6,
)
def runner_wave(course: Course, lamp: int, tick: int) -> Look:
    """Let the ring of colours pass the lamp."""
    return Look(course.color(course.passed(lamp, tick)))
