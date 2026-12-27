"""Palettes give WLED's colours at WLED's positions, and blend evenly in between."""

from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fauxled.color import BLACK, RGB, mix, rgb_to_hsv
from fauxled.manifest import Palette, load_palettes
from fauxled.palette import CYCLE_MS, Meta, Sampler, Wrap, gradient, sampler
from fauxled.rng import Random

ORANGE, TEAL, PINK = RGB(255, 160, 0), RGB(0, 120, 140), RGB(255, 60, 120)
COLORS = (ORANGE, TEAL, PINK)
STORED = [palette for palette in load_palettes() if palette.kind == "gradient"]
BY_NAME = {palette.name: palette for palette in load_palettes()}


def build(palette: int, colors: tuple[RGB, RGB, RGB] = COLORS, wrap: Wrap | None = None) -> Sampler:
    return sampler(palette, colors, Random(1), 0.0, wrap or Wrap.IF_MOVING)


def stops_of(palette: Palette) -> list[tuple[float, RGB]]:
    assert palette.stops is not None
    last = len(palette.stops) - 1
    return [
        (i / last if stop.position is None else stop.position / 255, RGB(*stop.rgb))
        for i, stop in enumerate(palette.stops)
    ]


def largest_step(colors: list[RGB]) -> int:
    return max(
        abs(a - b) for one, other in pairwise(colors) for a, b in zip(one, other, strict=True)
    )


# --- stored palettes ------------------------------------------------------------------------------


@pytest.mark.parametrize("wrap", [Wrap.IF_MOVING, Wrap.NEVER, Wrap.NONE])
@pytest.mark.parametrize("palette", STORED, ids=lambda palette: palette.name)
def test_position_0_is_the_first_stop_and_1_the_last(palette: Palette, wrap: Wrap) -> None:
    stops, sample = stops_of(palette), build(palette.index, wrap=wrap)

    assert sample(0.0) == stops[0][1]
    assert sample(1.0) == stops[-1][1]


@pytest.mark.parametrize("palette", STORED, ids=lambda palette: palette.name)
def test_every_stop_is_hit_at_its_own_position(palette: Palette) -> None:
    stops, sample = stops_of(palette), build(palette.index)
    # Of two stops at one position, the later one starts there.
    expected = dict(stops)

    assert {position: sample(position) for position in expected} == expected


def test_colours_between_stops_blend_evenly_to_the_eye() -> None:
    (start, red), (end, orange) = stops_of(BY_NAME["Sunset"])[:2]

    assert build(BY_NAME["Sunset"].index)((start + end) / 2) == mix(red, orange, 0.5)


def test_two_stops_at_one_position_make_a_hard_edge() -> None:
    beach = build(BY_NAME["Beach"].index)
    before, after = RGB(0xC0, 0xC3, 0x7C), RGB(0xB0, 0xFF, 0xE7)  # both at 28 of 255

    assert largest_step([beach(28 / 255 - 1e-6), before]) <= 1
    assert beach(28 / 255) == after


def test_sixteen_colour_palettes_are_spread_evenly() -> None:
    assert build(BY_NAME["Party"].index)(1 / 15) == stops_of(BY_NAME["Party"])[1][1]


@given(st.sampled_from(STORED), st.floats(-100, 100))
def test_a_still_palette_stops_at_its_ends(palette: Palette, position: float) -> None:
    sample = build(palette.index)

    if not 0 <= position <= 1:
        assert sample(position) == sample(min(max(position, 0), 1))


# --- what happens at the seam ---------------------------------------------------------------------


def test_wrap_modes_are_wleds() -> None:
    # The options of "Palette wrapping" on WLED's LED settings page, in its order.
    assert [mode.value for mode in Wrap] == [
        "Linear (wrap if moving)",
        "Linear (always wrap)",
        "Linear (never wrap)",
        "None (not recommended)",
    ]


SUNSET = BY_NAME["Sunset"].index  # starts red and ends blue, so a seam would show
FIRST, LAST = RGB(181, 0, 0), RGB(0, 0, 207)


