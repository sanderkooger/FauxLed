"""Embers: here and there a lamp begins to glow, and then slowly goes out.

Every lamp glows once in each of its rounds, at a moment that is left to chance, and in one of the
colours of the palette. It needs one spot to light up and two to go out, of the eight in a round.
The same seed always gives the same embers.

Source: FauxLed's own
"""

from math import floor

from fauxled.color import RGB
from fauxled.native import STEPS, Course, Edge, dimmed, native, stagger


@native(
    "Embers",
    controls={
        "palette": "The colors in which they glow",
        "seconds_per_spot": "How long an ember takes to light up",
        "depth": "How dark an ember gets",
    },
    channels=("color", "brightness"),
    default_palette="Orangery",
    directions=(),
    knots=8,
    fades=2,
    along=False,
    grain=0,
)
def embers(course: Course, lamp: int, phase: float) -> Edge:
    """Light up at some moment of the round, and go out again."""
    spots, period, random = course.spots, course.period, course.random
    own = stagger(lamp) * period

    def begin(number: int) -> float:
        """Return when the lamp begins to glow in one of its rounds, with time to go out in it."""
        free = (period - 3 * spots) * STEPS
        return own + number * period + int(random(lamp, number) * free) / STEPS

    def light(number: int) -> RGB:
        return course.shade(int(random(lamp, number, 1) * 1000))

    def rest(number: int) -> RGB:
        return dimmed(light(number), 1 - course.motion.depth / 100)

    number = floor((phase - own) / period)
    if phase < begin(number):
        number -= 1
    lit = begin(number) + spots
    out, coming = lit + 2 * spots, begin(number + 1)
    if phase < lit:
        return Edge(lit - spots, lit, rest(number - 1), light(number))
    if phase < out:
        return Edge(lit, out, light(number), rest(number))
    return Edge(out, coming, rest(number), rest(number))
