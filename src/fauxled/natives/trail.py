"""Trail: a light runs along the strip and leaves a tail that fades away.

A lamp comes up quickly, in half a spot, and then takes a long time to go down. So one can see where
the light came from. The tail is half as long as the strip, if nobody asks for another width. It
goes down to the second colour, or to the faintest light in its own hue while that is black.

With a palette, every pass has the next of its colours.

Source: FauxLed's own
"""

from fauxled.color import BLACK, RGB, glow
from fauxled.native import Course, Edge, native


@native(
    "Trail",
    controls={
        "color1": "The light that runs",
        "color2": "The ground",
        "palette": "A color for every pass",
        "seconds_per_spot": "How long the light takes to the next lamp",
        "direction": "Where the light runs",
        "width": "The length of the tail",
    },
    channels=("color", "brightness"),
    fades=2,
    passing=True,
    ramp=lambda course: course.spots / 2,
    grain=0,
)
def trail(course: Course, lamp: int, phase: float) -> Edge:
    """Come up shortly before the light is there, and go down behind it for a long time."""

    def light(number: int) -> RGB:
        return course.shade(number)

    def ground(number: int) -> RGB:
        second = course.settings.color2
        return glow(light(number)) if second == BLACK else second

    rise = course.ramp
    places = 1 + max(map(course.place, (0, (course.length - 1) // 2, course.length - 1)))
    tail = course.lasting(max(course.motion.width or places / 2, 2 * rise))
    tail = min(tail, course.period - rise)

    last, coming = course.passes(lamp, phase)
    up = coming.phase - rise
    fall = Edge(last.phase, last.phase + tail, light(last.number), ground(last.number))
    if up - last.phase < course.spots:  # the light turns round so close by that the lamp stays lit
        return Edge(last.phase, coming.phase, fall.origin, light(coming.number))
    # The light can also come back before the tail is gone. Then the lamp comes up from there.
    down = min(fall.end, up)
    if phase < down:
        return Edge(last.phase, down, fall.origin, fall.at(down))
    if phase >= up:
        return Edge(up, coming.phase, fall.at(up), light(coming.number))
    return Edge(down, up, fall.target, fall.target)
