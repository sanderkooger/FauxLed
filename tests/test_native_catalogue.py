"""How each of the later native effects looks, and what it asks of the lamps and the network.

What holds for all of them is in test_native.py, test_planner.py and test_effects.py. Spread, Runner
and Handover, which came first, are in test_native.py.
"""

import re
from itertools import product
from math import dist, inf
from pathlib import Path
from statistics import mean

import pytest
from bulbs import rig, steady
from courses import PALETTES, changing, course, edges, named

from fauxled.color import (
    BLACK,
    RGB,
    ColorTemperature,
    glow,
    mix,
    rgb_to_oklab,
    rgb_to_xy,
)
from fauxled.effect import Settings
from fauxled.native import BUDGET, LONGEST, Course, Motion, NativeSpec, UnfitError
from fauxled.natives import NATIVES
from fauxled.natives.aurora import CALM, KNOTS, Sky, look
from fauxled.natives.aurora_2 import LIVELY

ORDER = ("color1", "color2", "palette", "seconds_per_spot", "direction")
ORDER += ("softness", "depth", "width")
CODES = ("TRAIL", "CURTAIN", "SWELL", "TIDE", "WEATHER", "EMBERS", "HORIZON", "DUET")
TRAIL, CURTAIN, SWELL, TIDE, WEATHER, EMBERS, HORIZON, DUET = map(named, CODES)
SKIES = [(named("AURORA"), CALM), (named("AURORA_2"), LIVELY)]
RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)
RECORDS = Path(__file__).parents[1] / "docs/adr"


def apart(one: RGB, other: RGB) -> float:
    """Return how different two colours look; black and white are 1 apart."""
    return dist(rgb_to_oklab(one), rgb_to_oklab(other))


def lengths(path: list) -> list[float]:
    return [edge.end - edge.start for edge in path]


def shown(on: Course, lamp: int, phase: float) -> RGB | ColorTemperature:
    return on.edge(lamp, phase).at(phase)


# --- what each of them asks of a network ----------------------------------------------------------


def test_the_record_has_the_load_of_every_effect() -> None:
    # On five lamps and on fifty, at the usual pace, as long as nobody knows how quick they are.
    text = (RECORDS / "0018-the-native-catalogue.md").read_text("utf-8")
    rows = re.findall(r"^\| ([A-Z][\w ()]+) \| (.+) \| (.+) \| (.+) \| (.+) \|$", text, re.M)

    def told(spec: NativeSpec, length: int, seconds: float) -> tuple[str, str]:
        if not spec.least <= length <= spec.most:
            return "-", "-"
        on = course(spec, length, seconds)
        fade = "-" if spec.still else f"{round(on.fade, 1):g} s"
        return f"{on.load:.2f}", fade

    wanted = {spec.name: (*told(spec, 5, 4), *told(spec, 50, 4)) for spec in NATIVES.values()}
    assert {name: tuple(row) for name, *row in rows} == wanted


@pytest.mark.parametrize("length", [5, 50])
def test_a_light_that_runs_along_the_strip_has_a_top_speed(length: int) -> None:
    # Longer fades would only set more lamps in motion, and that would cost the network even more.
    for spec, seconds in ((CURTAIN, 0.2), (TRAIL, 0.4), (named("HANDOVER"), 0.4)):
        for direction, slower in (("forward", 1), ("center_out", 2), ("edges_in", 2)):
            fastest = course(spec, length, 0.1, direction).seconds_per_spot
            assert fastest == pytest.approx(seconds * slower)
    for spec in NATIVES.values():
        if not spec.passing and spec.least <= length <= spec.most:
            assert course(spec, length, 0.1).seconds_per_spot == 0.1


