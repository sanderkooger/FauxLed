"""How the effects look that are not Runner Wave, and what holds for the light of every effect.

What else holds for all of them is in test_native.py and test_ticks.py, and so is Runner Wave.
"""

import re
from cmath import exp
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from itertools import pairwise, product
from math import dist, tau
from pathlib import Path
from statistics import mean

import pytest
from backends import KAJPLATS, STEPPER, house
from courses import PALETTES, course, looks, named

from fauxled.color import (
    BLACK,
    RGB,
    WHITE,
    ColorTemperature,
    dimmed,
    rgb_to_linear,
    rgb_to_oklab,
    rgb_to_xy,
)
from fauxled.driver import Abilities, Fading
from fauxled.effect import WARM_WHITE, Settings
from fauxled.native import (
    DARK,
    DIRECTIONS,
    SHORTEST_TICK,
    Course,
    Motion,
    NativeSpec,
    transition_for,
)
from fauxled.natives import NATIVES
from fauxled.natives.aurora import CALM, ROUND, Sky
from fauxled.natives.aurora_2 import LIVELY
from fauxled.palette import Meta

ORDER = ("color1", "color2", "palette", "seconds_per_spot", "direction", "intensity")
ORDER += ("softness", "depth", "width")
CANDLE, RUNNER_DARK, RUNNER_RANDOM = map(named, ("CANDLE", "RUNNER_DARK", "RUNNER_RANDOM"))
SKIES = [(named("AURORA"), CALM), (named("AURORA_2"), LIVELY)]
RED, YELLOW, ORANGE = RGB(255, 0, 0), RGB(255, 255, 0), RGB(255, 160, 0)
WARM = RGB(255, 139, 22)  # what the white of a new strip looks like
GREEN, CYAN = RGB(0, 255, 0), RGB(0, 255, 255)
BLUE, MAGENTA = RGB(0, 0, 255), RGB(255, 0, 255)
RAINBOW = [RED, YELLOW, GREEN, CYAN, BLUE, MAGENTA]
DOCS = Path(__file__).parents[1] / "docs"
EFFECTS = pytest.mark.parametrize("spec", NATIVES.values(), ids=lambda spec: spec.name)
SPOTS = pytest.mark.parametrize("spec", [RUNNER_DARK, RUNNER_RANDOM], ids=lambda spec: spec.name)


def apart(one: RGB, other: RGB) -> float:
    """Return how different two colours look; black and white are 1 apart."""
    return dist(rgb_to_oklab(one), rgb_to_oklab(other))


# --- the numbers in the documents -----------------------------------------------------------------


def rows(path: str, pattern: str) -> list[tuple[str, ...]]:
    return re.findall(pattern, (DOCS / path).read_text("utf-8"), re.M)


@pytest.mark.parametrize("path", ["adr/0027-the-pace-you-set.md", "guide.md"])
def test_the_documents_have_the_load_of_a_tick(path: str) -> None:
    # It only depends on how many lamps there are and on the pace, and not on which effect is on.
    table = rows(path, r"^\| (\d+) \| (\d+) \| (\d+) \| ([\d.]+) \|$")

    assert [int(length) for length, *_ in table] == [1, 5, 10, 20, 50]
    for length, *loads in table:
        for pace, load in zip((0.5, 1.0, 2.0), loads, strict=True):
            assert course(CANDLE, int(length), pace).load == float(load)


def test_the_guide_says_how_long_a_fade_takes_at_an_intensity() -> None:
    table = rows("guide.md", r"^\| (\d+) \| ([\d.]+) s \| ([\d.]+) s \| ([\d.]+) s \| .+ \|$")

    assert [int(intensity) for intensity, *_ in table] == [0, 64, 128, 192, 255]
    fading = KAJPLATS.fading
    assert fading is not None
    for intensity, *seconds in table:
        for tick, told in zip((0.5, 1.0, 2.5), seconds, strict=True):
            assert fading.fit(transition_for(int(intensity), tick)) == float(told)


# --- the controls ---------------------------------------------------------------------------------

# Another value for every control that there is.
OTHERS = {
    **{"color1": RGB(1, 2, 250), "color2": RGB(10, 200, 30), "color3": RGB(200, 3, 90)},
    "palette": PALETTES["Party"],
}
MOVES = {"seconds_per_spot": 2.5, "direction": "backward", "intensity": 90}
MOVES |= {"softness": 60, "depth": 35, "width": 3}


