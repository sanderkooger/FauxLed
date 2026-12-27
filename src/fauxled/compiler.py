"""The palette compiler: turns a palette into the fewest knots with which fades still show it.

A lamp gets a command for every knot, and needs time for the fade that it begins with it. So a
palette loses knots, in an order that only depends on its colours:

1. those that nobody would miss, whichever way a bulb takes between the others;
2. and then, again and again, one of the two ends of the shortest edge: the one that is missed less.

It stops as soon as every edge is long enough and the network can carry all fades. So a faster pace
costs colours of a palette, and never makes a fade too short. docs/adr/0017 has the reasons.
"""

from collections.abc import Sequence
from functools import lru_cache
from itertools import combinations, pairwise
from math import ceil, dist, inf
from typing import NamedTuple

from fauxled.color import (
    RGB,
    XY,
    Oklab,
    glow,
    mix,
    rgb_to_oklab,
    rgb_to_xy,
    xy_to_rgb,
)

VISIBLE = 0.1  # a distance in Oklab, in which black and white are 1 apart (docs/adr/0008)
_EQUAL = 1e-6  # edges that differ by so little are equally long


class Stop(NamedTuple):
    """A colour of a palette, and where it is."""

    position: float  # 0-1
    color: RGB
    dark: bool = False  # it stands for black, in the hue of its neighbour


class Knot(NamedTuple):
    """A colour that lamps have to reach."""

    place: int  # in whole steps from the beginning of the palette
    color: RGB
    kept: int  # the number of the stop that it was made of


type Stops = tuple[Stop, ...]


@lru_cache(maxsize=256)
def lighted(stops: Stops, *, closed: bool) -> Stops:
    """Return a palette with the faintest light of a neighbour in place of black.

    A lamp that is told to go dark switches off. In the hue of the nearest colour, only its
    brightness has to change on the way. In a ``closed`` palette, the last colour comes before the
    first one.
    """
    lights = [stop for stop in stops if max(stop.color)]

    def away(stop: Stop, light: Stop) -> float:
        distance = abs(stop.position - light.position)
        return min(distance, 1 - distance) if closed else distance

    def hue(stop: Stop) -> RGB:
        return min(lights, key=lambda light: away(stop, light)).color if lights else stop.color

    return tuple(
        stop if max(stop.color) else Stop(stop.position, glow(hue(stop)), True) for stop in stops
    )


@lru_cache(maxsize=1024)
def compiled(
    stops: Stops,
    size: int,
    *,
    closed: bool,
    floor: int = 0,
    longest: float = inf,
    most: float = inf,
    least: int = 1,
) -> tuple[Knot, ...]:
    """Return the knots of a palette that is ``size`` steps long.

    Every edge gets at least ``floor`` steps. All edges together take no more than ``most`` fades,
    where one that is longer than ``longest`` counts as several. The last ``least`` knots stay as
    long as there is room for them: they are moved apart instead. The first and the last colour of a
    palette that is not ``closed`` always stay.
    """
    stops = lighted(stops, closed=closed)
    knots: tuple[Knot, ...] = ()
    for kept in _ladder(stops, closed):
        knots = tuple(Knot(round(stops[n].position * size), stops[n].color, n) for n in kept)
        if len(kept) <= least:
            knots = _apart(knots, size, floor, closed=closed)
        lengths = gaps(knots, size, closed=closed)
        if (
            min(lengths, default=size) >= floor
            and changes(knots, size, longest, closed=closed) <= most
        ):
            break
    return knots


def changes(knots: Sequence[Knot], size: int, longest: float, *, closed: bool) -> int:
    """Return how many fades a lamp makes on its way over all knots.

    Between two equal colours, it needs none. A fade never takes more than ``longest`` steps.
    """
    colors = [knot.color for knot in knots]
    pairs = pairwise([*colors, colors[0]] if closed else colors)
    return sum(
        ceil(gap / longest)
        for gap, (one, other) in zip(gaps(knots, size, closed=closed), pairs, strict=True)
        if one != other
    )


@lru_cache(maxsize=256)
def most_different(knots: tuple[Knot, ...]) -> tuple[int, int]:
    """Return the numbers of the two knots that differ the most, or twice that of the only one."""
    pairs = combinations(range(len(knots)), 2)
    return max(
        pairs,
        key=lambda pair: dist(*(_oklab(knots[number].color) for number in pair)),
        default=(0, 0),
    )