def test_the_guide_says_from_when_on_an_effect_has_to_give_in() -> None:
    # As long as nobody knows how quick the lamps are, so that a fade has to last a second.
    runner = named("RUNNER")
    colors = {seconds: len(course(runner, 5, seconds).knots) for seconds in (4, 3.2, 3.1)}
    assert colors[4] == colors[3.2] > colors[3.1]
    assert {knot.color for knot in course(runner, 5, 1).knots} == {RED, GREEN, BLUE}

    # The network has to carry what never rests.
    for spec, most in ((WEATHER, 40), (named("AURORA"), 20), (named("AURORA_2"), 20)):
        usual, slower = (course(spec, length, 4).spots for length in (most, most + 1))
        assert usual == course(spec, 5, 4).spots < slower

    # How many seconds the sun needs for the first lamp.
    needs = {
        seconds: edges(course(HORIZON, 5, seconds), 0, inf)[-1].start for seconds in range(1, 61)
    }
    assert (needs[1] * 1, needs[4] * 4) == (45, 180)
    assert max(spots * seconds for seconds, spots in needs.items()) == 180


# Another value for every control that there is.
OTHERS = {
    **{"speed": 200, "intensity": 3, "custom1": 9, "custom2": 9, "custom3": 9},
    **{"check1": True, "check2": True, "check3": True, "palette": PALETTES["Party"]},
    **{"color1": RGB(1, 2, 250), "color2": RGB(10, 200, 30), "color3": RGB(200, 3, 90)},
}
MOVES = {"seconds_per_spot": 2.5, "direction": "backward", "softness": 60, "depth": 35, "width": 3}


@pytest.mark.parametrize("spec", NATIVES.values(), ids=lambda spec: spec.name)
def test_an_effect_has_the_controls_that_it_declares_and_no_others(spec: NativeSpec) -> None:
    def film(settings: Settings, motion: Motion) -> list[RGB | ColorTemperature]:
        on = Course(spec, settings, motion, length=5)
        seconds = range(0, 120, 3)
        return [shown(on, lamp, at / on.seconds_per_spot) for lamp in range(5) for at in seconds]

    usual = film(Settings(), Motion())
    used = {name for name in OTHERS if film(Settings(**{name: OTHERS[name]}), Motion()) != usual}
    used |= {name for name in MOVES if film(Settings(), Motion(**{name: MOVES[name]})) != usual}

    assert used == spec.controls.keys()
    # Whoever goes from effect to effect finds them in the same order.
    assert [*spec.controls] == [name for name in ORDER if name in used]


# --- Trail ----------------------------------------------------------------------------------------


def test_a_trail_comes_quickly_and_goes_slowly() -> None:
    on = course(TRAIL, 5, 4, color1=RED)

    for lamp in range(5):
        path = changing(edges(on, lamp, 15, begin=5))
        rises = [edge for edge in path if edge.target == RED]
        falls = [edge for edge in path if edge.origin == RED]
        assert len(rises) + len(falls) == len(path)
        # The lamp is brightest when the light is there, and the tail is half as long as the strip.
        assert all(edge.end % 5 == lamp for edge in rises)
        assert {*lengths(rises)} == {0.5}
        assert {*lengths(falls)} == {2.5}
        assert {edge.target for edge in falls} == {glow(RED)}


@pytest.mark.parametrize(
    ("length", "seconds", "width", "tail"),
    [
        (5, 4, 1, 1),  # as wide as somebody wants
        (5, 4, 3, 3),
        (5, 4, 80, 4.5),  # up to when the lamp has to come up again
        (5, 0.5, 1, 4),  # twice as long as it takes to come up at least, or no light has a tail
        (50, 4, 0, 15),  # half of the strip would take longer than a minute
        (50, 1, 0, 25),
    ],
)
def test_the_tail_is_as_long_as_there_is_time_for(
    length: int, seconds: float, width: float, tail: float
) -> None:
    on = course(TRAIL, length, seconds, width=width)

    fall = on.edge(0, on.period)
    assert fall.start == on.period
    assert fall.end - fall.start == tail
    assert tail >= 2 * on.ramp
    assert tail * on.seconds_per_spot <= LONGEST


