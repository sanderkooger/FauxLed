"""Native effects: the contract, the limits of lamps and networks, and how each effect looks."""

import colorsys
import re
import sys
from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise, product
from math import dist, floor, inf
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fauxled.catalogue import CATALOGUE, find
from fauxled.color import BLACK, RGB, XY, mix, rgb_to_oklab, rgb_to_xy, xy_to_rgb
from fauxled.effect import Settings
from fauxled.effects import EFFECTS
from fauxled.manifest import load_effects, load_palettes
from fauxled.native import (
    BACK_AND_FORTH,
    BUDGET,
    DIRECTIONS,
    Course,
    Edge,
    Motion,
    NativeSpec,
    native,
    shortest_fade,
)
from fauxled.natives import NATIVES
from fauxled.palette import Meta

LENGTHS = (1, 2, 3, 5, 10, 50)
PALETTES = {palette.name: palette.index for palette in load_palettes()}
RUNNER, HANDOVER, SPREAD = (NATIVES[f"FAUXLED_{name}"] for name in ("RUNNER", "HANDOVER", "SPREAD"))
RUNNING = (RUNNER, HANDOVER)
RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)
GLOW = 1  # the highest channel of the faintest light that a lamp can give
RECORDS = Path(__file__).parents[1] / "docs/adr"


def course(
    spec: NativeSpec = RUNNER,
    length: int = 5,
    seconds: float = 4.0,
    direction: str = "forward",
    **others: float,
) -> Course:
    look = {name: value for name, value in others.items() if name in ("shortest", "speed", "seed")}
    settings = Settings(**{name: others[name] for name in others.keys() - look.keys()})
    motion = Motion(seconds, direction)
    return Course(spec, settings, motion, length=length, **look)


def edges(on: Course, lamp: int, until: float, begin: float = 0.0) -> list[Edge]:
    """Return the edges that a lamp is on, one after another."""
    found = [on.spec.edge(on, lamp, begin)]
    while found[-1].end < until:
        found.append(on.spec.edge(on, lamp, found[-1].end))
    return found


# --- the registry ---------------------------------------------------------------------------------


def test_there_are_three_native_effects() -> None:
    assert [spec.name for spec in NATIVES.values()] == ["Handover", "Runner", "Spread"]
    assert all(code == spec.code for code, spec in NATIVES.items())


def test_a_native_effect_never_has_the_name_of_one_of_wleds() -> None:
    # Otherwise an automation that asks for the one would get the other.
    wled = {entry.name.casefold() for entry in load_effects()}

    assert not wled & {spec.name.casefold() for spec in NATIVES.values()}
    assert not NATIVES.keys() & {entry.code for entry in load_effects()}
    with pytest.raises(ValueError, match="WLED has an effect called rainbow"):
        native("rainbow", controls={}, channels=())
    with pytest.raises(ValueError, match="Runner is already registered"):
        native("Runner", controls={}, channels=())


def test_what_a_native_effect_declares_has_to_exist() -> None:
    with pytest.raises(ValueError, match="there is no palette 'Disco'"):
        native("Dream", controls={}, channels=(), default_palette="Disco")
    with pytest.raises(ValueError, match="there is no control 'spin'"):
        native("Dream", controls={"spin": "Spin"}, channels=())
    with pytest.raises(ValueError, match="there is no direction 'up'"):
        native("Dream", controls={}, channels=(), directions=("up",))
    with pytest.raises(ValueError, match="there is no channel 'smell'"):
        native("Dream", controls={}, channels=("smell",))
    assert len(NATIVES) == 3


def test_a_native_effect_is_one_file_that_says_where_it_comes_from() -> None:
    for spec in NATIVES.values():
        module = spec.edge.__module__
        documentation = sys.modules[module].__doc__ or ""

        assert module == f"fauxled.natives.{spec.name.lower()}"
        assert documentation.startswith(f"{spec.name}: ")
        assert len(re.findall(r"^Source: ", documentation, re.MULTILINE)) == 1


