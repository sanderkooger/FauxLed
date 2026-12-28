"""Candle: the lamps flicker like the light of a flame.

In every tick, chance decides how far the flame ducks. It loses that much of its light, and goes as
far towards the second colour, if that is not black. Most of the time it hardly moves, and now and
then it ducks low. The intensity is how much: at 0 the flame burns calmly, and at 255 it can go more
than half of the way. The whole strip is one flame, unless every few lamps have one of their own.

Source: FauxLed's own
"""

from fauxled.color import BLACK, pure, turned
from fauxled.native import FORWARD, MAX_INTENSITY, Course, Look, native

# How far a flame ducks at most, at the lowest intensity and at the highest one.
_CALM, _WILD = 0.2, 0.7


@native(
    "Candle",
    controls={
        "color1": "The flame",
        "color2": "Its color when it ducks",
        "seconds_per_spot": "How long the flame takes for a move",
        "intensity": "How much it flickers",
        "width": "How many lamps share a flame; 0 is all of them",
    },
    directions=(FORWARD,),
)
def candle(course: Course, lamp: int, tick: int) -> Look:
    """Let the flame of the lamp duck by chance."""
    motion, (color, other, _) = course.motion, course.settings.colors
    flame = int(lamp / motion.width) if motion.width else 0
    most = _CALM + (_WILD - _CALM) * motion.intensity / MAX_INTENSITY
    # The square of an even chance: most often it is small.
    ducks = most * course.random(flame, tick) ** 2
    shown = pure(color)
    if other != BLACK:
        shown = turned(shown, pure(other), ducks)
    return Look(shown, max(color) / 255 * (1 - ducks))
