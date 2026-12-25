"""The effects: rules that hold for all of them, then what makes each one recognisable."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import fields, replace
from functools import cache
from itertools import groupby, pairwise
from math import dist
from statistics import correlation, mean, median
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fauxled.color import (
    BLACK,
    HS,
    RGB,
    WHITE,
    hs_to_rgb,
    rgb_to_hsv,
    rgb_to_linear,
    rgb_to_oklab,
)
from fauxled.effect import Settings, controls, defaults, render, scale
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


def course(frames: list[Frame]) -> list[float]:
    """Return how light the first pixel is in each frame."""
    return [level(frame[0]) for frame in frames]


def lit(frame: Frame) -> list[int]:
    return [x for x, color in enumerate(frame) if color != BLACK]


def shifted(frame: Frame, by: int) -> Frame:
    """Return the frame moved towards the end of the strip; what leaves it comes in again."""
    return frame[-by:] + frame[:-by]


# --- all effects ----------------------------------------------------------------------------------

# Two values that must look different. The extremes would not do for all: a duty cycle of 0, no
# palette, or a background as black as WLED's default hide what other controls do.
PLAIN: dict[str, Any] = {"palette": 0, "color2": RGB(60, 0, 60), "color3": RGB(0, 60, 0)}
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


# Controls that only matter together with another one.
TOGETHER: dict[tuple[str, str], dict[str, Any]] = {
    ("Dissolve", "check2"): {"speed": 255, "intensity": 0},  # a pass that takes too long
    ("Dissolve Rnd", "check2"): {"speed": 255, "intensity": 0},  # where it would matter as well
    ("Scanner", "check2"): {"custom1": 200},  # the wait that it repeats at the other end
    ("Scanner", "color3"): {"check1": True},  # the second dot
    ("Scanner Dual", "check2"): {"custom1": 200},
}
# WLED offers these, but nothing shows what they would change. See docs/provenance.md.
IDLE = {("Scan", "color3"), ("Scanner Dual", "check1")}


@pytest.mark.parametrize("control", OTHERS)
@pytest.mark.parametrize("name", BY_NAME)
def test_an_effect_listens_to_the_controls_wled_shows_and_to_no_others(
    name: str, control: str
) -> None:
    needed = TOGETHER.get((name, control), {})
    after = film(name, 30, step=300, **PLAIN | needed | {control: OTHERS[control]})
    listens = control in controls(BY_NAME[name].meta) and (name, control) not in IDLE

    assert (after != plain_film(name, *needed.items())) == listens


@cache
def plain_film(name: str, *needed: tuple[str, Any]) -> list[Frame]:
    return film(name, 30, step=300, **PLAIN | dict(needed))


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


# In these effects light comes or goes at once, because that is what they are about.
SUDDEN = {
    *("Blink", "Strobe", "Strobe Rainbow", "Strobe Mega", "Lightning"),
    *("Heartbeat", "Fireworks", "Sparkle", "Sparkle Dark", "Sparkle+", "Twinkle"),
    *("Dynamic", "Dissolve", "Dissolve Rnd", "Chase Flash", "Chase Flash Rnd", "Traffic Light"),
}


def steep(times: Sequence[float], name: str, **changes: Any) -> list[float]:
    """Return the moments from which a light changes by a tenth or more until the next one."""
    frames = [[rgb_to_oklab(color) for color in draw(name, ms, **changes)] for ms in times]
    return [
        ms
        for ms, (before, after) in zip(times, pairwise(frames), strict=False)
        if max(map(dist, before, after)) >= 0.1
    ]


def jumps(name: str, **changes: Any) -> list[float]:
    """Return the moments at which a light changes at once, in the first 2.4 s at full speed."""
    look = {"speed": 255, **changes}
    starts = steep(range(0, 2400, 5), name, **look)
    # A light that is only fast changes in small steps when one looks closer.
    return [
        ms for start in starts for ms in steep([start + i / 4 for i in range(21)], name, **look)
    ]


@pytest.mark.parametrize("length", [1, 2, 3, 7])
@pytest.mark.parametrize("name", sorted(BY_NAME.keys() - SUDDEN))
def test_an_effect_that_is_not_meant_to_be_sudden_never_jumps(name: str, length: int) -> None:
    # The third is for pixels on which three colours meet.
    for changes in ({"intensity": 128}, {"intensity": 255}, {"color2": BLUE, "color3": GREEN}):
        assert not jumps(name, length=length, **changes)


# In these effects the colours of a palette move or come by chance. Solid shows no palette, and the
# lamps of Traffic Light have colours of their own.
ROAMING = {
    *("Rainbow", "Theater Rainbow", "Strobe Rainbow", "Chase Rainbow", "Rainbow Runner"),
    *("Colorloop", "Random Colors", "Wipe Random", "Sweep Random", "Chase Random"),
    *("Chase Flash Rnd", "Dynamic", "Dissolve Rnd", "Color Clouds", "Fireworks", "Juggle"),
    *("Twinklefox", "Solid", "Traffic Light"),
}


@pytest.mark.parametrize("name", sorted(BY_NAME.keys() - ROAMING))
def test_a_palette_lies_along_the_strip(name: str) -> None:
    look: dict[str, Any] = {"palette": PALETTES["Rainbow"], "color1": BLACK}
    places = hues(draw("Blink", 0, **look))
    bright = set()
    for frame in film(name, 60, step=70, **look):
        for x, (color, hue) in enumerate(zip(frame, hues(frame), strict=True)):
            if max(color) > 100:
                bright.add(x)
                assert abs((hue - places[x] + 180) % 360 - 180) < 5

    assert bright == set(range(8))


@pytest.mark.parametrize("name", ["Chase Rainbow", "Rainbow Runner", "Theater Rainbow"])
def test_a_colour_of_the_rainbow_may_pass_the_opposite_of_any_other_one(name: str) -> None:
    colors = [hs_to_rgb(HS(hue, 100)) for hue in range(0, 361, 2)]
    for ms in range(0, 1500, 125):
        frames = [draw(name, ms, color1=color, color2=color) for color in colors]
        for before, after in pairwise(frames):
            assert max(map(dist, map(rgb_to_oklab, before), map(rgb_to_oklab, after))) < 0.1


@pytest.mark.parametrize(
    ("name", "changes"),
    [
        ("Theater", {"intensity": 0, "length": 9}),
        ("Theater Rainbow", {"intensity": 0, "length": 9, "palette": PALETTES["* Color 1"]}),
        ("Chase", {"intensity": 0}),
        ("Chase", {"length": 5}),
        ("Chase Rainbow", {"palette": PALETTES["* Color 1"], "color1": BLACK, "color2": WHITE}),
        ("Chase 2", {"intensity": 0}),
        ("Chase 2", {"intensity": 16}),
        ("Gradient", {}),
        ("Gradient", {"length": 5}),
        ("Loading", {}),
        ("Loading", {"intensity": 128, "length": 5}),
        ("Scan", {"intensity": 0}),
        ("Scan", {"length": 5}),
        ("Android", {"intensity": 0}),
        ("Chase Random", {"palette": PALETTES["* Color 1"], "color1": BLACK, "color3": WHITE}),
        ("Chase 3", {"intensity": 0, "length": 9}),
    ],
)
def test_what_moves_along_the_strip_does_not_flicker(name: str, changes: dict[str, Any]) -> None:
    frames = film(name, 10, **{"color1": WHITE} | changes)
    light = [sum(map(luminance, frame)) for frame in frames]

    assert min(light) > 0.8 * max(light)


def luminance(color: RGB) -> float:
    red, green, blue = rgb_to_linear(color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def flashes(light: list[float]) -> list[int]:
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


@pytest.mark.parametrize("changes", [{}, {"intensity": 0}, {"intensity": 255}], ids=str)
@pytest.mark.parametrize("name", BY_NAME)
def test_only_more_speed_makes_an_effect_pass_three_flashes_a_second(
    name: str, changes: dict[str, int]
) -> None:
    light = [[*map(luminance, f)] for f in film(name, 30, step=50, color1=WHITE, **changes)]
    strip = [mean(frame) for frame in light]

    for one in [strip, *map(list, zip(*light, strict=True))]:  # as a whole, and each pixel
        ends = flashes(one)
        assert all(fourth - first >= 20 for first, fourth in zip(ends, ends[3:], strict=False))


def test_the_seed_decides_what_a_random_effect_does() -> None:
    random = {
        name
        for name in BY_NAME
        if film(name, 30, step=300, seed=1) != film(name, 30, step=300, seed=2)
    }

    assert random == {
        *("Wipe Random", "Sweep Random", "Random Colors", "Dynamic", "Dissolve", "Dissolve Rnd"),
        *("Sparkle", "Sparkle Dark", "Sparkle+", "Twinkle", "Twinklefox", "Fireworks"),
        *("Chase Random", "Chase Flash Rnd", "Color Clouds", "Lightning"),
    }


@pytest.mark.parametrize(
    "name",
    ["Strobe Mega", "Sparkle", "Chase", "Gradient", "Loading", "Android", "Chase 3"],
)
def test_a_palette_takes_the_place_of_the_second_colour(name: str) -> None:
    colors = {"color1": RED, "color2": BLUE, "color3": RED}
    without, with_ = (film(name, 6, palette=palette, **colors) for palette in (0, 2))

    assert BLUE in {color for frame in without for color in frame}
    assert set(with_) == {(RED,) * 8}  # palette 2 is "* Color 1"


@pytest.mark.parametrize("name", ["Tri Wipe", "Tri Fade"])
def test_a_palette_takes_the_place_of_the_third_colour(name: str) -> None:
    colors = {"color1": RED, "color2": RED, "color3": BLUE}
    without, with_ = (film(name, 30, palette=palette, **colors) for palette in (0, 2))

    assert BLUE in {color for frame in without for color in frame}
    assert set(with_) == {(RED,) * 8}


@pytest.mark.parametrize(
    ("name", "background"),
    [
        *(("Sparkle", "color2"), ("Sparkle Dark", "color1"), ("Sparkle+", "color1")),
        *(("Scan", "color2"), ("Scan Dual", "color2"), ("Lightning", "color2")),
    ],
)
def test_overlay_leaves_the_background_unlit(name: str, background: str) -> None:
    painted, overlaid = (film(name, 30, **{background: BLUE}, check2=on) for on in (False, True))
    pairs = zip(sum(painted, ()), sum(overlaid, ()), strict=True)

    assert {over for color, over in pairs if color == BLUE} == {BLACK}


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


# --- the wipes and the sweeps ---------------------------------------------------------------------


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


def differ(colors: Sequence[RGB]) -> bool:
    """Return whether each colour has clearly another hue than the one before."""
    turns = [abs(a - b) for a, b in pairwise(rgb_to_hsv(color).hue for color in colors)]
    return all(30 < turn < 330 for turn in turns)


@pytest.mark.parametrize(
    ("name", "ms"), [("Wipe Random", 9000), ("Sweep Random", 9000), ("Random Colors", 6700)]
)
def test_a_random_effect_brings_a_new_colour_with_every_pass(name: str, ms: int) -> None:
    frames = [draw(name, ms * number) for number in range(10)]

    assert all(len(set(frame)) == 1 for frame in frames)
    assert differ([frame[0] for frame in frames])


def test_wipe_random_gets_to_see_the_whole_palette() -> None:
    colors = [rgb_to_oklab(frame[0]) for frame in film("Wipe Random", 900, step=9000)]

    for sample in draw("Rainbow", 0):  # the same palette at eight even steps
        assert min(dist(rgb_to_oklab(sample), color) for color in colors) < 0.06


def test_wipe_random_wipes_the_new_colour_over_the_old_one() -> None:
    frames = film("Wipe Random", 9.1, step=50)

    assert order(frames, frames[-1][-1]) == [0, 1, 2, 3, 4, 5, 6, 7]


@pytest.mark.parametrize(
    "name",
    [
        *("Wipe", "Sweep", "Wipe Random", "Fade", "Running", "Saw"),
        *("Gradient", "Loading", "Theater", "Chase 2"),
        *("Random Colors", "Sweep Random", "Chase Random", "Scan", "Scanner", "Android"),
        *("Chase 3", "Tri Wipe", "Tri Fade"),
    ],
)
def test_a_soft_edge_between_two_colours_is_never_white(name: str) -> None:
    # Straight through the middle, the way from yellow to blue is grey, which a bulb shows as white.
    frames = film(name, 18, step=20, color1=RGB(255, 255, 0), color2=BLUE, color3=RED)

    assert min(rgb_to_hsv(color).saturation for frame in frames for color in frame) > 90


@pytest.mark.parametrize("length", [1, 2, 3, 8])
@pytest.mark.parametrize("name", ["Scan Dual", "Scanner Dual", "Running Dual"])
def test_two_lights_that_meet_over_a_dark_background_never_get_white(
    name: str, length: int
) -> None:
    frames = film(name, 20, step=50, length=length, color1=RGB(255, 255, 0), color3=BLUE)
    bright = [color for frame in frames for color in frame if max(color) > 60]

    assert min(rgb_to_hsv(color).saturation for color in bright) > 90


def test_sweep_goes_back_the_way_it_came() -> None:
    frames = film("Sweep", 18, step=50, intensity=0, color1=RED, color2=BLUE)

    assert order(frames[:180], RED) == [0, 1, 2, 3, 4, 5, 6, 7]
    assert order(frames[180:], BLUE) == [7, 6, 5, 4, 3, 2, 1, 0]


def test_sweep_random_wipes_a_new_colour_on_in_both_directions() -> None:
    frames = film("Sweep Random", 27.1, step=50)
    there, back, again = (order(frames[i : i + 181], frames[i + 180][0]) for i in (0, 180, 360))

    assert there == again == [0, 1, 2, 3, 4, 5, 6, 7]
    assert back == [7, 6, 5, 4, 3, 2, 1, 0]


def test_tri_wipe_wipes_three_colours_over_each_other() -> None:
    frames = film("Tri Wipe", 27.1, step=50, color1=RED, color2=GREEN, color3=BLUE)

    for start, old, new in ((0, BLUE, RED), (180, RED, GREEN), (360, GREEN, BLUE)):
        assert frames[start] == (old,) * 8
        assert order(frames[start : start + 181], new) == [0, 1, 2, 3, 4, 5, 6, 7]


# --- Rainbow and Colorloop ------------------------------------------------------------------------


def hues(frame: Frame) -> list[float]:
    return [rgb_to_hsv(color).hue for color in frame]


def turned(frame: Frame) -> float:
    """Return by how many degrees the hue turns from one colour to the next, in the end."""
    turns = [(after - before) % 360 for before, after in pairwise(hues(frame))]
    return sum(turn if turn < 180 else turn - 360 for turn in turns)


def test_rainbow_shows_every_hue_once_along_the_strip() -> None:
    frame = draw("Rainbow", 0, length=100)

    assert turned((*frame, frame[0])) == pytest.approx(360)


def test_rainbow_moves() -> None:
    first = draw("Rainbow", 0)

    assert draw("Rainbow", 1800 / 8) == (*first[1:], first[0])
    assert draw("Rainbow", 1800) == first


def test_a_larger_size_repeats_the_rainbow() -> None:
    frame = draw("Rainbow", 0, intensity=192)

    assert frame[:4] == frame[4:]
    assert len(set(frame)) == 4


def test_colorloop_takes_the_whole_strip_through_the_rainbow() -> None:
    frames = film("Colorloop", 1.98, step=10)

    assert all(len(set(frame)) == 1 for frame in frames)
    assert frames[-1] == frames[0]
    assert abs(turned(tuple(frame[0] for frame in frames))) == pytest.approx(360)


def test_the_saturation_of_colorloop_takes_out_the_white() -> None:
    white, pale, full, more = (
        rgb_to_hsv(draw("Colorloop", 0, intensity=value)[0]).saturation
        for value in (0, 64, 128, 255)
    )

    assert white == 0
    assert 20 < pale < 80
    assert full == more == 100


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


# --- Fade, Tri Fade, Random Colors and Heartbeat --------------------------------------------------


def test_fade_goes_evenly_from_the_second_colour_to_the_first_and_back() -> None:
    levels = course(film("Fade", 2.7, color1=WHITE))
    steps = [after - before for before, after in pairwise(levels)]

    assert [levels[0], levels[13], levels[26]] == pytest.approx([0, 1, 0], abs=0.01)
    assert steps == pytest.approx([1 / 13] * 13 + [-1 / 13] * 13, abs=0.015)  # no rest anywhere


def test_tri_fade_takes_the_whole_strip_from_one_colour_to_the_next() -> None:
    rests = [draw("Tri Fade", 1330 * i, color1=RED, color2=GREEN, color3=BLUE) for i in range(7)]
    levels = course(film("Tri Fade", 4, step=133, color1=WHITE))

    assert rests == [(color,) * 8 for color in (RED, GREEN, BLUE, RED, GREEN, BLUE, RED)]
    assert levels[:11] == pytest.approx([1 - i / 10 for i in range(11)], abs=0.02)  # no rest
    assert set(levels[11:21]) == {0}
    assert levels[21:] == pytest.approx([i / 10 for i in range(1, 11)], abs=0.02)


@pytest.mark.parametrize(("intensity", "share"), [(0, 0.05), (128, 0.2), (255, 0.79)])
def test_the_fade_time_is_how_long_random_colors_changes(intensity: int, share: float) -> None:
    frames = film("Random Colors", 67, step=67, intensity=intensity)

    assert mean(a != b for a, b in pairwise(frames)) == pytest.approx(share, abs=0.02)


def test_heartbeat_beats_twice_and_waits() -> None:
    levels = course(film("Heartbeat", 5, step=10, color1=WHITE))
    beats = [i * 10 for i, (before, after) in enumerate(pairwise(levels), 1) if after > before]
    pauses = [after - before for before, after in pairwise(beats)]

    assert pauses == pytest.approx([675, 395] * 4, abs=10)
    assert all(levels[beat // 10] > 0.97 for beat in beats)  # both are equally strong
    assert min(levels) > 0.2  # and what is left of them glows until the next one


def test_the_intensity_of_heartbeat_is_how_long_a_beat_glows() -> None:
    glow = [
        mean(course(film("Heartbeat", 10.7, intensity=value, color1=WHITE)))
        for value in (0, 128, 255)
    ]

    assert glow == pytest.approx([0.25, 0.6, 0.87], abs=0.05)


# --- Dynamic, Dissolve and Dissolve Rnd -----------------------------------------------------------


def variety(colors: Sequence[RGB]) -> int:
    """Return how many of twelve hues occur."""
    return len({round(rgb_to_hsv(color).hue / 30) % 12 for color in colors})


def test_dynamic_gives_pixels_random_colours_at_every_step() -> None:
    frames = film("Dynamic", 19, length=40)
    steps = [frames[i : i + 19] for i in range(0, 190, 19)]

    assert all(len(set(step)) == 1 for step in steps)
    assert all(before[0] != after[0] for before, after in pairwise(steps))
    assert min(variety(step[0]) for step in steps) > 8


@pytest.mark.parametrize(("intensity", "share"), [(0, 0.01), (64, 0.25), (128, 0.5), (255, 1)])
def test_the_intensity_of_dynamic_is_how_many_pixels_change_at_a_time(
    intensity: int, share: float
) -> None:
    frames = film("Dynamic", 190, step=1900, length=100, intensity=intensity)
    changed = [mean(map(RGB.__ne__, before, after)) for before, after in pairwise(frames)]

    assert mean(changed) == pytest.approx(share, rel=0.1)


def test_smooth_dynamic_blends_into_the_same_colours() -> None:
    for step in range(10):
        sudden, smooth = (draw("Dynamic", 1900 * step + 1800, check1=on) for on in (False, True))
        assert sudden == smooth
    assert jumps("Dynamic")
    assert not jumps("Dynamic", check1=True)


def test_dissolve_fills_the_strip_in_random_order_and_empties_it_in_another() -> None:
    frames = film("Dissolve", 7.4, step=10, length=100, color1=RED, color2=BLUE)
    filling, emptying = frames[:370], frames[370:]
    orders = order(filling, RED), order(emptying, BLUE)

    assert (filling[0].count(BLUE), emptying[0].count(RED)) == pytest.approx((100, 100), abs=1)
    assert set(filling[80]) == {RED}  # it takes 0.8 s
    assert set(emptying[80]) == {BLUE}
    for i in (20, 40, 60):
        assert filling[i].count(RED) == pytest.approx(i / 0.8, abs=12)
    assert abs(correlation(*orders)) < 0.25
    assert all(abs(correlation(one, range(100))) < 0.25 for one in orders)
    assert set(sum(frames, ())) == {RED, BLUE}


@pytest.mark.parametrize("speed", [64, 128, 140])
@pytest.mark.parametrize(("intensity", "ms"), [(0, 3200), (128, 800), (255, 202)])
def test_dissolve_has_a_slider_for_each_of_its_speeds(speed: int, intensity: int, ms: int) -> None:
    second = 3700 / scale(speed)  # when the second pass begins
    look: dict[str, Any] = {"length": 100, "speed": speed, "intensity": intensity}

    for begin, lights in ((0, 0), (second, 100)):  # a pass takes as long at any speed
        half, end = (len(lit(draw("Dissolve", begin + part * ms, **look))) for part in (0.5, 1))
        assert half == pytest.approx(50, abs=15)
        assert end == 100 - lights


@pytest.mark.parametrize("name", ["Dissolve", "Dissolve Rnd"])
def test_a_slow_pass_of_dissolve_leaves_pixels_out_when_the_next_one_begins(name: str) -> None:
    look: dict[str, Any] = {"length": 100, "speed": 255, "intensity": 0}
    for number in range(8):
        begin, *_, end = lights = [
            set(lit(draw(name, 3700 / scale(255) * (number + part), **look)))
            for part in (0.01, 0.3, 0.6, 0.99)
        ]
        assert lights == sorted(lights, key=len, reverse=number % 2 == 1)
        assert begin > end if number % 2 else begin < end  # none changes the other way
        assert 0 < len(end) < 100


def test_a_complete_dissolve_waits_for_its_last_pixel() -> None:
    def counts(complete: bool) -> set[int]:
        look: dict[str, Any] = {"length": 20, "speed": 255, "intensity": 0, "check2": complete}
        return {len(lit(frame)) for frame in film("Dissolve", 60, **look)[50:]}

    assert 0 < min(counts(False)) < max(counts(False)) < 20
    assert {0, 20} <= counts(True)
    assert film("Dissolve", 30, check2=True) == film("Dissolve", 30)  # it need not wait here


@pytest.mark.parametrize(("name", "look"), [("Dissolve", {"check1": True}), ("Dissolve Rnd", {})])
def test_a_random_dissolve_gives_every_pixel_a_colour_of_its_own(
    name: str, look: dict[str, Any]
) -> None:
    rounds = [draw(name, 7400 * i + 1000, length=100, color2=BLACK, **look) for i in range(5)]

    assert all(min(max(color) for color in frame) > 150 for frame in rounds)
    assert min(map(variety, rounds)) == 12
    assert all(sum(map(RGB.__eq__, *pair)) < 5 for pair in pairwise(rounds))
    for i, frame in enumerate(rounds):
        assert draw(name, 7400 * i + 3600, length=100, **look) == frame
        assert not lit(draw(name, 7400 * i + 4700, length=100, **look))


def test_a_random_dissolve_takes_its_colours_from_the_palette() -> None:
    ocean = {"palette": PALETTES["Ocean"], "length": 100}

    assert draw("Dissolve", 1000, check1=True, **ocean) == draw("Dissolve Rnd", 1000, **ocean)


# --- the strobes ----------------------------------------------------------------------------------


def bursts(frames: list[Frame], color: RGB) -> list[tuple[int, int]]:
    """Return when the whole strip has a colour: the first frame and the number of frames."""
    found, start = [], 0
    for alight, group in groupby(set(frame) == {color} for frame in frames):
        count = len(list(group))
        if alight:
            found.append((start, count))
        start += count
    return found


@pytest.mark.parametrize("name", ["Strobe", "Strobe Rainbow", "Strobe Mega"])
def test_the_first_flash_waits_until_the_strip_has_faded_over(name: str) -> None:
    lights_up = [set(frame) != {BLUE} for frame in film(name, 2, step=10, color2=BLUE)]

    assert 750 <= 10 * lights_up.index(True) <= 850  # a crossfade takes 750 ms


@pytest.mark.parametrize("speed", [0, 128, 255])
def test_strobe_flashes_for_a_moment_over_the_second_colour(speed: int) -> None:
    frames = film("Strobe", 60, speed=speed, color1=RED, color2=BLUE)
    found = bursts(frames, RED)

    assert set(frames) == {(RED,) * 8, (BLUE,) * 8}
    assert len(found) == pytest.approx(60_000 * scale(speed) / 1840, abs=1)  # none is missed
    assert {count for _, count in found} <= {1, 2}


def test_strobe_rainbow_flashes_in_one_colour_after_the_other() -> None:
    frames = [frame for frame in film("Strobe Rainbow", 17) if frame != (BLACK,) * 8]

    assert all(len(set(frame)) == 1 for frame in frames)
    assert {round(hues(frame)[0] / 60) % 6 for frame in frames} == set(range(6))


def test_strobe_mega_flashes_several_times_and_pauses() -> None:
    found = bursts(film("Strobe Mega", 20, color1=RED, color2=BLUE), RED)
    gaps = [after - before for (before, _), (after, _) in pairwise(found)]

    assert gaps[:14] == [4, 4, 4, 4, 34, 4, 4, 4, 4, 34, 4, 4, 4, 4]  # in tenths of a second


@pytest.mark.parametrize(("intensity", "count"), [(0, 1), (128, 5), (255, 8)])
def test_the_intensity_of_strobe_mega_is_the_number_of_flashes(intensity: int, count: int) -> None:
    assert len(bursts(film("Strobe Mega", 5, intensity=intensity, color1=RED), RED)) == count


def test_more_speed_does_not_make_strobe_mega_flash_faster_only_more_often() -> None:
    found = bursts(film("Strobe Mega", 60, speed=255, color1=RED), RED)
    gaps = [after - before for (before, _), (after, _) in pairwise(found)]

    assert min(gaps) >= 4
    assert max(gaps) < 6


# --- Running, Saw and Running Dual ----------------------------------------------------------------


def test_running_is_a_wave_of_eight_pixels_that_moves_to_the_end() -> None:
    wave = draw("Running", 0, length=24, color1=WHITE)
    levels = [level(color) for color in wave]

    assert wave[:8] == wave[8:16] == wave[16:]
    assert levels[:9] == pytest.approx([1, 0.854, 0.5, 0.146, 0, 0.146, 0.5, 0.854, 1], abs=0.01)
    assert draw("Running", 125, length=24, color1=WHITE) == shifted(wave, 1)
    assert draw("Running", 1000, length=24, color1=WHITE) == wave


@pytest.mark.parametrize("name", ["Running", "Saw"])
@pytest.mark.parametrize(("intensity", "width"), [(0, 2), (64, 4), (192, 16)])
def test_the_intensity_is_the_width_of_a_wave(name: str, intensity: int, width: int) -> None:
    frame = draw(name, 130, length=48, intensity=intensity)

    assert frame == shifted(frame, width) != shifted(frame, width // 2)
    assert draw(name, 1130, length=48, intensity=intensity) == frame  # the pace stays the same


def test_saw_rises_fast_and_falls_slowly() -> None:
    levels = course(film("Saw", 1.01, step=10, color1=WHITE))
    top = levels.index(max(levels))

    assert (min(levels), max(levels)) == pytest.approx((0, 1))
    assert levels[: top + 1] == sorted(levels[: top + 1])
    assert levels[top:] == sorted(levels[top:], reverse=True)
    assert top == 20  # of a hundred


def test_the_steep_side_of_saw_goes_first() -> None:
    levels = [level(color) for color in draw("Saw", 1000, length=8, color1=WHITE)]
    steps = [after - before for before, after in pairwise([*levels, levels[0]])]

    assert min(steps) < -0.4  # looking ahead, light ends soon after its brightest pixel
    assert max(steps) < 0.2
    assert draw("Saw", 1125, length=8) == shifted(draw("Saw", 1000, length=8), 1)


def test_running_dual_has_waves_in_both_directions() -> None:
    def places(ms: float, channel: int) -> set[int]:
        frame = draw("Running Dual", ms, length=16, color1=RED, color3=BLUE)
        return {x for x, color in enumerate(frame) if color[channel]}

    for step in range(16):
        now, later = 62.5 + 125 * step, 62.5 + 125 * (step + 1)
        assert len(places(now, 0)) == len(places(now, 2)) == 8  # each lights half of its length
        assert places(later, 0) == {(x - 1) % 16 for x in places(now, 0)}  # "L" goes to the start
        assert places(later, 2) == {(x + 1) % 16 for x in places(now, 2)}  # "R" goes to the end


def test_the_waves_of_running_dual_take_their_colours_from_a_palette() -> None:
    frames = film("Running Dual", 4, palette=PALETTES["* Color 1"], color1=GREEN, color3=BLUE)

    assert {color.blue for frame in frames for color in frame} == {0}


# --- Gradient and Loading -------------------------------------------------------------------------


def test_gradient_moves_a_soft_spot_of_the_first_colour_along_the_strip() -> None:
    frame = draw("Gradient", 1000, length=100, color1=WHITE)
    levels = [level(color) for color in frame]

    assert frame[50] == WHITE  # after half a lap of two seconds
    assert levels[:51] == sorted(levels[:51])
    assert frame[1:] == frame[:0:-1]  # it is the same on both sides
    assert draw("Gradient", 1240, length=100, color1=WHITE)[62] == WHITE
    assert draw("Gradient", 3000, length=100, color1=WHITE) == frame


def test_loading_is_a_front_with_a_fading_tail() -> None:
    levels = [level(color) for color in draw("Loading", 1000, length=100, color1=WHITE)]

    assert levels[49] == max(levels) == level(WHITE)
    assert levels[:50] == sorted(levels[:50])  # the tail
    assert levels[50] < 0.5  # what lies ahead of the front is the end of the tail before it
    assert levels[50:] == sorted(levels[50:])


@pytest.mark.parametrize("name", ["Gradient", "Loading"])
def test_a_higher_intensity_spreads_the_first_colour_further(name: str) -> None:
    def reach(intensity: int) -> int:
        return len(lit(draw(name, 1000, length=100, intensity=intensity)))

    assert 10 < reach(0) < reach(64) < reach(128) == 100


# --- Theater, Chase and their relatives -----------------------------------------------------------


@pytest.mark.parametrize("name", ["Theater", "Theater Rainbow"])
@pytest.mark.parametrize(("intensity", "gap"), [(0, 2), (128, 10), (255, 17)])
def test_theater_moves_single_lights_with_a_gap_between_them(
    name: str, intensity: int, gap: int
) -> None:
    frames = film(name, 5.25, step=175, length=60, intensity=intensity)

    assert all(after - before == gap + 1 for f in frames for before, after in pairwise(lit(f)))
    for before, after in pairwise(frames):
        assert {x + 1 for x in lit(before)} - {60} == set(lit(after)) - {0}


def test_theater_shares_its_light_between_two_pixels_on_the_way() -> None:
    frame = draw("Theater", 262.5, length=11, color1=WHITE)

    assert [round(luminance(color), 2) for color in frame][:3] == [0.5, 0.5, 0]


def test_theater_rainbow_has_one_colour_at_a_time() -> None:
    frames = film("Theater Rainbow", 42, step=700, length=22)

    assert all(len({frame[x] for x in lit(frame)}) == 1 for frame in frames)
    assert {round(hues(frame)[lit(frame)[0]] / 60) % 6 for frame in frames} == set(range(6))


def test_chase_runs_the_first_colour_with_the_third_behind_it() -> None:
    background = RGB(40, 40, 40)
    colors = {"color1": RED, "color2": background, "color3": BLUE}
    for ms, front in ((1000, 50), (1500, 75), (3000, 50)):  # a lap takes two seconds
        frame = draw("Chase", ms, length=100, **colors)
        assert set(frame[front - 13 : front]) == {RED}
        assert set(frame[front - 27 : front - 14]) == {BLUE}
        assert set(frame[: front - 27] + frame[front:]) == {background}


def test_chase_rainbow_leaves_a_trail_that_changes_its_colour() -> None:
    first, second = RGB(9, 9, 9), RGB(90, 90, 90)
    trail = []
    for frame in film("Chase Rainbow", 1.5, step=50, length=100, color1=first, color2=second):
        places = [{x for x in range(100) if frame[x] == color} for color in (first, second)]
        assert len({(x - 14) % 100 for x in places[1]} - places[0]) <= 1  # the second one leads
        ((color, count),) = Counter(frame).most_common(1)
        assert count > 65
        trail.append(color)
    assert {round(hue / 60) % 6 for hue in hues(tuple(trail))} == set(range(6))


@pytest.mark.parametrize("name", ["Chase", "Chase Rainbow"])
def test_the_width_of_chase_is_that_of_its_blocks(name: str) -> None:
    block = RGB(9, 9, 9)
    widths = [
        draw(name, 1000, length=100, intensity=value, color1=block).count(block)
        for value in (0, 128, 255)
    ]

    assert widths == pytest.approx([1, 13, 25], abs=1)


@pytest.mark.parametrize("length", [3, 4, 5])
def test_the_blocks_of_chase_leave_a_pixel_to_the_background(length: int) -> None:
    colors = {"color1": RED, "color2": GREEN, "color3": BLUE}
    for step in range(length):
        frame = draw("Chase", 2000 * step / length, length=length, intensity=255, **colors)
        assert frame[step] == GREEN
        assert {frame[step - 1], frame[step + 1 - length]} == {RED, BLUE}


@pytest.mark.parametrize(("intensity", "width"), [(0, 1), (128, 9), (255, 16)])
def test_chase_2_moves_equal_blocks_of_two_colours_to_the_end(intensity: int, width: int) -> None:
    look: dict[str, Any] = {"length": 96, "intensity": intensity, "color1": RED, "color2": BLUE}
    frame = draw("Chase 2", 0, **look)
    blocks = [len(list(group)) for _, group in groupby(frame)][1:-1]

    assert set(blocks) == {width}
    assert set(frame) == {RED, BLUE}
    assert draw("Chase 2", 175, **look)[1:] == frame[:-1]


def test_chase_random_leaves_a_trail_in_a_new_colour_on_every_lap() -> None:
    laps = [draw("Chase Random", 2000 * i + 1000, length=100, color1=WHITE) for i in range(8)]

    for frame in laps:
        assert set(frame[37:50]) == {WHITE}  # the blocks of Chase, half-way along the strip
        assert set(frame[24:36]) == {BLACK}
        assert len(set(frame[:23])) == len(set(frame[50:])) == 1
    assert all(before[0] == after[99] for before, after in pairwise(laps))
    assert differ([frame[0] for frame in laps])


@pytest.mark.parametrize(
    ("name", "control"), [("Chase Flash", "color2"), ("Chase Flash Rnd", "color1")]
)
def test_chase_flash_moves_a_pair_of_flashing_pixels_to_the_end(name: str, control: str) -> None:
    frames = film(name, 7.2, step=40, **{control: WHITE})
    flashing = [[x for x, color in enumerate(frame) if color == WHITE] for frame in frames]
    runs = [(pixels, len(list(group))) for pixels, group in groupby(flashing)]

    assert runs[::2] == [(sorted({i % 8, (i + 1) % 8}), 3) for i in range(20)]
    assert runs[1::2] == [([], 6)] * 20


def test_chase_flash_keeps_the_rest_of_the_strip_in_the_first_colour() -> None:
    frames = film("Chase Flash", 7.2, step=40, color1=RED, color2=BLUE)

    assert set(sum(frames, ())) == {RED, BLUE}
    assert draw("Chase Flash", 300, color1=RED, color2=BLUE) == (RED,) * 8


@pytest.mark.parametrize("speed", [0, 128, 200, 255])
def test_chase_flash_always_goes_out_between_two_flashes(speed: int) -> None:
    frames = film("Chase Flash", 60, step=10, speed=speed, length=1, color1=RED, color2=BLUE)
    lasts = [len(list(group)) for color, group in groupby(frames) if color == (BLUE,)][:-1]

    assert max(lasts) - min(lasts) <= 1
    assert mean(lasts) * 10 == pytest.approx(min(120, 240 / scale(speed)), abs=5)


def test_chase_flash_rnd_leaves_a_random_colour_behind() -> None:
    laps = [
        [draw("Chase Flash Rnd", 360 * (8 * lap + i) + 200, color2=WHITE) for i in range(8)]
        for lap in range(6)
    ]

    for lap in laps:
        color = lap[0][0]
        assert lap == [(color,) * (i + 1) + (WHITE,) * (7 - i) for i in range(8)]
    assert differ([lap[0][0] for lap in laps])


@pytest.mark.parametrize(("intensity", "size"), [(0, 1), (128, 9), (255, 16)])
def test_chase_3_moves_equal_blocks_of_three_colours_to_the_end(intensity: int, size: int) -> None:
    colors = {"color1": RED, "color2": GREEN, "color3": BLUE}
    frame = draw("Chase 3", 0, length=144, intensity=intensity, **colors)
    blocks = [(color, len(list(group))) for color, group in groupby(frame)][1:-1]

    assert {count for _, count in blocks} == {size}
    # A pixel sees the first colour, then the second and then the third.
    follows = {RED: GREEN, GREEN: BLUE, BLUE: RED}
    assert all(follows[after] == before for (before, _), (after, _) in pairwise(blocks))
    assert draw("Chase 3", 295, length=144, intensity=intensity, **colors)[1:] == frame[:-1]


# --- Android --------------------------------------------------------------------------------------


def test_android_grows_and_shrinks_while_it_runs() -> None:
    frames = film("Android", 2.3, step=113, length=100, color1=WHITE)
    lengths = [sum(map(luminance, frame)) for frame in frames]

    assert lengths == pytest.approx([1 + 4.9 * min(i, 20 - i) for i in range(21)], abs=0.5)
    assert frames[20] == frames[0]  # it is where it was after exactly one lap


def test_the_front_and_the_back_of_android_take_turns_to_run_ahead() -> None:
    def ends(ms: int) -> tuple[int, int]:
        """Return the first and the last pixel of the section."""
        section = lit(draw("Android", ms, length=100))
        return section[0], section[-1]

    (back, front), (middle_back, middle_front), (end_back, end_front) = map(ends, (60, 1130, 2200))
    assert (middle_front - front, end_front - middle_front) == pytest.approx((71, 24), abs=2)
    assert (middle_back - back, end_back - middle_back) == pytest.approx((24, 71), abs=2)


def test_the_width_of_android_is_how_long_it_gets() -> None:
    longest = [
        max(len(lit(frame)) for frame in film("Android", 2.3, step=113, length=100, intensity=v))
        for v in (0, 128, 255)
    ]

    assert longest == pytest.approx([1, 50, 100], abs=1.5)


# --- Scan and Scan Dual ---------------------------------------------------------------------------


def where(frame: Frame, color: RGB) -> list[int]:
    return [x for x, one in enumerate(frame) if one == color]


@pytest.mark.parametrize(
    ("ms", "start"), [(0, 0), (4800, 37), (9600, 74), (14_400, 37), (19_200, 0)]
)
def test_scan_moves_a_block_to_the_end_and_back(ms: int, start: int) -> None:
    frame = draw("Scan", ms, length=100, color1=RED, color2=BLUE)

    assert where(frame, RED) == list(range(start, start + 26))
    assert set(frame) == {RED, BLUE}


@pytest.mark.parametrize("name", ["Scan", "Scan Dual"])
def test_the_number_of_dots_is_the_length_of_a_block(name: str) -> None:
    lengths = [
        len(where(draw(name, 9600, length=100, intensity=value, color3=RED), RGB(255, 160, 0)))
        for value in (0, 128, 255)
    ]

    assert lengths == pytest.approx([1, 26, 51], abs=1)


def test_scan_dual_moves_a_second_block_the_other_way() -> None:
    colors = {"color1": RED, "color2": BLUE, "color3": GREEN}
    start, meeting, end = (draw("Scan Dual", ms, length=100, **colors) for ms in (0, 4800, 9600))

    assert (where(start, RED), where(start, GREEN)) == ([*range(26)], [*range(74, 100)])
    assert (where(meeting, RED), where(meeting, GREEN)) == ([*range(37, 63)], [])
    assert (where(end, RED), where(end, GREEN)) == ([*range(74, 100)], [*range(26)])


@pytest.mark.parametrize("changes", [{}, {"color3": GREEN, "palette": PALETTES["* Color 1"]}])
def test_both_blocks_of_scan_dual_are_alike_without_a_third_colour_or_with_a_palette(
    changes: dict[str, Any],
) -> None:
    for frame in film("Scan Dual", 20, length=20, color1=RED, color2=BLUE, **changes):
        assert frame == frame[::-1]
        assert all(color.green == 0 for color in frame)


# --- Scanner and Scanner Dual ---------------------------------------------------------------------


def brightest(ms: float, **changes: Any) -> int:
    """Return where the dot of Scanner is, on a strip of 101 pixels."""
    levels = [level(color) for color in draw("Scanner", ms, length=101, color1=WHITE, **changes)]
    assert max(levels) == pytest.approx(1)
    return levels.index(max(levels))


def test_scanner_moves_a_dot_to_the_end_and_back() -> None:
    assert [brightest(825 * i) for i in range(9)] == [0, 50, 100, 50, 0, 50, 100, 50, 0]


def test_a_dot_of_scanner_keeps_its_light_between_two_pixels() -> None:
    for frame in film("Scanner", 6.6, step=30, length=20, intensity=0, color1=WHITE):
        assert sum(map(luminance, frame)) > 0.9


@pytest.mark.parametrize(("intensity", "left"), [(0, 0), (128, 0.65), (255, 0.91)])
def test_the_trail_of_scanner_fades_evenly(intensity: int, left: float) -> None:
    frame = draw("Scanner", 1650, length=101, intensity=intensity, color1=WHITE)
    levels = [level(color) for color in frame]
    steps = [after - before for before, after in pairwise(levels) if before > 0.3]

    assert levels[0] == pytest.approx(left, abs=0.01)
    assert max(steps) - min(steps) < 0.01
    way_back = draw("Scanner", 3300, length=101, intensity=intensity, color1=WHITE)
    assert way_back == frame[::-1]


def test_scanner_rests_at_the_start_and_with_bi_delay_at_both_ends() -> None:
    once, twice = (
        [brightest(825 * i, custom1=128, check2=both) for i in range(8)] for both in (False, True)
    )

    assert once == [0, 50, 100, 50, 0, 0, 0, 50]
    assert twice == [0, 50, 100, 100, 100, 50, 0, 0]


@pytest.mark.parametrize("palette", ["Default", "* Color 1"])
@pytest.mark.parametrize(("name", "dual"), [("Scanner", {"check1": True}), ("Scanner Dual", {})])
def test_a_second_dot_in_the_third_colour_mirrors_the_first(
    name: str, dual: dict[str, Any], palette: str
) -> None:
    look = {"length": 101, "palette": PALETTES[palette], "color1": RED, "color3": GREEN, **dual}
    places = [
        (where(frame, RED)[-1], where(frame, GREEN)[:1])
        for frame in (draw(name, 412.5 * i, **look) for i in range(5))
    ]

    assert places == [(0, [100]), (25, [75]), (50, []), (75, [25]), (100, [0])]
    # Each dot covers the trail of the other one with its own.
    end = draw(name, 1650, **look)
    assert {(color.red > 0, color.green > 0) for color in end[:50]} == {(False, True)}
    assert {(color.red > 0, color.green > 0) for color in end[51:]} == {(True, False)}


@pytest.mark.parametrize(("name", "dual"), [("Scanner", {"check1": True}), ("Scanner Dual", {})])
def test_both_dots_are_alike_without_a_third_colour(name: str, dual: dict[str, Any]) -> None:
    for frame in film(name, 7, length=20, color1=RED, color2=BLUE, **dual):
        assert frame == frame[::-1]


# --- Traffic Light --------------------------------------------------------------------------------


def lamps(**changes: Any) -> list[tuple[Frame, float]]:
    """Return what Traffic Light shows one after the other, and for how many seconds."""
    frames = film("Traffic Light", 29 * 2, color2=BLUE, **changes)
    return [(frame, len(list(group)) / 10) for frame, group in groupby(frames)]


def test_traffic_light_goes_through_its_signals() -> None:
    shown = lamps(length=7)
    names = [tuple("RYG"[x] for x in range(3) if frame[x] != BLUE) for frame, _ in shown]

    assert names == [("R",), ("R", "Y"), ("G",), ("Y",)] * 2
    assert [seconds for _, seconds in shown] == pytest.approx([12, 2.5, 12, 2.5] * 2, abs=0.11)
    assert all(frame[:3] == frame[3:6] and frame[0] == frame[6] for frame, _ in shown)
    red, yellow, green = shown[1][0][0], shown[1][0][1], shown[2][0][2]
    assert [round(hue) for hue in hues((red, green))] == [0, 120]
    assert 40 <= rgb_to_hsv(yellow).hue <= 60


def test_the_us_style_of_traffic_light_leaves_out_red_with_yellow() -> None:
    def together(intensity: int) -> list[float]:
        shown = lamps(length=3, intensity=intensity)
        return [seconds for frame, seconds in shown if frame.count(BLUE) == 1]

    assert together(255) == []
    assert 0 < max(together(200)) < max(together(128)) < max(together(0))


def test_traffic_light_shows_every_signal_on_one_or_two_bulbs() -> None:
    one, two = ([frame for frame, _ in lamps(length=length)][:4] for length in (1, 2))
    yellow = one[2][0]

    assert one[:3] == [(RED,), (GREEN,), (yellow,)]
    assert two == [(RED, RED), (RED, yellow), (GREEN, GREEN), (yellow, yellow)]


# --- the sparkles, Twinkle and Twinklefox ---------------------------------------------------------


def test_sparkle_lights_one_pixel_after_another() -> None:
    frames = film("Sparkle", 54, step=270, color1=RED)

    assert {len(lit(frame)) for frame in frames} == {1}
    assert {x for frame in frames for x in lit(frame)} == set(range(8))
    assert draw("Sparkle", 0) == draw("Sparkle", 260)


def gaps(name: str, seconds: float, step: int = 60, **changes: Any) -> list[list[int]]:
    """Return which pixels are dark in each flash of a dark sparkle."""
    frames = film(name, seconds, step=step, color1=WHITE, **changes)
    return [pixels for pixels, _ in groupby(where(frame, BLACK) for frame in frames) if pixels]


def test_sparkle_dark_turns_off_one_random_pixel_for_a_moment() -> None:
    flashes = gaps("Sparkle Dark", 300)

    assert {len(pixels) for pixels in flashes} == {1}
    assert {x for pixels in flashes for x in pixels} == set(range(8))
    assert len(flashes) == pytest.approx(300 / 2.6, rel=0.15)
    assert dark(film("Sparkle Dark", 300, step=60)) < 0.01


@pytest.mark.parametrize("name", ["Sparkle Dark", "Sparkle+"])
def test_the_intensity_of_a_dark_sparkle_is_how_often_it_flashes(name: str) -> None:
    counts = [len(gaps(name, 130, intensity=value)) for value in (0, 64, 128, 255)]

    assert counts == sorted(counts)
    assert (counts[0], counts[-1]) == (0, 99)  # once in every 1.3 seconds, after the first 1.3


@pytest.mark.parametrize("speed", [0, 128, 255])
def test_no_flash_of_a_dark_sparkle_falls_between_two_frames(speed: int) -> None:
    seen, all_ = (gaps("Sparkle Dark", 60, step, speed=speed) for step in (100, 10))

    assert seen in (all_, all_[:-1])  # the last one may come after the last frame
    assert len(all_) == pytest.approx(60 * scale(speed) / 2.6, abs=6)


@pytest.mark.parametrize(("length", "share"), [(1, 1), (2, 0.5), (3, 0.33), (100, 0.27)])
def test_sparkle_plus_turns_off_many_pixels_at_once(length: int, share: float) -> None:
    single, many = (gaps(name, 300, length=length) for name in ("Sparkle Dark", "Sparkle+"))

    assert len(many) == len(single)  # there is always at least one
    assert mean(map(len, many)) / length == pytest.approx(share, abs=0.02)


@pytest.mark.parametrize(("intensity", "most"), [(0, 1), (128, 4), (255, 8)])
def test_twinkle_lights_one_more_pixel_at_a_time_and_starts_over(intensity: int, most: int) -> None:
    lights = [set(lit(frame)) for frame in film("Twinkle", 65, step=650, intensity=intensity)]

    assert [len(one) for one in lights] == [i % most + 1 for i in range(100)]
    assert all(before < after for before, after in pairwise(lights) if len(after) > 1)
    assert set.union(*lights) == set(range(8))


def turns(name: str, **changes: Any) -> list[list[RGB]]:
    """Return what the first pixel shows each time that it lights up, until it is dark again."""
    colors = [frame[0] for frame in film(name, 120, step=20, length=1, **changes)]
    return [list(group) for alight, group in groupby(colors, key=lambda c: c != BLACK) if alight]


def test_a_twinkle_of_twinklefox_swells_and_dies_away_slowly() -> None:
    whole = turns("Twinklefox", color1=WHITE, intensity=64)[1:-1]
    tops = [[*map(level, turn)].index(max(map(level, turn))) / len(turn) for turn in whole]

    assert len(whole) > 10
    assert all(0.9 <= len(turn) * 0.02 <= 2.7 for turn in whole if len(turn) < 140)
    assert median(tops) == pytest.approx(1 / 3, abs=0.03)


def test_every_twinkle_of_twinklefox_has_a_colour_of_its_own() -> None:
    frames = film("Twinklefox", 60, palette=PALETTES["Rainbow"])
    bright = [color for frame in frames for color in frame if max(color) > 200]

    assert len({round(rgb_to_hsv(color).hue / 30) % 12 for color in bright}) > 8
    assert sum(len({round(hue / 30) for hue in hues(frame)}) > 2 for frame in frames) > 500


def test_the_twinkle_rate_is_how_often_the_pixels_of_twinklefox_light_up() -> None:
    shares = [dark(film("Twinklefox", 300, step=500, intensity=value)) for value in (0, 128, 255)]

    assert shares == pytest.approx([1, 0.5, 0], abs=0.07)


def test_twinklefox_glows_dimly_in_the_second_colour() -> None:
    frames = film("Twinklefox", 5, intensity=0, color2=WHITE)

    ((color,),) = {tuple(set(frame)) for frame in frames}
    assert level(color) == pytest.approx(level(RGB(16, 16, 16)), abs=0.02)


def test_a_cool_twinkle_of_twinklefox_gets_redder_the_darker_it_is() -> None:
    usual, cool = (
        [color for turn in turns("Twinklefox", color1=WHITE, check1=on) for color in turn]
        for on in (False, True)
    )
    pairs = [(b, c) for b, c in zip(usual, cool, strict=True) if level(b) > 0.2]
    dim, bright = ([c for b, c in pairs if (level(b) > 0.6) == light] for light in (False, True))

    assert all(color.red >= color.green >= color.blue for color in dim)
    assert mean(rgb_to_hsv(color).saturation for color in dim) > 50
    assert mean(rgb_to_hsv(color).saturation for color in bright) < 30


# --- Lightning ------------------------------------------------------------------------------------


def test_lightning_strikes_a_stretch_of_the_strip_for_a_moment() -> None:
    frames = film("Lightning", 300, length=20)
    struck = [lit(frame) for frame in frames if lit(frame)]

    assert dark(frames) > 0.9
    assert all(one == list(range(one[0], one[-1] + 1)) for one in struck)  # without a gap
    assert min(map(len, struck)) < 3 < 15 < max(map(len, struck))
    assert {x for one in struck for x in one} == set(range(20))
    flashes = [len(list(group)) for on, group in groupby(map(any, map(lit, frames))) if on]
    assert set(flashes) <= {1, 2}


def test_lightning_flickers_with_different_strength() -> None:
    strengths = {round(max(map(level, frame)), 1) for frame in film("Lightning", 300, color1=WHITE)}

    assert len(strengths) > 4
    assert strengths - {0} >= {0.5, 0.7, 0.9}


def test_a_higher_intensity_gives_lightning_more_flashes_in_a_strike() -> None:
    def count(intensity: int) -> int:
        frames = film("Lightning", 300, step=60, intensity=intensity)
        return sum(on for on, _ in groupby(map(bool, map(lit, frames))))

    assert count(0) == 100  # one in every three seconds
    assert 1.6 < count(128) / 100 < 2.4 < 2.7 < count(255) / 100


# --- Juggle ---------------------------------------------------------------------------------------


def dots(frame: Frame) -> int:
    """Return in how many places the strip is lit."""
    return sum(alight for alight, _ in groupby(max(color) > 90 for color in frame))


def test_juggle_keeps_eight_dots_in_the_air() -> None:
    counts = [dots(frame) for frame in film("Juggle", 106, step=1000, length=400, speed=128)]

    assert max(counts) == 8
    assert mean(counts) > 6
    assert dots(draw("Juggle", 106_000 * 7 / 8, length=400, speed=128)) == 1  # there they all meet


def test_a_dot_of_juggle_keeps_its_light_between_two_pixels() -> None:
    white = {"palette": PALETTES["* Color 1"], "color1": WHITE}
    frames = film("Juggle", 20, length=200, speed=128, intensity=0, **white)

    assert all(sum(map(luminance, frame)) > 0.9 * dots(frame) for frame in frames)


def test_the_dots_of_juggle_have_eight_colours_and_reach_both_ends() -> None:
    frames = film("Juggle", 60, step=100, length=20, intensity=0)
    bright = [(x, color) for f in frames for x, color in enumerate(f) if max(color) > 220]

    assert {x for x, _ in bright} == set(range(20))
    assert len({round(rgb_to_hsv(color).hue / 20) % 18 for _, color in bright}) >= 8


def test_the_trail_of_juggle_grows_with_its_slider() -> None:
    shares = [dark(film("Juggle", 60, step=500, length=60, intensity=v)) for v in (0, 128, 255)]

    assert shares == sorted(shares, reverse=True)
    assert shares[0] > shares[2] + 0.2