def test_every_pass_of_a_trail_has_the_next_colour() -> None:
    on = course(TRAIL, 5, 4, palette=PALETTES["C9"])
    colors = [on.edge(2, 2 + 5 * number).origin for number in range(1, 9)]

    assert colors == [on.color(number % len(on.knots)) for number in range(1, 9)]
    assert len({*colors}) == len(on.knots) > 3


def test_a_trail_goes_down_to_the_second_colour() -> None:
    on = course(TRAIL, 5, 4, color1=RED, color2=BLUE)

    assert {edge.target for edge in changing(edges(on, 1, 20, begin=5))} == {RED, BLUE}


def test_a_light_that_comes_back_meets_its_own_tail() -> None:
    on = course(TRAIL, 10, 1, "back_and_forth", color1=RED, width=9)
    turn = on.turn
    assert turn == 9

    # It was here four spots before it turned round, so it is back after eight.
    path = edges(on, 5, turn + 4.5, begin=5)
    assert [edge.origin for edge in path[:1]] == [RED]
    fall, rise = path[:2]
    assert (fall.start, fall.end, rise.end) == (5, 12, 13)
    assert fall.target == rise.origin == mix(RED, glow(RED), 7 / 9)
    assert rise.target == RED


# --- Curtain --------------------------------------------------------------------------------------


def test_every_front_of_a_curtain_leaves_its_colour_behind() -> None:
    on = course(CURTAIN, 5, 4)
    colors = [on.color(number) for number in range(len(on.knots))]
    assert len({*colors}) == len(colors) > 3

    for front in range(12):
        # When it has come to the last lamp, all of them have its colour.
        there = {shown(on, lamp, 5 * front + 4) for lamp in range(5)}
        assert there == {colors[front % len(colors)]}
        # Halfway, those behind it have the new colour, and those before it the one before.
        halfway = [shown(on, lamp, 5 * front + 2) for lamp in range(5)]
        assert (
            halfway == [colors[front % len(colors)]] * 3 + [colors[(front - 1) % len(colors)]] * 2
        )


@pytest.mark.parametrize(
    ("seconds", "softness", "spots"),
    [(4, 100, 1), (4, 50, 0.5), (4, 25, 0.25), (4, 0, 0.25), (0.5, 100, 2), (0.5, 0, 2)],
)
def test_softness_is_how_long_before_the_front_a_lamp_changes(
    seconds: float, softness: float, spots: float
) -> None:
    # It never gets less than the second that a lamp needs.
    on = course(CURTAIN, 5, seconds, softness=softness)

    for lamp in range(5):
        path = [edge for edge in changing(edges(on, lamp, 20, begin=5)) if edge.end <= 20]
        assert {*lengths(path)} == {spots}
        assert all(edge.end % 5 == lamp for edge in path)
        assert len(path) == 3


# --- Swell ----------------------------------------------------------------------------------------


def test_a_swell_changes_the_light_and_no_colour() -> None:
    on = course(SWELL, 5, 4, palette=PALETTES["Rainbow"], depth=50)

    for lamp in range(5):
        color = on.palette(lamp / 4)
        path = edges(on, lamp, 10)
        assert {edge.target for edge in path} == {color, RGB(*(round(c / 2) for c in color))}
    # What lies along the strip is what Spread shows.
    spread = course(named("SPREAD"), 5, palette=PALETTES["Rainbow"])
    assert [on.palette(lamp / 4) for lamp in range(5)] == [shown(spread, i, 0) for i in range(5)]


def test_the_crest_of_a_swell_goes_from_lamp_to_lamp() -> None:
    on = course(SWELL, 5, 4, color1=RED)
    assert (on.period, on.ramp, on.fades) == (5, 2.5, 2)

    for lamp in range(5):
        assert shown(on, lamp, 10 + lamp) == RGB(51, 0, 0)
        assert shown(on, lamp, 12.5 + lamp) == RED
        assert lengths(edges(on, lamp, 19, begin=10 + lamp)) == [2.5] * len(
            edges(on, lamp, 19, begin=10 + lamp)
        )


