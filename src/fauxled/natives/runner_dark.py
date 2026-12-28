"""Runner Dark: a spot of light runs from lamp to lamp, and all the others are off.

In every tick, the spot is one lamp further, and the lamp that it has left goes dark. It keeps its
colour on the way. When it has been everywhere, the next one sets off in the next colour of the
palette. Back and forth, it turns round at the ends of the strip. From the middle or from the ends,
each half of the strip has a spot of its own. The brightness of a spot is that of the strip.

Source: FauxLed's own
"""

from fauxled.native import BACK_AND_FORTH, DARK, Course, Look, native


@native(
    "Runner Dark",
    controls={
        "palette": "The colors of the spots, one after another",
        "seconds_per_spot": "How long a spot of light takes to the next lamp",
        "direction": "Where it runs",
        "intensity": "How sharply the lamps change",
    },
    default_palette="Rainbow",
    ring=6,
)
def runner_dark(course: Course, lamp: int, tick: int) -> Look:
    """Light the lamp that the spot has come to, and no other."""
    spot = spot_at(course, lamp, tick)
    return DARK if spot is None else Look(course.color(spot))


def spot_at(course: Course, lamp: int, tick: int) -> int | None:
    """Return the number of the spot that is at a lamp, counted from 0; None if there is no spot."""
    last = course.places - 1
    if course.direction == BACK_AND_FORTH:
        spot, place = divmod(tick, max(last, 1))  # so the lamps at the ends are lit once
        place = last - place if spot % 2 else place
    else:
        spot, place = divmod(tick, last + 1)
    return spot if course.place(lamp) == place else None