@pytest.mark.parametrize(
    ("wrap", "moving", "closed"),
    [
        (Wrap.IF_MOVING, False, False),
        (Wrap.IF_MOVING, True, True),
        (Wrap.ALWAYS, False, True),
        (Wrap.ALWAYS, True, True),
        (Wrap.NEVER, False, False),
        (Wrap.NEVER, True, False),
    ],
)
def test_a_closed_palette_spends_its_last_sixteenth_blending_back(
    wrap: Wrap, moving: bool, closed: bool
) -> None:
    sample = build(SUNSET, wrap=wrap)
    end = [sample(1 - i / 4096, moving=moving) for i in range(257, 0, -1)]

    if closed:
        assert end[1] == LAST
        assert sample(31 / 32, moving=moving) == mix(LAST, FIRST, 0.5)
        assert largest_step([*end, FIRST]) < 10  # the two ends are 207 apart
    else:
        assert largest_step([end[-1], LAST]) <= 1


@pytest.mark.parametrize("wrap", Wrap)
def test_a_moving_palette_repeats(wrap: Wrap) -> None:
    sample = build(SUNSET, wrap=wrap)

    for position in (0.0, 0.25, 0.5, 0.96875):
        assert sample(position + 1, moving=True) == sample(position, moving=True)
        assert sample(position - 3, moving=True) == sample(position, moving=True)


def test_without_blending_only_the_stops_appear_in_equal_shares() -> None:
    party = BY_NAME["Party"]
    shown = [build(party.index, wrap=Wrap.NONE)((i + 0.5) / 1600) for i in range(1600)]

    assert shown[::100] == [color for _, color in stops_of(party)]
    assert all(len(set(shown[i : i + 100])) == 1 for i in range(0, 1600, 100))


# --- palettes computed from the colour selectors --------------------------------------------------


def test_meta_palettes_have_wleds_ids_and_names() -> None:
    names = {palette.index: palette.name for palette in load_palettes() if palette.kind == "meta"}

    assert {meta.value: meta.name for meta in Meta} == {
        0: "DEFAULT",
        1: "RANDOM_CYCLE",
        2: "COLOR_1",
        3: "COLORS_1_AND_2",
        4: "COLOR_GRADIENT",
        5: "COLORS_ONLY",
    }
    assert names == {
        0: "Default",
        1: "* Random Cycle",
        2: "* Color 1",
        3: "* Colors 1&2",
        4: "* Color Gradient",
        5: "* Colors Only",
    }


def sampled(palette: Meta, *positions: float, colors: tuple[RGB, RGB, RGB] = COLORS) -> list[RGB]:
    return [build(palette, colors)(position) for position in positions]


@pytest.mark.parametrize("palette", [Meta.DEFAULT, Meta.COLOR_1])
def test_color_1_is_the_primary_colour_everywhere(palette: Meta) -> None:
    assert set(sampled(palette, 0, 0.3, 0.99, 1)) == {ORANGE}


def test_colors_1_and_2_is_a_third_each_with_a_blend_between() -> None:
    assert sampled(Meta.COLORS_1_AND_2, 0, 0.3, 0.7, 1) == [ORANGE, ORANGE, TEAL, TEAL]
    assert sampled(Meta.COLORS_1_AND_2, 0.5) == [mix(ORANGE, TEAL, 0.5)]


def test_color_gradient_runs_from_the_third_colour_to_the_first() -> None:
    assert sampled(Meta.COLOR_GRADIENT, 0, 0.5, 1) == [PINK, TEAL, ORANGE]


def test_colors_only_gives_each_colour_an_equal_band() -> None:
    assert sampled(Meta.COLORS_ONLY, 0, 0.3, 0.5, 0.7, 1) == [ORANGE, ORANGE, TEAL, PINK, PINK]


def test_colors_only_leaves_out_a_black_third_colour() -> None:
    colors = (ORANGE, TEAL, BLACK)
    positions = (0, 0.45, 0.55, 1)

    assert sampled(Meta.COLORS_ONLY, *positions, colors=colors) == [ORANGE, ORANGE, TEAL, TEAL]
    assert sampled(Meta.COLOR_GRADIENT, 0, colors=colors) == [BLACK]  # but the gradient keeps it