@pytest.mark.parametrize(("depth", "low"), [(0, 255), (50, 128), (80, 51), (99.9, 1), (100, 1)])
def test_depth_is_the_light_that_is_missing_between_two_swells(depth: float, low: int) -> None:
    on = course(SWELL, 5, 4, color1=RED, depth=depth)

    path = edges(on, 0, 20)
    assert {edge.target for edge in path} == {RGB(255, 0, 0), RGB(low, 0, 0)}
    if depth == 0:
        assert not changing(path)  # and then the lamps need nothing at all


@pytest.mark.parametrize(
    ("width", "softness", "path"),
    [
        (0, 100, [5, 5]),  # the whole wave, up and down
        (6, 100, [3, 3, 4]),  # and then a rest
        (6, 50, [1.5, 3, 1.5, 4]),  # one on the crest, too
        (6, 0, [0.25, 5.5, 0.25, 4]),  # as quick as a lamp can
        (0, 50, [2.5, 5, 2.5]),
        (1, 100, [0.5, 0.5, 9]),
        (40, 100, [5, 5]),  # it cannot be wider than the wave
    ],
)
def test_width_is_how_many_lamps_a_swell_covers(
    width: float, softness: float, path: list[float]
) -> None:
    on = course(SWELL, 10, 4, color1=RED, width=width, softness=softness)
    assert on.period == 10

    # A lamp gets a command for each of the two ramps, and none for a rest. Those are told in parts,
    # so what counts is how long it keeps its colour.
    found = [edges(on, 3, 13, begin=3)[0]]
    for edge in edges(on, 3, 13, begin=3)[1:]:
        if edge.origin == edge.target == found[-1].target == found[-1].origin:
            found[-1] = found[-1]._replace(end=edge.end)
        else:
            found.append(edge)
    assert lengths(found) == pytest.approx(path, abs=0.001)
    assert found[0].origin == RGB(51, 0, 0)
    assert len(changing(edges(on, 3, 13, begin=3))) == 2


# --- Tide -----------------------------------------------------------------------------------------


def test_a_tide_is_made_of_white_and_of_nothing_else() -> None:
    on = course(TIDE, 5, 4, color1=RED, palette=PALETTES["Rainbow"], whites=(2200, 5000), depth=100)

    for lamp in range(5):
        path = edges(on, lamp, 20)
        assert {edge.target for edge in path} == {ColorTemperature(2200), ColorTemperature(5000)}
        assert shown(on, lamp, 10 + lamp) == ColorTemperature(2200)
        assert shown(on, lamp, 12.5 + lamp) == ColorTemperature(5000)
        # Halfway is what lies in the middle for the eye, and not the middle of the kelvins.
        middle = shown(on, lamp, 11.25 + lamp)
        assert middle.kelvin == pytest.approx(3056, abs=2)


def test_depth_is_how_much_warmer_it_gets_between_two_crests() -> None:
    ends = [
        {round(edge.target.kelvin) for edge in edges(course(TIDE, 5, 4, depth=depth), 0, 10)}
        for depth in (0, 50, 80, 100)
    ]

    assert ends == [{6500}, {3815, 6500}, {3057, 6500}, {2700, 6500}]


def test_a_tide_needs_lamps_with_an_adjustable_white() -> None:
    # Colours that only look like white would be something else, so nobody gets them unasked.
    with pytest.raises(UnfitError, match="Tide needs lamps with an adjustable white") as refused:
        TIDE.check(5, None)
    assert (refused.value.spec, refused.value.why) == (TIDE, "white")

    TIDE.check(5, (2700, 6500))
    assert [spec.name for spec in NATIVES.values() if spec.white] == ["Tide"]
    for spec in NATIVES.values():
        if not spec.white:
            spec.check(max(spec.least, 1), None)