def test_the_catalogue_has_solid_then_the_native_effects_and_then_wleds() -> None:
    names = [spec.name for spec in CATALOGUE.values()]

    assert names[:4] == ["Solid", "Handover", "Runner", "Spread"]
    assert names[4:] == sorted(names[4:])
    assert CATALOGUE.keys() == NATIVES.keys() | EFFECTS.keys()
    assert find("FAUXLED_RUNNER") is RUNNER
    assert find("FX_MODE_BLINK") is EFFECTS["FX_MODE_BLINK"]
    for unknown in ("FAUXLED_DISCO", None, ["FX_MODE_BLINK"]):
        with pytest.raises(ValueError, match="is not implemented"):
            find(unknown)


# --- the controls ---------------------------------------------------------------------------------


@pytest.mark.parametrize("seconds", [0.1, 1, 4.0, 60])
def test_a_spot_may_take_from_a_tenth_of_a_second_to_a_minute(seconds: float) -> None:
    assert Motion(seconds).seconds_per_spot == seconds


@pytest.mark.parametrize("seconds", [0, 0.09, 60.1, inf, float("nan"), True, "4", None])
def test_any_other_pace_is_refused(seconds: float) -> None:
    with pytest.raises(ValueError, match="seconds_per_spot"):
        Motion(seconds)


@pytest.mark.parametrize("direction", ["up", "Forward", 1, None])
def test_an_unknown_direction_is_refused(direction: str) -> None:
    with pytest.raises(ValueError, match="direction"):
        Motion(4, direction)


def test_a_colour_stays_four_seconds_if_nobody_says_otherwise() -> None:
    assert Motion() == Motion(4.0, "forward")


# --- the path: edges that are joined at knots -----------------------------------------------------


@pytest.mark.parametrize("length", LENGTHS)
@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("spec", RUNNING, ids=lambda spec: spec.name)
def test_the_edges_of_a_lamp_join_end_to_end(spec: NativeSpec, direction: str, length: int) -> None:
    for seconds in (0.1, 0.3, 0.6, 4):
        on = course(spec, length, seconds, direction)
        for lamp in range(min(length, 12)):
            path = edges(on, lamp, 5 * on.period)
            for one, other in pairwise(path):
                assert (one.end, one.target) == (other.start, other.origin)
                # A lamp that was late never has to wait longer than one edge for the next knot.
                assert 0 < one.end - one.start <= on.spots
                if one.origin != one.target:
                    assert one.end - one.start == on.spots


@given(
    spec=st.sampled_from(RUNNING),
    length=st.sampled_from(LENGTHS),
    seconds=st.sampled_from([0.1, 0.3, 0.6, 1.0, 4.0]),
    direction=st.sampled_from(DIRECTIONS),
    lamp=st.integers(0, 49),
    phase=st.floats(0, 500),
)
def test_every_phase_lies_on_the_edge_that_the_effect_returns(
    spec: NativeSpec, length: int, seconds: float, direction: str, lamp: int, phase: float
) -> None:
    on, lamp = course(spec, length, seconds, direction), lamp % length

    edge = spec.edge(on, lamp, phase)

    assert edge.start <= phase < edge.end
    # Nothing but the lamp and the phase decides, so every moment on an edge gives the same one.
    assert {spec.edge(on, lamp, at) for at in (edge.start, phase, phase)} == {edge}


def test_an_edge_goes_evenly_from_one_colour_to_the_next() -> None:
    edge = Edge(2, 4, BLACK, RGB(255, 255, 255))

    assert [edge.at(phase) for phase in (1, 2, 4, 5)] == [BLACK, BLACK, edge.target, edge.target]
    assert BLACK < edge.at(3) < edge.target
    assert Edge(-inf, inf, RED, RED).at(7) == RED


@pytest.mark.parametrize("spec", NATIVES.values(), ids=lambda spec: spec.name)
def test_no_lamp_ever_goes_dark(spec: NativeSpec) -> None:
    # Level 0 switches a bulb off, and it would come back with a jump.
    for palette in PALETTES.values():
        on = course(spec, palette=palette, color1=BLACK, color2=BLACK)
        for lamp in range(on.length):
            for edge in edges(on, lamp, 3 * on.period if spec in RUNNING else 0):
                assert min(max(edge.origin), max(edge.target)) >= GLOW


