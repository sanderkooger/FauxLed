"""The palette compiler: the fewest knots with which fades still show a palette."""

import re
from itertools import pairwise
from math import dist
from pathlib import Path
from statistics import mean, median

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fauxled.color import BLACK, RGB, XY, glow, mix, rgb_to_oklab, rgb_to_xy, xy_to_rgb
from fauxled.compiler import VISIBLE, Knot, Stop, changes, compiled, lighted
from fauxled.manifest import load_palettes

RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)
WHITE, YELLOW = RGB(255, 255, 255), RGB(255, 255, 0)
SIZE = 5 * 1024  # the steps of a wave along five lamps
STORED = {
    palette.name: tuple(
        Stop(i / 15 if stop.position is None else stop.position / 255, RGB(*stop.rgb))
        for i, stop in enumerate(palette.stops)
    )
    for palette in load_palettes()
    if palette.stops
}
RINGS = {
    name: tuple(Stop(position * 15 / 16, color) for position, color, _ in stops)
    for name, stops in STORED.items()
}

channels = st.integers(0, 255)
colors = st.builds(RGB, channels, channels, channels)


def palettes(last: float) -> st.SearchStrategy[tuple[Stop, ...]]:
    """Return palettes with any stops, the first of them at 0 and the last one at ``last``."""

    def laid_out(stops: list[tuple[float, RGB]]) -> tuple[Stop, ...]:
        places = [0.0, *sorted(position for position, _ in stops[2:]), last]
        return tuple(Stop(place, color) for place, (_, color) in zip(places, stops, strict=False))

    return st.lists(st.tuples(st.floats(0, last), colors), min_size=1, max_size=18).map(laid_out)


# A palette that is closed to a ring, or one that goes from its first colour to its last.
anything = st.one_of(
    st.tuples(
        st.sampled_from([*RINGS.values()]) | palettes(15 / 16) | palettes(1.0), st.just(True)
    ),
    st.tuples(st.sampled_from([*STORED.values()]) | palettes(1.0), st.just(False)),
)
rings = anything.filter(lambda kind: kind[1]).map(lambda kind: kind[0])


def gaps(knots: tuple[Knot, ...], size: int, *, closed: bool = True) -> list[int]:
    """Return how many steps lie between two knots, all the way round."""
    places = [knot.place for knot in knots]
    if closed:
        places.append(places[0] + size)
    return [after - before for before, after in pairwise(places)]


def shown(knots: tuple[Knot, ...], size: int, place: float) -> RGB:
    """Return the colour of a ring of fades at a place."""
    for one, other in pairwise([*knots, Knot(knots[0].place + size, knots[0].color, 0)]):
        for at in (place, place + size):
            if one.place <= at < other.place:
                return mix(one.color, other.color, (at - one.place) / (other.place - one.place))
    return knots[0].color


# --- black has the hue of its neighbour -----------------------------------------------------------


def test_black_becomes_the_faintest_light_in_the_hue_of_its_neighbour() -> None:
    # Told to go dark, a lamp would switch off. In white, it would change its colour on the way.
    stops = (Stop(0, BLACK), Stop(0.4, RED), Stop(0.6, BLACK), Stop(0.7, BLUE), Stop(0.9, BLACK))

    lights = lighted(stops, closed=False)

    assert [stop.color for stop in lights] == [glow(RED), RED, glow(BLUE), BLUE, glow(BLUE)]
    assert [stop.dark for stop in lights] == [True, False, True, False, True]
    assert [stop.position for stop in lights] == [stop.position for stop in stops]
    # In a ring, the neighbour can be on the other side of the seam.
    ring = (Stop(0, BLACK), Stop(0.4, RED), Stop(0.8, BLUE))
    assert lighted(ring, closed=True)[0].color == glow(BLUE)
    assert lighted(ring, closed=False)[0].color == glow(RED)


def test_a_palette_without_any_light_is_a_faint_white() -> None:
    assert {stop.color for stop in lighted((Stop(0, BLACK), Stop(1, BLACK)), closed=True)} == {
        RGB(1, 1, 1)
    }


@pytest.mark.parametrize("name", STORED)
def test_no_palette_of_wled_has_a_dark_knot(name: str) -> None:
    for floor in (0, 200, 1000):
        for knot in compiled(RINGS[name], SIZE, floor=floor, closed=True):
            assert max(knot.color) >= 1


# --- what nobody would miss -----------------------------------------------------------------------


def test_three_knots_make_a_rainbow_and_six_show_all_of_it() -> None:
    stops = RINGS["Rainbow"]
    assert len(stops) == 16

    # The straight way from red to green leads through yellow, and never through grey.
    assert [knot.color for knot in compiled(stops, SIZE, floor=1024, closed=True)] == [
        RED,
        GREEN,
        BLUE,
    ]
    assert len(compiled(stops, SIZE, closed=True)) == 6


