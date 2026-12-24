"""The effects: rules that hold for all of them, then what makes each one recognisable."""

from dataclasses import fields, replace
from itertools import pairwise
from math import dist
from statistics import mean, median
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fauxled.color import BLACK, RGB, rgb_to_hsv, rgb_to_oklab
from fauxled.effect import Settings, controls, defaults, render
from fauxled.effects import EFFECTS
from fauxled.manifest import load_palettes

BY_NAME = {spec.meta.name: spec for spec in EFFECTS.values()}
PALETTES = {palette.name: palette.index for palette in load_palettes()}

RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)

type Frame = tuple[RGB, ...]


def draw(name: str, ms: float, *, length: int = 8, seed: int = 1, **changes: Any) -> Frame:
    """Draw an effect this long after its start, with WLED's defaults for all other settings."""
    spec = BY_NAME[name]
    settings = replace(Settings(), **defaults(spec.meta) | changes)
    t = ms * spec.pace(settings)
    return render(spec, settings, length=length, t=t, strip_t=ms, seed=seed)


def film(name: str, seconds: float, *, step: int = 100, **changes: Any) -> list[Frame]:
    return [draw(name, ms, **changes) for ms in range(0, round(seconds * 1000), step)]


def level(color: RGB) -> float:
    """Return how light a colour looks, 0-1."""
    return rgb_to_oklab(color).lightness


# --- all effects ----------------------------------------------------------------------------------

# Two values that must look different. The extremes would not do for all: a duty cycle of 0 and no
# palette, for example, hide what the other controls do.
OTHERS: dict[str, Any] = {
    "speed": 200,
    "intensity": 60,
    "custom1": 200,
    "custom2": 220,
    "custom3": 3,
    "check1": True,
    "check2": True,
    "check3": True,
    "color1": GREEN,
    "color2": BLUE,
    "color3": RED,
    "palette": PALETTES["Ocean"],
}


@pytest.mark.parametrize("control", OTHERS)
@pytest.mark.parametrize("name", BY_NAME)
def test_an_effect_listens_to_the_controls_wled_shows_and_to_no_others(
    name: str, control: str
) -> None:
    before = film(name, 30, step=700, palette=0)
    after = film(name, 30, step=700, **{"palette": 0, control: OTHERS[control]})

    assert (before != after) == (control in controls(BY_NAME[name].meta))


SLIDER, CHECK = st.integers(0, 255), st.booleans()
COLOR = st.builds(RGB, SLIDER, SLIDER, SLIDER)
SETTINGS = st.builds(
    Settings,
    speed=SLIDER,
    intensity=SLIDER,
    custom1=SLIDER,
    custom2=SLIDER,
    custom3=st.integers(0, 31),
    check1=CHECK,
    check2=CHECK,
    check3=CHECK,
    palette=st.integers(0, 72),
    color1=COLOR,
    color2=COLOR,
    color3=COLOR,
)


@pytest.mark.parametrize("name", BY_NAME)
@given(settings=SETTINGS, length=st.integers(1, 40), t=st.floats(0, 1e10), seed=st.integers())
def test_every_setting_gives_valid_colours_at_any_length_and_time(
    name: str, settings: Settings, length: int, t: float, seed: int
) -> None:
    frame = render(BY_NAME[name], settings, length=length, t=t, strip_t=t, seed=seed)

    assert len(frame) == length
    assert all(isinstance(color, RGB) for color in frame)
    assert all(type(channel) is int and 0 <= channel <= 255 for color in frame for channel in color)


@pytest.mark.parametrize("name", BY_NAME)
def test_frames_do_not_depend_on_the_frames_before_them(name: str) -> None:
    times = [0, 130, 5000, 77_777, 3_600_000]
    forwards = [draw(name, ms) for ms in times]
    backwards = [draw(name, ms) for ms in reversed(times)]

    assert forwards == backwards[::-1]


@pytest.mark.parametrize("length", [1, 2, 3, 7])
@pytest.mark.parametrize("name", sorted(BY_NAME.keys() - {"Blink", "Fireworks"}))
def test_an_effect_that_is_not_meant_to_flash_never_jumps(name: str, length: int) -> None:
    for intensity in (128, 255):
        frames = film(name, 2.4, step=5, length=length, speed=255, intensity=intensity)
        steps = [
            dist(*map(rgb_to_oklab, pair))
            for pair in zip(sum(frames[:-1], ()), sum(frames[1:], ()), strict=True)
        ]
        assert max(steps) < 0.1