# --- the limits of lamps and networks -------------------------------------------------------------


# How many spots lie between two knots, and the commands a second. Knots are whole spots apart. So a
# wave on five lamps has a colour for each of them, although three would make a rainbow.
@pytest.mark.parametrize(
    ("spec", "length", "seconds", "spots", "load"),
    [
        (RUNNER, 5, 1, 1, 5),  # one colour for each spot: at the limit
        (RUNNER, 5, 4, 1, 1.25),
        (RUNNER, 20, 4, 1, 5),  # the longest strip that shows all colours at the usual pace
        (RUNNER, 21, 4, 2, 21 / 8),
        (RUNNER, 50, 1, 10, 5),  # it would be 50 commands a second with one spot
        (RUNNER, 50, 4, 3, 50 / 12),
        (RUNNER, 5, 0.3, 4, 5 / 1.2),
        (HANDOVER, 5, 4, 1, 0.5),  # two for each spot that it moves, however long the strip is
        (HANDOVER, 50, 4, 1, 0.5),
        (HANDOVER, 50, 1, 1, 2),
        (HANDOVER, 50, 0.4, 3, 5),
    ],
)
def test_the_knots_are_as_close_as_the_lamps_and_the_network_allow(
    spec: NativeSpec, length: int, seconds: float, spots: int, load: float
) -> None:
    on = course(spec, length, seconds)

    assert (on.spots, on.seconds_per_spot) == (spots, seconds)
    assert on.peak == pytest.approx(load)


def test_the_record_about_the_knots_has_the_right_numbers() -> None:
    record = (RECORDS / "0014-knots-and-seconds-per-spot.md").read_text(encoding="utf-8")
    row = r"^\| (Runner|Handover) \| ([\d or]+) \| (.+) \| (.+) \| (.+) s \| (.+) \|$"
    rows = re.findall(row, record, re.M)

    assert len(rows) == 8
    for name, lengths, seconds, *numbers in rows:
        for length in lengths.split(" or "):
            on = course(NATIVES[f"FAUXLED_{name.upper()}"], int(length), float(seconds))
            assert on.seconds_per_spot == float(seconds)
            told = [on.spots, round(on.fade, 1), on.load]
            assert told == pytest.approx([float(number) for number in numbers], abs=0.05)


@pytest.mark.parametrize("length", LENGTHS)
@pytest.mark.parametrize("spec", RUNNING, ids=lambda spec: spec.name)
def test_every_course_keeps_to_the_limits(spec: NativeSpec, length: int) -> None:
    paces, limits = (0.1, 0.15, 0.3, 0.5, 1, 1.1, 4, 60), (0.5, 0.9, 1.0, 2.7, 9)
    for direction, seconds, shortest in product(DIRECTIONS, paces, limits):
        on = course(spec, length, seconds, direction, shortest=shortest)

        assert on.spots >= 1
        assert on.fade == on.spots * on.seconds_per_spot >= shortest - 1e-6
        assert on.peak <= BUDGET + 1e-6
        assert on.load <= on.peak + 1e-9
        assert on.period == on.knots * on.spots >= 4
        assert on.knots >= spec.knots
        # Not wider than needed: with knots one spot closer, one of the limits would be passed.
        if on.spots > 1:
            closer = (on.spots - 1) * on.seconds_per_spot
            crowd = length if spec is RUNNER else 0
            assert closer < shortest or crowd / closer > BUDGET


def test_runner_drops_colours_before_it_slows_down_and_handover_slows_down() -> None:
    # In Runner all lamps are in motion, so knots that are further apart save commands.
    fast = course(RUNNER, 50, 0.1)
    assert (fast.seconds_per_spot, fast.spots, fast.peak) == (0.1, 100, 5)
    # In Handover, a wider glow would only set more lamps in motion.
    fast = course(HANDOVER, 50, 0.3)
    assert (fast.seconds_per_spot, fast.spots) == (0.4, 3)
    assert fast.peak == pytest.approx(BUDGET)


def test_the_master_speed_counts_too() -> None:
    assert course(seconds=4, speed=2.0).seconds_per_spot == 2
    assert course(seconds=4, speed=0.1).seconds_per_spot == 40