@pytest.mark.parametrize(
    "palette", [Meta.COLOR_1, Meta.COLORS_1_AND_2, Meta.COLOR_GRADIENT, Meta.COLORS_ONLY]
)
def test_meta_palettes_follow_the_colour_selectors(palette: Meta) -> None:
    before = sampled(palette, 0, 0.25, 0.5, 0.75, 1)
    after = sampled(palette, 0, 0.25, 0.5, 0.75, 1, colors=(PINK, ORANGE, TEAL))

    assert all(one != other for one, other in zip(before, after, strict=True))


# --- the stops, for who draws a palette -----------------------------------------------------------


@pytest.mark.parametrize("palette", STORED, ids=lambda palette: palette.name)
def test_the_gradient_of_a_stored_palette_has_its_stops(palette: Palette) -> None:
    assert gradient(palette.index, PINK) == stops_of(palette)


def test_the_gradient_of_a_computed_palette_names_the_colours_of_the_strip() -> None:
    assert gradient(Meta.COLOR_1, PINK) == [(0, 1)]
    assert gradient(Meta.COLORS_1_AND_2, PINK) == [(0, 1), (1 / 3, 1), (2 / 3, 2), (1, 2)]
    assert gradient(Meta.COLOR_GRADIENT, PINK) == [(0, 3), (0.5, 2), (1, 1)]
    three, two = gradient(Meta.COLORS_ONLY, PINK), gradient(Meta.COLORS_ONLY, BLACK)
    assert three is not None
    assert two is not None
    assert [color for _, color in three] == [1, 1, 2, 2, 3, 3]
    assert [color for _, color in two] == [1, 1, 2, 2]


@pytest.mark.parametrize("third", [PINK, BLACK])
@pytest.mark.parametrize("palette", range(Meta.COLOR_1, len(BY_NAME)))
def test_a_palette_can_be_drawn_from_its_gradient(palette: int, third: RGB) -> None:
    colors = (ORANGE, TEAL, third)
    stops = gradient(palette, third)
    assert stops is not None

    drawn = Sampler(
        [(at, color if isinstance(color, RGB) else colors[color - 1]) for at, color in stops],
        Wrap.IF_MOVING,
    )

    places = [i / 32 for i in range(33)]
    assert [*map(drawn, places)] == [*map(build(palette, colors), places)]


def test_what_changes_by_itself_or_with_the_effect_has_no_gradient() -> None:
    assert [gradient(palette, PINK) for palette in (Meta.DEFAULT, Meta.RANDOM_CYCLE)] == [None] * 2


# --- random cycle ---------------------------------------------------------------------------------


def random_cycle(strip_ms: float, seed: int = 1) -> list[RGB]:
    sample = sampler(Meta.RANDOM_CYCLE, COLORS, Random(seed), strip_ms, Wrap.IF_MOVING)
    return [sample(i / 8) for i in range(9)]


def test_random_cycle_changes_every_five_seconds() -> None:
    assert CYCLE_MS == 5000
    settled = [random_cycle(cycle * CYCLE_MS + CYCLE_MS - 1) for cycle in range(6)]

    assert random_cycle(CYCLE_MS - 1000) == settled[0]  # it holds still between changes
    assert len({tuple(colors) for colors in settled}) == 6


def test_random_cycle_changes_without_a_jump() -> None:
    frames = [random_cycle(ms) for ms in range(0, 3 * CYCLE_MS, 10)]

    positions = [list(colors) for colors in zip(*frames, strict=True)]

    # 75 steps of 10 ms take a colour half-way round the colour circle; a jump would be 100 or more.
    assert max(largest_step(colors) for colors in positions) < 40


def test_random_cycle_depends_on_the_seed_only() -> None:
    assert random_cycle(7000) == random_cycle(7000)
    assert random_cycle(7000) != random_cycle(7000, seed=2)


def test_random_cycle_has_no_dull_colours() -> None:
    for cycle in range(100):
        for color in random_cycle(cycle * CYCLE_MS + CYCLE_MS - 1)[::8]:
            hsv = rgb_to_hsv(color)
            assert hsv.saturation > 65
            assert hsv.value > 55


def test_an_unknown_palette_is_refused() -> None:
    with pytest.raises(ValueError, match="73"):
        build(73)
