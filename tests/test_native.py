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
from bulbs import LENGTHS, RUNNING, STRIPS
from courses import PALETTES, changing, course, edges, named
from hypothesis import given
from hypothesis import strategies as st

from fauxled.catalogue import ALIASES, CATALOGUE, find
from fauxled.color import (
    BLACK,
    RGB,
    XY,
    ColorTemperature,
    mix,
    rgb_to_oklab,
    rgb_to_xy,
    xy_to_rgb,
)
from fauxled.effect import PREFIX
from fauxled.effects import EFFECTS
from fauxled.manifest import load_effects, load_palettes
from fauxled.native import (
    BACK_AND_FORTH,
    BUDGET,
    DIRECTIONS,
    LONGEST,
    STEPS,
    SUFFIX,
    Edge,
    Motion,
    NativeSpec,
    UnfitError,
    dimmed,
    native,
    seen,
    shortest_fade,
    stagger,
)
from fauxled.natives import NATIVES
from fauxled.palette import Meta

RUNNER, HANDOVER, SPREAD = map(named, ("RUNNER", "HANDOVER", "SPREAD"))
# Those with new colours for every wave or every pass, if the palette has them.
PASSING = (RUNNER, HANDOVER, named("TRAIL"), named("CURTAIN"))
RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)
GLOW = 1  # the highest channel of the faintest light that a lamp can give
RECORDS = Path(__file__).parents[1] / "docs/adr"


# --- the registry ---------------------------------------------------------------------------------


NAMES = [
    "Aurora (native)",
    "Aurora 2 (native)",
    "Curtain",
    "Duet",
    "Embers",
    "Handover",
    "Horizon",
    "Runner",
    "Spread",
    "Swell",
    "Tide",
    "Trail",
    "Weather",
]


def test_there_are_thirteen_native_effects() -> None:
    assert [spec.name for spec in NATIVES.values()] == NAMES
    assert all(code == spec.code for code, spec in NATIVES.items())


def test_no_native_effect_has_a_name_that_leads_to_one_of_wleds() -> None:
    # Otherwise an automation that asks for the one would get the other. That goes for the names
    # that WLED has given, those that people see here, and every alias; also of the effects that
    # FauxLed does not have.
    wled = {entry.name.casefold() for entry in load_effects()}
    aliases = {alias.casefold() for alias in ALIASES}
    natives = {spec.name.casefold() for spec in NATIVES.values()}

    assert len(natives) == len(NATIVES)
    assert not natives & (wled | aliases)
    assert not any(name.startswith(PREFIX.casefold()) for name in natives)
    assert not NATIVES.keys() & {entry.code for entry in load_effects()}


@pytest.mark.parametrize(
    ("name", "says"),
    [
        ("rainbow", "WLED has an effect called rainbow"),
        ("Matrix", "WLED has an effect called Matrix"),  # although FauxLed has not
        ("L-Rainbow", f"only the effects of WLED begin with {PREFIX}"),
        ("l-dream", f"only the effects of WLED begin with {PREFIX}"),
        ("Runner", "Runner is already registered"),
    ],
)
def test_a_name_that_is_taken_is_refused(name: str, says: str) -> None:
    with pytest.raises(ValueError, match=says):
        native(name, controls={}, channels=())
    assert len(NATIVES) == len(NAMES)


def test_the_auroras_have_a_suffix_because_the_plain_name_is_an_alias() -> None:
    assert [spec.code for spec in NATIVES.values() if spec.name.endswith(SUFFIX)] == [
        "FAUXLED_AURORA",
        "FAUXLED_AURORA_2",
    ]
    assert ALIASES["Aurora"] == "FX_MODE_AURORA"