def test_the_seed_decides_what_a_random_effect_does() -> None:
    random = {
        name
        for name in BY_NAME
        if film(name, 10, step=500, seed=1) != film(name, 10, step=500, seed=2)
    }

    assert random == {"Wipe Random", "Color Clouds", "Fireworks"}


def test_the_settings_an_effect_is_given_are_all_of_them() -> None:
    assert {field.name for field in fields(Settings)} == set(OTHERS)


# --- Solid ----------------------------------------------------------------------------------------


def test_solid_is_the_first_colour_everywhere_and_always() -> None:
    assert set(film("Solid", 10, color1=RED)) == {(RED,) * 8}


# --- Blink ----------------------------------------------------------------------------------------


def test_blink_switches_between_the_two_colours_without_fading() -> None:
    frames = film("Blink", 13, color1=RED, color2=BLUE)

    assert set(frames) == {(RED,) * 8, (BLUE,) * 8}
    assert sum(before != after for before, after in pairwise(frames)) == 9  # five cycles of 2.6 s


@pytest.mark.parametrize("duty", [0, 64, 128, 192])
def test_the_duty_cycle_is_the_time_blink_shows_its_first_colour(duty: int) -> None:
    frames = film("Blink", 26, step=26, intensity=duty, color1=RED, color2=BLUE)

    assert frames.count((RED,) * 8) / len(frames) == pytest.approx(duty / 256, abs=0.01)


def test_blink_spreads_a_palette_over_the_strip() -> None:
    frame = draw("Blink", 0, palette=PALETTES["* Colors 1&2"], color1=RED, color2=BLUE)

    assert (frame[0], frame[-1]) == (RED, BLUE)


# --- Breathe --------------------------------------------------------------------------------------


def test_breathe_swells_to_the_first_colour_and_never_quite_loses_it() -> None:
    levels = [level(frame[0]) for frame in film("Breathe", 2.4, step=20, length=1, color1=RED)]
    top = levels.index(max(levels))

    assert max(levels) == pytest.approx(level(RED), abs=0.01)
    assert min(levels) > 0.1 * level(RED)
    assert levels[:top] == sorted(levels[:top])
    assert levels[top:] == sorted(levels[top:], reverse=True)


def test_breathe_rests_before_the_next_breath() -> None:
    levels = [level(frame[0]) for frame in film("Breathe", 24, step=40, length=1, color1=RED)]

    assert levels.count(min(levels)) / len(levels) == pytest.approx(0.2, abs=0.02)


def test_breathe_fades_towards_the_second_colour() -> None:
    dimmest = min(film("Breathe", 2.4, color1=RED, color2=BLUE), key=lambda frame: frame[0].red)

    assert dimmest[0].blue > 200


# --- Wipe, Wipe Random and Sweep ------------------------------------------------------------------


def order(frames: list[Frame], color: RGB) -> list[int]:
    """Return the pixels in the order in which they take on a colour."""
    pixels = range(len(frames[0]))
    return sorted(pixels, key=lambda x: next(i for i, f in enumerate(frames) if f[x] == color))


def test_wipe_switches_the_pixels_one_by_one_from_start_to_end() -> None:
    frames = film("Wipe", 18, step=50, intensity=0, color1=RED, color2=BLUE)
    there, back = frames[:180], frames[180:]

    assert there[0] == (BLUE,) * 8
    assert back[0] == (RED,) * 8
    assert order(there, RED) == order(back, BLUE) == [0, 1, 2, 3, 4, 5, 6, 7]


def test_wipe_moves_at_an_even_pace() -> None:
    frames = film("Wipe", 18, step=50, intensity=0, color1=RED, color2=BLUE)
    changes = [i for i, (before, after) in enumerate(pairwise(frames)) if before != after]
    gaps = [after - before for before, after in pairwise(changes)]

    assert len(changes) == 16  # eight pixels there and eight back
    assert max(gaps) - min(gaps) <= 1


@pytest.mark.parametrize(("intensity", "width"), [(0, 0), (128, 1), (255, 2)])
def test_the_intensity_of_wipe_softens_its_edge(intensity: int, width: int) -> None:
    frames = film("Wipe", 9, step=50, intensity=intensity, color1=RED, color2=BLUE)
    between = [sum(color not in (RED, BLUE) for color in frame) for frame in frames]

    assert max(between) == width