# --- Weather --------------------------------------------------------------------------------------


@pytest.mark.parametrize(("length", "seconds", "fade"), [(5, 4, 8), (50, 4, 12), (50, 0.1, 10)])
def test_the_weather_changes_slowly(length: int, seconds: float, fade: float) -> None:
    # With 50 lamps, the budget of five commands a second leaves ten seconds for each fade.
    on = course(WEATHER, length, seconds)

    assert on.fade == pytest.approx(fade)
    assert length / fade <= BUDGET + 1e-6
    for lamp in range(0, length, 7):
        assert {*lengths(edges(on, lamp, 20 * on.spots))} == {on.spots}


def test_neighbours_have_much_the_same_weather() -> None:
    on = course(WEATHER, 50, 4, palette=PALETTES["Rainbow"])
    phases = [on.spots * number for number in range(200)]

    def between(distance: int) -> float:
        return mean(
            apart(shown(on, lamp, phase), shown(on, lamp + distance, phase))
            for lamp in range(0, 50 - distance, 3)
            for phase in phases
        )

    near, far = between(1), between(10)
    assert near < 0.6 * far


def test_the_weather_keeps_to_the_colours_of_the_palette() -> None:
    # A fade is a straight line. If it was a long way along the palette, it would leave out colours.
    for name in PALETTES:
        if name.startswith("*"):
            continue
        on = course(WEATHER, 5, 4, palette=PALETTES[name])
        way = [on.along(number / 200) for number in range(201)]
        for phase in range(0, 300, 5):
            color = shown(on, 0, phase + 1)
            assert min(apart(color, one) for one in way) <= 0.1, name


def test_the_seed_decides_on_the_weather() -> None:
    def seen(seed: int, begin: float = 0) -> list[RGB]:
        on = course(WEATHER, 5, 4, seed=seed)
        return [
            shown(on, lamp, begin + phase) for lamp, phase in product(range(5), range(0, 60, 7))
        ]

    assert seen(1) == seen(1) != seen(2)
    assert seen(1) != seen(1, begin=100)


# --- Embers ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(("length", "seconds"), [(1, 4), (5, 4), (50, 4), (50, 0.3)])
def test_every_ember_glows_once_in_a_round(length: int, seconds: float) -> None:
    on = course(EMBERS, length, seconds, depth=90)
    spots = on.spots
    assert on.period == 8 * spots

    for lamp in range(0, length, 9):
        path = changing(edges(on, lamp, 21 * on.period, begin=on.period))
        rises, falls = path[::2], path[1::2]
        if max(path[0].origin) > max(path[0].target):
            rises, falls = falls, rises
        assert len(rises) in (19, 20, 21)
        assert all(max(edge.target) > 4 * max(edge.origin) for edge in rises)
        assert {*lengths(rises)} == {spots}
        assert {*lengths(falls)} == {2 * spots}
        # When that is, is left to chance.
        begins = {(edge.start % on.period) for edge in rises}
        assert len(begins) > 15


def test_embers_are_here_and_there() -> None:
    # Three spots of the eight in a round are bright, so that is how many lamps glow on average.
    on = course(EMBERS, 50, 4, color1=RED, palette=PALETTES["* Color 1"], depth=100)

    glowing = [
        sum(max(shown(on, lamp, phase)) > 1 for lamp in range(50)) / 50
        for phase in range(8, 400, 3)
    ]
    assert mean(glowing) == pytest.approx(3 / 8, abs=0.03)
    assert 0.1 < min(glowing) < max(glowing) < 0.7


@pytest.mark.parametrize(("depth", "low"), [(100, 1), (80, 51), (0, 255)])
def test_embers_go_as_dark_as_somebody_wants(depth: float, low: int) -> None:
    on = course(EMBERS, 5, 4, color1=RED, palette=PALETTES["* Color 1"], depth=depth)

    assert {max(edge.target) for edge in edges(on, 0, 100)} == {low, 255}