def gaps(knots: Sequence[Knot], size: int, *, closed: bool) -> list[int]:
    """Return how many steps lie between each knot and the next one."""
    places = [knot.place for knot in knots]
    if closed:
        places.append(places[0] + size)
    return [after - before for before, after in pairwise(places)]


def _apart(knots: tuple[Knot, ...], size: int, floor: int, *, closed: bool) -> tuple[Knot, ...]:
    """Make room for the shortest edge, at the cost of the longer ones and no more than needed."""
    lengths = gaps(knots, size, closed=closed)
    whole, shortest = sum(lengths), min(lengths, default=size)
    if shortest >= floor or floor * len(lengths) > whole:
        return knots
    room, spare = whole - floor * len(lengths), whole - shortest * len(lengths)
    place, moved = knots[0].place, []
    for knot, gap in zip(knots, [*lengths, 0], strict=False):
        moved.append(knot._replace(place=place))
        place += floor + (gap - shortest) * room // spare
    if not closed:
        moved[-1] = knots[-1]
    return tuple(moved)


@lru_cache(maxsize=256)
def _ladder(stops: Stops, closed: bool) -> tuple[tuple[int, ...], ...]:
    """Return which stops are left after each step, by number: from the most of them to the fewest.

    The steps do not depend on how much time there is. So with less of it, there are fewer knots,
    and never other ones.
    """
    kept = list(range(len(stops)))
    ends = 0 if closed else 1  # the knots at both ends that have to stay

    def inner() -> range:
        return range(ends, len(kept) - ends)

    while len(kept) > 1 and inner():
        missed = {i: _missed(stops, kept, i) for i in inner()}
        least = min(missed, key=missed.__getitem__)
        if missed[least] > VISIBLE:
            break
        del kept[least]

    rungs = [tuple(kept)]
    while len(kept) > 1 and inner():
        knots = [Knot(0, stops[n].color, n) for n in kept]
        lengths = [
            stops[other.kept].position - stops[one.kept].position for one, other in pairwise(knots)
        ]
        if closed:
            lengths.append(1 + stops[kept[0]].position - stops[kept[-1]].position)
        short = min(lengths) + _EQUAL
        either = {
            i % len(kept) for n, gap in enumerate(lengths) if gap <= short for i in (n, n + 1)
        } & {*inner()}
        # A gap between two lights has no colour of its own, so it goes before they do.
        del kept[
            min(sorted(either), key=lambda i: (not stops[kept[i]].dark, _missed(stops, kept, i)))
        ]
        rungs.append(tuple(kept))
    return tuple(rungs)


def _missed(stops: Stops, kept: Sequence[int], which: int) -> float:
    """Return how far a stop would be from the path if one more knot was dropped, at worst.

    Bulbs take different ways from one colour to another (docs/adr/0016). So two of them count: the
    straight one in Oklab, and the one in the CIE diagram, in which most lamps are told a colour.
    """
    count = len(stops)
    before = kept[which - 1] - (count if which == 0 else 0)
    after = kept[which + 1] if which + 1 < len(kept) else kept[0] + count
    begin, end = _at(stops, before), _at(stops, after)
    one, other = stops[before % count].color, stops[after % count].color
    worst = 0.0
    for number in range(before + 1, after):
        part = (_at(stops, number) - begin) / (end - begin) if end > begin else 0.0
        wanted = _oklab(stops[number % count].color)
        for way in (mix, _in_xy):
            worst = max(worst, dist(wanted, rgb_to_oklab(way(one, other, part))))
    return worst


def _at(stops: Stops, number: int) -> float:
    """Return the position of a stop. In a ring, they go on after the last and before the first."""
    rounds, which = divmod(number, len(stops))
    return rounds + stops[which].position


@lru_cache(maxsize=1024)
def _oklab(color: RGB) -> Oklab:
    return rgb_to_oklab(color)


def _in_xy(start: RGB, end: RGB, amount: float) -> RGB:
    """Return what a bulb shows that goes straight to another point in the CIE diagram."""
    ends = zip(rgb_to_xy(start), rgb_to_xy(end), strict=True)
    color = xy_to_rgb(XY(*(a + (b - a) * amount for a, b in ends))).color
    light = max(start) + (max(end) - max(start)) * amount
    return RGB(*(round(channel * light / max(color)) for channel in color))