def test_wipe_random_brings_a_new_colour_with_every_pass() -> None:
    frames = film("Wipe Random", 90, step=9000)  # the start of ten passes

    assert all(len(set(frame)) == 1 for frame in frames)
    for before, after in pairwise(frame[0] for frame in frames):
        turn = abs(rgb_to_hsv(before).hue - rgb_to_hsv(after).hue)
        assert min(turn, 360 - turn) > 30


def test_wipe_random_gets_to_see_the_whole_palette() -> None:
    colors = [rgb_to_oklab(frame[0]) for frame in film("Wipe Random", 900, step=9000)]

    for sample in draw("Rainbow", 0):  # the same palette at eight even steps
        assert min(dist(rgb_to_oklab(sample), color) for color in colors) < 0.06


def test_wipe_random_wipes_the_new_colour_over_the_old_one() -> None:
    frames = film("Wipe Random", 9.1, step=50)

    assert order(frames, frames[-1][-1]) == [0, 1, 2, 3, 4, 5, 6, 7]


@pytest.mark.parametrize("name", ["Wipe", "Sweep", "Wipe Random"])
def test_a_soft_edge_between_two_colours_is_never_white(name: str) -> None:
    # Straight through the middle, the way from yellow to blue is grey, which a bulb shows as white.
    frames = film(name, 18, step=20, color1=RGB(255, 255, 0), color2=BLUE)

    assert min(rgb_to_hsv(color).saturation for frame in frames for color in frame) > 90


def test_sweep_goes_back_the_way_it_came() -> None:
    frames = film("Sweep", 18, step=50, intensity=0, color1=RED, color2=BLUE)

    assert order(frames[:180], RED) == [0, 1, 2, 3, 4, 5, 6, 7]
    assert order(frames[180:], BLUE) == [7, 6, 5, 4, 3, 2, 1, 0]


# --- Rainbow --------------------------------------------------------------------------------------


def hues(frame: Frame) -> list[float]:
    return [rgb_to_hsv(color).hue for color in frame]


def test_rainbow_shows_every_hue_once_along_the_strip() -> None:
    frame = hues(draw("Rainbow", 0, length=100))
    turns = [(after - before) % 360 for before, after in pairwise([*frame, frame[0]])]

    assert sum(turn if turn < 180 else turn - 360 for turn in turns) == pytest.approx(360)


def test_rainbow_moves() -> None:
    first = draw("Rainbow", 0)

    assert draw("Rainbow", 1800 / 8) == (*first[1:], first[0])
    assert draw("Rainbow", 1800) == first


def test_a_larger_size_repeats_the_rainbow() -> None:
    frame = draw("Rainbow", 0, intensity=192)

    assert frame[:4] == frame[4:]
    assert len(set(frame)) == 4


# --- Rainbow Runner -------------------------------------------------------------------------------


def test_rainbow_runner_runs_a_block_over_the_first_colour() -> None:
    background = RGB(40, 40, 40)
    laps = film("Rainbow Runner", 1.8, step=18, length=100, color1=background)
    blocks = [[x for x, color in enumerate(frame) if color != background] for frame in laps]
    middles = [sum(block) / len(block) for block in blocks if block[-1] - block[0] < 50]

    assert all(26 <= len(block) <= 27 for block in blocks)
    assert max(middles) - min(middles) > 70
    assert sum(after < before for before, after in pairwise(middles)) <= 1  # only where it wraps


def test_rainbow_runner_goes_through_the_rainbow_in_one_colour_at_a_time() -> None:
    frames = film("Rainbow Runner", 1.45, step=50, length=100)
    blocks = [{color for color in frame if color != RGB(255, 160, 0)} for frame in frames]

    assert all(len(block) <= 3 for block in blocks)  # the block and its two soft edges
    assert len(set.union(*blocks)) > 25


def test_the_size_of_rainbow_runner_is_that_of_its_block() -> None:
    def width(intensity: int) -> int:
        frame = draw("Rainbow Runner", 900, length=100, intensity=intensity, color1=BLACK)
        return sum(color != BLACK for color in frame)

    assert width(0) <= 2 < width(100) < width(255)


# --- Color Clouds ---------------------------------------------------------------------------------