@pytest.mark.parametrize(
    ("times", "shortest"),
    [
        ([], 1.0),  # nobody knows yet
        ([5.0] * 9, 1.0),  # nor from so few, in which a single stall would count too much
        ([0.6] * 10, 0.9),
        ([0.6] * 9 + [6.0], 0.9),  # one stall in ten says nothing about the others
        ([0.6] * 8 + [6.0] * 2, 9.0),
        ([0.05] * 50, 0.5),  # nothing is gained by shorter fades, and they would flash
        ([0.4] * 45 + [2.0] * 55, 3.0),
    ],
)
def test_the_shortest_fade_follows_from_how_long_the_lamps_take(
    times: list[float], shortest: float
) -> None:
    assert shortest_fade(times) == pytest.approx(shortest)


def test_a_rounding_error_does_not_cost_a_spot() -> None:
    assert 2.7 / 0.3 > 9

    assert course(RUNNER, 1, 0.3, shortest=2.7).spots == 9


def test_a_strip_that_is_too_short_for_an_effect_is_refused() -> None:
    pair = replace(RUNNER, least=2)

    assert course(pair, 2).length == 2
    with pytest.raises(ValueError, match="Runner needs at least 2 lamps"):
        course(pair, 1)


# --- where the lamps are --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("direction", "length", "places"),
    [
        ("forward", 5, [0, 1, 2, 3, 4]),
        ("backward", 5, [4, 3, 2, 1, 0]),
        ("center_out", 5, [2, 1, 0, 1, 2]),
        ("center_out", 4, [1, 0, 0, 1]),
        ("edges_in", 5, [0, 1, 2, 1, 0]),
        ("edges_in", 4, [0, 1, 1, 0]),
        ("back_and_forth", 3, [0, 1, 2]),
        *((direction, 1, [0]) for direction in DIRECTIONS),
        ("center_out", 2, [0, 0]),
    ],
)
def test_a_direction_decides_when_the_wave_reaches_a_lamp(
    direction: str, length: int, places: list[int]
) -> None:
    on = course(RUNNER, length, direction=direction)

    assert [on.place(lamp) for lamp in range(length)] == places
    if direction != BACK_AND_FORTH:
        # The colour of the first knot is where the wave has come to.
        reached = [on.spec.edge(on, lamp, on.place(lamp)) for lamp in range(length)]
        starts = [edge.start for edge in reached]
        assert (starts, {edge.origin for edge in reached}) == (places, {reached[0].origin})


def test_an_effect_runs_forward_if_it_does_not_know_the_direction() -> None:
    one_way = replace(RUNNER, directions=("forward", "backward"))

    for wanted, there in (("backward", "backward"), ("center_out", "forward")):
        on = course(one_way, 5, direction=wanted)
        assert on.direction == there
        assert [on.place(lamp) for lamp in range(5)] == [
            course(RUNNER, 5, direction=there).place(lamp) for lamp in range(5)
        ]


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("seconds", [0.3, 4])
@pytest.mark.parametrize("spec", RUNNING, ids=lambda spec: spec.name)
def test_no_colour_jumps_if_the_next_wave_has_others(
    spec: NativeSpec, seconds: float, direction: str
) -> None:
    on = course(spec, 5, seconds, direction, palette=Meta.RANDOM_CYCLE, seed=3)

    for lamp in range(5):
        path = edges(on, lamp, 6 * on.round)
        assert all(one.target == other.origin for one, other in pairwise(path))
        # There are new colours in every round, and not only in the first one.
        rounds = [
            {edge.target for edge in path if n * on.round < edge.end < (n + 1) * on.round}
            for n in range(1, 5)
        ]
        assert all(one != other for one, other in pairwise(rounds))


def test_back_and_forth_the_colours_come_back_in_the_opposite_order() -> None:
    on = course(RUNNER, 5, direction="back_and_forth")
    assert (on.spots, on.period, on.turn) == (1, 5, 5)

    for lamp in range(5):
        colors = [edge.origin for edge in edges(on, lamp, 20)]
        there, back = colors[:6], colors[5:11]
        assert there == back[::-1]
        assert len({*there}) == 5
        assert colors[10:20] == colors[:10]


