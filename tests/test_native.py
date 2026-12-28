"""Native effects: what they declare, their controls, and what they know of a strip (ADR 0025)."""

import re
import sys
from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise
from math import dist, inf

import pytest
from courses import PALETTES, course, looks, named

from fauxled.color import (
    BLACK,
    RGB,
    WHITE,
    XY,
    mix,
    pure,
    rgb_to_oklab,
    rgb_to_xy,
    turned,
    xy_to_rgb,
)
from fauxled.native import (
    BACK_AND_FORTH,
    DARK,
    DIRECTIONS,
    SUFFIX,
    Course,
    Look,
    Motion,
    NativeSpec,
    native,
)
from fauxled.natives import NATIVES
from fauxled.palette import Meta

RUNNER_WAVE = named("RUNNER_WAVE")
RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)
EFFECTS = pytest.mark.parametrize("spec", NATIVES.values(), ids=lambda spec: spec.name)


# --- the registry ---------------------------------------------------------------------------------


NAMES = {
    "FAUXLED_AURORA": "Aurora (native)",
    "FAUXLED_AURORA_2": "Aurora 2 (native)",
    "FAUXLED_CANDLE": "Candle",
    "FAUXLED_RUNNER_DARK": "Runner Dark",
    "FAUXLED_RUNNER_RANDOM": "Runner Random",
    "FAUXLED_RUNNER_WAVE": "Runner Wave",
}
PACE = {"seconds_per_spot": "How long a color stays", "intensity": "How sharply it changes"}


def test_there_are_six_native_effects() -> None:
    assert {code: spec.name for code, spec in NATIVES.items()} == NAMES
    assert all(code == spec.code for code, spec in NATIVES.items())


def test_what_a_native_effect_declares_has_to_exist() -> None:
    with pytest.raises(ValueError, match="Runner Wave is already registered"):
        native("Runner Wave", controls=PACE)
    with pytest.raises(ValueError, match="there is no palette 'Disco'"):
        native("Dream", controls=PACE, default_palette="Disco")
    with pytest.raises(ValueError, match="there is no control 'speed'"):  # as WLED's effects had
        native("Dream", controls={**PACE, "speed": "Speed"})
    with pytest.raises(ValueError, match="there is no direction 'up'"):
        native("Dream", controls=PACE, directions=("up",))
    for name in PACE:  # every effect is made of ticks, and of fades that take a part of them
        others = {other: use for other, use in PACE.items() if other != name}
        with pytest.raises(ValueError, match="Dream has to have a pace and an intensity"):
            native("Dream", controls=others)
    assert len(NATIVES) == len(NAMES)


def test_a_native_effect_is_one_file_that_says_where_it_comes_from() -> None:
    for spec in NATIVES.values():
        module = spec.look.__module__
        documentation = sys.modules[module].__doc__ or ""

        name = spec.name.removesuffix(SUFFIX).lower().replace(" ", "_")
        assert module == f"fauxled.natives.{name}"
        assert documentation.startswith(f"{spec.name}: ")
        assert len(re.findall(r"^Source: ", documentation, re.MULTILINE)) == 1


# --- the controls ---------------------------------------------------------------------------------


@pytest.mark.parametrize("seconds", [0.1, 0.5, 1, 1.3, 2.5, 60])
def test_a_tick_may_be_asked_for_in_tenths_of_a_second(seconds: float) -> None:
    assert Motion(seconds).seconds_per_spot == seconds


@pytest.mark.parametrize("seconds", [0, 0.09, 60.1, inf, float("nan"), True, "4", None])
def test_any_other_pace_is_refused(seconds: float) -> None:
    with pytest.raises(ValueError, match="seconds_per_spot"):
        Motion(seconds)


@pytest.mark.parametrize("direction", ["up", "Forward", 1, None])
def test_an_unknown_direction_is_refused(direction: str) -> None:
    with pytest.raises(ValueError, match="direction"):
        Motion(4, direction)


def test_a_new_strip_has_what_looked_smooth_on_real_bulbs() -> None:
    assert Motion() == Motion(1.0, "forward", 0, softness=100, depth=80, width=0)


@pytest.mark.parametrize(
    ("name", "most"), [("intensity", 255), ("softness", 100), ("depth", 100), ("width", 100)]
)
def test_the_other_controls_have_limits_too(name: str, most: int) -> None:
    for value in (0, 0.5, most):
        assert getattr(Motion(**{name: value}), name) == value
    for value in (-1, most + 1, float("nan"), True, "50", None):
        with pytest.raises(ValueError, match=f"{name} must be a number from 0 to {most}"):
            Motion(**{name: value})


