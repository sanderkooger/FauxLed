"""The ring: a palette as a few colours that are equally far apart (docs/adr/0025)."""

from itertools import pairwise

import pytest
from courses import PALETTES, course, named

from fauxled.color import BLACK, RGB, WHITE, apart, rgb_to_hsv
from fauxled.palette import Meta, stops_of
from fauxled.ring import Stop, along, different, lighted, ring
from fauxled.rng import Random

RED, YELLOW, GREEN = RGB(255, 0, 0), RGB(255, 255, 0), RGB(0, 255, 0)
CYAN, BLUE, MAGENTA = RGB(0, 255, 255), RGB(0, 0, 255), RGB(255, 0, 255)
RAINBOW = [RED, YELLOW, GREEN, CYAN, BLUE, MAGENTA]
RUNNER_WAVE = named("RUNNER_WAVE")
THREE = {"color1": RED, "color2": GREEN, "color3": BLUE}


def colors(palette: int, **look: RGB | int) -> list[RGB]:
    """Return the ring that Runner Wave makes of a palette."""
    on = course(RUNNER_WAVE, palette=palette, **look)
    return [on.color(number) for number in range(RUNNER_WAVE.ring)]


# --- the ring of an effect ------------------------------------------------------------------------


def test_christmas_is_red_and_green_in_turns() -> None:
    # Six stops for the six colours of a ring. With any other number of them, some of the colours
    # would be from between the two, and that is yellow.
    assert colors(PALETTES["Christmas"]) == [RED, GREEN] * 3


@pytest.mark.parametrize("palette", ["Default", "Rainbow", "Rainbow Bands", "* Colors Only"])
def test_a_rainbow_is_six_colours_sixty_degrees_apart(palette: str) -> None:
    # They are red, yellow, green, cyan, blue and magenta, which were seen to be smooth on real
    # bulbs. No palette has all six: WLED's Rainbow has three between red and yellow, and no cyan.
    found = colors(PALETTES[palette], **THREE)

    assert found == RAINBOW
    assert [round(rgb_to_hsv(color).hue) for color in found] == [0, 60, 120, 180, 240, 300]
    assert {round(apart(one, other)) for one, other in pairwise([*found, found[0]])} == {60}


@pytest.mark.parametrize("palette", PALETTES)
def test_the_ring_of_any_palette_is_at_full_value_and_has_no_end(palette: str) -> None:
    on = course(RUNNER_WAVE, palette=PALETTES[palette], seed=2, **THREE)
    first, second = ([on.color(number + begin) for number in range(6)] for begin in (0, 6))

    # What a palette says about brightness is left out, because a wave of colours has none.
    assert {max(color) for color in first} == {255}
    if palette == "* Random Cycle":
        assert second != first  # each round has another one
    else:
        assert second == first


@pytest.mark.parametrize("palette", [name for name in PALETTES if name[0] != "*"])
def test_the_colours_of_a_ring_are_equally_far_apart(palette: str) -> None:
    known = stops_of(PALETTES[palette], (RED, GREEN, BLUE), Random(0), 0, closed=True)
    stops = lighted(known, closed=True)
    whole = ring(stops, 120, closed=True)

    # The way from one colour to the next one can have bends, so it is measured in small steps.
    steps = [apart(one, other) for one, other in pairwise([*whole, whole[0]])]
    ways = [sum(steps[begin : begin + 20]) for begin in range(0, 120, 20)]

    assert ring(stops, 6, closed=True) == whole[::20]
    # It is exact for full colours. A way through pale ones is measured from stop to stop, and that
    # can be some degrees less than its bends are long.
    assert ways == pytest.approx([sum(ways) / 6] * 6, abs=15)


def test_the_places_of_the_colours_in_a_palette_do_not_count() -> None:
    crowded = [Stop(0, RED, 1), Stop(0.05, YELLOW, 1), Stop(0.1, GREEN, 1), Stop(0.9, BLUE, 1)]

    assert ring(tuple(crowded), 6, closed=True) == tuple(RAINBOW)
    assert ring(tuple(crowded), 3, closed=True) == (RED, GREEN, BLUE)
    assert ring(tuple(crowded), 12, closed=True)[::2] == tuple(RAINBOW)


def test_a_palette_that_is_not_closed_goes_back_the_way_it_came() -> None:
    way = (Stop(0, RED, 1), Stop(1, YELLOW, 1))

    there = ring(way, 4, closed=False)

    assert there == (RED, RGB(255, 128, 0), YELLOW, RGB(255, 128, 0))


def test_white_is_in_the_middle_of_all_colours() -> None:
    pale, *others = ring((Stop(0, WHITE, 1), Stop(0.5, RED, 1)), 4, closed=True)

    assert (pale, others[1]) == (WHITE, RED)
    # On its way there and back, the red only gets paler.
    assert others[0] == others[2] == RGB(255, 128, 128)


def test_a_palette_of_one_colour_makes_a_ring_that_never_changes() -> None:
    assert colors(Meta.COLOR_1, color1=RGB(40, 80, 0)) == [RGB(128, 255, 0)] * 6
    assert colors(Meta.COLOR_1, color1=BLACK) == [WHITE] * 6


def test_colours_that_nobody_can_tell_apart_count_as_one() -> None:
    red, pale = RGB(255, 3, 0), RGB(255, 253, 253)  # less than a degree from red and from white

    assert different((RED, GREEN, red, RED, WHITE, pale, GREEN)) == (RED, GREEN, WHITE)
    assert different((RED, RGB(255, 6, 0))) == (RED, RGB(255, 6, 0))
    assert different(()) == ()


# --- colours and their light ----------------------------------------------------------------------


def test_the_light_of_a_palette_is_told_apart_from_its_colours() -> None:
    palette = [(0.0, BLACK), (0.4, RGB(128, 0, 0)), (0.5, RGB(0, 0, 255)), (1.0, BLACK)]

    # Black has no colour. So it is a red or a blue that has no light, and not a grey.
    assert lighted(palette, closed=False) == (
        Stop(0.0, RED, 0),
        Stop(0.4, RED, 128 / 255),
        Stop(0.5, BLUE, 1),
        Stop(1.0, BLUE, 0),
    )
    # In a palette that goes round, the beginning is next to the end.
    around = [(0.1, BLACK), (0.5, RED), (0.95, BLUE)]
    assert [stop.color for stop in lighted(around, closed=True)] == [BLUE, RED, BLUE]
    assert [stop.color for stop in lighted(around, closed=False)] == [RED, RED, BLUE]
    assert lighted([(0.0, BLACK)], closed=True) == (Stop(0.0, WHITE, 0),)


def test_along_a_palette_there_is_a_colour_and_a_light_everywhere() -> None:
    stops = lighted([(0.2, RGB(100, 0, 0)), (0.8, RGB(0, 0, 200))], closed=False)

    assert along(stops, 0.2) == (0.2, RED, 100 / 255)
    assert along(stops, 0.1).color == RED  # before the first one, and
    assert along(stops, 0.9)[1:] == (BLUE, 200 / 255)  # after the last one, nothing changes
    middle = along(stops, 0.5)
    assert max(middle.color) == 255
    assert middle.color not in (RED, BLUE)
    assert 0.2 < middle.light < 0.8