@pytest.mark.parametrize("length", LENGTHS)
@pytest.mark.parametrize("seconds", [0.1, 0.3, 0.6, 4])
def test_back_and_forth_no_lamp_stays_lit(length: int, seconds: float) -> None:
    on = course(HANDOVER, length, seconds, "back_and_forth")

    for lamp in range(length):
        path = edges(on, lamp, 4 * on.turn)
        assert {max(edge.origin) for edge in path} == {GLOW, 255}


# --- a wave goes on when something changes --------------------------------------------------------


@pytest.mark.parametrize("direction", ["forward", "back_and_forth"])
@pytest.mark.parametrize("phase", [0.0, 0.3, 2.5, 4.0, 7.75, 31.2])
def test_runner_keeps_its_place_in_the_palette_when_the_wave_gets_longer(
    direction: str, phase: float
) -> None:
    before = course(RUNNER, 5, 4, direction)
    after = course(RUNNER, 5, 0.3, direction)
    assert (before.period, after.period) == (5, 12)

    there = after.carry(before, phase)

    assert there / after.round == pytest.approx(phase / before.round)
    assert before.carry(after, there) == pytest.approx(phase)


@pytest.mark.parametrize("phase", [0.0, 1.5, 2.5, 4.0, 5.0, 8.75])
def test_handover_goes_on_at_the_lamp_where_it_is(phase: float) -> None:
    before, after = course(HANDOVER, 5, 4), course(HANDOVER, 5, 0.3)
    assert (before.period, after.period) == (5, 9)

    there = after.carry(before, phase)

    assert there % after.period == pytest.approx(phase % 5)
    assert floor(there / after.period) == floor(phase / 5)  # so it keeps its colour, too
    assert before.carry(after, there) == pytest.approx(phase)


def test_handover_begins_again_if_its_light_has_left_the_strip() -> None:
    before, after = course(HANDOVER, 5, 0.3), course(HANDOVER, 5, 4)
    assert (before.period, after.period) == (9, 5)

    # Eight spots on, it is beyond lamp 4. It must not turn up on lamp 3 of the next pass.
    assert after.carry(before, 8.0) == 5
    assert after.carry(before, 9 + 8.0) == 5 + 5


def test_handover_goes_on_at_its_lamp_on_the_way_back_too() -> None:
    before = course(HANDOVER, 5, 4, "back_and_forth")
    after = course(HANDOVER, 5, 0.4, "back_and_forth")
    assert (before.turn, after.turn) == (4, 5)

    assert after.carry(before, 3.0) == 3  # on lamp 3, on its way there
    assert after.carry(before, 5.0) == 7  # and on its way back
    assert after.carry(before, 8 + 5.0) == 10 + 7


def test_the_phase_stays_exactly_as_it_is_if_the_wave_does() -> None:
    before = course(RUNNER, 5, 4)
    phase = 0.1 + 0.2 + 77

    for changes in ({"seconds": 2}, {"direction": "backward"}, {"palette": 6}, {"speed": 0.7}):
        assert course(RUNNER, 5, **{"seconds": 4} | changes).carry(before, phase) == phase


# --- Spread ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("length", LENGTHS)
def test_spread_lays_the_palette_along_the_strip_and_stands_still(length: int) -> None:
    on = course(SPREAD, length, palette=Meta.COLORS_1_AND_2, color1=RED, color2=BLUE)

    colors = [SPREAD.edge(on, lamp, 0).target for lamp in range(length)]

    assert colors[0] == RED
    assert length == 1 or colors[-1] == BLUE
    for lamp, phase in product(range(length), (0, 0.5, 1000)):
        assert SPREAD.edge(on, lamp, phase) == Edge(-inf, inf, colors[lamp], colors[lamp])
    assert (on.load, on.peak, SPREAD.still) == (0, 0, True)


def test_spread_shows_a_rainbow_until_somebody_chooses_a_palette() -> None:
    usual, rainbow = (course(SPREAD, palette=PALETTES[name]) for name in ("Default", "Rainbow"))

    colors = [SPREAD.edge(usual, lamp, 0).target for lamp in range(5)]

    assert colors == [SPREAD.edge(rainbow, lamp, 0).target for lamp in range(5)]
    assert len({*colors}) == 5