# --- a tick ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("asked", "speed", "tick"),
    [
        (1.0, 1.0, 1.0),
        (0.5, 1.0, 0.5),
        (0.6, 1.0, 0.6),
        (2.5, 1.0, 2.5),
        (60.0, 1.0, 60.0),
        (1.0, 2.0, 0.5),  # the master speed of the strip counts too
        (1.0, 0.1, 10.0),
        # It is a whole number of tenths, because most lamps cannot fade for anything else. They
        # would stand still for the rest of the tick.
        (1.0, 1.5, 0.7),
        (1.0, 1.7, 0.6),
        (4.0, 3.0, 1.3),
        # Only this counts for more than what somebody wants: no light may flash too often.
        (0.4, 1.0, 0.5),
        (0.1, 1.0, 0.5),
        (0.1, 5.0, 0.5),
    ],
)
def test_a_tick_lasts_as_long_as_somebody_wants(asked: float, speed: float, tick: float) -> None:
    on = course(RUNNER_WAVE, 5, asked, speed=speed)

    assert on.tick == on.transition == tick
    assert on.load == 5 / tick
    # The intensity is a part of the tick that there really is.
    sharp = course(RUNNER_WAVE, 5, asked, speed=speed, intensity=255)
    assert (sharp.tick, sharp.transition) == (tick, pytest.approx(0.3))


@pytest.mark.parametrize("tenths", range(5, 601))
def test_every_pace_from_half_a_second_on_is_kept_exactly(tenths: int) -> None:
    # The slider has steps of a tenth, and each of them is what a tick lasts.
    assert course(RUNNER_WAVE, 50, tenths / 10).tick == tenths / 10


@EFFECTS
def test_an_effect_only_knows_ticks_and_not_how_long_they_are(spec: NativeSpec) -> None:
    slow = course(spec, 5, 4.0, seed=3)
    fast = course(spec, 5, 0.5, seed=3, speed=2)

    # So another pace moves nothing, and there is no lamp or network that an effect has to know of.
    for lamp in range(5):
        assert looks(slow, lamp, 300) == looks(fast, lamp, 300)


@EFFECTS
def test_an_effect_is_a_pure_function(spec: NativeSpec) -> None:
    one = course(spec, 5, palette=Meta.RANDOM_CYCLE, seed=3)
    forward = [one.look(lamp, tick) for tick in range(80) for lamp in range(5)]

    # Whoever looks later, or in another order, or for a single tick, sees the same.
    other = course(spec, 5, palette=Meta.RANDOM_CYCLE, seed=3)
    backward = [other.look(lamp, tick) for tick in reversed(range(80)) for lamp in (4, 3, 2, 1, 0)]

    assert backward[::-1] == forward


@EFFECTS
def test_only_an_effect_that_wants_it_has_lamps_that_are_off(spec: NativeSpec) -> None:
    dark = {"color1": RGB(3, 0, 0), "color2": BLACK, "color3": BLACK}
    seen = []
    for palette in PALETTES.values():
        on = course(spec, 5, palette=palette, depth=100, softness=50, intensity=255, **dark)
        seen += looks(on, 1, 240)
    # Not even one whose colours are all black, which nobody would choose, makes a lamp dark.
    nothing = course(spec, 5, palette=Meta.COLOR_1, color1=BLACK)
    seen += looks(nothing, 0, 50)

    assert (DARK in seen) == (spec.name in {"Runner Dark", "Runner Random"})
    for look in seen:
        if look != DARK:
            assert max(look.color) == 255  # how bright it is does not belong into the colour
            assert look.light is None or 0 <= look.light <= 1
            assert max(look.shown) > 0


def test_a_look_is_dark_if_it_has_no_colour() -> None:
    assert DARK.dark
    assert DARK.shown == BLACK
    # However little light a lamp has, it is on. So one that has a colour is not dark.
    assert not Look(RED, 0.0).dark
    assert not Look(RED).dark
    assert Look(RED).shown == RED


# --- where the lamps are --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("direction", "five", "four"),
    [
        ("forward", [0, 1, 2, 3, 4], [0, 1, 2, 3]),
        ("backward", [4, 3, 2, 1, 0], [3, 2, 1, 0]),
        ("center_out", [2, 1, 0, 1, 2], [1, 0, 0, 1]),
        ("edges_in", [0, 1, 2, 1, 0], [0, 1, 1, 0]),
        ("back_and_forth", [0, 1, 2, 3, 4], [0, 1, 2, 3]),
    ],
)
def test_a_direction_decides_in_which_tick_the_wave_reaches_a_lamp(
    direction: str, five: list[int], four: list[int]
) -> None:
    for wanted in (five, four, [0]):
        on = course(RUNNER_WAVE, len(wanted), direction=direction)
        assert [on.place(lamp) for lamp in range(on.length)] == wanted
        for lamp, place in enumerate(wanted):
            assert on.look(lamp, place - 1) is None
            # The first colour that comes to any lamp is the first one of the palette.
            assert on.look(lamp, place) == (RED, None)