def test_the_seed_decides_where_the_embers_glow() -> None:
    def glows(seed: int) -> list[tuple[int, float]]:
        on = course(EMBERS, 5, 4, seed=seed)
        return [(lamp, edge.start) for lamp in range(5) for edge in changing(edges(on, lamp, 60))]

    assert glows(1) == glows(1) != glows(2)


# --- Horizon --------------------------------------------------------------------------------------


@pytest.mark.parametrize("length", [1, 5, 50])
def test_the_sun_comes_up_once(length: int) -> None:
    on = course(HORIZON, length, 4)
    first, last = on.color(0), on.color(len(on.knots) - 1)
    assert max(first) == 1  # it is night
    assert min(last) > 100

    for lamp in range(0, length, 7):
        path = edges(on, lamp, 1000)
        assert path[-1].end == inf
        assert path[-1].origin == path[-1].target == last
        ways = changing(path)
        assert (ways[0].start, ways[0].origin, ways[-1].target) == (lamp, first, last)
        # It gets lighter all the time.
        light = [rgb_to_oklab(edge.origin).lightness for edge in path]
        assert light == sorted(light)


def test_a_sunrise_needs_six_commands_at_most() -> None:
    # The first one is for the colour of the night. No fade takes longer than a minute.
    for palette, seconds in product(PALETTES.values(), (0.1, 1, 4, 15, 60)):
        for length in (1, 5, 50):
            on = course(HORIZON, length, seconds, palette=palette)
            path = changing(edges(on, 0, 2000))
            assert len(path) <= HORIZON.fades == 5
            assert all(gap * on.seconds_per_spot <= LONGEST + 1e-6 for gap in lengths(path))


def test_whoever_waits_sees_nothing_more_after_the_sunrise() -> None:
    on = course(HORIZON, 5, 1)
    strip = rig(on, busy=steady(0.3))

    events = strip.run(on.period * on.seconds_per_spot + 3)
    assert 5 < len(events) <= 6 * 5
    assert strip.run(3600) == []
    assert {bulb.color(strip.now) for bulb in strip.bulbs} == {on.color(len(on.knots) - 1)}


# --- Duet -----------------------------------------------------------------------------------------


def test_neighbours_swap_their_colours() -> None:
    on = course(DUET, 5, 4, color1=RED, color2=BLUE)

    for swap in range(1, 7):
        colors = [shown(on, lamp, swap - 1e-9) for lamp in range(5)]
        assert colors == ([RED, BLUE] * 3 if swap % 2 else [BLUE, RED] * 3)[:5]
        # All of them change at the same moment, and take the whole time for it.
        assert {on.edge(lamp, swap)[:2] for lamp in range(5)} == {(swap, swap + 1)}


def test_a_duet_can_rest_between_two_swaps() -> None:
    on = course(DUET, 4, 4, color1=RED, color2=BLUE, softness=25)

    path = edges(on, 1, 2, begin=1)
    assert lengths(path) == [0.25, 0.75]
    assert [(edge.origin == edge.target) for edge in path] == [False, True]


def test_a_duet_takes_the_two_colours_that_differ_the_most() -> None:
    for name in ("Party", "C9", "Sunset", "Rainbow"):
        on = course(DUET, 2, 4, palette=PALETTES[name])
        colors = [on.color(number) for number in range(len(on.knots))]
        widest = max(apart(one, other) for one, other in product(colors, colors))

        both = {shown(on, lamp, 0.999999999) for lamp in range(2)}
        assert len(both) == 2
        assert apart(*both) == pytest.approx(widest)


def test_a_duet_is_for_two_to_eight_lamps() -> None:
    for length in range(2, 9):
        assert course(DUET, length, 0.1).load <= BUDGET + 1e-6
    for length, why, wants in ((1, "few", "at least 2 lamps"), (50, "many", "8 lamps at most")):
        with pytest.raises(UnfitError, match=wants) as refused:
            course(DUET, length)
        assert refused.value.why == why