def test_what_a_native_effect_declares_has_to_exist() -> None:
    with pytest.raises(ValueError, match="there is no palette 'Disco'"):
        native("Dream", controls={}, channels=(), default_palette="Disco")
    with pytest.raises(ValueError, match="there is no control 'spin'"):
        native("Dream", controls={"spin": "Spin"}, channels=())
    with pytest.raises(ValueError, match="there is no direction 'up'"):
        native("Dream", controls={}, channels=(), directions=("up",))
    with pytest.raises(ValueError, match="there is no channel 'smell'"):
        native("Dream", controls={}, channels=("smell",))
    with pytest.raises(ValueError, match="Dream has to declare how many fades a lamp makes"):
        native("Dream", controls={}, channels=())
    assert len(NATIVES) == len(NAMES)


def test_a_native_effect_is_one_file_that_says_where_it_comes_from() -> None:
    for spec in NATIVES.values():
        module = spec.edge.__module__
        documentation = sys.modules[module].__doc__ or ""

        name = spec.name.removesuffix(SUFFIX).lower().replace(" ", "_")
        assert module == f"fauxled.natives.{name}"
        assert documentation.startswith(f"{spec.name}: ")
        assert len(re.findall(r"^Source: ", documentation, re.MULTILINE)) == 1


def test_the_catalogue_has_solid_then_the_native_effects_and_then_wleds() -> None:
    names = [spec.name for spec in CATALOGUE.values()]

    assert names[: len(NAMES) + 1] == ["Solid", *NAMES]
    others = names[len(NAMES) + 1 :]
    assert others == sorted(others)
    assert all(name.startswith(PREFIX) for name in others)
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
    assert Motion() == Motion(4.0, "forward", softness=100, depth=80, width=0)


@pytest.mark.parametrize(("name", "most"), [("softness", 100), ("depth", 100), ("width", 100)])
def test_the_other_controls_have_limits_too(name: str, most: int) -> None:
    for value in (0, 0.5, most):
        assert getattr(Motion(**{name: value}), name) == value
    for value in (-1, most + 1, float("nan"), True, "50", None):
        with pytest.raises(ValueError, match=f"{name} must be a number from 0 to {most}"):
            Motion(**{name: value})


# --- the path: edges that are joined at knots -----------------------------------------------------