def test_a_stop_on_the_straight_way_between_two_others_is_no_knot() -> None:
    # From red to orange, all bulbs take the same way.
    orange = RGB(255, 128, 0)
    stops = (Stop(0, RED), *(Stop(i / 4, mix(RED, orange, i / 4)) for i in (1, 2)), Stop(1, orange))

    assert [knot.kept for knot in compiled(stops, 100, closed=False)] == [0, 3]
    bent = (Stop(0, RED), Stop(0.5, GREEN), Stop(1, BLUE))
    assert [knot.kept for knot in compiled(bent, 100, closed=False)] == [0, 1, 2]


def in_xy(one: RGB, other: RGB, part: float) -> RGB:
    """Return what a bulb shows that goes straight to a point in the CIE diagram."""
    (x, y), (u, v) = rgb_to_xy(one), rgb_to_xy(other)
    color = xy_to_rgb(XY(x + (u - x) * part, y + (v - y) * part)).color
    light = max(one) + (max(other) - max(one)) * part
    return RGB(*(round(channel * light / max(color)) for channel in color))


@pytest.mark.parametrize("name", STORED)
def test_nobody_can_see_which_stops_are_missing_if_there_is_time_for_all_others(name: str) -> None:
    stops, knots = RINGS[name], compiled(RINGS[name], SIZE, closed=True)
    kept = [knot.kept for knot in knots]

    # Whichever of the two ways a bulb takes, it passes close by every stop that was left out.
    for one, other in pairwise([*kept, kept[0] + len(stops)]):
        begin, end = stops[one], stops[other % len(stops)]
        length = (end.position - begin.position) + (other >= len(stops))
        for number in range(one + 1, other):
            stop = lighted(stops, closed=True)[number % len(stops)]
            part = (stop.position + (number >= len(stops)) - begin.position) / length
            for way in (mix, in_xy):
                ends = (knots[kept.index(n % len(stops))].color for n in (one, other))
                off = dist(rgb_to_oklab(way(*ends, part)), rgb_to_oklab(stop.color))
                assert off <= VISIBLE


# --- the rules that hold for every palette --------------------------------------------------------