@EFFECTS
def test_an_effect_runs_forward_if_it_does_not_know_the_direction(spec: NativeSpec) -> None:
    def film(direction: str) -> list[list[Look | None]]:
        on = course(spec, 5, direction=direction)
        return [[on.look(lamp, tick) for tick in range(20)] for lamp in range(5)]

    for direction in DIRECTIONS:
        unknown = direction not in spec.directions
        assert (film(direction) == film("forward")) == (unknown or direction == "forward")


def test_back_and_forth_the_colours_come_back_in_the_opposite_order() -> None:
    on = course(RUNNER_WAVE, 5, direction=BACK_AND_FORTH)
    first = [look.color for look in looks(on, 0, 25)]

    # A lamp has seen all six colours when the wave turns round, and then sees them again.
    assert first[:7] == [on.color(number) for number in range(7)]
    assert first[6:13] == first[:7][::-1]
    assert first[12:] == first[:13]
    # Where it turns round, a lamp may keep a colour, but it never misses one.
    for lamp in range(5):
        seen = [look.color for look in looks(on, lamp, 40)]
        steps = [(RAINBOW.index(b) - RAINBOW.index(a)) % 6 for a, b in pairwise(seen)]
        assert {*steps} == {1, 5}


# --- Runner Wave ----------------------------------------------------------------------------------

RAINBOW = [course(RUNNER_WAVE).color(number) for number in range(6)]


@pytest.mark.parametrize("length", [1, 2, 5, 6, 7, 40])
@pytest.mark.parametrize("direction", DIRECTIONS)
def test_a_colour_runs_from_lamp_to_lamp(length: int, direction: str) -> None:
    on = course(RUNNER_WAVE, length, direction=direction, palette=PALETTES["Party"])
    way = max(6, length)

    for tick in range(way):  # until a wave turns round that goes back and forth
        for lamp in range(length):
            for other in range(length):
                if on.place(other) == on.place(lamp) + 1:
                    assert on.look(other, tick + 1) == on.look(lamp, tick)


def test_a_wave_takes_its_colours_from_the_palette_that_is_chosen() -> None:
    plain = course(RUNNER_WAVE, palette=Meta.COLOR_1, color1=RED)
    three = course(RUNNER_WAVE, palette=Meta.COLORS_ONLY, color1=RED, color2=GREEN, color3=BLUE)

    assert {look.color for look in looks(plain, 0, 20)} == {RED}
    assert {RED, GREEN, BLUE} <= {look.color for look in looks(three, 0, 20)}


def test_with_a_random_palette_every_round_has_colours_of_its_own() -> None:
    on = course(RUNNER_WAVE, palette=Meta.RANDOM_CYCLE, seed=7)
    seen = [look.color for look in looks(on, 0, 24)]
    rounds = [tuple(seen[begin : begin + 6]) for begin in range(0, 24, 6)]

    assert len({*rounds}) == 4
    # Every lamp sees the same ones, and another strip sees others.
    assert [look.color for look in looks(on, 3, 24)] == seen
    other = replace(on, seed=8)
    assert [look.color for look in looks(other, 0, 24)] != seen


def by_xy(start: RGB, end: RGB, part: float) -> RGB:
    """Return what a bulb shows that goes straight to a point in the CIE diagram."""
    (x, y), (u, v) = rgb_to_xy(start), rgb_to_xy(end)
    return pure(xy_to_rgb(XY(x + (u - x) * part, y + (v - y) * part)).color)


def straight(start: RGB, end: RGB, part: float) -> RGB:
    """Return the straight way in Oklab, with which FauxLed reckoned up to 0.6.0."""
    return pure(mix(start, end, part))


@pytest.mark.parametrize("way", [by_xy, straight])
def test_a_rainbow_hardly_depends_on_the_way_that_a_bulb_takes(
    way: Callable[[RGB, RGB, float], RGB],
) -> None:
    # No command can say how a bulb gets to a colour. The planner reckons with the way round the
    # colour circle. ADR 0025 has the distance, and ADR 0008 that 0.1 is what one can see.
    off = [
        dist(rgb_to_oklab(way(one, other, step / 20)), rgb_to_oklab(turned(one, other, step / 20)))
        for one, other in pairwise([*RAINBOW, RAINBOW[0]])
        for step in range(21)
    ]

    assert max(off) == pytest.approx(0.1, abs=0.01)


def test_a_course_says_nothing_about_the_lamps() -> None:
    # What an effect is given is all that it can go by. So this list is what keeps brands out of it.
    given = {"spec", "settings", "motion", "length", "speed", "seed"}

    assert Course.__dataclass_fields__.keys() - given == {"tick", "transition"}
    assert course(RUNNER_WAVE, palette=Meta.COLOR_1, color1=WHITE).look(0, 0) == (WHITE, None)