# --- Aurora and Aurora 2 --------------------------------------------------------------------------


@pytest.mark.parametrize(("spec", "sky"), SKIES)
def test_the_sky_repeats_itself_after_sixty_four_knots(spec: NativeSpec, sky: Sky) -> None:
    for length in (5, 50):
        on = course(spec, length, 4)
        assert on.period == KNOTS * on.spots
        first = [on.edge(lamp, phase) for lamp in (0, 3) for phase in range(on.period)]
        again = [on.edge(lamp, phase + on.period) for lamp in (0, 3) for phase in range(on.period)]
        for one, other in zip(first, again, strict=True):
            assert other.start - one.start == on.period
            assert one[2:] == other[2:]
        # It is the same for everybody who chooses it, and it is not over any sooner.
        assert first == [
            course(spec, length, 4).edge(lamp, phase)
            for lamp in (0, 3)
            for phase in range(on.period)
        ]
        colors = [look(on, sky, 0, knot) for knot in range(KNOTS)]
        assert all(colors[turn:] + colors[:turn] != colors for turn in range(1, KNOTS))


@pytest.mark.parametrize(("spec", "sky"), SKIES)
def test_a_lamp_is_on_the_sky_at_every_knot(spec: NativeSpec, sky: Sky) -> None:
    on = course(spec, 5, 4, seed=3)

    for lamp in range(5):
        for edge in edges(on, lamp, 40):
            assert edge.end - edge.start == on.spots
            assert edge.origin == look(on, sky, lamp, edge.start / on.spots)
            assert edge.target == look(on, sky, lamp, edge.end / on.spots)


@pytest.mark.parametrize("direction", ["forward", "backward", "center_out", "edges_in"])
@pytest.mark.parametrize(("spec", "sky"), SKIES)
def test_the_light_drifts_where_somebody_wants(spec: NativeSpec, sky: Sky, direction: str) -> None:
    on = course(spec, 9, 4, direction)
    drift = sky[0]
    # The lamp that the narrowest swell reaches later has the same light later.
    later = KNOTS / drift.often / drift.wide / 5

    for lamp, knot in product(range(9), range(0, KNOTS, 5)):
        moment = knot + on.place(lamp) * later
        assert drift.at(on, lamp, moment) == pytest.approx(drift.at(on, on_front(on), knot))


def on_front(on: Course) -> int:
    """Return the lamp at which everything begins."""
    return min(range(on.length), key=on.place)


def test_the_width_softness_and_depth_of_the_swells() -> None:
    spec, sky = SKIES[0]

    def lights(**controls: float) -> list[int]:
        on = course(spec, 5, 4, palette=PALETTES["* Color 1"], color1=RED, **controls)
        return [look(on, sky, 0, knot).red for knot in range(KNOTS)]

    # Depth is the light that is missing in the darkest places.
    assert {*lights(depth=0)} == {255}
    assert min(lights(depth=50)) == pytest.approx(128, abs=8)
    assert min(lights(depth=100)) <= 12
    # Less softness is a steeper sky, with more of what is quite dark or quite bright. Below half
    # of it, the fades of a lamp could not follow any more.
    ends = [sum(light in (51, 255) for light in lights(softness=soft)) for soft in (100, 75, 50)]
    assert ends == sorted(ends)
    assert ends[0] < 5 < 15 < ends[-1]
    assert lights(softness=50) == lights(softness=20) == lights(softness=0)
    # The width is that of the narrowest swell: that far away, its light is the same again.
    for width in (0, 4, 20):
        on = course(spec, 50, 4, width=width)
        assert sky[0].at(on, width or 5, 3) == pytest.approx(sky[0].at(on, 0, 3))