@given(kind=anything, floor=st.integers(0, SIZE // 3))
def test_every_edge_is_long_enough(kind: tuple[tuple[Stop, ...], bool], floor: int) -> None:
    stops, closed = kind

    knots = compiled(stops, SIZE, floor=floor, least=3, closed=closed)

    assert 1 <= len(knots) <= len(stops)
    if len(knots) > 1:
        assert min(gaps(knots, SIZE, closed=closed)) >= floor
    # They still go round once, from the first to the last.
    assert all(gap >= 0 for gap in gaps(knots, SIZE, closed=closed))
    assert not closed or sum(gaps(knots, SIZE)) == SIZE


@given(kind=anything, floor=st.integers(0, SIZE // 3))
def test_what_is_kept_is_exactly_as_in_the_palette(
    kind: tuple[tuple[Stop, ...], bool], floor: int
) -> None:
    stops, closed = kind
    knots = compiled(stops, SIZE, floor=floor, least=3, closed=closed)

    kept = [knot.kept for knot in knots]
    assert kept == sorted({*kept})
    lights = lighted(stops, closed=closed)
    for knot in knots:
        assert knot.color == lights[knot.kept].color
        assert knot.color == stops[knot.kept].color or stops[knot.kept].color == BLACK
    if len(knots) > 3:  # there was no need to move any of them
        assert [knot.place for knot in knots] == [
            round(stops[number].position * SIZE) for number in kept
        ]
    if not closed and len(stops) > 1:  # the light comes from the first, and stays at the last
        assert (kept[0], kept[-1]) == (0, len(stops) - 1)
        assert (knots[0].place, knots[-1].place) == (0, SIZE)


@given(kind=anything, floors=st.lists(st.integers(0, SIZE // 3), min_size=2))
def test_less_time_never_brings_more_knots_nor_other_ones(
    kind: tuple[tuple[Stop, ...], bool], floors: list[int]
) -> None:
    stops, closed = kind
    found = [
        {knot.kept for knot in compiled(stops, SIZE, floor=floor, least=3, closed=closed)}
        for floor in sorted(floors)
    ]

    assert all(fewer <= more for more, fewer in pairwise(found))


@given(stops=rings, floor=st.integers(1, SIZE // 3))
def test_no_knot_is_dropped_without_need(stops: tuple[Stop, ...], floor: int) -> None:
    all_of_them = compiled(stops, SIZE, closed=True)
    knots = compiled(stops, SIZE, floor=floor, least=3, closed=True)

    if len(all_of_them) == 1 or min(gaps(all_of_them, SIZE)) >= floor:
        assert knots == all_of_them
    assert len(knots) >= min(3, len(all_of_them))
    # The same question always has the same answer.
    assert compiled(stops, SIZE, floor=floor, least=3, closed=True) == knots


@given(stops=rings, most=st.integers(3, 20), longest=st.integers(SIZE // 8, SIZE))
def test_no_more_fades_than_the_network_can_carry(
    stops: tuple[Stop, ...], most: int, longest: int
) -> None:
    knots = compiled(stops, SIZE, most=most, longest=longest, least=1, closed=True)

    assert changes(knots, SIZE, longest, closed=True) <= most or len(knots) == 1


def test_a_fade_between_two_equal_colours_costs_nothing_and_a_long_one_counts_twice() -> None:
    knots = (Knot(0, RED, 0), Knot(100, RED, 1), Knot(400, BLUE, 2))

    assert changes(knots, 1000, 1000, closed=True) == 2
    assert changes(knots, 1000, 300, closed=True) == 1 + 2
    assert changes(knots, 1000, 299, closed=True) == 2 + 3
    assert changes(knots, 1000, 1000, closed=False) == 1
    assert changes(knots[:1], 1000, 10, closed=True) == 0


# --- which knots go first -------------------------------------------------------------------------


def test_the_shortest_edge_loses_the_end_that_is_missed_less() -> None:
    # Between the green and the blue there is no time. Red to blue leads close by the violet, and
    # nothing leads past the green.
    violet = RGB(170, 0, 255)
    stops = (Stop(0, RED), Stop(0.4, GREEN), Stop(0.45, violet), Stop(0.8, BLUE))
    assert [knot.kept for knot in compiled(stops, 100, closed=False)] == [0, 1, 2, 3]

    assert [knot.kept for knot in compiled(stops, 100, floor=10, closed=False)] == [0, 1, 3]


def test_the_colours_of_a_palette_stay_longer_than_its_gaps() -> None:
    # Rainbow Bands has eight colours with black in between. Without the time for all of that, it
    # must not end as a dark strip.
    knots = compiled(RINGS["Rainbow Bands"], SIZE, floor=SIZE // 10, least=3, closed=True)

    assert len(knots) == 8
    assert all(max(knot.color) > 100 for knot in knots)


def test_the_last_three_knots_make_room_for_each_other() -> None:
    stops = (Stop(0, RED), Stop(0.1, GREEN), Stop(0.2, BLUE))
    kept = {"least": 3, "closed": True}

    assert [knot.place for knot in compiled(stops, 1000, floor=100, **kept)] == [0, 100, 200]
    # They move no further than they have to, and in the end they are evenly spread.
    assert [knot.place for knot in compiled(stops, 1000, floor=200, **kept)] == [0, 200, 400]
    assert [knot.place for knot in compiled(stops, 1000, floor=333, **kept)] == [0, 333, 666]
    assert len(compiled(stops, 1000, floor=334, **kept)) == 2  # there is no room for three


def test_a_palette_of_two_colours_keeps_both() -> None:
    knots = compiled(RINGS["Yellowout"], SIZE, floor=SIZE // 3, least=3, closed=True)

    assert len({knot.color for knot in knots}) == 2
    assert min(gaps(knots, SIZE)) >= SIZE // 3


# --- how close it is ------------------------------------------------------------------------------


def off(name: str, floor: int) -> float:
    """Return how far a wave is from its palette, on average over all places."""
    stops, places = lighted(RINGS[name], closed=True), range(0, SIZE, SIZE // 160)
    whole = tuple(Knot(round(stop.position * SIZE), stop.color, 0) for stop in stops)
    knots = compiled(RINGS[name], SIZE, floor=floor, least=3, closed=True)
    pairs = [(shown(knots, SIZE, place), shown(whole, SIZE, place)) for place in places]
    return mean(dist(rgb_to_oklab(one), rgb_to_oklab(other)) for one, other in pairs)


def test_the_record_says_how_close_a_wave_is_to_its_palette() -> None:
    record = Path(__file__).parents[1] / "docs/adr/0017-the-palette-compiler.md"
    row = r"^\| (\d+) s \| ([\d.]+) \| (\d+) of (\d+) \| ([\d.]+) \| ([\d.]+), (.+) \|$"
    rows = re.findall(row, record.read_text(encoding="utf-8"), re.M)

    def counted(floor: int) -> list[int]:
        found = (compiled(r, SIZE, floor=floor, least=3, closed=True) for r in RINGS.values())
        return [len(knots) for knots in found]

    assert len(rows) == 4
    for seconds, knots, complete, of, *distances in rows:  # that a wave takes along five lamps
        floor = round(SIZE / int(seconds))
        counts = counted(floor)
        lose_nothing = sum(few == all_ for few, all_ in zip(counts, counted(0), strict=True))
        assert (f"{mean(counts):.1f}", lose_nothing, len(RINGS)) == (knots, int(complete), int(of))
        away = {palette: off(palette, floor) for palette in STORED}
        told = f"{median(away.values()):.2f}", f"{max(away.values()):.2f}"
        assert [*told, max(away, key=away.__getitem__)] == distances