def dark(frames: list[Frame]) -> float:
    """Return which part of all pixels is black."""
    colors = [color for frame in frames for color in frame]
    return colors.count(BLACK) / len(colors)


def test_color_clouds_drift_slowly_with_dark_sky_between_them() -> None:
    frames = film("Color Clouds", 120)
    steps = [
        abs(level(a) - level(b)) for f, g in pairwise(frames) for a, b in zip(f, g, strict=True)
    ]

    assert 0.1 < dark(frames) < 0.5
    assert max(steps) < 0.35
    assert sum(steps) / len(steps) < 0.03


def test_the_distance_of_color_clouds_is_the_sky_between_them() -> None:
    shares = [
        dark(film("Color Clouds", 300, step=1000, custom3=distance)) for distance in (0, 8, 16, 31)
    ]

    assert shares == sorted(shares)
    assert shares[0] < 0.05
    assert shares[-1] > 0.8


def test_the_clouds_of_color_clouds_are_how_many_fit_on_the_strip() -> None:
    def turns(clouds: int) -> int:
        """Count how often the strip goes from lighter to darker or back."""
        count = 0
        for frame in film("Color Clouds", 60, step=1000, length=40, custom1=clouds, custom3=0):
            steps = [level(after) - level(before) for before, after in pairwise(frame)]
            count += sum(one * other < 0 for one, other in pairwise(steps))
        return count

    assert turns(0) == 0
    assert turns(20) < turns(60) < turns(180)


def test_the_colours_of_color_clouds_are_how_much_they_differ() -> None:
    def variety(colors: int) -> float:
        """Return how many different colours a frame has, on average."""
        frames = film("Color Clouds", 60, step=1000, length=20, custom2=colors, check3=True)
        return mean(len({round(hue / 15) for hue in hues(frame)}) for frame in frames)

    assert variety(0) < 2 < variety(64) < variety(255)


def test_cozy_color_clouds_never_go_dark() -> None:
    assert dark(film("Color Clouds", 300, step=1000, check3=True)) == 0


# --- Fireworks ------------------------------------------------------------------------------------


def lit(frame: Frame) -> list[int]:
    return [x for x, color in enumerate(frame) if color != BLACK]


def test_fireworks_light_up_at_once_and_fade_away() -> None:
    frames = film("Fireworks", 60, step=20, length=1)
    levels = [level(frame[0]) for frame in frames]
    rises = [after - before for before, after in pairwise(levels) if after > before]
    falls = [before - after for before, after in pairwise(levels) if after < before]

    assert 3 <= len(rises) <= 15  # a fixture has about one spark every eight seconds
    assert min(rises) > 0.3
    assert max(falls) < 0.07  # the step from the darkest colour that 8 bits can hold to black


def test_fireworks_glow_on_the_pixels_beside_them() -> None:
    frames = film("Fireworks", 60, length=30, intensity=0)
    alone = [
        frames[i + 3][x - 2 : x + 3]
        for i, (before, after) in enumerate(pairwise(frames[:-3]), 1)
        for x in range(2, 28)
        if set(before[x - 2 : x + 3]) == {BLACK} and level(after[x]) > 0.4
    ]
    far, left, spark, right, away = (
        median(map(level, column)) for column in zip(*alone, strict=True)
    )

    assert len(alone) > 5
    assert 0.2 * spark < left < 0.6 * spark
    assert 0.2 * spark < right < 0.6 * spark
    assert far == away == 0


def test_fireworks_reach_every_pixel_in_many_colours() -> None:
    frames = film("Fireworks", 120, step=500)
    colors = {round(rgb_to_hsv(color).hue / 30) for frame in frames for color in frame}

    assert {x for frame in frames for x in lit(frame)} == set(range(8))
    assert len(colors) > 8


def test_the_frequency_of_fireworks_adds_sparks_and_keeps_those_there_are() -> None:
    few, more, most = (film("Fireworks", 60, step=300, intensity=value) for value in (0, 128, 255))

    assert sum(map(len, map(lit, few))) < sum(map(len, map(lit, more)))
    assert sum(map(len, map(lit, more))) < sum(map(len, map(lit, most)))
    assert all(set(lit(a)) <= set(lit(b)) for a, b in zip(few, more, strict=True))


def test_fireworks_light_up_over_the_second_colour() -> None:
    frames = film("Fireworks", 20, color2=BLUE, intensity=0)

    assert sum(frame.count(BLUE) for frame in frames) > len(frames)
