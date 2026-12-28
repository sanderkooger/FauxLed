"""The colour ring: a palette as a few colours that are equally far apart.

A wave gives a lamp another colour in every tick. If all of them are equally far apart, the hue
turns at an even pace, and no lamp seems to hurry or to wait. The places of the colours in a palette
do not see to that: WLED's Rainbow has three colours between red and yellow, and none that is cyan.
So a ring is measured along the way that the colours take, round the colour circle. A rainbow of six
is red, yellow, green, cyan, blue and magenta then, 60 degrees apart.

An effect declares how many colours its ring has. What a palette says about brightness is not part
of it, because a wave of colours leaves the brightness alone. docs/adr/0025 has the reasons.
"""

from bisect import bisect_right
from collections.abc import Sequence
from functools import lru_cache
from itertools import accumulate, pairwise
from typing import NamedTuple

from fauxled.color import BLACK, RGB, apart, dimmed, mix, pure, turned


class Stop(NamedTuple):
    """A colour of a palette, and where it is."""

    position: float  # 0-1
    color: RGB  # at full value
    light: float  # how much of that there is, 0-1


type Stops = tuple[Stop, ...]


def lighted(palette: Sequence[tuple[float, RGB]], *, closed: bool) -> Stops:
    """Take the colours of a palette and their light apart.

    Black has no colour, so it is in that of its nearest neighbour, without any light. In a
    ``closed`` palette, the last colour comes before the first one.
    """
    lights = [(position, color) for position, color in palette if color != BLACK]

    def neighbour(position: float) -> RGB:
        def away(light: tuple[float, RGB]) -> float:
            distance = abs(position - light[0])
            return min(distance, 1 - distance) if closed else distance

        return min(lights, key=away)[1] if lights else BLACK

    return tuple(
        Stop(position, pure(color if max(color) else neighbour(position)), max(color) / 255)
        for position, color in palette
    )


@lru_cache(maxsize=256)
def ring(stops: Stops, size: int, *, closed: bool) -> tuple[RGB, ...]:
    """Return so many colours at full value, equally far apart on the way through a palette.

    They begin with its first colour. A ``closed`` palette goes on from its last colour to its first
    one, and any other goes back the way it came. Either way, the ring has no end.
    """
    colors = [stop.color for stop in stops]
    way = [*colors, colors[0]] if closed else [*colors, *reversed(colors[:-1])]
    ends = [0.0, *accumulate(apart(one, other) for one, other in pairwise(way))]
    whole, found = ends[-1], []
    for number in range(size):
        place = whole * number / size
        after = min(bisect_right(ends, place), len(ends) - 1)
        length = ends[after] - ends[after - 1] if after else 0
        part = (place - ends[after - 1]) / length if length else 0
        found.append(turned(way[after - 1], way[after], part) if after else way[0])
    return tuple(found)


@lru_cache(maxsize=256)
def different(colors: tuple[RGB, ...]) -> tuple[RGB, ...]:
    """Return each of these colours at full value once.

    Two of them are the same if they are less than a degree apart, because nobody can see that. A
    ring has such a pair where its palette goes back the way it came.
    """
    found: list[RGB] = []
    for color in colors:
        if all(apart(color, other) >= 1 for other in found):
            found.append(color)
    return tuple(found)


def along(stops: Stops, position: float) -> Stop:
    """Return what a palette has at a place, 0-1: the colour, and how much light."""
    after = bisect_right([stop.position for stop in stops], position)
    if after in (0, len(stops)):
        return stops[0 if after == 0 else -1]
    one, other = stops[after - 1], stops[after]
    part = (position - one.position) / (other.position - one.position)
    shown = mix(dimmed(one.color, one.light), dimmed(other.color, other.light), part)
    return Stop(position, pure(shown), max(shown) / 255)