# --- Runner ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("direction", ["forward", "backward", "center_out", "edges_in"])
@pytest.mark.parametrize("seconds", [0.3, 1, 4])
@pytest.mark.parametrize("length", LENGTHS)
def test_a_colour_runs_from_spot_to_spot(length: int, seconds: float, direction: str) -> None:
    on = course(RUNNER, length, seconds, direction)
    lamp_at = {on.place(lamp): lamp for lamp in range(length)}

    for place in range(max(lamp_at)):
        one, other = (edges(on, lamp_at[p], 6 * on.period, begin=p) for p in (place, place + 1))
        # One spot later, the next lamp is on the same edge.
        assert [(e.start + 1, e.end + 1, e.origin, e.target) for e in one[:9]] == other[:9]


def test_when_the_front_reaches_a_lamp_the_one_before_it_moves_on() -> None:
    on = course(RUNNER, 5)  # one colour for each spot
    first, second = (RUNNER.edge(on, lamp, 1) for lamp in (0, 1))

    # Lamp 1 now has the colour that lamp 0 had when it began, and lamp 0 has the next one.
    assert second.origin == RUNNER.edge(on, 0, 0).origin
    assert first.origin == RUNNER.edge(on, 0, 0).target != second.origin
    # And lamp 2 begins to fade to the colour of lamp 1 at the moment when lamp 1 reaches it.
    assert RUNNER.edge(on, 2, 1).target == second.origin


def test_runner_shows_the_whole_palette_in_every_wave() -> None:
    on = course(RUNNER, 5)
    colors = [edge.origin for edge in edges(on, 0, 14.5)]

    assert len({*colors[:5]}) == 5
    assert colors[:5] == colors[5:10] == colors[10:]


def full(color: RGB) -> RGB:
    return RGB(*(round(255 * channel / max(color)) for channel in color))


def straight(origin: RGB, target: RGB, part: float) -> RGB:
    """Return what FauxLed reckons with on the way from one colour to another."""
    return full(mix(origin, target, part))


def by_xy(origin: RGB, target: RGB, part: float) -> RGB:
    """Return what a bulb shows that goes straight to a point in the CIE diagram."""
    (x, y), (u, v) = rgb_to_xy(origin), rgb_to_xy(target)
    return full(xy_to_rgb(XY(x + (u - x) * part, y + (v - y) * part)).color)


def by_hue(origin: RGB, target: RGB, part: float) -> RGB:
    """Return what a bulb shows that goes the short way round the colour circle."""
    (h, s, _), (k, t, _) = (colorsys.rgb_to_hsv(*(v / 255 for v in c)) for c in (origin, target))
    hue = h + ((k - h + 0.5) % 1 - 0.5) * part
    return full(RGB(*(round(255 * v) for v in colorsys.hsv_to_rgb(hue % 1, s + (t - s) * part, 1))))


def apart(one: RGB, other: RGB) -> float:
    return dist(rgb_to_oklab(one), rgb_to_oklab(other))


# ADR 0016 has these numbers. Every bulb has a way of its own, and 0.1 is what one can see.
@pytest.mark.parametrize(
    ("way", "length", "most"),
    [(by_xy, 5, 0.1), (by_xy, 10, 0.05), (by_hue, 5, 0.19), (by_hue, 10, 0.13)],
)
def test_a_rainbow_hardly_depends_on_the_way_that_a_bulb_takes(
    way: Callable[[RGB, RGB, float], RGB], length: int, most: float
) -> None:
    off = [
        apart(
            way(edge.origin, edge.target, step / 20), straight(edge.origin, edge.target, step / 20)
        )
        for edge in edges(course(RUNNER, length), 0, length - 1)
        for step in range(21)
    ]

    assert max(off) == pytest.approx(most, abs=0.005)