def _off(spec: NativeSpec, sky: Sky, length: int, seconds: float) -> tuple[str, ...]:
    """Return how far simulated bulbs are from the sky, at 60 frames a second for a whole round."""
    on = course(spec, length, seconds)
    strip = rig(on, busy=steady(0.3))
    strip.run(10)
    whole = on.period * on.seconds_per_spot
    events = strip.run(whole)

    off = sorted(
        apart(
            strip.bulbs[lamp].color(10 + frame / 60),
            look(on, sky, lamp, (10 + frame / 60) / (on.spots * on.seconds_per_spot)),
        )
        for lamp in range(0, length, max(1, length // 5))
        # A part of the frames, spread evenly, says the same as all of them.
        for frame in range(0, int(whole * 60), 7)
    )
    most, load = off[int(0.95 * len(off))], len(events) / whole
    return tuple(f"{part:.2f}" for part in (load, mean(off), most, off[-1]))


@pytest.mark.parametrize("length", [5, 50])
@pytest.mark.parametrize(("spec", "sky"), SKIES)
def test_the_record_says_how_far_an_aurora_is_from_sixty_frames_a_second(
    spec: NativeSpec, sky: Sky, length: int
) -> None:
    text = (RECORDS / "0019-aurora-as-fades.md").read_text("utf-8")
    pattern = rf"^\| {re.escape(spec.name)} \| {length} \| (.+) \| (.+) \| (.+) \| (.+) \|$"
    row = re.search(pattern, text, re.M)

    assert row
    numbers = _off(spec, sky, length, 4)
    assert row.groups() == numbers
    # What the record promises: hardly any moment at which somebody could see a difference.
    assert float(numbers[2]) <= 0.06
    assert float(numbers[3]) <= 0.12


def _frames_off(spec: NativeSpec, sky: Sky, rate: float) -> tuple[str, ...]:
    """Return how far five lamps are from the sky if they jump from frame to frame instead."""
    on = course(spec, 5, 4)
    spot, whole = on.seconds_per_spot * on.spots, on.period * on.seconds_per_spot
    off = sorted(
        apart(
            look(on, sky, lamp, frame / 60 // (1 / rate) / rate / spot),
            look(on, sky, lamp, frame / 60 / spot),
        )
        for lamp in range(5)
        for frame in range(0, int(whole * 60), 7)
    )
    return tuple(f"{part:.2f}" for part in (mean(off), off[int(0.95 * len(off))], off[-1]))


def test_the_record_says_how_many_frames_would_be_as_close() -> None:
    text = (RECORDS / "0019-aurora-as-fades.md").read_text("utf-8")
    row = r"^\| (Aurora|Aurora 2) \| ([\d.]+) \| (.+) \| (.+) \| (.+) \| (.+) \|$"
    rows = re.findall(row, text, re.M)

    assert len(rows) == 6
    for name, rate, load, *numbers in rows:
        spec, sky = SKIES[name == "Aurora 2"]
        assert float(load) == 5 * float(rate)
        assert tuple(numbers) == _frames_off(spec, sky, float(rate))


def test_an_aurora_stays_among_the_colours_of_its_palette() -> None:
    for (spec, sky), name in zip(SKIES, ("Aurora", "Aurora 2"), strict=True):
        on = course(spec, 5, 4, depth=0)
        assert spec.default_palette == PALETTES[name]
        way = [on.along(number / 300) for number in range(301)]
        used = [look(on, sky, lamp, knot / 4) for lamp in range(5) for knot in range(4 * KNOTS)]
        assert all(min(apart(color, one) for one in way) < 0.02 for color in used)
        # It goes to both ends of it.
        assert min(apart(color, way[0]) for color in used) < 0.05
        assert min(apart(color, way[-1]) for color in used) < 0.05
        assert BLACK not in used
        # Its hues are those of northern lights: from the first knot on, there is green in it.
        assert any(rgb_to_xy(color).y > 0.5 for color in used)
