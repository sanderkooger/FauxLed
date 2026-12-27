"""Handover: one colour passes from lamp to lamp along a quiet ground.

While a lamp comes up, the one before it goes down, so there is always about one light on the strip.
The ground is the second colour. While that is black, a lamp goes down to the faintest light that it
can give, in the hue that it had: a lamp that is told to go dark would switch off. So only its
brightness has to change then.

With a palette, every pass has a colour of its own. After eight of them, they come again.

Source: FauxLed's own
"""

from fauxled.color import BLACK, RGB, glow
from fauxled.native import Course, Edge, native

COLORS = 8  # that a palette gives, one after another


@native(
    "Handover",
    controls={
        "color1": "The light that passes",
        "color2": "The ground",
        "palette": "A color for every pass",
        "seconds_per_spot": "How long the light takes to the next lamp",
        "direction": "Where the light runs",
    },
    channels=("color", "brightness"),
    fades=2,
    passing=True,
)
def handover(course: Course, lamp: int, phase: float) -> Edge:
    """Come up before the light is there and go down behind it, each in one fade."""

    def light(number: int) -> RGB:
        return course.palette(number % COLORS / COLORS, number)

    def ground(number: int) -> RGB:
        second = course.settings.color2
        return glow(light(number)) if second == BLACK else second

    last, coming = course.passes(lamp, phase)
    down, up = last.phase + course.spots, coming.phase - course.spots
    if down > up:  # the light turns round so close by that the lamp stays lit
        return Edge(last.phase, coming.phase, light(last.number), light(last.number))
    if phase < down:
        return Edge(last.phase, down, light(last.number), ground(last.number))
    if phase >= up:
        return Edge(up, coming.phase, ground(last.number), light(coming.number))
    return Edge(down, up, ground(last.number), ground(last.number))
