"""Palettes give WLED's colours at WLED's positions, and leave room for the way back."""

import pytest

from fauxled.color import BLACK, RGB, rgb_to_hsv
from fauxled.manifest import Palette, load_palettes
from fauxled.palette import Colors, Meta, Stops, gradient, stops_of
from fauxled.rng import Random

ORANGE, TEAL, PINK = RGB(255, 160, 0), RGB(0, 120, 140), RGB(255, 60, 120)
COLORS = (ORANGE, TEAL, PINK)
STORED = [palette for palette in load_palettes() if palette.kind == "gradient"]
BY_NAME = {palette.name: palette for palette in load_palettes()}


def build(
    palette: int,
    colors: Colors = COLORS,
    *,
    cycle: int = 0,
    seed: int = 1,
    closed: bool = False,
) -> Stops:
    return stops_of(palette, colors, Random(seed), cycle, closed=closed)


def in_manifest(palette: Palette) -> Stops:
    assert palette.stops is not None
    last = len(palette.stops) - 1
    return [
        (i / last if stop.position is None else stop.position / 255, RGB(*stop.rgb))
        for i, stop in enumerate(palette.stops)
    ]


# --- stored palettes ------------------------------------------------------------------------------


@pytest.mark.parametrize("palette", STORED, ids=lambda palette: palette.name)
def test_a_stored_palette_has_every_colour_at_its_own_position(palette: Palette) -> None:
    stops = build(palette.index)

    assert stops == in_manifest(palette)
    assert (stops[0][0], stops[-1][0]) == (0, 1)


def test_two_stops_at_one_position_make_a_hard_edge() -> None:
    edge = [color for position, color in build(BY_NAME["Beach"].index) if position == 28 / 255]

    assert edge == [RGB(0xC0, 0xC3, 0x7C), RGB(0xB0, 0xFF, 0xE7)]


def test_sixteen_colour_palettes_are_spread_evenly() -> None:
    assert [position for position, _ in build(BY_NAME["Party"].index)] == [
        i / 15 for i in range(16)
    ]


@pytest.mark.parametrize("palette", [*Meta, *(palette.index for palette in STORED)])
def test_a_closed_palette_has_its_last_sixteenth_for_the_way_back(palette: int) -> None:
    assert build(palette, closed=True) == [
        (position * 15 / 16, color) for position, color in build(palette)
    ]


def test_an_unknown_palette_is_refused() -> None:
    with pytest.raises(ValueError, match="the last one is 73"):
        build(74)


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


@pytest.mark.parametrize("palette", [Meta.DEFAULT, Meta.COLOR_1])
def test_color_1_is_the_primary_colour_everywhere(palette: Meta) -> None:
    assert build(palette) == [(0, ORANGE)]


def test_colors_1_and_2_is_a_third_each_with_a_blend_between() -> None:
    assert build(Meta.COLORS_1_AND_2) == [(0, ORANGE), (1 / 3, ORANGE), (2 / 3, TEAL), (1, TEAL)]


def test_color_gradient_runs_from_the_third_colour_to_the_first() -> None:
    assert build(Meta.COLOR_GRADIENT) == [(0, PINK), (0.5, TEAL), (1, ORANGE)]


def test_colors_only_gives_each_colour_an_equal_band() -> None:
    stops = build(Meta.COLORS_ONLY)

    assert [color for _, color in stops] == [ORANGE, ORANGE, TEAL, TEAL, PINK, PINK]
    # Between two bands, a sixteenth of the palette blends them.
    third, blend = 1 / 3, 1 / 32
    borders = [third - blend, third + blend, 2 * third - blend, 2 * third + blend]
    assert [position for position, _ in stops] == pytest.approx([0, *borders, 1])


def test_colors_only_leaves_out_a_black_third_colour() -> None:
    colors = (ORANGE, TEAL, BLACK)

    assert [color for _, color in build(Meta.COLORS_ONLY, colors)] == [ORANGE] * 2 + [TEAL] * 2
    assert build(Meta.COLOR_GRADIENT, colors)[0] == (0, BLACK)  # but the gradient keeps it


# --- the stops, for who draws a palette -----------------------------------------------------------


@pytest.mark.parametrize("palette", STORED, ids=lambda palette: palette.name)
def test_the_gradient_of_a_stored_palette_has_its_stops(palette: Palette) -> None:
    assert gradient(palette.index, PINK) == in_manifest(palette)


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

    drawn = [(at, color if isinstance(color, RGB) else colors[color - 1]) for at, color in stops]

    assert drawn == build(palette, colors)


def test_what_changes_by_itself_or_with_the_effect_has_no_gradient() -> None:
    assert [gradient(palette, PINK) for palette in (Meta.DEFAULT, Meta.RANDOM_CYCLE)] == [None] * 2


# --- random cycle ---------------------------------------------------------------------------------


def test_random_cycle_has_other_colours_in_every_cycle() -> None:
    cycles = [build(Meta.RANDOM_CYCLE, cycle=cycle) for cycle in range(6)]

    assert len({tuple(color for _, color in stops) for stops in cycles}) == 6
    assert {tuple(position for position, _ in stops) for stops in cycles} == {(0, 1 / 3, 2 / 3, 1)}


def test_random_cycle_depends_on_the_seed_only() -> None:
    assert build(Meta.RANDOM_CYCLE, cycle=7) == build(Meta.RANDOM_CYCLE, (BLACK,) * 3, cycle=7)
    assert build(Meta.RANDOM_CYCLE, cycle=7) != build(Meta.RANDOM_CYCLE, cycle=7, seed=2)


def test_random_cycle_has_no_dull_colours() -> None:
    for cycle in range(100):
        for _, color in build(Meta.RANDOM_CYCLE, cycle=cycle):
            hsv = rgb_to_hsv(color)
            assert hsv.saturation > 65
            assert hsv.value > 55