def test_the_record_about_the_ways_of_a_colour_has_the_right_numbers() -> None:
    record = (RECORDS / "0016-which-way-a-colour-takes.md").read_text(encoding="utf-8")
    names = {"red": RED, "green": GREEN, "blue": BLUE, "orange": RGB(255, 128, 0)}
    names["cyan"] = RGB(0, 255, 255)
    rows = re.findall(
        r"^\| (\w+) \| (\w+) \| ([\d, ]+) \| (.+): (.+) \| (.+): (.+) \|$", record, re.M
    )

    assert len(rows) == 5
    for origin, target, reckoned, *others in rows:
        middle = straight(names[origin], names[target], 0.5)
        assert reckoned == "{}, {}, {}".format(*middle)
        for way, (shown, off) in zip((by_xy, by_hue), (others[:2], others[2:]), strict=True):
            color = way(names[origin], names[target], 0.5)
            assert (shown, off) == ("{}, {}, {}".format(*color), f"{apart(color, middle):.2f}")


def test_runner_takes_its_colours_from_the_palette_that_is_chosen() -> None:
    plain = course(RUNNER, palette=Meta.COLOR_1, color1=RED)
    three = course(RUNNER, 12, palette=Meta.COLORS_ONLY, color1=RED, color2=GREEN, color3=BLUE)

    assert {edge.target for edge in edges(plain, 0, 20)} == {RED}
    assert {RED, GREEN, BLUE} <= {edge.target for edge in edges(three, 0, 20)}


def test_with_a_random_palette_every_wave_has_colours_of_its_own() -> None:
    on = course(RUNNER, 5, palette=Meta.RANDOM_CYCLE, seed=7)
    waves = [[RUNNER.edge(on, 0, 5 * wave + knot).origin for knot in range(5)] for wave in range(4)]

    assert len({tuple(wave) for wave in waves}) == 4
    # Every lamp sees the same ones, and so does whoever looks later.
    assert [RUNNER.edge(on, 3, 3 + 5 + knot).origin for knot in range(5)] == waves[1]
    other = course(RUNNER, 5, palette=Meta.RANDOM_CYCLE, seed=8)
    assert RUNNER.edge(other, 0, 0).origin != waves[0][0]


# --- Handover -------------------------------------------------------------------------------------


@pytest.mark.parametrize("length", LENGTHS)
def test_one_colour_passes_along_a_quiet_ground(length: int) -> None:
    on = course(HANDOVER, length, color1=RED)

    for lamp in range(length):
        path = edges(on, lamp, 2 * on.period, begin=0)
        changes = [edge for edge in path if edge.origin != edge.target]
        lit = {edge.end for edge in changes if edge.target == RED}
        assert lit <= {lamp + on.period * i for i in range(3)}
        # It comes up in one fade and goes down in the next one, and rests in between.
        assert {edge.target for edge in changes} == {RED, RGB(GLOW, 0, 0)}
        for edge in changes:
            assert edge.end - edge.start == on.spots


def test_the_crest_is_on_one_lamp_after_another() -> None:
    on = course(HANDOVER, 5, color1=RED)
    crests = [
        [lamp for lamp in range(5) if HANDOVER.edge(on, lamp, phase).origin == RED]
        for phase in range(10)
    ]

    assert crests == [[0], [1], [2], [3], [4]] * 2


def test_the_ground_is_the_second_colour_if_that_is_not_black() -> None:
    on = course(HANDOVER, 5, color1=RED, color2=RGB(0, 0, 40))

    assert {edge.origin for edge in edges(on, 2, 20)} == {RED, RGB(0, 0, 40)}


def test_with_a_palette_every_pass_has_a_colour_of_its_own() -> None:
    on = course(HANDOVER, 5, palette=PALETTES["Rainbow"], color1=RED)
    crests = [HANDOVER.edge(on, 1, 1 + 5 * number).origin for number in range(9)]

    assert len({*crests[:8]}) == 8
    assert crests[8] == crests[0]
    # The whole pass has it, up to the last lamp.
    assert HANDOVER.edge(on, 4, 4 + 5 * 3).origin == crests[3]
    # A light goes down in the colour in which it came up: only its brightness changes.
    fall = HANDOVER.edge(on, 1, 1 + 5 * 3)
    assert max(fall.target) == GLOW
    assert fall.target == RGB(*(round(channel / max(crests[3])) for channel in crests[3]))