@EFFECTS
def test_an_effect_has_the_controls_that_it_declares_and_no_others(spec: NativeSpec) -> None:
    def film(settings: Settings, motion: Motion) -> tuple[object, ...]:
        on = Course(spec, settings, motion, length=5)
        seen = [on.look(lamp, tick) for lamp in range(5) for tick in range(60)]
        return on.tick, on.transition, seen

    usual = film(Settings(), Motion())
    used = {name for name in OTHERS if film(Settings(**{name: OTHERS[name]}), Motion()) != usual}
    used |= {name for name in MOVES if film(Settings(), Motion(**{name: MOVES[name]})) != usual}

    assert used == spec.controls.keys()
    # Whoever goes from effect to effect finds them in the same order.
    assert [*spec.controls] == [name for name in ORDER if name in used]


# --- flashes --------------------------------------------------------------------------------------


def luminance(color: RGB) -> float:
    red, green, blue = rgb_to_linear(color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def flashes(light: Sequence[float]) -> list[int]:
    """Return the frames in which light has flashed: it rose by a tenth of white and fell again.

    That is what WCAG 2.3.1 counts as a flash.
    """
    ends, extreme, rising = [], light[0], True
    for i, now in enumerate(light):
        if (now > extreme) == rising:
            extreme = now
        elif abs(now - extreme) >= 0.1:
            ends += [i] if rising else []
            extreme, rising = now, not rising
    return ends


def most_flashes(frames: list[tuple[RGB, ...]]) -> int:
    """Return how often the strip or one of its lamps flashes in any second, 50 ms a frame."""
    light = [[*map(luminance, frame)] for frame in frames]
    strip = [mean(frame) for frame in light]
    ends = [flashes(one) for one in (strip, *zip(*light, strict=True))]
    return max(
        sum(start <= end < start + 20 for end in one) for one in ends for start in one or [0]
    )


def test_a_lamp_that_flashes_is_found() -> None:
    # Four times a second on one lamp of three, and evenly on the others.
    frames = [(WHITE if tick % 5 < 2 else BLACK, RED, BLACK) for tick in range(40)]

    assert most_flashes(frames) == 4
    assert most_flashes([(RED, WHITE, BLACK)] * 40) == 0


# Lamps that are as quick as nothing else: they do whatever they are told at once.
QUICK = replace(KAJPLATS, fading=Fading(step=0.05, shortest=0.05, longest=60.0), airtime=0.0)


# More than three a second is too much. At the pace that a strip starts with, there are fewer.
@pytest.mark.parametrize(("pace", "tick", "most"), [(0.1, SHORTEST_TICK, 3), (5.0, 1.0, 2)])
@pytest.mark.parametrize("abilities", [QUICK, STEPPER], ids=["fades", "jumps"])
@EFFECTS
def test_no_setting_makes_a_native_effect_flash_too_often(
    spec: NativeSpec, abilities: Abilities, pace: float, tick: float, most: int
) -> None:
    white, bands = PALETTES["* Color 1"], PALETTES["Rainbow Bands"]
    shows = [
        house(spec.name, abilities, seconds_per_spot=pace, intensity=255, palette=palette)
        for palette in PALETTES.values()
    ]
    # As harsh as it gets, for one lamp and for several, in white and in colours.
    harsh = {"seconds_per_spot": pace, "depth": 100, "color1": WHITE}
    shows += [
        house(spec.name, abilities, length=length, direction=direction, palette=palette, **harsh)
        for direction, length, palette in product(DIRECTIONS, (1, 2, 8), (white, bands))
    ]
    shows += [
        house(spec.name, abilities, softness=softness, width=width, intensity=255, **harsh)
        for softness, width in product((0, 50, 100), (0, 1, 3))
    ]

    for seed, show in enumerate(shows):
        show.strip.master_speed = 5
        show.strip.restore({**show.strip.snapshot(), "seed": seed})
        # From the first lamp that comes in until all of them have had all of the colours.
        seconds = (len(show.drivers) + 6) * tick
        show.run(seconds)
        assert show.planner.course.tick == tick
        times = [n / 20 for n in range(round(seconds * 20))]
        lamps = [[driver.shows(at) for at in times] for driver in show.drivers]
        frames = [
            tuple(look.shown if look else BLACK for look in frame)
            for frame in zip(*lamps, strict=True)
        ]
        assert most_flashes(frames) <= most


# --- Candle ---------------------------------------------------------------------------------------


def lights(on: Course, lamp: int = 0, ticks: int = 2000) -> list[float]:
    """Return how bright a flame is in each tick."""
    return [look.light or 0 for look in looks(on, lamp, ticks)]


def test_a_candle_flickers_in_its_own_colour() -> None:
    on = course(CANDLE, color1=ORANGE, seed=3)

    # Every tick is another move, and all of them are moves of the brightness.
    flame = lights(on)
    assert {look.color for look in looks(on, 0, 200)} == {ORANGE}
    assert len({round(light, 6) for light in flame}) > 1900
    # At most a fifth of the light goes, and mostly much less than that.
    assert 0.8 <= min(flame) < 0.81
    assert max(flame) > 0.999
    assert sorted(flame)[1000] == pytest.approx(0.95, abs=0.01)


def test_a_dark_colour_is_a_small_flame() -> None:
    flame = looks(course(CANDLE, color1=ORANGE, seed=3), 0, 200)
    small = looks(course(CANDLE, color1=dimmed(ORANGE, 0.4), seed=3), 0, 200)

    # It has the same hue at full value, and less light.
    assert {look.color for look in small} == {ORANGE}
    for one, other in zip(small, flame, strict=True):
        assert one.light == pytest.approx(0.4 * (other.light or 0), abs=0.002)


@pytest.mark.parametrize(("intensity", "darkest"), [(0, 0.8), (128, 0.55), (255, 0.3)])
def test_the_intensity_of_a_candle_is_how_low_it_ducks(intensity: int, darkest: float) -> None:
    flame = lights(course(CANDLE, intensity=intensity, seed=3))

    assert min(flame) == pytest.approx(darkest, abs=0.01)
    assert max(flame) > 0.99
    # It ducks low now and then, and stays up for most of the time.
    low = [light for light in flame if light < (1 + darkest) / 2]
    assert 0.2 < len(low) / len(flame) < 0.4


def test_a_candle_that_ducks_goes_towards_its_second_colour() -> None:
    wild = course(CANDLE, color1=YELLOW, color2=RED, intensity=255, seed=3)

    flame = looks(wild, 0, 2000)

    # The lower it ducks, the redder it is. At its lowest, that is more than half of the way.
    order = sorted(flame, key=lambda look: look.light or 0)
    greens = [look.color.green for look in order]
    assert greens == sorted(greens)
    assert greens[0] < 128
    assert greens[-1] > 250
    assert {(look.color.red, look.color.blue) for look in flame} == {(255, 0)}


@pytest.mark.parametrize(
    ("width", "flames"),
    [(0, [0, 0, 0, 0, 0]), (1, [0, 1, 2, 3, 4]), (2, [0, 0, 1, 1, 2]), (2.5, [0, 0, 0, 1, 1])],
)
def test_lamps_share_a_flame_or_have_one_each(width: float, flames: list[int]) -> None:
    # The two candles of WLED were these: one for the whole strip, and one for every lamp.
    on = course(CANDLE, width=width, seed=3)

    seen = [[on.look(lamp, tick) for tick in range(4, 40)] for lamp in range(5)]

    assert [seen.index(one) for one in seen] == [flames.index(flame) for flame in flames]


def test_chance_is_the_same_for_everybody_who_looks() -> None:
    on = course(CANDLE, seed=3)

    assert lights(on) == lights(course(CANDLE, seed=3))
    assert lights(on) != lights(course(CANDLE, seed=4))


# --- Runner Dark and Runner Random ----------------------------------------------------------------


def spots(on: Course, ticks: int, first: int = 0) -> list[dict[int, RGB]]:
    """Return which lamps are lit at the end of each tick, and in what colour."""
    seen = []
    for tick in range(first, first + ticks):
        looks = {lamp: on.look(lamp, tick) for lamp in range(on.length)}
        lit = {lamp: look for lamp, look in looks.items() if look is not None and not look.dark}
        # Whoever has no spot is really dark, and not only faint. That begins when the first spot
        # has come by: until then, a lamp is left alone like in every other effect.
        for lamp in looks.keys() - lit.keys():
            assert looks[lamp] == (DARK if tick >= on.place(lamp) else None)
        # How bright a spot is, is up to the strip.
        assert {look.light for look in lit.values()} == {None}
        seen.append({lamp: look.color for lamp, look in lit.items()})
    return seen


@SPOTS
@pytest.mark.parametrize(
    ("direction", "way"),
    [
        ("forward", [[0], [1], [2], [3], [4]]),
        ("backward", [[4], [3], [2], [1], [0]]),
        ("center_out", [[2], [1, 3], [0, 4]]),
        ("edges_in", [[0, 4], [1, 3], [2]]),
        # The lamps at the ends are lit once and not twice when it turns round.
        ("back_and_forth", [[0], [1], [2], [3], [4], [3], [2], [1]]),
    ],
)
def test_one_spot_runs_along_the_strip_and_the_rest_is_off(
    spec: NativeSpec, direction: str, way: list[list[int]]
) -> None:
    on = course(spec, direction=direction)

    assert [[*lit] for lit in spots(on, 4 * len(way))] == way * 4


@SPOTS
@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("length", [1, 2, 3, 4, 10, 25])
def test_there_is_a_spot_in_every_tick_on_any_strip(
    spec: NativeSpec, direction: str, length: int
) -> None:
    on = course(spec, length, direction=direction)

    # On the way from the middle or from the ends there are two, one for each half.
    halves = direction in ("center_out", "edges_in")
    seen = spots(on, 5 * length + 3)
    assert {len(lit) for lit in seen} <= ({1, 2} if halves else {1})
    assert all(len({*lit.values()}) == 1 for lit in seen)
    # Nobody is left out, and nobody has two ticks in a row, unless there is only one lamp.
    assert {lamp for lit in seen for lamp in lit} == {*range(length)}
    if on.places > 1:
        assert all(one.keys().isdisjoint(other) for one, other in pairwise(seen))


# --- the colours of Runner Dark -------------------------------------------------------------------


def test_a_spot_takes_its_colour_along_and_the_next_one_has_another() -> None:
    on = course(RUNNER_DARK)  # the palette is Rainbow

    seen = [color for lit in spots(on, 40) for color in lit.values()]

    runs = [seen[begin : begin + 5] for begin in range(0, 40, 5)]
    assert runs == [[color] * 5 for color in [*RAINBOW, RED, YELLOW]]


def test_a_spot_that_turns_round_goes_back_in_another_colour() -> None:
    on = course(RUNNER_DARK, direction="back_and_forth")

    seen = [color for lit in spots(on, 12) for color in lit.values()]

    assert seen == [RED] * 4 + [YELLOW] * 4 + [GREEN] * 4


def test_the_spots_of_christmas_are_red_and_green_in_turns() -> None:
    on = course(RUNNER_DARK, palette=PALETTES["Christmas"])

    assert [lit[tick % 5] for tick, lit in enumerate(spots(on, 20))] == (
        [RED] * 5 + [GREEN] * 5 + [RED] * 5 + [GREEN] * 5
    )


# --- the colours of Runner Random -----------------------------------------------------------------


def draws(on: Course, count: int = 600) -> list[RGB]:
    """Return the colours of so many ticks, one after another."""
    alone = replace(on, length=1)  # where every tick lights the only lamp that there is
    return [color for lit in spots(alone, count) for color in lit.values()]


def never_twice_in_a_row(drawn: list[RGB]) -> bool:
    return all(one != other for one, other in pairwise(drawn))


@pytest.mark.parametrize("direction", DIRECTIONS)
def test_every_lamp_that_lights_up_draws_the_colour_of_its_tick(direction: str) -> None:
    on = course(RUNNER_RANDOM, direction=direction, seed=3)

    seen = [{*lit.values()} for lit in spots(on, 40)]

    # A strip of any length draws the same, in every direction; both halves share a tick's colour.
    assert seen == [{color} for color in draws(on, 40)]


def test_a_spot_does_not_take_its_colour_along() -> None:
    seen = [color for lit in spots(course(RUNNER_RANDOM, seed=3), 1000) for color in lit.values()]

    # Five lamps that each draw one of six colours have 3.6 different ones on average.
    ways = [len({*seen[begin : begin + 5]}) for begin in range(0, 1000, 5)]
    assert mean(ways) == pytest.approx(6 * (1 - (5 / 6) ** 5), rel=0.05)


def test_a_spot_draws_by_chance_and_not_in_the_order_of_the_palette() -> None:
    drawn = draws(course(RUNNER_RANDOM, seed=3), 3000)  # the palette is Rainbow

    # No colour comes more often than another one, and no other colour comes next more often.
    colors = Counter(drawn)
    assert colors.keys() == {*RAINBOW}
    assert [*colors.values()] == pytest.approx([500] * 6, rel=0.1)
    steps = Counter((RAINBOW.index(b) - RAINBOW.index(a)) % 6 for a, b in pairwise(drawn))
    assert steps.keys() == {0, 1, 2, 3, 4, 5}
    assert [*steps.values()] == pytest.approx([500] * 6, rel=0.1)


def test_a_palette_has_all_the_colours_that_there_are() -> None:
    for name, number in PALETTES.items():
        if number <= Meta.COLORS_ONLY:
            continue  # these are not stored, and have tests of their own
        on = course(RUNNER_RANDOM, palette=number, color1=BLUE, color2=RED, seed=3)
        ring = {on.color(place) for place in range(6)}

        drawn = draws(on)

        assert {*drawn} <= ring, name
        # Two that nobody can tell apart are one. Else that one would come more often than others.
        same = [color for color in ring if color not in drawn]
        assert len(same) == {"Aurora": 1, "Breeze": 1}.get(name, 0), name
        assert all(min(apart(one, other) for other in drawn) < 0.004 for one in same), name


def test_the_two_colours_of_christmas_take_turns() -> None:
    # A lamp never has the colour of the one before it. So chance only decides which one begins.
    christmas = PALETTES["Christmas"]
    turns = [draws(course(RUNNER_RANDOM, palette=christmas, seed=seed), 20) for seed in range(8)]

    assert {tuple(drawn) for drawn in turns} == {(RED, GREEN) * 10, (GREEN, RED) * 10}


@pytest.mark.parametrize("length", [1, 2, 5, 6])
@pytest.mark.parametrize("direction", DIRECTIONS)
def test_two_colours_take_turns_wherever_a_spot_runs(direction: str, length: int) -> None:
    lit = spots(course(RUNNER_RANDOM, length, 1, direction, palette=PALETTES["Christmas"]), 40)

    # From the middle and from the ends, each half of the strip has a spot of its own.
    halves = [range((length + 1) // 2), range(length // 2, length)]
    for way in halves if direction in {"center_out", "edges_in"} else [range(length)]:
        drawn = [lamps[lamp] for lamps in lit for lamp in way if lamp in lamps]
        assert (len(drawn), never_twice_in_a_row(drawn)) == (40, True)


def test_with_the_palette_default_a_lamp_has_the_first_or_the_second_colour() -> None:
    on = course(RUNNER_RANDOM, color1=BLUE, color2=ORANGE, color3=GREEN, seed=3)

    drawn = draws(on, 2000)

    # Here chance is all that decides. So both come as often, and each can come again at once.
    assert Counter(drawn) == {color: pytest.approx(1000, rel=0.1) for color in (BLUE, ORANGE)}
    again = sum(one == other for one, other in pairwise(drawn))
    assert again == pytest.approx(1000, rel=0.1)


@pytest.mark.parametrize(
    ("color1", "color2", "shown"),
    [
        # Black is no colour that a lamp could draw.
        (BLUE, BLACK, {BLUE}),
        (BLACK, BLUE, {BLUE}),
        (WHITE, WHITE, {WHITE}),
        # How bright a spot is, is up to the strip.
        (dimmed(BLUE, 0.4), RED, {BLUE, RED}),
        (dimmed(BLUE, 0.4), BLUE, {BLUE}),
        # As long as nobody has chosen a colour, the palette Default is Rainbow.
        (WARM_WHITE, BLACK, {*RAINBOW}),
        (ORANGE, BLACK, {*RAINBOW}),  # as strips began up to 0.10.0, and as they have saved it
        (BLACK, BLACK, {*RAINBOW}),
        (WARM_WHITE, BLUE, {WARM, BLUE}),
        (ORANGE, BLUE, {ORANGE, BLUE}),
        # Any other white is one that somebody has chosen.
        (ColorTemperature(2700), BLACK, {RGB(255, 173, 88)}),
    ],
)
def test_only_a_colour_that_somebody_has_chosen_is_drawn(
    color1: RGB | ColorTemperature, color2: RGB, shown: set[RGB]
) -> None:
    drawn = draws(course(RUNNER_RANDOM, color1=color1, color2=color2, seed=3))

    assert {*drawn} == shown


@pytest.mark.parametrize(
    ("palette", "shown", "without_black"),
    [
        (Meta.COLOR_1, {RED}, {RED}),
        (Meta.COLORS_1_AND_2, {RED, BLUE}, {RED}),
        (Meta.COLOR_GRADIENT, {RED, BLUE, GREEN}, {RED, GREEN}),
        (Meta.COLORS_ONLY, {RED, BLUE, GREEN}, {RED, GREEN}),
    ],
)
def test_a_palette_of_the_strips_own_colours_has_nothing_between_them(
    palette: Meta, shown: set[RGB], without_black: set[RGB]
) -> None:
    # Runner Dark goes through violet on its way from red to blue. Whoever has chosen two colours
    # wants to see these two.
    drawn = draws(course(RUNNER_RANDOM, palette=palette, color1=RED, color2=BLUE, color3=GREEN))
    assert {*drawn} == shown
    # Two colours take turns; with more of them, chance can give the same one twice.
    assert never_twice_in_a_row(drawn) == (len(shown) == 2)

    drawn = draws(course(RUNNER_RANDOM, palette=palette, color1=RED, color3=GREEN))
    assert {*drawn} == without_black
    # And like in all other effects, a strip without any colour is white.
    assert {*draws(course(RUNNER_RANDOM, palette=palette, color1=BLACK))} == {WHITE}


def test_a_random_palette_has_other_colours_after_every_six_ticks() -> None:
    on = course(RUNNER_RANDOM, palette=Meta.RANDOM_CYCLE, seed=7)

    drawn = draws(on)

    for tick, color in enumerate(drawn):
        begin = tick // 6 * 6
        assert color in [on.color(number) for number in range(begin, begin + 6)]


def test_a_strip_draws_the_same_again_and_another_strip_does_not() -> None:
    drawn = draws(course(RUNNER_RANDOM, seed=3))

    assert draws(course(RUNNER_RANDOM, seed=3)) == drawn
    assert draws(course(RUNNER_RANDOM, seed=4)) != drawn


# --- Aurora and Aurora 2 --------------------------------------------------------------------------


@pytest.mark.parametrize(("spec", "sky"), SKIES)
def test_the_sky_repeats_itself_after_four_minutes(spec: NativeSpec, sky: Sky) -> None:
    assert spec.look is not SKIES[sky is CALM][0].look
    for length in (5, 50):
        on = course(spec, length)
        for lamp in (0, 3):
            seen = [look.shown for look in looks(on, lamp, 2 * ROUND)]
            assert seen[ROUND:] == seen[:ROUND]
            # And not any sooner.
            half = seen[:ROUND]
            assert all(half[turn:] + half[:turn] != half for turn in range(1, ROUND))
    assert ROUND * Motion().seconds_per_spot == 4 * 60


@pytest.mark.parametrize(("spec", "sky"), SKIES)
def test_two_swells_run_through_each_other(spec: NativeSpec, sky: Sky) -> None:
    # On forty lamps, both of them fit a whole number of times: one is 5 spots wide, the other 8.
    on = course(spec, 40, palette=PALETTES["* Color 1"], color1=WHITE, depth=100)
    seen = [(lamp, tick, on.look(lamp, tick)) for lamp in range(40) for tick in range(40, 280)]
    light = [(lamp, tick, look.light or 0) for lamp, tick, look in seen if look]

    def strength(often: int, spots: int) -> float:
        """Return how much of the light is such a swell; it runs backward if ``spots`` is < 0."""
        turns = (
            value * exp(-1j * tau * (often * tick / ROUND - lamp / spots))
            for lamp, tick, value in light
        )
        return abs(sum(turns)) / len(light)

    assert strength(sky.one.often, 5) == pytest.approx(1 / 8, abs=0.005)
    assert strength(sky.other.often, -8) == pytest.approx(1 / 8, abs=0.005)
    assert strength(sky.one.often, -5) == pytest.approx(0, abs=0.005)
    assert strength(sky.other.often, 8) == pytest.approx(0, abs=0.005)


def test_the_second_aurora_is_livelier() -> None:
    def moves(spec: NativeSpec) -> float:
        """Return how much light a lamp gets or loses in a tick, on average."""
        light = lights(course(spec, palette=PALETTES["* Color 1"], color1=WHITE), ticks=ROUND + 1)
        return mean(abs(one - other) for one, other in pairwise(light))

    calm, lively = (moves(spec) for spec, _ in SKIES)

    assert 1.3 < lively / calm < 1.7


@pytest.mark.parametrize("spec", [spec for spec, _ in SKIES], ids=lambda spec: spec.name)
def test_an_aurora_never_seems_to_jump(spec: NativeSpec) -> None:
    on = course(spec, 9)

    for lamp in range(9):
        steps = [apart(a.shown, b.shown) for a, b in pairwise(looks(on, lamp, ROUND + 1))]
        # That is what one can see at all, and a lamp has a whole tick for it.
        assert mean(steps) < 0.05
        assert max(steps) < 0.15


@pytest.mark.parametrize("direction", ["forward", "backward", "center_out", "edges_in"])
@pytest.mark.parametrize(("spec", "sky"), SKIES)
def test_the_sky_drifts_where_somebody_wants(spec: NativeSpec, sky: Sky, direction: str) -> None:
    on = course(spec, 9, direction=direction)
    first = min(range(9), key=on.place)
    # The first swell runs away from where the effect began. A lamp has its light so much later.
    later = ROUND / sky.one.often / (5 * sky.one.wide)

    for lamp in range(9):
        for tick in range(0, ROUND, 5):
            moment = round(tick + on.place(lamp) * later)
            here, there = sky.one.at(on, lamp, moment), sky.one.at(on, first, tick)
            assert here == pytest.approx(there, abs=0.1)
        # The colours pass on like those of Runner Wave, from lamp to lamp in every tick.
        colors = [look.color for look in looks(on, lamp, 50)]
        assert colors == [look.color for look in looks(on, first, 50)]


def test_the_width_softness_and_depth_of_the_swells() -> None:
    spec, sky = SKIES[0]

    def seen(**controls: float) -> list[int]:
        on = course(spec, palette=PALETTES["* Color 1"], color1=RED, **controls)
        return [round(100 * light) for light in lights(on, ticks=ROUND)]

    # Depth is the light that is missing in the darkest places.
    assert {*seen(depth=0)} == {100}
    assert min(seen(depth=50)) == pytest.approx(50, abs=2)
    assert min(seen(depth=100)) <= 4
    # Less softness is a steeper sky, with more of what is quite dark or quite bright. Below half
    # of it, a swell would jump from tick to tick.
    ends = [sum(light in (20, 100) for light in seen(softness=soft)) for soft in (100, 75, 50)]
    assert ends == sorted(ends)
    assert ends[0] < 20 < 60 < ends[-1]
    assert seen(softness=50) == seen(softness=20) == seen(softness=0)
    # The width is that of the narrowest swell: that far away, its light is the same again.
    for width in (0, 4, 20):
        on = course(spec, 50, width=width)
        assert sky.one.at(on, width or 5, 3) == pytest.approx(sky.one.at(on, 0, 3))


def test_an_aurora_stays_among_the_colours_of_its_palette() -> None:
    for (spec, _), name in zip(SKIES, ("Aurora", "Aurora 2"), strict=True):
        on = course(spec, depth=0)
        assert spec.default_palette == PALETTES[name]
        way = [on.along(number / 300) for number in range(301)]
        used = {look for lamp in range(5) for look in looks(on, lamp, ROUND)}
        for look in used:
            assert min(apart(look.color, color) for _, color, _ in way) < 0.02
        # It goes to both ends of it.
        assert min(abs((look.light or 0) - way[0].light) for look in used) < 0.05
        assert {way[0].color, way[-1].color} <= {look.color for look in used}
        # Its hues are those of northern lights: there is a lot of green in it.
        assert any(rgb_to_xy(look.color).y > 0.5 for look in used)