@pytest.mark.parametrize(("spec", "length"), STRIPS, ids=lambda it: getattr(it, "name", it))
def test_the_edges_of_a_lamp_join_end_to_end(spec: NativeSpec, length: int) -> None:
    for direction, seconds in product(spec.directions or DIRECTIONS[:1], (0.1, 0.3, 0.6, 4)):
        on = course(spec, length, seconds, direction)
        for lamp in range(0, length, 1 + length // 6):
            path = edges(on, lamp, min(3 * on.round, 100 * on.spots))
            for one, other in pairwise(path):
                assert (one.end, one.target) == (other.start, other.origin)
                assert one.end > one.start
                # A lamp that was late never has to wait longer than this for the next knot.
                if one.origin == one.target:
                    assert one.end - one.start <= on.spots
            for edge in changing(path):
                assert on.shortest - 1e-6 <= (edge.end - edge.start) * on.seconds_per_spot
                assert (edge.end - edge.start) * on.seconds_per_spot <= LONGEST + 1e-6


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
    length = int(min(max(length, spec.least), spec.most))
    on, lamp = course(spec, length, seconds, direction), lamp % length

    edge = on.edge(lamp, phase)

    assert edge.start - 1e-9 <= phase < edge.end + 1e-9
    # Nothing but the lamp and the phase decides, so every moment on an edge gives the same one.
    middle = edge.start + (min(edge.end, edge.start + 1) - edge.start) / 2
    assert {on.edge(lamp, at) for at in (edge.start, middle, middle)} == {edge}


def test_an_edge_goes_evenly_from_one_colour_to_the_next() -> None:
    edge = Edge(2, 4, BLACK, RGB(255, 255, 255))

    assert [edge.at(phase) for phase in (1, 2, 4, 5)] == [BLACK, BLACK, edge.target, edge.target]
    assert BLACK < edge.at(3) < edge.target
    assert Edge(-inf, inf, RED, RED).at(7) == RED
    # From one white to another, it goes in mireds.
    warm, cool = ColorTemperature(2500), ColorTemperature(5000)
    white = Edge(0, 2, warm, cool)
    assert [white.at(phase) for phase in (-1, 0, 2, 3)] == [warm, warm, cool, cool]
    assert white.at(1) == ColorTemperature(3333)


@pytest.mark.parametrize("spec", NATIVES.values(), ids=lambda spec: spec.name)
def test_no_lamp_ever_goes_dark(spec: NativeSpec) -> None:
    # Level 0 switches a bulb off, and it would come back with a jump.
    for palette in PALETTES.values():
        on = course(spec, palette=palette, color1=BLACK, color2=BLACK, depth=100)
        until = min(2 * on.period, 30 * on.spots) if spec in RUNNING else 0
        for lamp in (0, 1, 4):
            for edge in edges(on, lamp, until):
                assert min(max(seen(edge.origin)), max(seen(edge.target))) >= GLOW


def test_a_colour_with_less_light_keeps_its_hue() -> None:
    orange = RGB(200, 100, 0)

    assert [dimmed(orange, light) for light in (1, 0.5, 0.01, 0)] == [
        orange,
        RGB(100, 50, 0),
        RGB(2, 1, 0),
        RGB(1, 0, 0),  # never dark
    ]
    assert dimmed(BLACK, 1) == RGB(1, 1, 1)


def test_the_lamps_of_an_effect_without_waves_are_told_one_by_one() -> None:
    for length in (2, 3, 5, 10, 50):
        moments = sorted(stagger(lamp) for lamp in range(length))
        gaps = [after - before for before, after in pairwise([*moments, 1 + moments[0]])]
        assert max(gaps) <= 2 / length + 1e-9


# --- the limits of lamps and networks -------------------------------------------------------------


# In how many whole spots a fade fits, after how many a wave is over, and the commands a second.
@pytest.mark.parametrize(
    ("spec", "length", "seconds", "spots", "period", "load"),
    [
        (RUNNER, 5, 4, 1, 5, 1.5),  # all six knots of the rainbow, in twenty seconds
        (RUNNER, 5, 1, 1, 5, 3),  # three of them
        (RUNNER, 5, 0.3, 4, 12, 25 / 6),
        (RUNNER, 50, 4, 3, 50, 1.5),  # the longer the strip, the more time there is for them
        (RUNNER, 50, 0.1, 100, 300, 5),  # at the limit
        (HANDOVER, 5, 4, 1, 5, 0.5),  # two for each spot that it moves, however long the strip is
        (HANDOVER, 50, 4, 1, 50, 0.5),
        (HANDOVER, 50, 1, 1, 50, 2),
        (HANDOVER, 50, 0.4, 3, 50, 5),
    ],
)
def test_fades_are_as_short_as_the_lamps_and_the_network_allow(
    spec: NativeSpec, length: int, seconds: float, spots: int, period: int, load: float
) -> None:
    on = course(spec, length, seconds)

    assert (on.spots, on.period, on.seconds_per_spot) == (spots, period, seconds)
    assert on.load == pytest.approx(load)


def test_the_record_about_the_knots_has_the_right_numbers() -> None:
    record = (RECORDS / "0014-knots-and-seconds-per-spot.md").read_text(encoding="utf-8")
    row = r"^\| (Runner|Handover) \| ([\d or]+) \| (.+) \| (.+) \| (.+) \| (.+) s \| (.+) \|$"
    rows = re.findall(row, record, re.M)

    assert len(rows) == 8
    for name, lengths, seconds, *numbers in rows:
        for length in lengths.split(" or "):
            on = course(NATIVES[f"FAUXLED_{name.upper()}"], int(length), float(seconds))
            assert on.seconds_per_spot == float(seconds)
            told = [on.period, on.fades, round(on.fade, 1), on.load]
            wanted = [int(length) if number == "the strip" else float(number) for number in numbers]
            assert told == pytest.approx(wanted, abs=0.05)


@pytest.mark.parametrize(("spec", "length"), STRIPS, ids=lambda it: getattr(it, "name", it))
def test_every_course_keeps_to_the_limits(spec: NativeSpec, length: int) -> None:
    paces, limits = (0.1, 0.15, 0.3, 0.5, 1, 1.1, 4, 60), (0.5, 0.9, 1.0, 2.7, 9)
    for direction, seconds, shortest in product(spec.directions or ("forward",), paces, limits):
        on = course(spec, length, seconds, direction, shortest=shortest, softness=10)

        assert shortest - 1e-6 <= on.fade <= max(LONGEST, shortest) + 1e-6
        assert on.load <= BUDGET + 1e-6
        assert on.period * on.seconds_per_spot >= spec.knots * shortest - 1e-6
        # The wave covers the strip, and one can see which way it runs.
        assert not spec.along or on.period >= max(4, *(1 + on.place(i) for i in range(length)))
        assert on.seconds_per_spot == seconds or (spec.passing and on.seconds_per_spot > seconds)
        # A fade takes no more spots than it has to: with one spot less, one limit would be passed.
        if on.spots > max(1, spec.slow):
            closer = (on.spots - 1) * on.seconds_per_spot
            fades = spec.knots if spec.fades is None else spec.fades
            busy = 0 if spec.passing else length * fades / (spec.knots * closer)
            assert closer < shortest or busy > BUDGET


def test_most_effects_drop_detail_before_they_slow_down_and_those_that_pass_slow_down() -> None:
    # In Runner all lamps are in motion, so fewer colours save commands.
    fast = course(RUNNER, 50, 0.1)
    assert (fast.seconds_per_spot, fast.spots, len(fast.knots)) == (0.1, 100, 3)
    # Where a light passes, longer fades would only set more lamps in motion.
    fast = course(HANDOVER, 50, 0.3)
    assert (fast.seconds_per_spot, fast.spots) == (0.4, 3)
    assert fast.load == pytest.approx(BUDGET)


def test_the_master_speed_counts_too() -> None:
    assert course(RUNNER, seconds=4, speed=2.0).seconds_per_spot == 2
    assert course(RUNNER, seconds=4, speed=0.1).seconds_per_spot == 40


def test_a_faster_pace_or_slower_lamps_leave_fewer_colours() -> None:
    paces = [len(course(RUNNER, 5, seconds).knots) for seconds in (60, 4, 2, 1, 0.1)]
    lamps = [len(course(RUNNER, 5, 4, shortest=s).knots) for s in (0.5, 1.0, 2.0, 4.0, 9.0)]

    assert paces == [6, 6, 5, 3, 3]
    assert lamps == [6, 6, 5, 3, 3]


def test_a_fade_that_takes_longer_than_a_minute_is_told_in_parts() -> None:
    on = course(RUNNER, 5, 60)  # five minutes for a wave, and more than one for some edges
    whole = [RUNNER.edge(on, 0, knot.place / STEPS) for knot in on.knots]
    parts = changing(edges(on, 0, 4.99))

    assert any(edge.end - edge.start > 1 for edge in whole)
    assert len(parts) == on.fades > len(on.knots)
    for edge in parts:
        (one,) = (e for e in whole if e.start <= edge.start < e.end)
        assert (edge.origin, edge.target) == (one.at(edge.start), one.at(edge.end))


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
    with pytest.raises(UnfitError, match="Runner needs at least 2 lamps") as few:
        course(pair, 1)
    assert few.value.why == "few"
    with pytest.raises(UnfitError, match="Runner is for 4 lamps at most") as many:
        course(replace(RUNNER, most=4), 5)
    assert many.value.why == "many"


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
        reached = [on.edge(lamp, on.place(lamp)) for lamp in range(length)]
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
@pytest.mark.parametrize("spec", PASSING, ids=lambda spec: spec.name)
def test_no_colour_jumps_if_the_next_wave_has_others(
    spec: NativeSpec, seconds: float, direction: str
) -> None:
    on = course(spec, 5, seconds, direction, palette=Meta.RANDOM_CYCLE, seed=3)

    for lamp in range(5):
        path = edges(on, lamp, 6 * on.round)
        assert all(one.target == other.origin for one, other in pairwise(path))
        # There are new colours in every round, and not only in the first one.
        rounds = [
            {edge.target for edge in path if n * on.round <= edge.end < (n + 1) * on.round}
            for n in range(1, 5)
        ]
        assert all(one != other for one, other in pairwise(rounds))


def test_back_and_forth_the_colours_come_back_in_the_opposite_order() -> None:
    on = course(RUNNER, 5, direction="back_and_forth")
    assert (on.period, on.turn, on.round, len(on.knots)) == (5, 5, 10, 6)

    for lamp in range(5):
        # A round, from the moment on which the wave turns at the beginning of the strip.
        path = changing(edges(on, lamp, 19.99, begin=10))
        half = len(path) // 2
        there = [edge.origin for edge in path[:half]] + [path[half - 1].target]
        back = [edge.origin for edge in path[half:]] + [path[-1].target]
        assert there == back[::-1]
        assert len({*there}) == 6
        # The first lamp sees the first knot twice, as the wave is just as long as the strip.
        assert len(there) == (7 if lamp == 0 else 6)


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
        assert on.edge(lamp, phase) == Edge(-inf, inf, colors[lamp], colors[lamp])
    assert (on.load, on.knots, SPREAD.still) == (0, (), True)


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
    on = course(RUNNER, 5)

    for place in (knot.place / STEPS for knot in on.knots):
        reached, before = on.edge(1, 1 + place), on.edge(0, 1 + place)
        # Lamp 1 now has the colour that lamp 0 had one spot earlier, and lamp 0 has gone on.
        assert reached.start == 1 + place
        assert reached.origin == on.edge(0, place).origin
        assert before.at(1 + place) not in (reached.origin, on.edge(0, place).at(place))
        # And lamp 2 is on its way to that colour, or to one before it.
        assert on.edge(2, 1 + place).at(1 + place) != reached.origin


def test_runner_shows_the_whole_palette_in_every_wave() -> None:
    on = course(RUNNER, 5)
    colors = [edge.origin for edge in edges(on, 0, 14.99)]

    assert len({*colors[:6]}) == 6
    assert colors[:6] == colors[6:12] == colors[12:]
    # They are those of the palette, and at the places where the palette has them.
    rainbow = load_palettes()[PALETTES["Rainbow"]].stops or ()
    assert {*colors} <= {RGB(*stop.rgb) for stop in rainbow}
    places = [(n * 5 / 16, RGB(*stop.rgb)) for n, stop in enumerate(rainbow)]
    assert {(edge.start, edge.origin) for edge in edges(on, 0, 4.99)} <= {*places}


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
    ("way", "seconds", "most"),
    [(by_xy, 4, 0.07), (by_xy, 1, 0.17), (by_hue, 4, 0.06), (by_hue, 1, 0.16)],
)
def test_a_rainbow_hardly_depends_on_the_way_that_a_bulb_takes(
    way: Callable[[RGB, RGB, float], RGB], seconds: float, most: float
) -> None:
    off = [
        apart(
            way(edge.origin, edge.target, step / 20), straight(edge.origin, edge.target, step / 20)
        )
        for edge in edges(course(RUNNER, 5, seconds), 0, 4.99)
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
    count = len(on.knots)
    path = [edge.origin for edge in edges(on, 0, 4 * 5 - 0.01)]
    waves = [tuple(path[i : i + count]) for i in range(0, 4 * count, count)]

    assert count == 4
    assert len({*waves}) == len(path) / count == 4
    # Every lamp sees the same ones, and so does whoever looks later.
    assert tuple(edge.origin for edge in edges(on, 3, 3 + 9.99, begin=3 + 5)) == waves[1]
    other = course(RUNNER, 5, palette=Meta.RANDOM_CYCLE, seed=8)
    assert on.edge(0, 0).origin != other.edge(0, 0).origin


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
