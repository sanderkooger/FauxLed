"""The effects: rules that hold for all of them, then what makes each one recognisable."""

from cmath import exp, phase
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import fields, replace
from functools import cache
from itertools import groupby, pairwise, product
from math import dist, tau
from statistics import correlation, mean, median, pstdev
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
from fauxled.effect import Memory, Settings, controls, defaults, recall, render, scale
from fauxled.effects import EFFECTS
from fauxled.engine import Strip
from fauxled.manifest import load_palettes
from fauxled.native import DIRECTIONS, Course, Motion, NativeSpec, seen, shortest_fade
from fauxled.natives import NATIVES
from fauxled.particles import STEP_MS, Particle

BY_NAME = {spec.meta.name: spec for spec in EFFECTS.values()}
PALETTES = {palette.name: palette.index for palette in load_palettes()}

PARTICLES = {name for name, spec in BY_NAME.items() if spec.step}

RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)

type Frame = tuple[RGB, ...]


def shown(
    name: str, times: Iterable[float], *, length: int = 8, seed: int = 1, **changes: Any
) -> list[Frame]:
    """Draw an effect at these times after its start, with WLED's defaults for other settings.

    Like a strip, it remembers its particles from one frame to the next.
    """
    spec = BY_NAME[name]
    settings = replace(Settings(), **defaults(spec.meta) | changes)
    pace, memory, frames = spec.pace(settings), None, []
    for ms in times:
        moment: dict[str, Any] = {"length": length, "t": ms * pace, "seed": seed}
        memory = recall(spec, settings, **moment, memory=memory)
        frames.append(render(spec, settings, **moment, strip_t=ms, memory=memory))
    return frames


def draw(name: str, ms: float, **changes: Any) -> Frame:
    """Draw one frame of an effect."""
    return shown(name, [ms], **changes)[0]


def film(name: str, seconds: float, *, step: int = 100, **changes: Any) -> list[Frame]:
    return shown(name, range(0, round(seconds * 1000), step), **changes)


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
    # These defaults are the same as the values in OTHERS.
    ("Palette", "check1"): {"check1": False},
    ("Fill Noise", "palette"): {"palette": PALETTES["Rainbow"]},
    ("Tetrix", "check1"): {"palette": PALETTES["Rainbow"]},  # without it there is just one colour
    # Patterns that are too long for eight pixels at first.
    **{("Solid Pattern", name): {"speed": 1, "intensity": 1} for name in ("intensity", "color2")},
    ("Solid Pattern", "speed"): {"speed": 1},
    ("Solid Pattern Tri", "color3"): {"intensity": 0},
    ("Spots", "speed"): {"speed": 0},
    ("Sunrise", "intensity"): {"speed": 1},  # a sun that is high enough within the 30 seconds
    ("Slow Transition", "check2"): {"speed": 1},  # a transition that takes any time
    ("Wavesins", "custom1"): {"palette": PALETTES["Rainbow"]},  # a palette with more than a colour
    ("Wavesins", "custom2"): {"palette": PALETTES["Rainbow"]},
    ("Wavesins", "custom3"): {"palette": PALETTES["Rainbow"]},
    ("Shimmer", "custom3"): {"custom2": 128},  # the grains
    ("Shimmer", "check1"): {"custom2": 128},
    ("PacMan", "intensity"): {"intensity": 255},  # more than one power dot on a short strip
    ("PacMan", "check1"): {"check1": False},
    ("Morse Code", "check2"): {"check2": False},
    ("Percent", "check1"): {"palette": PALETTES["Rainbow"]},  # which it replaces by one colour
    ("Fireworks Starburst", "speed"): {"speed": 0},  # a chance that is small enough to miss a star
    ("Pacifica", "palette"): {"palette": PALETTES["Rainbow"]},  # "Default" stands for Atlantica
    ("PS Pinball", "check1"): {"check1": False},
    ("PS Fireworks 1D", "check1"): {"check1": False},
    ("PS Hourglass", "check1"): {"check1": False},
    ("PS Hourglass", "check2"): {"check2": False},
    ("PS Hourglass", "check3"): {"check3": False},
    ("PS 1D Balance", "check1"): {"check1": False},
    ("PS Spray 1D", "speed"): {"speed": 60},
    ("PS Sparkler", "palette"): {"custom1": 255},  # sparks that are not white
    ("PS Sparkler", "custom2"): {"check1": True},  # sparks that move
}


@pytest.mark.parametrize("control", OTHERS)
@pytest.mark.parametrize("name", BY_NAME)
def test_an_effect_listens_to_the_controls_wled_shows_and_to_no_others(
    name: str, control: str
) -> None:
    needed = TOGETHER.get((name, control), {})
    after = film(name, 30, step=300, **PLAIN | needed | {control: OTHERS[control]})
    listens = control in controls(BY_NAME[name].meta).keys() - BY_NAME[name].idle

    assert (after != plain_film(name, *needed.items())) == listens


@cache
def plain_film(name: str, *needed: tuple[str, Any]) -> list[Frame]:
    return film(name, 30, step=300, **PLAIN | dict(needed))


@pytest.mark.parametrize(
    ("name", "palette"),
    [
        *[("Noise 1", "Pastel"), ("Noise 2", "Yelblu"), ("Noise 3", "Fire"), ("Noise 4", "Beech")],
        *[("Fire 2012", "Fire"), ("Glitter", "Rainbow"), ("Colorwaves", "Beech")],
        *[("Railway", "* Colors 1&2"), ("Colortwinkles", "Party"), ("Lake", "Party")],
        *[("Meteor", "Party"), ("Ripple", "Party"), ("Color Clouds", "Party"), ("Bpm", "Party")],
    ],
)
def test_default_is_the_palette_that_suits_the_effect(name: str, palette: str) -> None:
    look = {"color1": RED, "color2": BLUE, "color3": GREEN}

    assert film(name, 9, step=300, palette=0, **look) == film(
        name, 9, step=300, palette=PALETTES[palette], **look
    )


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
    *("Blink Rainbow", "Rain", "Fire Flicker", "ICU", "Twinklecat", "Glitter", "Solid Glitter"),
    *("Halloween Eyes", "TV Simulator", "PacMan", "Xmas Twinkle"),
}


def steep(times: Sequence[float], name: str, **changes: Any) -> list[float]:
    """Return the moments from which a light changes by a tenth or more until the next one."""
    frames = [[rgb_to_oklab(color) for color in frame] for frame in shown(name, times, **changes)]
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


# In these effects the colours of a palette move, come by chance or lie in another order. Solid,
# Solid Pattern Tri, Solid Glitter, Pride 2015, Stream 2, Two Dots, Oscillate and TV Simulator show
# no palette, and the lamps of Traffic Light have colours of their own. Both Spots leave some pixels
# dark, and Percent a part of the strip.
ROAMING = {
    *("Rainbow", "Theater Rainbow", "Strobe Rainbow", "Chase Rainbow", "Rainbow Runner"),
    *("Colorloop", "Random Colors", "Wipe Random", "Sweep Random", "Chase Random"),
    *("Chase Flash Rnd", "Dynamic", "Dissolve Rnd", "Color Clouds", "Fireworks", "Juggle"),
    *("Twinklefox", "Solid", "Traffic Light", "Blink Rainbow", "Colorful", "Aurora", "Stream"),
    *("Rain", "Pride 2015", "Colorwaves", "Tetrix", "Fairy", "Two Dots", "Fairytwinkle"),
    *("Stream 2", "Oscillate", "Palette", "Bpm", "Fill Noise", "Noise 1", "Noise 2"),
    *("Railway", "Twinklecat", "Solid Pattern Tri", "Spots", "Spots Fade", "Glitter"),
    *("Solid Glitter", "Noise 3", "Noise 4", "Lake", "Colortwinkles", "Ripple", "Halloween Eyes"),
    *("Fire 2012", "Fireworks 1D", "Rolling Balls"),
    *("Sunrise", "Phased", "Phased Noise", "Sine", "Twinkleup", "Noise Pal", "Flow", "Chunchun"),
    *("Washing Machine", "Blends", "TV Simulator", "Dynamic Smooth", "PacMan", "Xmas Twinkle"),
    *("Flow Stripe", "Wavesins", "Morse Code"),
    *("Fireworks Starburst", "Dancing Shadows", "Bouncing Balls", "Popcorn", "Drip"),
    *("Sinelon Rainbow", "Plasma", "Percent", "Ripple Rainbow", "Pacifica"),
    *PARTICLES,
}


@pytest.mark.parametrize("name", sorted(BY_NAME.keys() - ROAMING))
def test_a_palette_lies_along_the_strip(name: str) -> None:
    look: dict[str, Any] = {"palette": PALETTES["Rainbow"], "color1": BLACK}
    places = hues(draw("Blink", 0, **look))
    # The dot of Sinelon lies over a trail that is almost black, where rounding shifts the hue more.
    most = 7 if name == "Sinelon" else 5
    bright = set()
    for frame in film(name, 60, step=70, **look):
        for x, (color, hue) in enumerate(zip(frame, hues(frame), strict=True)):
            if max(color) > 100:
                bright.add(x)
                assert abs((hue - places[x] + 180) % 360 - 180) < most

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
        ("Two Dots", {"intensity": 0}),
        ("Two Dots", {"length": 5}),
        ("Lighthouse", {"intensity": 255}),
        ("Rolling Balls", {"intensity": 0}),
        ("Bouncing Balls", {"intensity": 0}),
        ("Bouncing Balls", {"intensity": 0, "length": 3}),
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


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"intensity": 0},
        {"intensity": 255},
        {"palette": PALETTES["* Color 1"], "length": 3},
        # What is dim on a dark strip is not on a light one.
        {"color1": BLACK, "color2": WHITE, "length": 12},
    ],
    ids=["usual", "intensity 0", "intensity 255", "one colour on 3 pixels", "dark on light"],
)
@pytest.mark.parametrize("name", BY_NAME)
def test_only_more_speed_makes_an_effect_pass_three_flashes_a_second(
    name: str, changes: dict[str, Any]
) -> None:
    assert most_flashes(film(name, 30, step=50, **{"color1": WHITE} | changes)) <= 3


@pytest.mark.parametrize("length", [1, 3, 8])
def test_no_effect_of_the_self_test_passes_three_flashes_a_second(length: int) -> None:
    strip = Strip(["a"])
    for code, spec in EFFECTS.items():
        strip.select(code)  # the settings of the effects before it stay, as far as it has none
        look = {field.name: getattr(strip.settings, field.name) for field in fields(Settings)}

        assert most_flashes(film(spec.meta.name, 10, step=50, length=length, **look)) <= 3


CROWDED = ["Fireworks Starburst", "Dancing Shadows", "Bouncing Balls", "Popcorn", "Drip"]
CROWDED += ["Ripple Rainbow", "Candle Multi"]


@pytest.mark.parametrize(
    ("name", "length"),
    [*product(CROWDED, [2, 5, 12, 20]), *product(sorted(PARTICLES), [2, 5, 12, 16])],
)
def test_as_many_lights_as_possible_do_not_flash_too_often_at_other_lengths(
    name: str, length: int
) -> None:
    look = {"length": length, "intensity": 255, "palette": PALETTES["* Color 1"], "color1": WHITE}

    assert most_flashes(film(name, 30, step=50, **look)) <= 3


@pytest.mark.parametrize("spec", NATIVES.values(), ids=lambda spec: spec.name)
def test_no_setting_makes_a_native_effect_flash_too_often(spec: NativeSpec) -> None:
    # As fast as it goes, on lights that answer at once.
    white, bands = PALETTES["* Color 1"], PALETTES["Rainbow Bands"]
    looks = [(Motion(0.1), 5, palette) for palette in PALETTES.values()]
    lengths = (length for length in (1, 2, 8, 12) if spec.least <= length <= spec.most)
    looks += [
        (Motion(0.1, direction), length, palette)
        for direction, length, palette in product(DIRECTIONS, lengths, (white, bands))
    ]
    # And as harsh as it gets.
    looks += [
        (Motion(0.1, softness=softness, depth=100, width=width), 8, palette)
        for softness, width, palette in product((0, 50, 100), (0, 1, 3), (white, bands))
    ]

    for motion, length, palette in looks:
        look, shortest = Settings(palette=palette, color1=WHITE), shortest_fade([0.01] * 10)
        on = Course(spec, look, motion, length=length, speed=5, shortest=shortest)
        phases = [tick * 0.05 / on.seconds_per_spot for tick in range(100)]
        frames = [
            tuple(seen(on.edge(lamp, phase).at(phase)) for lamp in range(length))
            for phase in phases
        ]
        assert most_flashes(frames) <= 2


def most_flashes(frames: list[Frame]) -> int:
    """Return how often the strip or one of its pixels flashes in any second, 50 ms a frame."""
    light = [[*map(luminance, frame)] for frame in frames]
    strip = [mean(frame) for frame in light]
    ends = [flashes(one) for one in (strip, *map(list, zip(*light, strict=True)))]
    return max(
        sum(start <= end < start + 20 for end in one) for one in ends for start in one or [0]
    )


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
        *("Aurora", "Stream", "Stream 2", "Rain", "Tetrix", "Fire Flicker", "Fairy"),
        *("Fairytwinkle", "ICU", "Fill Noise", "Noise 1", "Noise 2"),
        *("Twinklecat", "Glitter", "Solid Glitter", "Multi Comet", "Noise 3", "Noise 4"),
        *("Colortwinkles", "Meteor", "Ripple", "Halloween Eyes", "Fire 2012", "Fireworks 1D"),
        *("Rolling Balls",),
        *("Twinkleup", "Phased Noise", "Noise Pal", "TV Simulator", "Dynamic Smooth"),
        *("Xmas Twinkle", "Perlin Move"),
        *("Fireworks Starburst", "Dancing Shadows", "Candle", "Candle Multi", "Popcorn", "Drip"),
        "Ripple Rainbow",
        *PARTICLES - {"PS Hourglass", "PS Chase"},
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
        *(("Two Dots", "color3"), ("ICU", "color2"), ("Spots", "color2"), ("Spots Fade", "color2")),
        *(("Ripple", "color2"), ("Halloween Eyes", "color2"), ("Rolling Balls", "color2")),
        *(("Fireworks Starburst", "color2"), ("Bouncing Balls", "color2")),
        *(("Popcorn", "color2"), ("Drip", "color2")),
    ],
)
def test_overlay_leaves_the_background_unlit(name: str, background: str) -> None:
    painted, overlaid = (film(name, 30, **{background: BLUE}, check2=on) for on in (False, True))
    pairs = zip(sum(painted, ()), sum(overlaid, ()), strict=True)

    assert {over for color, over in pairs if color == BLUE} == {BLACK}


def test_the_settings_an_effect_is_given_are_all_of_them() -> None:
    assert {field.name for field in fields(Settings)} == set(OTHERS)


@pytest.mark.parametrize(
    ("name", "palette"),
    [
        *(("Sunrise", "Fire"), ("Sine", "Party"), ("Flow", "Party"), ("Washing Machine", "Party")),
        *(("Blends", "Party"), ("Dynamic Smooth", "Rainbow"), ("Xmas Twinkle", "C9")),
        *(("Flow Stripe", "Rainbow"), ("Morse Code", "Rainbow")),
        *(("Fireworks Starburst", "Rainbow"), ("Dancing Shadows", "Party")),
        *(("Sinelon Rainbow", "Rainbow"), ("Ripple Rainbow", "Rainbow")),
        *(("Aurora", "Aurora"), ("Pacifica", "Atlantica"), ("Fireworks", "Rainbow")),
        *(("Fireworks 1D", "Rainbow"), ("Shimmer", "Breeze"), ("Tetrix", "Rainbow")),
        *(("PS Chase", "Rainbow"), ("PS 1D Balance", "Analogous"), ("PS Hourglass", "Tertiary")),
        *(("PS Starburst", "C9 2"), ("PS Fire 1D", "Fire")),
        *(
            (name, "Party")
            for name in sorted(
                PARTICLES
                - {"PS Fire 1D", "PS Chase", "PS 1D Balance", "PS Hourglass", "PS Starburst"}
            )
        ),
    ],
)
def test_default_stands_for_a_palette_that_suits_the_effect(name: str, palette: str) -> None:
    films = [film(name, 20, speed=140, palette=index) for index in (0, PALETTES[palette])]

    assert films[0] == films[1]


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
        *("Sinelon", "Candle", "Candle Multi"),
    ],
)
def test_a_soft_edge_between_two_colours_is_never_white(name: str) -> None:
    # Straight through the middle, the way from yellow to blue is grey, which a bulb shows as white.
    frames = film(name, 18, step=20, color1=RGB(255, 255, 0), color2=BLUE, color3=RED)

    assert min(rgb_to_hsv(color).saturation for frame in frames for color in frame) > 90


@pytest.mark.parametrize("length", [1, 2, 3, 8])
@pytest.mark.parametrize("name", ["Scan Dual", "Scanner Dual", "Running Dual", "Sinelon Dual"])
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


@pytest.mark.parametrize("name", ["Colorloop", "Colorful"])
def test_the_saturation_takes_out_the_white(name: str) -> None:
    white, pale, full, more = (
        rgb_to_hsv(draw(name, 0, intensity=value)[0]).saturation for value in (0, 64, 128, 255)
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


@pytest.mark.parametrize(
    ("name", "dual"),
    [("Scanner", {"check1": True}), ("Scanner Dual", {}), ("Sinelon Dual", {})],
)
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


@pytest.mark.parametrize("name", ["Twinklefox", "Twinklecat"])
def test_every_twinkle_has_a_colour_of_its_own(name: str) -> None:
    frames = film(name, 60, palette=PALETTES["Rainbow"])
    bright = [color for frame in frames for color in frame if max(color) > 200]

    assert len({round(rgb_to_hsv(color).hue / 30) % 12 for color in bright}) > 8
    assert sum(len({round(hue / 30) for hue in hues(frame)}) > 2 for frame in frames) > 200


def test_the_twinkle_rate_is_how_often_the_pixels_light_up() -> None:
    shares = [dark(film("Twinklefox", 300, step=500, intensity=v)) for v in (0, 128, 255)]

    assert shares == pytest.approx([1, 0.5, 0], abs=0.07)


@pytest.mark.parametrize("name", ["Twinklefox", "Twinklecat"])
def test_the_background_of_a_twinkle_glows_dimly_in_the_second_colour(name: str) -> None:
    frames = film(name, 5, intensity=0, color2=WHITE)

    ((color,),) = {tuple(set(frame)) for frame in frames}
    assert level(color) == pytest.approx(level(RGB(16, 16, 16)), abs=0.02)


@pytest.mark.parametrize("name", ["Twinklefox", "Twinklecat"])
def test_a_cool_twinkle_gets_redder_the_darker_it_is(name: str) -> None:
    usual, cool = (
        [color for turn in turns(name, color1=WHITE, check1=on) for color in turn]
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


# --- Blink Rainbow and Colorful -------------------------------------------------------------------


@pytest.mark.parametrize("duration", [0, 64, 192])
def test_blink_rainbow_blinks_like_blink(duration: int) -> None:
    rainbow, plain = (
        film(name, 26, step=26, intensity=duration, color2=WHITE)
        for name in ("Blink Rainbow", "Blink")
    )

    assert [where(frame, WHITE) for frame in rainbow] == [where(frame, WHITE) for frame in plain]


def test_blink_rainbow_shows_one_colour_of_the_rainbow_after_the_other() -> None:
    frames = film("Blink Rainbow", 26, step=26)

    assert all(len(set(frame)) == 1 for frame in frames)
    assert variety([frame[0] for frame in frames if frame[0] != BLACK]) == 12
    assert draw("Blink Rainbow", 6000) == draw("Blink Rainbow", 0)


def test_colorful_moves_a_pattern_of_four_colours_to_the_start() -> None:
    first = draw("Colorful", 0)

    assert hues(first) == pytest.approx([0, 45, 120, 205] * 2, abs=10)
    assert draw("Colorful", 1050) == shifted(first, -1)
    assert draw("Colorful", 4 * 1050) == first


def test_colorful_rests_between_two_steps() -> None:
    frames = film("Colorful", 10.5, step=10)

    still = sum(before == after for before, after in pairwise(frames))
    assert still / len(frames) == pytest.approx(0.7, abs=0.02)


def test_colorful_takes_four_colours_from_places_all_over_a_palette() -> None:
    palette = draw("Blink", 0, length=17, palette=PALETTES["Rainbow"])

    assert draw("Colorful", 0, palette=PALETTES["Rainbow"]) == palette[::5] * 2


# --- Stream, Stream 2 and Rain --------------------------------------------------------------------


@pytest.mark.parametrize(("intensity", "width"), [(0, 32), (64, 16), (128, 8), (192, 4)])
def test_the_zone_size_of_stream_makes_its_bands_narrower(intensity: int, width: int) -> None:
    frame = draw("Stream", 0, length=160, intensity=intensity)

    assert [len(list(band)) for _, band in groupby(frame)] == [width] * (160 // width)


@pytest.mark.parametrize("name", ["Stream", "Stream 2"])
def test_the_bands_of_a_stream_flow_to_the_end(name: str) -> None:
    before, between, after = (draw(name, ms, length=60) for ms in (0, 200, 400))

    assert after[1:] == before[:-1]
    assert between not in (before, after)


def test_two_bands_of_stream_side_by_side_never_look_alike() -> None:
    bands = [color for color, _ in groupby(draw("Stream", 0, length=8000))]

    assert len(bands) == 1000
    assert variety(bands) == 12


def test_stream_2_changes_red_green_and_blue_one_by_one() -> None:
    frame = draw("Stream 2", 0, length=3000)
    changes = [sum(map(int.__ne__, *pair)) for pair in pairwise(frame) if pair[0] != pair[1]]

    assert 3000 / len(changes) == pytest.approx(4.6, abs=0.4)
    assert changes.count(1) / len(changes) > 0.9
    assert min(map(min, zip(*frame, strict=True))) < 10
    assert max(map(max, zip(*frame, strict=True))) > 245


def test_a_drop_of_rain_falls_to_the_start_and_fades() -> None:
    frames = film("Rain", 900, step=50, length=12, intensity=0, color1=WHITE)
    tops = [max((level(color), x) for x, color in enumerate(frame)) for frame in frames]
    births = [
        i
        for i, (before, now) in enumerate(pairwise(frames), 1)
        # High up on a dark strip, and nothing else follows until it is dark again.
        if lit(now) and not lit(before) and tops[i][1] in (9, 10) and not lit(frames[i + 48])
    ]
    alone = [i for i in births if all(b[0] < a[0] + 0.1 for a, b in pairwise(tops[i : i + 48]))]

    assert len(alone) >= 8
    for i in alone:
        assert tops[i][0] > 0.9
        assert 0.35 < level(frames[i][tops[i][1] + 1]) < 0.55  # its glow
        assert 0.35 < tops[i + 24][0] < 0.6
        assert tops[i][1] - tops[i + 24][1] in (4, 5)


def test_rain_spawns_drops_everywhere_in_many_colours() -> None:
    frames = film("Rain", 300, step=300, length=20, palette=PALETTES["Rainbow"])
    bright = [(x, color) for frame in frames for x, color in enumerate(frame) if max(color) > 150]

    assert {x for x, _ in bright} == set(range(20))
    assert variety([color for _, color in bright]) == 12


def test_the_spawning_rate_of_rain_adds_drops() -> None:
    shares = [dark(film("Rain", 60, length=40, intensity=value)) for value in (0, 128, 255)]

    assert shares == sorted(shares, reverse=True)
    assert shares[0] > 0.6 > 0.2 > shares[2]


# --- Pride 2015 and Colorwaves --------------------------------------------------------------------


def dips(frame: Frame) -> int:
    """Return how often a strip gets darker and lighter again on the way to its end."""
    light = [max(color) for color in frame]
    falls = [after < before for before, after in pairwise(light) if after != before]
    return sum(falling and not still for falling, still in pairwise(falls))


def test_pride_shows_the_rainbow_now_wider_and_now_narrower() -> None:
    rainbows = [turned(frame) / 360 for frame in film("Pride 2015", 127, step=1000, length=100)]

    assert rainbows[0] == max(rainbows) == pytest.approx(4.55, abs=0.05)
    assert min(rainbows) == pytest.approx(0, abs=0.05)
    assert max(abs(after - before) for before, after in pairwise(rainbows)) < 0.2


@pytest.mark.parametrize("length", [2, 3, 8, 20])
def test_a_short_strip_shows_the_whole_rainbow_of_pride_too(length: int) -> None:
    frame = draw("Pride 2015", 0, length=length)

    assert [(hue - hues(frame)[0]) % 360 for hue in hues(frame)] == pytest.approx(
        [360 * x / length for x in range(length)], abs=5
    )


def test_the_rainbow_of_pride_moves_to_the_start() -> None:
    frames = [draw("Pride 2015", ms, length=5) for ms in range(0, 2200, 50)]
    turns = [turned((before[0], after[0])) for before, after in pairwise(frames)]

    assert min(turns) > 0
    assert turned(frames[0]) > 0  # so what the second pixel shows now comes to the first
    assert sum(turns) == pytest.approx(360, abs=15)


@pytest.mark.parametrize("name", ["Pride 2015", "Colorwaves"])
def test_fine_waves_of_brightness_run_through_the_colours(name: str) -> None:
    look = {"length": 100, "palette": PALETTES["* Color 1"], "color1": WHITE}
    frames = film(name, 100, step=2000, **look)
    lights = [[max(color) for color in frame] for frame in frames]

    assert min(map(dips, frames)) == 10
    assert max(map(dips, frames)) == 15
    assert all(max(light) > 240 for light in lights)
    assert 90 < min(map(min, lights)) < 130


@pytest.mark.parametrize("name", ["Pride 2015", "Colorwaves"])
def test_the_waves_of_brightness_run_to_the_start(name: str) -> None:
    look = {"length": 11, "palette": PALETTES["* Color 1"], "color1": WHITE}
    before, after = ([max(color) for color in draw(name, ms, **look)] for ms in (0, 82.5))
    ways = {by: correlation(before[1 + by : 10 + by], after[1:10]) for by in (-1, 0, 1)}

    assert max(ways, key=ways.__getitem__) == 1
    assert ways[1] > 0.99


def test_colorwaves_goes_there_and_back_through_the_first_half_of_a_palette() -> None:
    frames = film("Colorwaves", 6, step=20, palette=PALETTES["Rainbow"])
    shown = [hues(frame)[0] for frame in frames]
    turns = [turned((before[0], after[0])) for before, after in pairwise(frames)]

    assert min(shown) < 5
    assert 145 < max(shown) < 160  # a greenish blue, half-way from red to red
    assert sum(turns) == pytest.approx(0, abs=160)
    assert sum(map(abs, turns)) == pytest.approx(5 * 2 * 151, abs=60)


def test_a_short_strip_shows_half_a_palette_of_colorwaves_too() -> None:
    shown = hues(draw("Colorwaves", 0, palette=PALETTES["Rainbow"]))

    assert shown == sorted(shown)
    assert shown[-1] > 120


def test_the_hue_of_colorwaves_is_how_much_the_colours_change_along_the_strip() -> None:
    def turns(value: int) -> int:
        """Return how often the colours come back on the way along the strip."""
        look = {"length": 200, "palette": PALETTES["Rainbow"], "intensity": value}
        reddish = [hue < 40 for hue in hues(draw("Colorwaves", 0, **look))]
        return sum(now for now, _ in groupby(reddish)) - 1

    assert [turns(value) for value in (0, 64, 128, 192)] == [1, 2, 4, 8]


# --- Tetrix ---------------------------------------------------------------------------------------

DROP_MS = 75  # the time in which a brick falls one pixel at a speed of 128


@pytest.mark.parametrize(("intensity", "width"), [(0, 1), (64, 2), (128, 4), (192, 8), (255, 16)])
def test_the_bricks_of_tetrix_fall_to_the_start_one_after_another(
    intensity: int, width: int
) -> None:
    look: dict[str, Any] = {"length": 32, "speed": 128, "intensity": intensity}
    look |= {"color1": RED, "color2": BLUE, "palette": PALETTES["* Color 1"]}
    ways = [32 - bottom for bottom in range(0, 32, width)]

    for number, way in enumerate(ways):
        bottom, start = number * width, sum(ways[:number]) * DROP_MS
        for fallen in {1, way // 2, way - 1}:
            top = bottom + way - fallen  # where the falling brick begins
            stacked = [*range(bottom), *range(top, min(top + width, 32))]
            assert where(draw("Tetrix", start + fallen * DROP_MS, **look), RED) == stacked


def test_a_full_tetrix_fades_out_and_starts_over() -> None:
    fill = sum(range(1, 9)) * DROP_MS
    look = {"intensity": 0, "palette": PALETTES["* Color 1"], "color1": WHITE}
    frames = film("Tetrix", 4 * 5, step=20, speed=128, **look)
    full = frames.index((WHITE,) * 8) * 20
    levels = [level(frame[0]) for frame in frames[full // 20 :]]
    empty = levels.index(0)

    assert full == pytest.approx(fill, abs=20)
    assert all(len(set(frame)) == 1 for frame in frames[full // 20 : full // 20 + empty])
    assert levels[:empty] == sorted(levels[:empty], reverse=True)
    assert empty * 20 == pytest.approx(1000, abs=40)
    assert draw("Tetrix", fill + 1500 + 800, speed=128) != draw("Tetrix", 800, speed=128)


def test_one_color_makes_all_bricks_of_tetrix_alike() -> None:
    fill = sum(range(1, 9)) * DROP_MS
    many, one = (
        [draw("Tetrix", r * (fill + 1500) + fill, speed=128, check1=on) for r in range(6)]
        for on in (False, True)
    )

    assert all(len(set(frame)) == 8 for frame in many)
    assert all(len(set(frame)) == 1 for frame in one)
    assert len(set(one)) == 6


# --- Fire Flicker, Fairy and Fairytwinkle ---------------------------------------------------------


@pytest.mark.parametrize(("intensity", "lowest"), [(0, 1), (128, 0.9), (255, 0.8)])
def test_the_intensity_of_fire_flicker_is_how_dark_a_pixel_gets(
    intensity: int, lowest: float
) -> None:
    frames = film("Fire Flicker", 170, step=170, intensity=intensity)
    levels = [level(color) / level(RGB(255, 160, 0)) for frame in frames for color in frame]

    assert (min(levels), max(levels)) == pytest.approx((lowest, 1), abs=0.01)
    assert mean(levels) == pytest.approx((1 + lowest) / 2, abs=0.01)


def test_every_pixel_of_fire_flicker_flickers_on_its_own() -> None:
    frames = film("Fire Flicker", 17, step=170, color1=WHITE)
    one, other = ([level(frame[x]) for frame in frames] for x in (3, 4))

    assert draw("Fire Flicker", 171) == draw("Fire Flicker", 339) != draw("Fire Flicker", 341)
    assert abs(correlation(one, other)) < 0.25


@pytest.mark.parametrize(("intensity", "every"), [(0, 8), (64, 6), (128, 5), (255, 2)])
def test_the_flashers_of_fairy_are_evenly_spread(intensity: int, every: int) -> None:
    frames = film("Fairy", 8, step=50, length=40, intensity=intensity, color2=BLUE)
    flashers = [x for x, colors in enumerate(zip(*frames, strict=True)) if len(set(colors)) > 1]

    assert flashers == list(range(0, 40, every))
    assert all(BLUE in colors for colors in list(zip(*frames, strict=True))[::every])


def test_a_flasher_of_fairy_goes_out_for_a_moment_in_every_turn() -> None:
    colors = [frame[0] for frame in film("Fairy", 150, step=10, color1=WHITE)]
    out = [len(list(dip)) * 10 for off, dip in groupby(color == BLACK for color in colors) if off]

    assert len(out) == pytest.approx(100, abs=1)
    assert 110 <= min(out) < 140
    assert 380 < max(out) <= 430


@pytest.mark.parametrize("name", ["Fairy", "Fairytwinkle"])
def test_every_pixel_has_a_colour_of_its_own(name: str) -> None:
    look = {"length": 40, "intensity": 0, "palette": PALETTES["Rainbow"]}
    first, later = (draw(name, ms, **look)[1:20] for ms in (0, 600_000))

    assert first == later
    assert variety(first) > 7


@pytest.mark.parametrize("name", ["Fairy", "Fairytwinkle"])
def test_the_pixels_do_not_go_out_in_step(name: str) -> None:
    frames = film(name, 60, step=50, length=200, intensity=255, color1=WHITE)

    assert all(BLACK in frame for frame in frames)


def test_fairytwinkle_is_lit_except_for_pixels_that_die_away_and_come_back() -> None:
    colors = [frame[0] for frame in film("Fairytwinkle", 360, step=10, color1=WHITE)]
    levels = [level(color) for color in colors]
    whole = colors.count(WHITE) / len(colors)
    falls = [sum(1 for _ in g) for d, g in groupby(b < a for a, b in pairwise(levels)) if d]
    rises = [sum(1 for _ in g) for d, g in groupby(b > a for a, b in pairwise(levels)) if d]
    dark = [sum(1 for _ in g) * 10 for off, g in groupby(c == BLACK for c in colors) if off]

    assert whole == pytest.approx(0.85, abs=0.03)
    assert median(falls) == pytest.approx(33, abs=2)
    assert median(rises) == pytest.approx(17, abs=2)
    assert 290 <= min(dark) < 400
    assert 700 < max(dark) <= 860


@pytest.mark.parametrize(("intensity", "times"), [(0, 0), (64, 25), (128, 50), (255, 100)])
def test_the_intensity_of_fairytwinkle_is_how_often_a_pixel_dies_away(
    intensity: int, times: int
) -> None:
    frames = film("Fairytwinkle", 360, step=50, color1=WHITE, intensity=intensity)
    courses = zip(*frames, strict=True)
    counts = [sum(off for off, _ in groupby(c == BLACK for c in colors)) for colors in courses]

    assert mean(counts) == pytest.approx(times, abs=5)


# --- Two Dots, ICU and Oscillate ------------------------------------------------------------------


@pytest.mark.parametrize(("intensity", "size"), [(0, 1), (64, 12), (128, 25), (255, 50)])
def test_two_dots_run_to_the_end_half_a_strip_apart(intensity: int, size: int) -> None:
    look = {"length": 100, "intensity": intensity, "color1": RED, "color2": BLUE, "color3": GREEN}
    for ms, end in ((0, 0), (445, 25), (890, 50), (1780, 0)):
        frame = draw("Two Dots", ms, **look)
        first = [(end - 1 - i) % 100 for i in range(size)]
        second = [(end + 49 - i) % 100 for i in range(size)]

        assert abs(len(where(frame, RED)) - size) <= 1
        assert set(where(frame, RED)) <= set(first)
        assert set(where(frame, BLUE)) <= set(second)
        assert len(where(frame, GREEN)) >= 100 - 2 * size - 2


def test_a_single_bulb_shows_both_dots_in_turn() -> None:
    frames = film("Two Dots", 3.56, step=89, length=1, color1=RED, color2=BLUE)
    pure = [frame[0] for frame in frames if frame[0] in (RED, BLUE)]

    assert [color for color, _ in groupby(pure)] in ([RED, BLUE] * 2, [BLUE, RED] * 2)


def eyes(frames: list[Frame]) -> list[tuple[int, ...]]:
    """Return where the eyes of ICU are whenever they rest, one place after the other."""
    places = [tuple(where(frame, WHITE)) for frame in frames]
    return [place for place, stay in groupby(places) if place and len(list(stay)) > 5]


@pytest.mark.parametrize(("intensity", "apart"), [(0, 99), (64, 94), (128, 50), (192, 6), (255, 2)])
def test_the_intensity_of_icu_is_how_close_together_its_eyes_are(
    intensity: int, apart: int
) -> None:
    look = {"length": 100, "intensity": intensity, "color1": WHITE}
    places = eyes(film("ICU", 60, step=50, **look))

    assert {right - left for left, right in places} == {apart}


def test_icu_looks_at_one_random_place_after_the_other() -> None:
    frames = film("ICU", 300, step=50, length=20, color1=WHITE)
    left = {place[0] for place in eyes(frames)}

    assert left == set(range(10))
    assert all(sum(map(luminance, frame)) > 1.7 or not lit(frame) for frame in frames)


def test_the_eyes_of_icu_blink_while_they_rest() -> None:
    frames = film("ICU", 300, step=20, length=20, color1=WHITE)
    blinks = [i for i, (a, b) in enumerate(pairwise(frames)) if lit(a) and not lit(b)]

    assert len(blinks) == pytest.approx(100, abs=2)
    assert all(frames[i] == frames[i + 7] for i in blinks[:-1])
    assert all(not lit(frames[i + 6]) for i in blinks[:-1])


@pytest.mark.parametrize("speed", [64, 128, 192])
def test_a_blink_of_icu_lasts_equally_long_at_any_speed(speed: int) -> None:
    frames = film("ICU", 60, step=10, length=20, color1=WHITE, speed=speed)
    blinks = [len(list(blink)) * 10 for dark, blink in groupby(not lit(f) for f in frames) if dark]

    assert set(blinks) == {120}


@pytest.mark.parametrize("length", [20, 100])
def test_the_eyes_of_icu_run_evenly_and_rest_for_most_of_the_time(length: int) -> None:
    ways = []
    for turn in range(1, 20):
        look = {"length": length, "color1": WHITE}
        frames = [draw("ICU", turn * 3000 + ms, **look) for ms in range(0, 3000, 50)]
        rest = next(frame for frame in reversed(frames) if lit(frame))
        way = abs(lit(frames[0])[0] - lit(rest)[0])

        ways.append(way)
        assert frames.index(rest) * 50 == pytest.approx(min(way * 150, 1800), abs=50)
    assert max(ways) > length / 3


def test_the_eyes_of_icu_take_the_colours_of_their_places() -> None:
    rainbow = draw("Blink", 0, palette=PALETTES["Rainbow"])

    for frame in film("ICU", 60, step=1000, palette=PALETTES["Rainbow"]):
        assert all(frame[x] == rainbow[x] for x in lit(frame))


def ways(name: str, color: RGB, seconds: float, step: int, **changes: Any) -> list[int]:
    """Return where the first pixel in this colour is in each frame."""
    frames = film(name, seconds, step=step, **changes)
    return [where(frame, color)[0] for frame in frames]


def test_the_areas_of_oscillate_swing_between_the_ends() -> None:
    look: dict[str, Any] = {"length": 100, "color1": BLACK, "color2": BLACK, "color3": BLACK}
    slow, fast, third = (
        ways("Oscillate", RED, 54, 270, **look | {color: RED})
        for color in ("color1", "color2", "color3")
    )

    for places, pace in ((slow, 1), (fast, 2), (third, 1)):
        steps = Counter(abs(after - before) for before, after in pairwise(places))
        assert steps.most_common(1)[0][0] == pace
        assert min(places) == 0
        assert max(places) == pytest.approx(87, abs=2)
    assert len({slow[0], fast[0], third[0]}) == 3


def test_an_area_of_oscillate_covers_a_quarter_of_the_strip() -> None:
    for length in (4, 8, 100):
        frame = draw("Oscillate", 540, length=length, color1=WHITE)

        assert sum(map(luminance, frame)) == pytest.approx(length / 4, rel=0.05)


@pytest.mark.parametrize("length", [1, 2, 3])
def test_an_area_of_oscillate_lights_a_whole_bulb_on_a_very_short_strip(length: int) -> None:
    frames = film("Oscillate", 60, length=length, color1=WHITE)

    assert max(map(luminance, sum(frames, ()))) > 0.9
    assert (BLACK,) * length in frames


def test_oscillate_combines_the_colours_where_they_touch() -> None:
    frames = film("Oscillate", 60, length=100, color1=RED, color2=BLUE)
    colors = {color for frame in frames for color in frame}
    both = [color for color in colors if color.red > 80 and color.blue > 80]

    assert {RED, BLUE, BLACK} <= colors
    assert both
    assert max(color.green for color in both) < 100


def test_an_area_of_oscillate_without_a_colour_leaves_no_shadow() -> None:
    frames = film("Oscillate", 60, length=100, color1=RED, color3=BLACK)
    alone = [color for frame in frames for color in frame if color.red and not color.blue]

    assert alone.count(RED) / len(alone) > 0.9


# --- Palette and Bpm ------------------------------------------------------------------------------

STILL: dict[str, Any] = {"check1": False, "speed": 0, "palette": PALETTES["Rainbow"]}


def test_palette_shows_a_palette_once_along_the_strip() -> None:
    frame = draw("Palette", 5000, length=100, **STILL)

    assert turned((*frame, frame[0])) == pytest.approx(360)
    assert frame == draw("Palette", 0, length=100, **STILL)


def test_the_shift_of_palette_is_where_it_begins_or_how_fast_it_moves() -> None:
    first, half = (draw("Palette", 0, **STILL | {"speed": shift}) for shift in (0, 128))
    moving = {"palette": PALETTES["Rainbow"], "speed": 128}

    assert half == shifted(first, 4)
    assert draw("Palette", 4400 / 8, **moving) == shifted(draw("Palette", 0, **moving), 1)
    assert draw("Palette", 4400 / 8, **moving | {"speed": 192}) == draw("Palette", 1100, **moving)


def test_the_size_of_palette_is_how_often_it_fits_on_the_strip() -> None:
    once, twice = (draw("Palette", 0, length=40, **STILL, intensity=v) for v in (112, 176))
    half = draw("Palette", 0, length=40, **STILL, intensity=48)

    assert twice[:20] == twice[20:]
    assert hues(half)[0] == pytest.approx(hues(once)[10], abs=6)
    assert hues(half)[-1] == pytest.approx(hues(once)[29], abs=6)


def test_the_rotation_of_palette_turns_it_round_until_it_runs_backwards() -> None:
    straight, half, across, back = (
        draw("Palette", 0, length=100, **STILL, custom1=rotation) for rotation in (0, 85, 128, 255)
    )

    assert half == draw("Palette", 0, length=100, **STILL, intensity=48)  # half as many colours
    assert max(hues(across)) - min(hues(across)) < 4
    assert turned(back) == pytest.approx(-turned(straight), abs=2)


def test_an_animated_rotation_of_palette_goes_on_and_on() -> None:
    look = {"length": 100, **STILL, "check2": True, "custom1": 128}
    spans = [turned(draw("Palette", ms, **look)) for ms in range(0, 10_001, 500)]

    assert spans[0] == pytest.approx(spans[-1], abs=1)
    assert min(spans) == pytest.approx(-max(spans), abs=2)
    assert sum((before > 0) != (after > 0) for before, after in pairwise(spans)) == 2
    # Half-way there is one colour, however fast the palette moves.
    assert len(set(draw("Palette", 2500, **look | {"check1": True, "speed": 255}))) == 1


@pytest.mark.parametrize("speed", [64, 128])
def test_the_speed_of_bpm_is_its_beats_per_minute(speed: int) -> None:
    look = {"speed": speed, "palette": PALETTES["* Color 1"], "color1": WHITE, "length": 1}
    beat = 60_000 / speed
    first = course([draw("Bpm", ms * beat / 50, **look) for ms in range(50)])
    second = course([draw("Bpm", beat + ms * beat / 50, **look) for ms in range(50)])
    half = course([draw("Bpm", beat / 2 + ms * beat / 50, **look) for ms in range(50)])

    assert first == pytest.approx(second, abs=0.02)
    assert max(abs(one - other) for one, other in zip(first, half, strict=True)) > 0.3


def test_the_pulses_of_bpm_are_teeth_that_swing_to_and_fro() -> None:
    look = {"length": 100, "palette": PALETTES["* Color 1"], "color1": WHITE}
    steps = [
        [after - before for before, after in pairwise(map(level, frame))]
        for frame in film("Bpm", 1, step=20, **look)
    ]
    falls = [[x for x, step in enumerate(one) if step < 0] for one in steps]
    edges = [fall[len(fall) // 2] for fall in falls if fall[-1] - fall[0] > 75]

    assert all(12 <= len(fall) <= 19 for fall in falls)  # it falls on a small part of the way
    assert len({x // 26 for fall in falls for x in fall}) == 4
    assert max(edges) - min(edges) > 10


def test_a_short_strip_shows_one_tooth_of_bpm() -> None:
    look = {"palette": PALETTES["* Color 1"], "color1": WHITE}
    levels = [level(color) for color in draw("Bpm", 0, **look)]

    assert levels[:7] == sorted(levels[:7])
    assert levels[0] < 0.3
    assert levels[6] > 0.95
    assert levels[7] < 0.6


def test_the_light_of_bpm_swings_between_two_bulbs_once_in_a_beat() -> None:
    look = {"length": 2, "palette": PALETTES["* Color 1"], "color1": WHITE, "speed": 128}
    levels = [tuple(map(level, frame)) for frame in film("Bpm", 60 / 128, step=5, **look)]
    left, right = (levels.index(max(levels, key=lambda pair: pair[x])) for x in (0, 1))

    assert levels[left] == pytest.approx((0.92, 0.28), abs=0.01)
    assert levels[right] == pytest.approx((0.28, 0.92), abs=0.01)
    assert abs(left - right) * 5 == pytest.approx(30_000 / 128, abs=10)
    assert {round(sum(pair), 2) for pair in levels} == {1.2}


def test_bpm_moves_its_palette_to_the_start() -> None:
    look = {"palette": PALETTES["Rainbow"], "speed": 128, "length": 12}
    before, after = draw("Bpm", 0, **look)[1:], draw("Bpm", 5100 / 12, **look)[:-1]
    turns = [turned(pair) for pair in zip(before, after, strict=True)]

    assert all(abs(turn) < 6 for turn in turns)


# --- the noise effects ----------------------------------------------------------------------------

GREYS = {"palette": PALETTES["* Color Gradient"], "color2": RGB(99, 99, 99), "color1": WHITE}


def alike(name: str, pixels: int, ms: float = 0) -> float:
    """Return how alike the light of two pixels is, so far apart and with this time between them."""
    moments = range(0, 400_000, 4000)
    pairs = [
        (level(before[x]), level(after[x + pixels]))
        for moment in moments
        for before in [draw(name, moment, length=64, speed=128, **GREYS)]
        for after in [draw(name, moment + ms, length=64, speed=128, **GREYS)]
        for x in (0, 13, 26)
    ]
    return correlation(*zip(*pairs, strict=True))


def test_every_pixel_of_fill_noise_changes_softly_on_its_own() -> None:
    assert alike("Fill Noise", 0, 200) > 0.9
    assert abs(alike("Fill Noise", 1)) < 0.2
    assert abs(alike("Fill Noise", 0, 4000)) < 0.2


def test_noise_1_has_large_shapes_that_change_in_place() -> None:
    assert alike("Noise 1", 6) > 0.8  # a tenth of the strip away
    assert abs(alike("Noise 1", 37)) < 0.25
    assert alike("Noise 1", 0, 100) > 0.9
    assert 0.3 < alike("Noise 1", 0, 700) < 0.6
    assert abs(alike("Noise 1", 0, 2800)) < 0.25


def moved(name: str, ms: float, later: float) -> int:
    """Return by how many of 100 pixels the light has moved to the start after this time."""
    look = {"length": 100, "speed": 128, **GREYS}
    before, after = ([*map(level, draw(name, at, **look))] for at in (ms, ms + later))
    return max(range(-20, 21), key=lambda by: correlation(before[20 + by : 80 + by], after[20:80]))


def test_the_shapes_of_noise_1_sway() -> None:
    there = [moved("Noise 1", turn * 8000, 300) for turn in range(20)]
    back = [moved("Noise 1", (turn + 0.5) * 8000, 300) for turn in range(20)]

    assert median(there) > 2
    assert median(back) < -2


def test_noise_2_runs_to_the_start_in_small_shapes() -> None:
    assert {moved("Noise 2", ms, 500) for ms in range(0, 20_000, 1000)} <= {11, 12, 13}
    assert alike("Noise 2", 1) > 0.9
    assert abs(alike("Noise 2", 16)) < 0.25


def test_noise_3_has_small_shapes_that_change_in_place() -> None:
    assert alike("Noise 3", 2) > 0.8
    assert 0.3 < alike("Noise 3", 6) < 0.65  # a tenth of the strip away
    assert abs(alike("Noise 3", 21)) < 0.25
    assert alike("Noise 3", 0, 100) > 0.9
    assert 0.3 < alike("Noise 3", 0, 450) < 0.65
    assert abs(alike("Noise 3", 0, 1300)) < 0.25
    assert abs(mean(moved("Noise 3", ms, 200) for ms in range(0, 40_000, 1000))) < 0.5


def test_every_pixel_of_noise_4_changes_on_its_own_and_faster_than_in_fill_noise() -> None:
    assert abs(alike("Noise 4", 1)) < 0.2
    assert alike("Noise 4", 0, 100) > 0.9
    assert 0.5 < alike("Noise 4", 0, 450) < 0.77
    assert abs(alike("Noise 4", 0, 2000)) < 0.2
    assert alike("Noise 4", 0, 700) < alike("Fill Noise", 0, 700) - 0.1


# --- Aurora ---------------------------------------------------------------------------------------


def test_a_wave_of_aurora_swells_and_fades_while_it_moves() -> None:
    frames = film("Aurora", 600, length=100, speed=128, intensity=0, color1=WHITE)
    lives = [list(life) for alight, life in groupby(frames, key=lambda f: bool(lit(f))) if alight]
    whole = [life for life in lives[1:-1] if min(map(min, map(lit, life))) > 0]
    whole = [life for life in whole if max(map(max, map(lit, life))) < 99]

    assert all(dots(frame) <= 1 for frame in frames)
    assert len(lives) > 60
    assert len(whole) > 5
    for life in whole:
        light = [max(map(level, frame)) for frame in life]
        places = [mean(lit(frame)) for frame in life]
        assert 0.3 < light.index(max(light)) / len(light) < 0.7
        assert abs(places[-1] - places[0]) > 10


def test_the_waves_of_aurora_run_both_ways() -> None:
    frames = film("Aurora", 300, step=100, length=100, speed=128, intensity=0, color1=WHITE)
    places = [mean(lit(frame)) if lit(frame) else None for frame in frames]
    ways = Counter(b > a for a, b in pairwise(places) if a and b and a != b)

    assert min(ways.values()) > 0.2 * sum(ways.values())


def test_the_intensity_of_aurora_is_the_number_of_its_waves() -> None:
    shares = [
        dark(film("Aurora", 120, step=500, length=100, intensity=value)) for value in (0, 128, 255)
    ]

    assert shares == sorted(shares, reverse=True)
    assert shares[0] > 0.7 > 0.4 > shares[2]


def test_the_light_of_two_waves_of_aurora_adds_up() -> None:
    look = {
        "color1": RED,
        "color2": GREEN,
        "color3": BLUE,
        "palette": PALETTES["* Colors Only"],
        "length": 30,
    }
    colors = {color for frame in film("Aurora", 300, step=500, **look) for color in frame}

    assert any(min(color[:2]) > 150 for color in colors)  # yellow, from red and green
    assert {max(range(3), key=color.__getitem__) for color in colors if color != BLACK} == {0, 1, 2}

    white = {"palette": PALETTES["* Color 1"], "color1": WHITE, "speed": 128}
    one, many = (film("Aurora", 300, intensity=value, **white) for value in (0, 255))
    assert max(map(max, sum(one, ()))) < 220
    assert WHITE in sum(many, ())


def test_the_waves_of_aurora_do_not_come_and_go_together() -> None:
    white = {"palette": PALETTES["* Color 1"], "color1": WHITE, "speed": 128}
    frames = film("Aurora", 120, intensity=255, **white)

    assert min(sum(map(luminance, frame)) for frame in frames) > 0.1


# --- the solid patterns and Railway ---------------------------------------------------------------


@pytest.mark.parametrize(("front", "back"), [(0, 0), (1, 2), (2, 0), (9, 29)])
def test_the_sliders_of_solid_pattern_are_how_many_pixels_have_each_colour(
    front: int, back: int
) -> None:
    look = {"length": 80, "speed": front, "intensity": back, "color1": RED, "color2": BLUE}
    pattern = (RED,) * (front + 1) + (BLUE,) * (back + 1)

    assert draw("Solid Pattern", 0, **look) == (pattern * 40)[:80]


def test_a_new_solid_pattern_has_a_foreground_that_fills_a_whole_strip() -> None:
    assert set(draw("Solid Pattern", 0, length=100, color1=RED, color2=BLUE)) == {RED}


@pytest.mark.parametrize(("intensity", "size"), [(0, 1), (86, 3), (128, 5), (255, 8)])
def test_the_size_of_solid_pattern_tri_is_how_many_pixels_each_colour_gets(
    intensity: int, size: int
) -> None:
    look = {"length": 48, "intensity": intensity, "color1": RED, "color2": GREEN, "color3": BLUE}
    pattern = (RED,) * size + (GREEN,) * size + (BLUE,) * size

    assert draw("Solid Pattern Tri", 0, **look) == (pattern * 16)[:48]


@pytest.mark.parametrize("name", ["Solid Pattern", "Solid Pattern Tri"])
def test_a_solid_pattern_stands_still(name: str) -> None:
    assert len(set(film(name, 60, speed=1, intensity=1, color2=BLUE))) == 1


SWAP_MS = 5500  # the time from one swap of Railway to the next


def test_neighbours_in_railway_have_two_colours_and_swap_them() -> None:
    frames = [draw("Railway", SWAP_MS * i, color1=RED, color2=BLUE) for i in range(4)]

    assert frames == [(RED, BLUE) * 4, (BLUE, RED) * 4] * 2


@pytest.mark.parametrize(("intensity", "share"), [(0, 0), (64, 0.25), (128, 0.5), (255, 1)])
def test_the_smoothness_of_railway_is_how_much_of_the_time_it_changes(
    intensity: int, share: float
) -> None:
    look = {"intensity": intensity, "palette": PALETTES["Rainbow"]}
    frames = film("Railway", 4 * SWAP_MS / 1000, step=SWAP_MS // 100, **look)
    changes = [before != after for before, after in pairwise(frames)]

    assert mean(changes) == pytest.approx(share, abs=0.02)
    assert sum(changes) >= 3  # it always swaps


def test_a_pixel_of_railway_goes_through_the_whole_palette_to_the_other_colour() -> None:
    frames = film("Railway", 5.5, step=50, palette=PALETTES["Rainbow"], intensity=255)
    even, odd = (
        sum(turned((before[x], after[x])) for before, after in pairwise(frames)) for x in (0, 1)
    )

    assert even == pytest.approx(-odd, abs=10)
    assert 300 < even < 360


# --- Spots and Spots Fade -------------------------------------------------------------------------


@pytest.mark.parametrize(("spread", "apart"), [(0, 4), (64, 8), (128, 16), (192, 32), (255, 64)])
def test_the_spread_of_spots_is_the_distance_between_them(spread: int, apart: int) -> None:
    frame = draw("Spots", 0, length=128, speed=spread, intensity=0, color1=RED, color2=BLUE)

    assert where(frame, RED) == list(range(apart // 2, 128, apart))
    assert set(frame) == {RED, BLUE}


@pytest.mark.parametrize(("width", "pixels"), [(0, 1), (64, 3), (128, 7), (192, 11), (255, 15)])
def test_the_width_of_spots_is_how_far_their_light_reaches(width: int, pixels: int) -> None:
    levels = [*map(level, draw("Spots", 0, length=16, intensity=width, color1=WHITE))]
    steps = [after - before for before, after in pairwise([0.0, *levels[:9]]) if after]

    assert sum(one > 0 for one in levels) == pixels
    assert levels[1:8] == levels[15:8:-1]  # the same on both sides of the middle
    assert levels[8] == pytest.approx(1)
    assert max(steps) - min(steps) < 0.02  # it falls evenly


@pytest.mark.parametrize("length", [1, 2, 3, 5, 8, 20, 100])
@pytest.mark.parametrize("name", ["Spots", "Spots Fade"])
def test_there_is_always_a_spot_and_each_has_a_bright_middle(name: str, length: int) -> None:
    frames = film(name, 4, length=length, color1=WHITE)
    always = [x for x, colors in enumerate(zip(*frames, strict=True)) if set(colors) == {WHITE}]
    gaps = [after - before for before, after in pairwise(always)]

    assert always
    assert max(gaps, default=0) - min(gaps, default=0) <= 1  # evenly spread


def test_the_spots_of_spots_fade_grow_and_shrink() -> None:
    frames = film("Spots Fade", 3.3, step=25, length=80, color1=WHITE)
    sizes = [len(lit(frame)) // 10 for frame in frames]
    turns = [size for size, _ in groupby(sizes)]

    assert turns == [8, 7, 5, 3, 1, 3, 5, 7] * 2 + [8]  # twice in 3.3 seconds


@pytest.mark.parametrize(("width", "light"), [(0, 0), (96, 0), (128, 0.2), (255, 0.55)])
def test_the_width_of_spots_fade_is_how_far_its_biggest_spots_reach(
    width: int, light: float
) -> None:
    frame = draw("Spots Fade", 0, length=80, intensity=width, color1=WHITE)

    assert level(frame[8]) == pytest.approx(light, abs=0.02)  # half-way between two spots


def test_the_first_slider_of_spots_fade_is_its_speed() -> None:
    assert draw("Spots Fade", 400, speed=192) == draw("Spots Fade", 800, speed=128)
    assert draw("Spots Fade", 400, speed=192) != draw("Spots Fade", 400, speed=128)


@pytest.mark.parametrize("name", ["Spots", "Spots Fade"])
def test_the_spots_take_the_colours_of_their_places(name: str) -> None:
    rainbow = hues(draw("Blink", 0, length=80, palette=PALETTES["Rainbow"]))
    frames = film(name, 2, length=80, palette=PALETTES["Rainbow"])

    for frame in frames:
        for x, (color, hue) in enumerate(zip(frame, hues(frame), strict=True)):
            assert max(color) < 100 or abs((hue - rainbow[x] + 180) % 360 - 180) < 5


# --- Lighthouse and Multi Comet -------------------------------------------------------------------


def test_the_dot_of_lighthouse_runs_to_the_end_again_and_again() -> None:
    look = {"length": 100, "color1": WHITE, "color2": BLUE}
    places = ways("Lighthouse", WHITE, 1.97 * 3, 197, **look)

    assert places[1:] == [(10 * i - 1) % 100 for i in range(1, 30)]


@pytest.mark.parametrize(("rate", "seconds"), [(64, 7.8), (128, 3.9), (192, 1.95), (255, 0.98)])
def test_the_fade_rate_of_lighthouse_is_how_fast_its_trail_fades(rate: int, seconds: float) -> None:
    frame = draw("Lighthouse", 1970, length=100, intensity=rate, color1=WHITE)
    levels = [*map(level, frame)]  # the dot has just reached the end
    steps = [after - before for before, after in pairwise(levels) if before > 0.2]

    assert levels[-1] == pytest.approx(1)
    assert mean(steps) == pytest.approx(0.0197 / seconds, rel=0.05)
    assert max(steps) - min(steps) < 0.012  # evenly


def reached(frames: list[Frame], x: int) -> list[int]:
    """Return the frames in which a dot has reached a pixel: it gets lighter there."""
    levels = [level(frame[x]) for frame in frames]
    return [i for i, (a, b) in enumerate(pairwise(levels)) if b > a and levels[i - 1] >= a]


def test_the_comets_of_multi_comet_come_at_random_times_and_are_equally_fast() -> None:
    frames = film("Multi Comet", 120, step=20, length=9, intensity=255, color1=WHITE)
    first, last = reached(frames, 0), reached(frames, 8)
    gaps = [(after - before) * 20 for before, after in pairwise(first)]

    assert len(first) == pytest.approx(75, abs=2)  # one in every 1.6 seconds
    assert 480 <= min(gaps) < 800
    assert 2300 < max(gaps) <= 2720
    # Each of them needs 200 ms for a pixel, so nobody overtakes.
    assert all(min(abs(there - 80 - here) for here in first) <= 2 for there in last if there > 90)


def test_the_trail_of_a_comet_fades_like_that_of_lighthouse() -> None:
    frames = film("Multi Comet", 60, step=20, length=4, color1=WHITE)
    levels = course(frames)
    falls = [a - b for a, b in pairwise(levels) if b < a and b > 0.2]

    assert max(levels) == pytest.approx(1)
    assert median(falls) == pytest.approx(0.02 / 3.9, abs=0.002)
    assert dark(film("Multi Comet", 60, step=100, intensity=255, color1=WHITE)) > 0.2


@pytest.mark.parametrize(
    ("name", "darkest"), [("Lighthouse", 0.75), ("Multi Comet", 0.5), ("Meteor", 0)]
)
def test_what_runs_along_a_strip_makes_a_single_bulb_brighter_and_darker(
    name: str, darkest: float
) -> None:
    look = {"length": 1, "palette": PALETTES["* Color 1"], "color1": WHITE}
    levels = course(film(name, 20, step=20, **look))

    assert max(levels) == pytest.approx(1)
    assert min(levels) == pytest.approx(darkest, abs=0.03)


# --- Twinklecat and Colortwinkles -----------------------------------------------------------------

NINE: dict[str, Any] = {"length": 9, "palette": PALETTES["* Color 1"], "color1": WHITE}


def lives(name: str, **changes: Any) -> list[list[float]]:
    """Return how light a pixel is, every 20 ms while it is lit, if it lights up only once."""
    found = []
    for pixel in zip(*film(name, 60, step=20, **NINE, **changes), strict=True):
        levels = [*map(level, pixel)]
        found += [[*group] for alight, group in groupby(levels, key=bool) if alight][1:-1]
    ways = [groupby(b > a for a, b in pairwise(life) if a != b) for life in found]
    return [life for life, way in zip(found, ways, strict=True) if len([*way]) <= 2]


@pytest.mark.parametrize("reverse", [False, True])
def test_a_twinkle_of_twinklecat_lights_up_at_once_and_dies_away_slowly(reverse: bool) -> None:
    alone = [life[::-1] if reverse else life for life in lives("Twinklecat", check2=reverse)]
    seconds = [len(life) * 0.02 for life in alone]

    assert len(alone) > 25
    assert all(life[0] > 0.95 and life == sorted(life, reverse=True) for life in alone)
    assert 1 < min(seconds) < 1.7
    assert 2.5 < max(seconds) < 3.5


def test_a_twinkle_of_colortwinkles_lights_up_quickly_and_fades_away() -> None:
    alone = lives("Colortwinkles")

    assert len(alone) > 25
    for life in alone:
        assert max(life) > 0.95
        assert life.index(max(life)) * 0.02 == pytest.approx(0.3, abs=0.05)
        assert len(life) * 0.02 == pytest.approx(2.2, abs=0.15)


@pytest.mark.parametrize(("speed", "seconds"), [(64, 4.4), (192, 1.1), (255, 0.55)])
def test_the_fade_speed_of_colortwinkles_is_how_long_a_twinkle_lives(
    speed: int, seconds: float
) -> None:
    alone = lives("Colortwinkles", speed=speed, intensity=64)

    assert median(map(len, alone)) * 0.02 == pytest.approx(seconds, rel=0.06)


def starts(name: str, **changes: Any) -> int:
    """Return how often a pixel of the strip lights up in two minutes."""
    count = 0
    for pixel in zip(*film(name, 120, step=40, **NINE | {"length": 5} | changes), strict=True):
        extreme, rising = 1.0, False
        for now in map(level, pixel):
            if (now > extreme) == rising:
                extreme = now
            elif abs(now - extreme) > 0.05:
                extreme, rising = now, not rising
                count += rising
    return count


@pytest.mark.parametrize(
    ("name", "each"), [("Twinklecat", (0, 25, 50)), ("Colortwinkles", (5, 39, 50))]
)
def test_the_intensity_is_how_often_the_pixels_light_up(name: str, each: tuple[int, ...]) -> None:
    rates = [starts(name, intensity=value) / 5 for value in (0, 128, 255)]

    assert rates == pytest.approx(each, rel=0.12, abs=2)
    assert starts(name, length=1) == pytest.approx(rates[1], rel=0.3)
    assert starts(name, length=10) / 10 == pytest.approx(rates[1], rel=0.1)
    assert starts(name, length=9, intensity=255) / 9 == pytest.approx(rates[2] * 5 / 9, rel=0.1)


@pytest.mark.parametrize("length", [4, 6, 9])
@pytest.mark.parametrize("name", ["Twinklecat", "Colortwinkles"])
def test_random_twinkles_do_not_make_a_short_strip_flash_too_often(name: str, length: int) -> None:
    frames = film(name, 120, step=50, **NINE | {"length": length, "intensity": 255})

    assert most_flashes(frames) <= 3


def test_the_twinkles_of_a_long_strip_do_not_start_together() -> None:
    look = NINE | {"length": 60, "intensity": 255}
    light = [mean(map(level, frame)) for frame in film("Twinklecat", 30, **look)]

    assert max(after - before for before, after in pairwise(light)) < 0.1


def test_the_fade_speed_does_not_change_how_often_colortwinkles_lights_up() -> None:
    assert starts("Colortwinkles", speed=255) == pytest.approx(starts("Colortwinkles"), rel=0.1)


def test_the_twinkles_of_colortwinkles_have_random_colours() -> None:
    frames = film("Colortwinkles", 120, palette=PALETTES["Rainbow"])
    bright = [(x, color) for frame in frames for x, color in enumerate(frame) if max(color) > 200]

    assert {x for x, _ in bright} == set(range(8))
    assert variety([color for _, color in bright]) == 12


# --- Glitter and Solid Glitter --------------------------------------------------------------------


@pytest.mark.parametrize("name", ["Glitter", "Solid Glitter"])
@pytest.mark.parametrize(("intensity", "often"), [(0, 0), (128, 1.25), (255, 2.5)])
def test_the_intensity_of_glitter_is_how_often_it_sparkles(
    name: str, intensity: int, often: float
) -> None:
    look = {"intensity": intensity, "color1": BLACK, "check2": name == "Glitter"}
    frames = film(name, 240, step=20, **look)
    sparkles = [(x, len([*g])) for x, g in groupby(tuple(lit(frame)) for frame in frames) if x]

    assert len(sparkles) / 240 == pytest.approx(often, rel=0.1)
    assert all(len(x) == 1 and frames_ in (6, 7) for x, frames_ in sparkles)  # one, for 120 ms
    assert {color for frame in frames for color in frame} <= {BLACK, WHITE}
    assert not sparkles or {x for places, _ in sparkles for x in places} == set(range(8))


@pytest.mark.parametrize(("length", "pixels"), [(1, 1), (8, 1), (40, 2), (200, 10)])
def test_a_long_strip_glitters_in_several_places_at_once(length: int, pixels: int) -> None:
    frames = film("Solid Glitter", 60, step=100, length=length, intensity=255, color1=BLACK)
    counts = [len(lit(frame)) for frame in frames if lit(frame)]

    assert max(counts) == pixels
    assert mean(counts) > 0.9 * pixels


@pytest.mark.parametrize("name", ["Glitter", "Solid Glitter"])
def test_the_third_colour_is_that_of_the_glitter_and_black_stands_for_white(name: str) -> None:
    look = {"intensity": 255, "color1": BLUE, "palette": PALETTES["* Color 1"]}

    assert {color for frame in film(name, 20, **look) for color in frame} == {BLUE, WHITE}
    assert {c for f in film(name, 20, color3=RED, **look) for c in f} == {BLUE, RED}


def moments(frames: list[Frame]) -> list[int]:
    """Return in which frames something is lit."""
    return [i for i, frame in enumerate(frames) if lit(frame)]


def test_glitter_sparkles_at_irregular_times() -> None:
    lit_ = moments(film("Solid Glitter", 60, step=20, intensity=255, color1=BLACK))
    starts = [after for before, after in pairwise([-9, *lit_]) if after - before > 1]
    waits = [after - before for before, after in pairwise(starts)]

    assert min(waits) * 20 < 320
    assert max(waits) * 20 > 480


def test_the_speed_of_glitter_moves_its_palette_and_not_its_sparkles() -> None:
    look = {"intensity": 0, "length": 40}
    first = draw("Glitter", 0, **look)

    assert draw("Glitter", 1000, **look) == shifted(first, 10)  # a round in four seconds
    assert draw("Glitter", 1000, speed=192, **look) == shifted(first, 20)
    slow, fast = (moments(film("Glitter", 60, step=20, speed=v, check2=True)) for v in (0, 255))
    assert slow == fast


# --- Lake -----------------------------------------------------------------------------------------


def test_the_waves_of_lake_swing_to_and_fro() -> None:
    ways = [moved("Lake", ms, 400) for ms in range(0, 60_000, 500)]

    assert min(ways) < -1 < 1 < max(ways)
    assert abs(mean(ways)) < 0.7


def test_the_waves_of_lake_are_11_and_17_pixels_long() -> None:
    look = {"length": 11 * 17 + 40, "speed": 128, "palette": PALETTES["* Color 1"], "color1": WHITE}
    for ms in range(0, 20_000, 1000):
        light = [*map(luminance, draw("Lake", ms, **look))]
        # Both waves are at the same height again after 11 times 17 pixels, and not before.
        assert light[:40] == pytest.approx(light[187:], abs=0.01)
        assert light[:40] != pytest.approx(light[11:51], abs=0.1)


def test_the_whole_lake_rises_and_falls_every_four_seconds() -> None:
    look = {"length": 11 * 17, "speed": 128, "palette": PALETTES["* Color 1"], "color1": WHITE}
    light = [mean(map(level, draw("Lake", ms, **look))) for ms in range(0, 8000, 500)]
    first = light[:8]

    assert light[8:] == pytest.approx(first, abs=0.02)
    assert (first.index(max(first)), first.index(min(first))) == (2, 6)
    assert max(first) - min(first) > 0.2


def test_the_height_of_lake_is_its_colour_and_its_light() -> None:
    look = {"length": 60, "color2": GREEN, "color3": RED}
    rainbow = film("Lake", 60, palette=PALETTES["* Color Gradient"], color1=BLUE, **look)
    white = film("Lake", 60, palette=PALETTES["* Color 1"], color1=WHITE, **look)
    light = [*map(luminance, sum(white, ()))]
    seen = [hue for light, hue in sorted(zip(light, hues(sum(rainbow, ())), strict=True))]
    high = seen[sum(one < 0.05 for one in light) :]

    assert high == pytest.approx(sorted(high), abs=8)  # from red to green and on towards blue
    assert high[0] < 30
    assert high[-1] > 150
    assert 0.05 < light.count(0) / len(light) < 0.2  # the deepest places are dark


# --- Meteor ---------------------------------------------------------------------------------------

METEOR: dict[str, Any] = {"length": 96, "palette": PALETTES["* Color 1"], "color1": WHITE}


def blocks(frame: Frame, color: RGB) -> list[tuple[int, int]]:
    """Return where every row of pixels in this colour starts, and how long it is."""
    found, start = [], 0
    for one, group in groupby(frame):
        size = len([*group])
        found += [(start, size)] if one == color else []
        start += size
    return found


def test_the_head_of_a_meteor_runs_to_the_end_again_and_again() -> None:
    frames = [draw("Meteor", 1670 / 8 * i, **METEOR) for i in range(17)]

    assert [blocks(frame, WHITE) for frame in frames] == [
        [((i - 1) * 12 % 96, 12)] for i in range(17)
    ]


@pytest.mark.parametrize(("trail", "share"), [(0, 0.21), (64, 0.3), (128, 0.47), (255, 0.92)])
def test_the_trail_of_a_meteor_is_as_long_as_its_slider_says(trail: int, share: float) -> None:
    frames = film("Meteor", 16.7, step=167, intensity=trail, **METEOR)

    assert 1 - dark(frames) == pytest.approx(share, abs=0.03)


def test_a_trail_of_meteor_crumbles_and_a_smooth_one_fades_evenly() -> None:
    def trail(ms: float, **changes: Any) -> list[float]:
        """Return how light the pixels behind a head at the end of the strip are."""
        return [*map(level, draw("Meteor", ms, **METEOR, **changes)[:84])]

    crumbled, smooth = trail(1670), trail(1670 * 1.8, check3=True)
    assert sum(before > after + 0.03 for before, after in pairwise(crumbled)) > 8
    assert crumbled != trail(3340)  # another one each time
    assert smooth == sorted(smooth)
    assert smooth[0] > 0.3  # it lasts for longer than a lap


@pytest.mark.parametrize("length", [2, 3, 5, 8, 40])
def test_the_head_of_a_meteor_keeps_its_light_between_two_pixels(length: int) -> None:
    look = METEOR | {"length": length, "intensity": 0}

    assert min(sum(map(luminance, f)) for f in film("Meteor", 5, step=20, **look)) > 0.9


def test_slow_makes_meteor_ten_times_as_slow() -> None:
    slow, usual = (film("Meteor", 5, step=1000), film("Meteor", 0.5, step=100))

    assert film("Meteor", 5, step=1000, check2=True) == usual != slow


@pytest.mark.parametrize(("slider", "count"), [(0, 1), (31, 1), (32, 2), (96, 4), (255, 8)])
def test_several_meteors_run_at_even_distances(slider: int, count: int) -> None:
    look = METEOR | {"custom1": slider, "intensity": 0}
    starts = [start for start, _ in blocks(draw("Meteor", 300, **look), WHITE)]

    assert len(starts) == count
    assert {b - a for a, b in pairwise(starts)} <= {96 // count}
    assert most_flashes(film("Meteor", 5, step=50, **look)) <= 3


def test_every_meteor_has_two_pixels_for_itself() -> None:
    look = METEOR | {"length": 8, "custom1": 255, "intensity": 0}

    assert max(sum(map(luminance, f)) for f in film("Meteor", 5, step=50, **look)) < 4.5


def test_with_gradient_the_trail_of_a_meteor_runs_through_the_palette() -> None:
    look = {"length": 40, "palette": PALETTES["Rainbow"], "intensity": 64}
    along, through = (
        [frame[0] for frame in film("Meteor", 1.6, step=20, check1=on, **look)]
        for on in (False, True)
    )

    assert variety([color for color in along if max(color) > 50]) == 1
    assert turned(tuple(through)) == pytest.approx(-360, abs=1)  # to its end, and back to its start


# --- Ripple ---------------------------------------------------------------------------------------


def test_a_ripple_runs_both_ways_from_where_it_starts_and_fades() -> None:
    look = {"length": 16, "intensity": 0, "palette": PALETTES["* Color 1"], "color1": WHITE}
    levels = [[*map(level, frame)] for frame in film("Ripple", 450, **look)]
    alone = 0
    for i, (before, after) in enumerate(pairwise(levels[:-24]), 1):
        start = after.index(max(after))
        if max(before) or not max(after) or max(levels[i + 24]) or not 6 <= start <= 9:
            continue  # not dark before it and after its 2.4 seconds, or too near to an end
        alone += 1
        tops = []
        for wait, way in ((9, 3), (18, 6)):  # a pixel in 300 ms
            to_start = levels[i + wait][start::-1]
            to_end = levels[i + wait][start:]
            assert to_start[:7] == pytest.approx(to_end[:7], abs=0.01)
            assert to_start.index(max(to_start)) == pytest.approx(way, abs=1)
            tops.append(max(to_start))
        assert tops[1] < tops[0] / 1.5
    assert alone > 5


def test_the_drops_of_ripple_fall_at_irregular_times() -> None:
    frames = film("Ripple", 300, length=16, intensity=0)
    starts = [i for i, (a, b) in enumerate(pairwise(frames)) if not lit(a) and lit(b)]

    assert len(starts) > 25
    assert len({start % 12 for start in starts}) > 4  # a drop can fall every 1.2 seconds


def test_the_waves_of_ripple_do_not_end_or_start_together_on_a_long_strip() -> None:
    frames = film("Ripple", 36, step=200, length=160, intensity=255)
    light = [mean(map(level, frame)) for frame in frames]
    in_turn = [mean(light[i::6]) for i in range(6)]  # drops can fall every 1.2 seconds

    assert max(in_turn) < 1.2 * min(in_turn)


def test_a_wave_of_ripple_runs_on_where_the_drops_of_another_zone_fall() -> None:
    frames = film("Ripple", 600, step=1000, length=64)
    light = [mean(level(frame[x]) for frame in frames) for x in range(64)]
    before, after = (
        mean(light[start + i] for start in (16, 32, 48) for i in range(first, first + 4))
        for first in (-4, 0)  # a zone is 16 pixels long
    )

    assert after > 0.9 * before


def test_the_waves_of_ripple_are_how_many_there_are() -> None:
    shares = [dark(film("Ripple", 120, step=500, length=64, intensity=v)) for v in (0, 128, 255)]

    assert shares[0] > shares[1] + 0.1 > shares[2] + 0.2


def test_the_blur_of_ripple_makes_its_fronts_wider() -> None:
    shares = [dark(film("Ripple", 120, step=500, length=32, custom1=v)) for v in (0, 128, 255)]

    assert shares[0] > shares[1] + 0.1 > shares[2] + 0.2


def test_ripples_start_everywhere_in_many_colours() -> None:
    frames = film("Ripple", 300, length=20, palette=PALETTES["Rainbow"])
    bright = [(x, color) for frame in frames for x, color in enumerate(frame) if max(color) > 99]

    assert {x for x, _ in bright} == set(range(20))
    assert variety([color for _, color in bright]) > 10


# --- Halloween Eyes -------------------------------------------------------------------------------


def looks(**changes: Any) -> list[tuple[tuple[int, ...], float]]:
    """Return which pixels are lit one after the other, and for how many seconds.

    Halloween Eyes blinks for less than 0.2 seconds. That does not count.
    """
    frames = film("Halloween Eyes", 300, step=50, **changes)
    seen: list[tuple[tuple[int, ...], float]] = []
    for place, group in groupby(tuple(lit(frame)) for frame in frames):
        seconds = len([*group]) * 0.05
        if not place and seconds < 0.2:
            place = seen[-1][0]
        if seen and seen[-1][0] == place:
            seconds += seen.pop()[1]
        seen.append((place, seconds))
    return seen[1:-1]


def test_two_halloween_eyes_open_in_one_place_after_another() -> None:
    places = [place for place, _ in looks(length=20) if place]

    assert len(places) > 30
    assert len(set(places)) > 12
    assert {right - left for left, right in places} == {4}


@pytest.mark.parametrize(("off", "on"), [(128, 128), (64, 128), (128, 64), (192, 192)])
def test_the_sliders_of_halloween_eyes_are_how_long_they_are_gone_and_there(
    off: int, on: int
) -> None:
    shown = looks(length=5, speed=off, intensity=on)
    gone, there = ([time for place, time in shown if bool(place) == one] for one in (False, True))

    assert min(gone) >= 0.95 * scale(off)
    assert max(gone) <= 2.1 * scale(off)
    assert mean(gone) == pytest.approx(1.5 * scale(off), rel=0.12)
    assert mean(there) == pytest.approx(5 * scale(on), rel=0.12)


def test_halloween_eyes_blink_together() -> None:
    frames = film("Halloween Eyes", 300, step=20, length=5)
    places = [(place, len([*group])) for place, group in groupby(tuple(lit(f)) for f in frames)]
    blinks = [size for place, size in places if not place and size < 10]

    assert 55 < len(blinks) < 100  # not in every 1.5 seconds, or there would be 150
    assert set(blinks) <= {6, 7}  # 120 ms
    assert all(len(place) in (0, 2) for place, _ in places)


def test_halloween_eyes_open_softly() -> None:
    frames = film("Halloween Eyes", 60, step=50, length=5, color1=WHITE)
    levels = [max(map(level, frame)) for frame in frames]
    opening = [
        levels[i - 1 : i + 6]
        for i in range(4, len(levels) - 6)
        if levels[i] and not any(levels[i - 4 : i])  # a blink is shorter
    ]

    assert len(opening) > 5
    for rise in opening:
        assert max(after - before for before, after in pairwise(rise)) < 0.25
        assert rise[-1] > 0.95


def test_both_halloween_eyes_have_one_random_colour_of_the_palette() -> None:
    frames = film("Halloween Eyes", 300, step=500, length=20, palette=PALETTES["Rainbow"])
    pairs = [{frame[x] for x in lit(frame)} for frame in frames if lit(frame)]

    assert {len(pair) for pair in pairs} == {1}
    assert variety([color for pair in pairs for color in pair]) > 8


@pytest.mark.parametrize(("length", "apart"), [(1, 0), (2, 1), (3, 2), (8, 2), (12, 3), (16, 4)])
def test_halloween_eyes_are_closer_together_on_a_short_strip(length: int, apart: int) -> None:
    frames = film("Halloween Eyes", 60, step=300, length=length)

    assert {max(lit(frame)) - min(lit(frame)) for frame in frames if lit(frame)} == {apart}


# --- Fire 2012 ------------------------------------------------------------------------------------


def heat(**changes: Any) -> list[float]:
    """Return how light every pixel of Fire 2012 is on average."""
    frames = film("Fire 2012", 200, step=500, length=20, **changes)
    return [mean(map(level, column)) for column in zip(*frames, strict=True)]


def test_fire_2012_burns_at_the_start_of_the_strip_and_dies_away_towards_its_end() -> None:
    levels = heat()

    assert levels == sorted(levels, reverse=True)
    assert levels[0] > 0.6
    assert levels[-1] < 0.15


def test_fire_2012_flickers() -> None:
    low = [level(frame[3]) for frame in film("Fire 2012", 200, length=20)]

    assert pstdev(low) > 0.08
    assert correlation(low[:-1], low[1:]) > 0.8  # softly
    assert correlation(low[:-5], low[5:]) < 0.25  # after half a second, it is another flame


def test_the_flames_of_fire_2012_rise() -> None:
    frames = film("Fire 2012", 300, length=20)
    low, high = ([level(frame[x]) for frame in frames] for x in (2, 7))
    behind = [correlation(low[: -i or None], high[i:]) for i in range(13)]

    assert behind.index(max(behind)) in (5, 6, 7)  # 600 ms for five of the twenty pixels
    assert max(behind) > 0.6 > behind[0]


def test_the_sliders_of_fire_2012_change_how_much_of_the_strip_burns() -> None:
    for name, values in (("speed", (255, 64, 0)), ("intensity", (0, 160, 255))):
        light = [sum(heat(**{name: value})) for value in values]
        assert light[0] < light[1] - 0.5 < light[2] - 1
    boosted = [sum(heat(custom3=value)) for value in (0, 16, 31)]
    assert boosted[0] < boosted[1] - 0.3 < boosted[2] - 0.6


# --- Fireworks 1D ---------------------------------------------------------------------------------

SHELL_MS = 3500  # from one rocket to the next
SKY: dict[str, Any] = {"length": 100, "intensity": 0}  # all rockets come from the start


@pytest.mark.parametrize("number", range(6))
def test_a_rocket_of_fireworks_1d_is_white_and_climbs_slower_and_slower(number: int) -> None:
    frames = [draw("Fireworks 1D", number * SHELL_MS + ms, **SKY) for ms in range(100, 1101, 100)]
    places = [lit(frame)[-1] for frame in frames]
    steps = [after - before for before, after in pairwise(places)]

    assert all(color.red == color.green == color.blue for frame in frames for color in frame)
    assert all(len(lit(frame)) <= 5 for frame in frames)
    assert steps[0] > 5
    assert steps == sorted(steps, reverse=True) or max(map(int.__sub__, steps[1:], steps)) <= 1
    assert 38 <= places[-1] <= 92


def test_every_rocket_of_fireworks_1d_climbs_to_another_height() -> None:
    tops = [lit(draw("Fireworks 1D", i * SHELL_MS + 1100, **SKY))[-1] for i in range(30)]

    assert min(tops) < 50
    assert max(tops) > 80
    assert len(set(tops)) > 15


@pytest.mark.parametrize("length", [2, 3, 4, 7, 30])
def test_the_sparks_of_fireworks_1d_start_where_the_rocket_stopped(length: int) -> None:
    for number in range(20):
        burst = number * SHELL_MS + 1100
        assert not steep([burst - 0.25, burst, burst + 0.25], "Fireworks 1D", length=length)


def test_a_shell_of_fireworks_1d_bursts_both_ways_in_the_colours_of_the_palette() -> None:
    for number in range(8):
        start = number * SHELL_MS
        top = lit(draw("Fireworks 1D", start + 1100, **SKY))[-1]
        early, late = (draw("Fireworks 1D", start + ms, **SKY) for ms in (1300, 1900))

        assert lit(early)[0] < top < lit(early)[-1]
        assert lit(late)[-1] - lit(late)[0] > lit(early)[-1] - lit(early)[0]
        assert mean(rgb_to_hsv(early[x]).saturation for x in lit(early)) < 60
        assert mean(rgb_to_hsv(late[x]).saturation for x in lit(late)) > 80
        assert variety([late[x] for x in lit(late)]) > 3
        assert not lit(draw("Fireworks 1D", start + 3200, **SKY))


def test_the_sparks_of_fireworks_1d_fade() -> None:
    look = SKY | {"palette": PALETTES["* Color 1"], "color1": WHITE}
    for number in range(6):
        times = (number * SHELL_MS + ms for ms in (1300, 2050, 2800))
        light = [max(map(level, draw("Fireworks 1D", ms, **look))) for ms in times]
        assert light == pytest.approx([1, 0.75, 0.2], abs=0.05)


@pytest.mark.parametrize(("side", "share"), [(0, 0), (64, 0.25), (128, 0.5), (255, 1)])
def test_the_firing_side_is_the_end_from_which_the_rockets_come(side: int, share: float) -> None:
    look = SKY | {"intensity": side}
    from_end = [lit(draw("Fireworks 1D", i * SHELL_MS + 100, **look))[0] > 50 for i in range(200)]

    assert mean(from_end) == pytest.approx(share, abs=0.08)


def test_gravity_pulls_the_sparks_of_fireworks_1d_back_to_where_they_came_from() -> None:
    def places(gravity: int, side: int) -> float:
        """Return where the light is, shortly before the sparks go out."""
        look = SKY | {"intensity": side, "speed": gravity, "color1": WHITE}
        frames = [draw("Fireworks 1D", i * SHELL_MS + 2500, **look) for i in range(30)]
        light = [sum(luminance(frame[x]) for frame in frames) for x in range(100)]
        return sum(x * one for x, one in enumerate(light)) / sum(light)

    assert places(0, 0) > places(128, 0) + 5 > places(255, 0) + 10
    assert places(0, 255) < places(128, 255) - 5 < places(255, 255) - 10


# --- Rolling Balls --------------------------------------------------------------------------------

BALLS: dict[str, Any] = {"length": 101, "speed": 128, "color1": WHITE}


def balls(ms: float, **changes: Any) -> list[int]:
    """Return which pixels are lit, but only one for a ball that lies on two of them."""
    light = [*map(luminance, draw("Rolling Balls", ms, **BALLS | changes))]
    return [x for x, one in enumerate(light) if one > 0.499 and (not x or light[x - 1] <= 0.5)]


def test_a_ball_rolls_from_end_to_end_at_an_even_pace() -> None:
    places = [balls(ms, intensity=0)[0] for ms in range(0, 30_000, 200)]
    steps = [abs(after - before) for before, after in pairwise(places)]
    usual = median(steps)

    assert {*range(3)} & {*places}
    assert {*range(98, 101)} & {*places}
    assert 100 / 7 * 0.2 - 1 <= usual <= 100 / 3 * 0.2 + 1  # three to seven seconds for the strip
    assert sum(abs(step - usual) <= 1 for step in steps) > 0.9 * len(steps)


def test_some_balls_are_twice_as_fast_as_others() -> None:
    def seconds(seed: int) -> float:
        """Return how long a ball takes from one end of the strip to the other."""
        places = [balls(ms, intensity=0, seed=seed)[0] for ms in range(0, 10_000, 200)]
        return 20 / median(abs(after - before) for before, after in pairwise(places))

    times = [seconds(seed) for seed in range(1, 9)]
    assert min(times) < 4
    assert max(times) > 6


@pytest.mark.parametrize(("slider", "count"), [(0, 1), (128, 5), (255, 8)])
def test_the_number_of_balls_is_the_one_of_the_slider(slider: int, count: int) -> None:
    assert max(len(balls(ms, intensity=slider)) for ms in range(0, 60_000, 500)) == count


@pytest.mark.parametrize("length", [1, 2, 3, 5, 8])
def test_a_ball_on_a_short_strip_has_room_beside_it(length: int) -> None:
    frames = film("Rolling Balls", 60, length=length, intensity=255, color1=WHITE)

    assert max(sum(map(luminance, frame)) for frame in frames) <= max(length // 2, 1) + 0.01


def test_balls_that_collide_never_get_past_each_other() -> None:
    def swapped(collide: bool) -> int:
        """Return in how many frames the second ball is nearer to the start than the first."""
        look = {"length": 101, "intensity": 36, "color1": RED, "color3": GREEN, "check1": collide}
        frames = film("Rolling Balls", 120, step=500, **look)
        first, second = (
            [
                max(range(101), key=[color[channel] for color in frame].__getitem__)
                for frame in frames
            ]
            for channel in (0, 1)
        )
        return sum(map(int.__gt__, first, second))

    assert swapped(collide=False) > 60
    assert swapped(collide=True) == 0


def test_a_ball_leaves_a_trail_only_if_it_should() -> None:
    without, with_ = (
        [draw("Rolling Balls", ms, **BALLS, intensity=0, check3=on) for ms in range(0, 9000, 300)]
        for on in (False, True)
    )

    assert all(1 <= len(lit(frame)) <= 2 for frame in without)
    assert median(len(lit(frame)) for frame in with_) > 10
    for frame in with_:
        assert WHITE in frame or sum(map(luminance, frame)) > 0.95


def test_a_third_of_the_light_is_left_a_second_after_a_ball() -> None:
    checked = 0
    for ms in range(2000, 30_000, 700):
        before, now = (balls(at, intensity=0)[0] for at in (ms - 900, ms))
        if abs(now - before) > 12:  # or else it has turned round
            trail = draw("Rolling Balls", ms, **BALLS, intensity=0, check3=True)
            assert level(trail[before]) == pytest.approx(0.37, abs=0.04)
            checked += 1
    assert checked > 25


def test_a_trail_keeps_the_colour_of_the_ball_that_left_it() -> None:
    look = {"length": 20, "intensity": 36, "color1": RED, "color3": GREEN, "check1": True}
    without, with_ = (film("Rolling Balls", 30, step=50, check3=on, **look) for on in (False, True))
    left: dict[int, tuple[int, bool]] = {}  # when the last ball was on a pixel; was it the red one?
    right = []
    for i, (now, trails) in enumerate(zip(without, with_, strict=True)):
        for x, color in enumerate(now):
            if max(color) > 200:
                left[x] = i, color.red > color.green
            elif color == BLACK and x in left and 4 <= i - left[x][0] <= 20:
                right.append((trails[x].red > trails[x].green) == left[x][1])

    assert len(right) > 2500
    assert mean(right) > 0.985  # the rest are pixels on which both balls met


def test_a_palette_gives_every_ball_a_colour_of_its_own() -> None:
    look = BALLS | {"intensity": 255, "palette": PALETTES["Rainbow"]}
    frames = film("Rolling Balls", 60, step=500, **look)

    assert variety([color for frame in frames for color in frame if max(color) > 120]) >= 8


def test_the_balls_take_turns_in_the_first_and_the_third_colour() -> None:
    def shares(**changes: Any) -> Counter[RGB]:
        frames = film(
            "Rolling Balls", 120, step=500, **BALLS | {"length": 20, "intensity": 255} | changes
        )
        return Counter(color for frame in frames for color in frame if max(color) == 255)

    both = shares(color1=RED, color3=GREEN)
    assert both[RED] == pytest.approx(both[GREEN], rel=0.2)
    assert set(shares(color1=RED)) == {RED}
    assert set(shares(color1=RED, color3=GREEN, palette=PALETTES["* Color 1"])) == {RED}


# --- Sunrise and Slow Transition ------------------------------------------------------------------


MINUTE = 60_000


@pytest.mark.parametrize("minutes", [1, 10, 60])
def test_the_sun_rises_in_as_many_minutes_as_its_slider_says(minutes: int) -> None:
    course = [draw("Sunrise", part * minutes * MINUTE / 10, speed=minutes) for part in range(13)]
    middle = [level(frame[4]) for frame in course]

    assert course[0] == (BLACK,) * 8
    assert middle[:7] == sorted(middle[:7])
    assert course[9] != course[10] == course[11] == course[12]
    assert course[10][4] == WHITE


def test_a_sunset_is_a_sunrise_backwards() -> None:
    for part in range(11):
        rising = draw("Sunrise", part * MINUTE, speed=10)
        setting = draw("Sunrise", (10 - part) * MINUTE, speed=70)
        assert [*map(level, setting)] == pytest.approx([*map(level, rising)], abs=0.01)
    assert draw("Sunrise", 99 * MINUTE, speed=70) == (BLACK,) * 8


def test_a_sun_without_a_time_stands_still_in_full_daylight() -> None:
    assert set(film("Sunrise", 60, step=1000, speed=0)) == {draw("Sunrise", MINUTE, speed=1)}


@pytest.mark.parametrize(("speed", "seconds"), [(128, 24), (192, 12)])
def test_a_sun_with_a_high_speed_goes_up_and_down(speed: int, seconds: int) -> None:
    frames = film("Sunrise", 2 * seconds, step=500, speed=speed)

    assert frames[0] == frames[2 * seconds] == (BLACK,) * 8
    assert frames[seconds][4] == WHITE
    assert frames[1 : 2 * seconds] == frames[2 * seconds - 1 : 0 : -1]


@pytest.mark.parametrize("length", [1, 2, 3, 8, 9])
def test_the_sun_stands_in_the_middle_of_the_strip(length: int) -> None:
    frame = draw("Sunrise", 0, length=length, speed=0)
    levels = [level(color) for color in frame]

    assert frame == frame[::-1]
    assert levels[: (length + 1) // 2] == sorted(levels[: (length + 1) // 2])
    assert frame[length // 2] == WHITE


@pytest.mark.parametrize(("width", "share"), [(0, 0.02), (128, 0.34), (255, 0.52)])
def test_the_width_of_the_sun_is_how_much_of_the_strip_has_daylight(
    width: int, share: float
) -> None:
    frame = draw("Sunrise", 0, length=100, speed=0, intensity=width)

    assert frame.count(WHITE) / 100 == pytest.approx(share, abs=0.02)


def test_a_slow_transition_takes_as_many_minutes_as_its_slider_says() -> None:
    course = [draw("Slow Transition", part * MINUTE, speed=10, color1=WHITE) for part in range(12)]
    levels = [level(frame[0]) for frame in course]

    assert all(len(set(frame)) == 1 for frame in course)
    assert levels[:11] == pytest.approx([part / 10 for part in range(11)], abs=0.01)
    assert course[10] == course[11] == (WHITE,) * 8


def test_a_slow_transition_without_a_time_is_over_at_once() -> None:
    assert draw("Slow Transition", 0, color1=RED) == (RED,) * 8


def test_a_slow_transition_can_sweep_from_one_light_to_the_next() -> None:
    look: dict[str, Any] = {"speed": 8, "check2": True, "color1": WHITE}

    for minute in range(9):
        assert draw("Slow Transition", minute * MINUTE, **look) == (
            *(WHITE,) * minute,
            *(BLACK,) * (8 - minute),
        )
    assert 0.4 < level(draw("Slow Transition", 2.5 * MINUTE, **look)[2]) < 0.6


# --- Phased, Phased Noise and Sine ----------------------------------------------------------------

ROUND = 3050  # the time after which the lights of Phased meet again


def swells(name: str, length: int) -> list[int]:
    """Return how often each pixel lights up in a round of Phased."""
    frames = film(name, 5 * ROUND / 1000, step=50, color1=WHITE, length=length)
    lights = zip(*(map(level, frame) for frame in frames), strict=True)
    counts = [sum(after > 0.5 >= before for before, after in pairwise(one)) for one in lights]
    return [round(count / 5) for count in counts]


def test_each_of_five_neighbours_of_phased_swells_once_more_than_the_one_before() -> None:
    assert swells("Phased", 8) == [1, 2, 3, 4, 5, 1, 2, 3]


def test_phased_noise_has_groups_of_random_sizes() -> None:
    counts = swells("Phased Noise", 60)
    sizes = [before for before, after in pairwise(counts) if after == 1]

    assert all(after in (1, before + 1) for before, after in pairwise(counts))
    assert max(counts) == 5
    assert set(sizes) == {1, 2, 3, 4, 5}


@pytest.mark.parametrize("name", ["Phased", "Phased Noise"])
def test_the_lights_of_phased_meet_every_three_seconds(name: str) -> None:
    def unrest(ms: float) -> float:
        levels = [level(color) for color in draw(name, ms, length=40, color1=WHITE)]
        return mean(abs(after - before) for before, after in pairwise(levels))

    together = [unrest(number * ROUND) for number in range(4)]
    apart = [unrest((number + part) * ROUND) for number in range(4) for part in (0.3, 0.5, 0.7)]

    assert max(together) < 0.25 < 0.35 < min(apart)


@pytest.mark.parametrize("name", ["Phased", "Phased Noise"])
@pytest.mark.parametrize(
    ("intensity", "share", "top"), [(0, 0.2, 0.6), (128, 0.5, 1), (255, 0.8, 1)]
)
def test_the_intensity_of_phased_is_how_long_a_light_is_on_and_how_bright_it_gets(
    name: str, intensity: int, share: float, top: float
) -> None:
    frames = film(name, ROUND / 100, step=61, color1=WHITE, intensity=intensity)

    assert 1 - dark(frames) == pytest.approx(share, abs=0.06)
    assert max(level(color) for frame in frames for color in frame) == pytest.approx(top, abs=0.02)


@pytest.mark.parametrize("name", ["Phased", "Phased Noise"])
def test_the_colours_of_phased_drift_to_the_start(name: str) -> None:
    look = {"palette": PALETTES["Rainbow"], "intensity": 255, "length": 60}
    first, later = (hues(draw(name, ms, **look)) for ms in (0, 3 * ROUND))
    drift = [(after - before) % 360 for before, after in zip(first, later, strict=True)]

    assert first[0] < 5
    assert median(drift) == pytest.approx(360 * 3 * ROUND / 21_000, abs=25)
    assert turned(draw(name, 0, **look)) == pytest.approx(360 * 0.73, abs=25)


@pytest.mark.parametrize(("intensity", "width"), [(0, 32), (64, 16), (128, 8), (192, 4)])
def test_the_scale_of_sine_is_how_short_its_waves_are(intensity: int, width: int) -> None:
    look = {"palette": PALETTES["* Color 1"], "color1": WHITE, "length": 64}
    levels = [level(color) for color in draw("Sine", 0, intensity=intensity, **look)]

    assert levels[width:] == pytest.approx(levels[:-width], abs=0.01)
    assert levels[0] == pytest.approx(1)
    assert levels[width // 2] == 0


def test_the_waves_of_sine_run_to_the_start() -> None:
    look = {"palette": PALETTES["* Color 1"], "color1": WHITE}
    first = draw("Sine", 0, **look)

    assert draw("Sine", 855 / 8, **look) == shifted(first, -1)
    assert draw("Sine", 855, **look) == first


def test_neighbours_in_sine_have_colours_that_are_far_apart() -> None:
    look = {"palette": PALETTES["Rainbow"], "length": 24}
    tops = tuple(draw("Sine", 855 * (1 - x % 8 / 8), **look)[x] for x in range(24))

    assert tops[:12] == tops[12:]
    assert variety(tops[:12]) > 8
    assert all(min(turn, 360 - turn) > 60 for turn in map(abs, map(turned, pairwise(tops))))


# --- Twinkleup and Xmas Twinkle -------------------------------------------------------------------


def test_a_pixel_of_twinkleup_swells_up_and_sinks_again() -> None:
    levels = course(film("Twinkleup", 20.3, step=10, length=1, color1=WHITE, intensity=255))
    dips = [i for i, now in enumerate(levels) if now < 0.02]
    turn = levels[dips[0] : dips[0] + 203]
    top = turn.index(max(turn))

    assert max(turn) > 0.99
    assert 100 <= top <= 104
    assert turn[:top] == sorted(turn[:top])
    assert turn[top:-2] == sorted(turn[top:-2], reverse=True)


@pytest.mark.parametrize(("intensity", "share"), [(0, 0), (64, 0.25), (128, 0.5), (255, 1)])
def test_the_intensity_of_twinkleup_is_how_many_lights_twinkle(
    intensity: int, share: float
) -> None:
    frames = film("Twinkleup", 203, step=203, color1=WHITE, intensity=intensity)

    assert 1 - dark(frames) == pytest.approx(share, abs=0.05)


def test_every_light_of_twinkleup_takes_its_turn_but_not_in_step() -> None:
    frames = film("Twinkleup", 60, color1=WHITE)
    lights = [[level(color) for color in colors] for colors in zip(*frames, strict=True)]

    assert all(max(light) > 0.95 for light in lights)
    assert all(abs(correlation(one, other)) < 0.6 for one, other in pairwise(lights))


def test_the_colour_of_a_light_of_twinkleup_wanders_through_the_palette() -> None:
    look = {"palette": PALETTES["Rainbow"], "intensity": 255, "length": 1}
    shown = [frame[0] for frame in film("Twinkleup", 23, **look) if max(frame[0]) > 100]
    steps = [abs(turned(pair)) for pair in pairwise(shown)]

    assert max(steps) < 40  # while it is dark
    assert median(steps) < 3
    assert abs(turned(tuple(shown))) == pytest.approx(360, abs=30)


ALWAYS: dict[str, Any] = {"custom1": 255, "intensity": 255, "palette": PALETTES["Rainbow"]}


@pytest.mark.parametrize(("density", "bulbs"), [(0, 1), (64, 5), (128, 10), (255, 20)])
def test_the_density_of_xmas_twinkle_is_how_many_bulbs_it_has(density: int, bulbs: int) -> None:
    frames = film("Xmas Twinkle", 60, length=20, intensity=density)
    with_bulb = {x for frame in frames for x in lit(frame)}

    assert len(with_bulb) == bulbs
    assert density == 255 or not any({x, x + 1, x + 2} <= with_bulb for x in range(18))


@pytest.mark.parametrize(("duty", "share"), [(43, 0.17), (128, 0.5), (200, 0.785), (255, 1)])
def test_the_duty_cycle_is_how_long_the_bulbs_of_xmas_twinkle_are_on(
    duty: int, share: float
) -> None:
    frames = film("Xmas Twinkle", 600, step=500, intensity=255, custom1=duty)

    assert 1 - dark(frames) == pytest.approx(share, abs=0.02)


def test_each_bulb_of_xmas_twinkle_has_an_irregular_rhythm_of_its_own() -> None:
    frames = film("Xmas Twinkle", 120, step=50, intensity=255)
    for colors in zip(*frames, strict=True):
        runs = [(on, len(list(run))) for on, run in groupby(color != BLACK for color in colors)]
        for alight in (True, False):
            lengths = [length for on, length in runs[1:-1] if on is alight]
            assert max(lengths) > 2 * min(lengths)
    averages = [
        sum(on for on, _ in groupby(color != BLACK for color in colors))
        for colors in zip(*frames, strict=True)
    ]
    assert max(averages) > 1.3 * min(averages)


def test_a_bulb_of_xmas_twinkle_keeps_its_colour_unless_it_is_random() -> None:
    def colors(**look: Any) -> list[set[RGB]]:
        frames = film("Xmas Twinkle", 60, intensity=255, palette=PALETTES["Rainbow"], **look)
        return [set(colors) - {BLACK} for colors in zip(*frames, strict=True)]

    fixed = colors()
    assert all(len(shown) == 1 for shown in fixed)
    assert len(set.union(*fixed)) > 5
    assert all(len(shown) > 5 for shown in colors(check1=True))


def test_the_colours_of_xmas_twinkle_are_random_by_default() -> None:
    frame = draw("Xmas Twinkle", 0, length=32, **ALWAYS)

    assert variety(frame) > 7
    assert all(frame[size:] != frame[:-size] for size in range(1, 17))


@pytest.mark.parametrize(("pattern", "size"), [(0, 1), (32, 8), (64, 4), (128, 2)])
def test_the_pattern_of_xmas_twinkle_repeats_its_colours(pattern: int, size: int) -> None:
    frame = draw("Xmas Twinkle", 0, length=32, custom2=pattern, **ALWAYS)

    assert len(set(frame[:size])) == size
    assert frame[size:] == frame[:-size]


def test_a_bulb_of_xmas_twinkle_goes_on_and_off_at_once_or_glows() -> None:
    look = {"length": 1, "intensity": 255, "palette": PALETTES["* Color 1"], "color1": WHITE}
    hard = {frame[0] for frame in film("Xmas Twinkle", 60, step=10, **look)}
    soft = course(film("Xmas Twinkle", 60, step=10, custom3=16, **look))
    rises = sum(after > before for before, after in pairwise(soft))
    falls = sum(after < before for before, after in pairwise(soft))

    assert hard == {BLACK, WHITE}
    assert max(abs(after - before) for before, after in pairwise(soft)) < 0.15
    assert 0 < 3 * rises < falls


# --- Noise Pal, Flow, Washing Machine and Blends --------------------------------------------------


def test_noise_pal_has_small_soft_shapes_that_change_slowly() -> None:
    assert 0.2 < alike("Noise Pal", 1) < 0.9
    assert abs(alike("Noise Pal", 5)) < 0.25
    assert alike("Noise Pal", 0, 200) > 0.9
    assert abs(alike("Noise Pal", 0, 4000)) < 0.25


def test_the_shapes_of_noise_pal_drift_to_the_start_while_they_change() -> None:
    # A light is like the one after it was a second ago, but no longer quite the same.
    assert alike("Noise Pal", 1, 1000) + 0.2 < alike("Noise Pal", 1, -1000) < 0.75


def test_the_scale_of_noise_pal_is_how_fine_its_shapes_are() -> None:
    def roughness(scale: int) -> float:
        frames = film("Noise Pal", 60, step=1000, length=40, intensity=scale, **GREYS)
        steps = [abs(level(b) - level(a)) for frame in frames for a, b in pairwise(frame)]
        return mean(steps)

    coarse, medium, fine = map(roughness, (0, 128, 255))
    assert 2 * coarse < medium < fine


def test_the_palette_of_noise_pal_changes_slowly_until_the_user_chooses_one() -> None:
    frames = film("Noise Pal", 120, length=20)
    steps = [abs(turned(pair)) for pair in zip(sum(frames, ()), sum(frames[1:], ()), strict=False)]
    shown = [{round(hue / 30) for hue in hues(frame)} for frame in frames]
    greens = film("Noise Pal", 60, length=20, palette=PALETTES["* Color 1"], color1=GREEN)

    assert median(steps) < 5
    # It has up to ten of the 13 names of a hue at first, and only half as many after 23 seconds.
    assert max(map(len, shown)) < 11
    assert mean(map(len, shown[220:250])) < 0.6 * mean(map(len, shown[:30]))
    assert set.union(*shown) == set(range(13))
    assert set(greens) == {(GREEN,) * 20}


@pytest.mark.parametrize(
    ("length", "zones", "count"),
    [(100, 0, 1), (100, 128, 8), (100, 255, 16), (8, 0, 1), (8, 128, 2), (8, 255, 4), (3, 128, 1)],
)
def test_the_zones_of_flow_are_how_often_the_palette_is_on_the_strip(
    length: int, zones: int, count: int
) -> None:
    frame = draw("Flow", 0, length=length, intensity=zones, palette=PALETTES["Rainbow"])
    ways = [(after - before + 180) % 360 - 180 > 0 for before, after in pairwise(hues(frame))]

    assert len(list(groupby(ways))) == count
    assert frame == frame[::-1] or count % 2


def test_flow_runs_out_of_the_borders_between_its_zones() -> None:
    look = {"length": 24, "palette": PALETTES["Rainbow"], "intensity": 110}  # two zones of twelve
    first, next_ = (draw("Flow", ms, **look) for ms in (0, 2000 / 12))

    assert draw("Flow", 2000, **look) == first
    assert next_[:11] == first[1:12]  # to the start
    assert next_[13:] == first[12:23]  # to the end


def test_washing_machine_spins_to_and_fro_and_rests_in_between() -> None:
    def turn(frame: Frame) -> float:
        """Return how far a pattern that repeats after 16 pixels has moved to the end, in rounds."""
        waves = (level(color) * exp(1j * tau * x / 16) for x, color in enumerate(frame))
        return phase(sum(waves)) / tau

    turns = [turn(frame) for frame in film("Washing Machine", 23.4, step=50, length=64, **GREYS)]
    paces = [(after - before + 0.5) % 1 - 0.5 for before, after in pairwise(turns)]
    there, rest, back, end = paces[:130], paces[130:234], paces[234:364], paces[364:]

    assert set(rest) == set(end) == {0}
    assert min(there) > -0.001
    assert max(back) < 0.001
    assert sum(there) == pytest.approx(4, abs=0.01)
    assert sum(back) == pytest.approx(-4, abs=0.01)
    assert max(there[:15] + there[-15:]) < 0.6 * max(there)


@pytest.mark.parametrize(("intensity", "width"), [(0, 8), (128, 16), (203, 24)])
def test_the_intensity_of_washing_machine_is_the_width_of_its_colours(
    intensity: int, width: int
) -> None:
    look = {"length": 80, "palette": PALETTES["Rainbow"], "intensity": intensity}
    frame = draw("Washing Machine", 0, **look)
    levels = [level(color) for color in frame]
    there, back = levels[: width // 2 + 1], levels[width // 2 : width + 1]

    assert levels[width:] == pytest.approx(levels[:-width], abs=0.03)
    assert there == pytest.approx(back[::-1], abs=0.03)
    assert abs(turned(frame[: width // 2 + 1])) > 330  # the whole palette


def test_every_pixel_of_blends_goes_through_the_whole_palette() -> None:
    look = {"palette": PALETTES["Rainbow"], "intensity": 255}
    for colors in zip(*film("Blends", 4, step=100, **look), strict=True):
        assert abs(turned((*colors, colors[0]))) == pytest.approx(360, abs=5)
    assert draw("Blends", 0, **look) == draw("Blends", 4000, **look) != draw("Blends", 3600, **look)


def test_the_colours_of_blends_lie_in_waves() -> None:
    look = {"palette": PALETTES["Rainbow"], "intensity": 255, "length": 64}
    frame = hues(draw("Blends", 0, **look))
    steps = [(after - before + 180) % 360 - 180 for before, after in pairwise(frame)]
    ways = [len(list(run)) for _, run in groupby(step > 0 for step in steps)]

    assert len(ways) in (8, 9)  # up and down four times, with waves of 16 pixels
    assert max(map(abs, steps)) > 60
    assert (frame[48] - frame[0]) % 360 == pytest.approx(360 * 48 / 85, abs=20)


def test_a_low_blend_speed_blurs_the_colours_of_blends() -> None:
    def contrast(intensity: int, speed: int = 128) -> float:
        look = {"length": 1, "intensity": intensity, "speed": speed, **GREYS}
        levels = course(film("Blends", 8, step=50, **look))
        return max(levels) - min(levels)

    slow, usual, fast = map(contrast, (0, 128, 255))
    assert 0.2 < slow < 0.8 * usual < usual < fast
    assert contrast(64, speed=192) < 0.9 * contrast(64)  # it blends for as long as before


# --- TV Simulator and Dynamic Smooth --------------------------------------------------------------


def test_tv_simulator_lights_the_whole_strip_in_one_colour() -> None:
    assert all(len(set(frame)) == 1 for frame in film("TV Simulator", 60))


def test_the_pictures_of_tv_simulator_last_up_to_two_and_a_half_seconds() -> None:
    colors = [frame[0] for frame in film("TV Simulator", 600, step=50, length=1)]
    held = [len(list(run)) * 50 for _, run in groupby(colors)]
    cuts = sum(dist(*map(rgb_to_oklab, pair)) > 0.15 for pair in pairwise(colors))
    fading = mean(before != after for before, after in pairwise(colors))

    assert 1500 < max(held) <= 2500
    assert cuts == pytest.approx(600 / 1.35 / 3, rel=0.35)  # a third of them comes at once
    assert 0.25 < fading < 0.45  # the others take all of their time at most, and half on average


def test_the_light_of_tv_simulator_is_pale_and_now_dark_and_now_bright() -> None:
    colors = {frame[0] for frame in film("TV Simulator", 600, step=500)}
    levels = [level(color) for color in colors]

    assert max(rgb_to_hsv(color).saturation for color in colors) < 72
    assert min(levels) < 0.4
    assert max(levels) > 0.75
    assert len({round(rgb_to_hsv(color).hue / 60) % 6 for color in colors}) == 6


def test_dynamic_smooth_is_dynamic_with_smooth_changes() -> None:
    assert film("Dynamic Smooth", 20) == film("Dynamic", 20, check1=True) != film("Dynamic", 20)


# --- Chunchun and Perlin Move ---------------------------------------------------------------------


def centre(frame: Frame) -> float:
    """Return the middle of the light on a strip."""
    light = [luminance(color) for color in frame]
    return sum(x * share for x, share in enumerate(light)) / sum(light)


@pytest.mark.parametrize(("length", "birds"), [(2, 2), (8, 2), (9, 3), (100, 3)])
def test_the_birds_of_chunchun_fly_one_behind_the_other(length: int, birds: int) -> None:
    look = {"length": length, "palette": PALETTES["Rainbow"], "intensity": 255}
    # Evenly spread over the way there and back, they turn round at the start one after another.
    colors = [draw("Chunchun", bird * 4930 / birds, **look)[0] for bird in range(birds + 1)]

    assert colors[0] == colors[birds] == RED
    assert len({round(rgb_to_hsv(color).hue / 30) for color in colors}) == birds
    assert max(len(lit(frame)) for frame in film("Chunchun", 5, **look)) <= 2 * birds


def test_a_bird_of_chunchun_flies_to_the_end_and_back_and_turns_softly() -> None:
    frames = film("Chunchun", 4.94, step=10, length=50, palette=PALETTES["Rainbow"])
    # The first bird is the only one that has nothing but red in its colour.
    first = [max(range(50), key=[r - g - b for r, g, b in frame].__getitem__) for frame in frames]

    assert first[0] == first[493] == 0
    assert first[246] == 49
    assert first[:247] == sorted(first[:247])
    assert first[247:] == sorted(first[247:], reverse=True)
    assert first[20] < 2  # slow where it turns
    assert first[133] - first[113] >= 6  # fast in the middle


@pytest.mark.parametrize(("intensity", "gap"), [(0, 900), (128, 1087), (255, 1643)])
def test_the_gap_size_of_chunchun_is_the_time_between_its_birds(intensity: int, gap: int) -> None:
    look = {"length": 12, "intensity": intensity, "color1": WHITE}
    starts = [draw("Chunchun", ms, **look)[0] for ms in (gap - 150, gap, gap + 150)]

    assert starts[0] != starts[1] == WHITE != starts[2]


@pytest.mark.parametrize(("length", "intensity", "count"), [(8, 0, 1), (8, 128, 2), (100, 128, 10)])
def test_the_dots_of_perlin_move_are_as_many_as_its_slider_says(
    length: int, intensity: int, count: int
) -> None:
    look = {"length": length, "intensity": intensity, "color1": WHITE, "custom1": 255}
    light = [sum(map(luminance, f)) for f in film("Perlin Move", 200, step=4000, **look)]

    assert max(light) == pytest.approx(count, rel=0.05)  # where none lies on another one


def test_the_dots_of_perlin_move_drift_slowly_to_every_place() -> None:
    frames = film("Perlin Move", 900, step=200, intensity=0, color1=WHITE, custom1=255)
    places = [centre(frame) for frame in frames]
    steps = [abs(after - before) for before, after in pairwise(places)]

    assert max(steps) < 0.2
    assert min(places) < 0.1
    assert max(places) > 6.9
    assert {round(place) for place in places} == set(range(8))


def test_the_fade_rate_of_perlin_move_is_how_soon_its_trail_is_gone() -> None:
    def trail(rate: int, speed: int = 128) -> float:
        look = {"length": 40, "intensity": 0, "color1": WHITE, "custom1": rate, "speed": speed}
        return mean(len(lit(frame)) for frame in film("Perlin Move", 80, step=500, **look))

    long, usual, short = map(trail, (0, 128, 255))
    assert long > usual + 1 > short + 1
    assert trail(64, speed=255) > trail(64) + 0.5  # a faster dot gets further in that time


def test_the_dots_of_perlin_move_do_not_follow_each_other() -> None:
    before, *later = (set(lit(f)) for f in film("Perlin Move", 60, step=1000, length=100))

    assert max(len(before & after) for after in later[5:]) < 0.7 * len(before)


def test_the_dots_of_perlin_move_do_not_all_turn_round_together() -> None:
    def moved(ms: int) -> float:
        frames = [draw("Perlin Move", ms + more, length=100, color1=WHITE) for more in (0, 400)]
        return sum(abs(luminance(b) - luminance(a)) for a, b in zip(*frames, strict=True))

    # Every 20 seconds, smooth noise is flat.
    assert mean(map(moved, range(19_800, 99_800, 20_000))) > 1


# --- Flow Stripe and Wavesins ---------------------------------------------------------------------


def test_flow_stripe_is_stretched_until_it_shows_one_colour() -> None:
    spans = [abs(turned(frame)) for frame in film("Flow Stripe", 10.4, step=100, length=40)]

    assert spans[0] == spans[52] == turned(draw("Flow Stripe", 5200, length=40, speed=200)) == 0
    assert spans[26] == pytest.approx(max(spans), abs=3) == pytest.approx(351, abs=3)
    assert max(abs(after - before) for before, after in pairwise(spans)) < 45


def test_the_hue_speed_of_flow_stripe_turns_its_colours_round() -> None:
    def middle(speed: int) -> float:
        frames = film("Flow Stripe", 8, step=100, length=9, speed=speed)
        return turned(tuple(frame[4] for frame in frames))

    assert middle(128) == pytest.approx(360, abs=15)
    assert middle(64) == pytest.approx(180, abs=35)


def test_the_effect_speed_of_flow_stripe_is_how_often_it_is_stretched() -> None:
    def times(intensity: int) -> int:
        frames = film("Flow Stripe", 20.8, step=50, length=40, intensity=intensity)
        whole = [abs(turned(frame)) > 180 for frame in frames]
        return sum(now for now, _ in groupby(whole))

    assert [times(value) for value in (64, 128, 192)] == [2, 4, 8]


def test_the_lights_of_wavesins_swell_once_a_second_and_neighbours_in_turn() -> None:
    one, other = ([level(f[x]) for f in film("Wavesins", 10.1, step=10)] for x in (2, 3))
    top = level(RGB(255, 160, 0))

    assert one[:-101] == pytest.approx(one[101:], abs=0.01)
    assert correlation(one, other) < -0.99
    assert (min(one), max(one)) == pytest.approx((0.1 * top, top), abs=0.01)


def test_wavesins_without_variation_swells_everywhere_at_once() -> None:
    assert all(len(set(frame)) == 1 for frame in film("Wavesins", 5, intensity=0))


def test_the_colours_of_wavesins_begin_at_one_place_of_the_palette_and_have_a_range() -> None:
    def shown(**look: int) -> list[float]:
        frames = film("Wavesins", 20, step=50, length=20, palette=PALETTES["Rainbow"], **look)
        return [hue for frame in frames for color, hue in zip(frame, hues(frame), strict=True)]

    assert set(shown(custom1=0, custom2=0)) == {0}
    assert max(shown(custom1=64, custom2=64)) - min(shown(custom1=64, custom2=64)) < 130
    assert min(shown(custom1=64, custom2=64)) > 55
    assert variety([hs_to_rgb(HS(hue, 100)) for hue in shown(custom1=0, custom2=255)]) == 12


def test_the_colours_of_wavesins_swing_once_in_eight_seconds() -> None:
    look = {"palette": PALETTES["Rainbow"], "custom1": 0, "custom2": 128, "custom3": 0}
    # Every light is at its brightest at these moments, so that its hue can be seen.
    course = [hues(draw("Wavesins", 505 + 1010 * n, intensity=0, **look))[0] for n in range(17)]

    assert course[4] > 120 > 20 > course[0]
    assert course[8:] == pytest.approx(course[:9], abs=15)


def test_the_colour_variation_of_wavesins_is_how_much_neighbours_differ() -> None:
    def spread(variation: int) -> float:
        look = {"palette": PALETTES["Rainbow"], "custom1": 0, "custom2": 128, "intensity": 0}
        brightest = [505 + 1010 * number for number in range(16)]
        frames = [draw("Wavesins", ms, custom3=variation, **look) for ms in brightest]
        return mean(max(hues(frame)) - min(hues(frame)) for frame in frames)

    assert spread(0) < 1
    assert spread(0) < spread(8) < spread(16)


# --- Shimmer --------------------------------------------------------------------------------------

BRIGHT: dict[str, Any] = {"palette": PALETTES["* Color 1"], "color1": WHITE, "length": 40}


def passes(seconds: float, **look: Any) -> list[tuple[bool, list[Frame]]]:
    """Return when the light of Shimmer is on the strip and when not, in frames of 50 ms.

    It starts outside the strip, so the first of them is a frame without light.
    """
    frames = film("Shimmer", seconds, step=50, **BRIGHT | look)
    return [(on, list(run)) for on, run in groupby(frames, key=lambda f: bool(lit(f)))][1:-1]


def waits(seconds: float, **look: Any) -> list[float]:
    """Return how many seconds the strip rests between two lights of Shimmer."""
    return [len(run) * 0.05 for on, run in passes(seconds, **look) if not on]


def test_a_light_of_shimmer_crosses_the_strip_and_waits() -> None:
    way = [centre(frame) for frame in passes(6, custom1=20)[0][1]]

    assert way == sorted(way)
    assert way[0] < 2
    assert way[-1] > 37
    assert waits(30, custom1=20) == pytest.approx([60 * 10 / 255] * 7, abs=0.1)


@pytest.mark.parametrize(("intensity", "seconds"), [(64, 15), (255, 60)])
def test_the_interval_of_shimmer_is_up_to_a_minute(intensity: int, seconds: int) -> None:
    rests = waits(150, custom1=0, intensity=intensity)

    assert rests == pytest.approx([seconds] * len(rests), abs=0.2)
    assert len(rests) >= 2


def test_shimmer_without_an_interval_does_not_rest() -> None:
    assert sum(waits(30, custom1=0, intensity=0)) < 0.2


def test_a_sporadic_shimmer_waits_for_a_random_time() -> None:
    rests = waits(300, custom1=0, check3=True)

    assert max(rests) > 3 * min(rests)
    assert max(rests) < 60 * 10 / 255 + 1 + 0.1
    assert max(waits(60, custom1=0, intensity=0, check3=True)) > 0.3


@pytest.mark.parametrize(("size", "width"), [(0, 1), (32, 25), (64, 51), (128, 101), (255, 101)])
def test_the_size_of_shimmer_is_the_width_of_its_light(size: int, width: int) -> None:
    frame = draw("Shimmer", 0, **BRIGHT | {"length": 101, "speed": 0, "custom1": size})

    assert len(lit(frame)) == pytest.approx(width, abs=2)
    assert frame[50] == WHITE
    assert (level(frame[0]) > 0.6) == (size == 255)


def test_a_shimmer_without_speed_stands_in_the_middle() -> None:
    frames = set(film("Shimmer", 60, **BRIGHT | {"speed": 0}))

    assert len(frames) == 1
    assert centre(frames.pop()) == pytest.approx(19.5, abs=0.01)


def test_shimmer_can_run_the_other_way() -> None:
    there, back = (film("Shimmer", 8, **BRIGHT | {"check2": on}) for on in (False, True))

    assert back == [frame[::-1] for frame in there]


def test_the_light_of_shimmer_shows_the_colours_that_lie_along_the_strip() -> None:
    look = {"palette": PALETTES["Rainbow"], "color2": BLACK, "check2": True}
    rainbow = draw("Blink", 0, palette=PALETTES["Rainbow"])

    for frame in film("Shimmer", 5, **look):
        for x in lit(frame):
            if max(frame[x]) > 100:
                assert turned((frame[x], rainbow[x])) == pytest.approx(0, abs=5)


def stripes(ms: float, **look: Any) -> list[int]:
    """Return where a still and very wide Shimmer is lighter than on both sides."""
    whole = BRIGHT | {"length": 80, "speed": 0, "custom1": 255}
    levels = [level(color) for color in draw("Shimmer", ms, **whole | look)]
    return [
        x
        for x, (left, here, right) in enumerate(
            zip(levels, levels[1:], levels[2:], strict=False), 1
        )
        if left < here >= right
    ]


def test_a_zebra_of_shimmer_has_regular_stripes_and_others_have_not() -> None:
    zebra = stripes(0, custom2=64, check1=True)
    gaps = {after - before for before, after in pairwise(zebra)}
    others = stripes(0, custom2=64)

    assert len(stripes(0)) == 1  # only the light itself
    assert gaps <= {7, 8}
    assert len({after - before for before, after in pairwise(others)}) > 2
    assert len(stripes(0, custom2=128, check1=True)) > 1.7 * len(zebra)


def test_the_stripes_of_shimmer_move_with_flow() -> None:
    look = {"custom2": 64, "check1": True}

    assert stripes(0, **look) == stripes(5000, **look)
    assert stripes(0, custom3=16, **look) != stripes(300, custom3=16, **look)
    assert stripes(0, custom3=31, **look) == stripes(700, custom3=31, **look)
    assert stripes(0, custom3=31, **look) != stripes(350, custom3=31, **look)


# --- PacMan ---------------------------------------------------------------------------------------

YELLOW = RGB(255, 255, 0)
CHASED = RGB(0, 0, 255)


def pac(step: float, **changes: Any) -> Frame:
    """Draw PacMan when he has made this many steps. What blinks is on after each second one."""
    look = {"length": 40, "speed": 128, "check1": False, "intensity": 0, "custom1": 0} | changes
    return draw("PacMan", step * 500, **look)


def test_pacman_runs_to_the_end_with_the_ghosts_behind_him_and_chases_them_back() -> None:
    for step in (12, 20, 38):
        assert where(pac(step), YELLOW) == [step]
        assert lit(pac(step)) == [step - 10, step - 8, step - 6, step - 4, step, 39]
    colors = [pac(20)[x] for x in (16, 14, 12, 10)]

    assert len(set(colors)) == 4
    assert colors[0] == RED
    for step in (12, 20, 38):
        back = pac(78 - step)
        assert where(back, YELLOW) == [step]
        assert where(back, CHASED) == [step - 10, step - 8, step - 6, step - 4]
    assert pac(78 + 20) == pac(20)  # it starts over


@pytest.mark.parametrize(("intensity", "count"), [(0, 1), (100, 4), (255, 10)])
def test_the_power_dots_of_pacman_are_evenly_spread_and_blink(intensity: int, count: int) -> None:
    on, off = (lit(pac(step, intensity=intensity)) for step in (2, 1))

    assert on == [2, *(40 * (number + 1) // count - 1 for number in range(count))]
    assert off == [1]
    assert pac(2)[39] == RGB(255, 110, 0)


def test_the_ghosts_run_when_pacman_has_eaten_a_power_dot() -> None:
    look = {"intensity": 100}
    dots = [9, 19, 29, 39]
    steps = 0
    for number, dot in enumerate(dots):
        assert where(pac(steps + dot, **look), YELLOW) == [dot]
        assert CHASED not in pac(steps + dot - 1, **look)
        assert CHASED in pac(steps + dot + 3, **look) or dot < 12
        left = dots[number + 1 :] or dots  # after the last one it starts over
        assert lit(pac(steps + 2 * dot, **look))[1:] == left
        steps += 2 * dot


@pytest.mark.parametrize(("slider", "ghosts"), [(0, 1), (12, 4), (31, 8)])
def test_pacman_is_chased_by_as_many_ghosts_as_the_slider_says(slider: int, ghosts: int) -> None:
    assert len(lit(pac(39, custom3=slider))) == ghosts + 1


def test_the_ghosts_of_pacman_take_their_colours_from_a_palette() -> None:
    frame = pac(30, palette=PALETTES["Rainbow"], custom3=31)
    ghosts = [frame[x] for x in lit(frame) if frame[x] != YELLOW]

    assert variety(ghosts) >= 7
    assert where(frame, YELLOW) == [30]


def test_ghosts_that_walk_close_together_leave_no_dark_seam() -> None:
    # On this strip he turns round after 11 steps. From the 14th to the 17th, four ghosts pass by.
    light = {
        round(luminance(pac(step / 8, length=12, custom1=255)[3]), 2)
        for step in range(8 * 14, 8 * 17 + 1)
    }

    assert light == {0.07, 1}  # as blue and as white as a ghost that covers all of the pixel


def test_the_ghosts_of_pacman_blink_when_they_are_near_the_start() -> None:
    def blinks(distance: int) -> set[int]:
        frames = [pac(step, custom1=distance) for step in range(39, 78)]
        return {x for frame in frames for x in where(frame, WHITE)}

    assert blinks(0) == set()
    assert max(blinks(64)) == 9
    assert max(blinks(128)) == 19


def test_pacman_eats_the_dots() -> None:
    every, second = (pac(20, check1=True, check3=compact) for compact in (True, False))

    assert set(lit(every)) >= set(range(21, 40))
    assert set(lit(second)) & set(range(21, 39)) == set(range(22, 39, 2))
    assert lit(second)[:5] == [10, 12, 14, 16, 20]


def test_smear_leaves_the_colours_of_pacman_behind() -> None:
    frame = pac(20, check2=True)

    assert frame[:11] == (frame[10],) * 11  # what the last ghost has left
    assert frame[11] == frame[12]
    assert frame[17:21] == (YELLOW,) * 4
    assert frame[21:39] == (BLACK,) * 18
    # On his way back, the first pixels still show who came by last on the way there.
    assert pac(78 - 20, check2=True) == (
        *(frame[10],) * 10,
        *(CHASED,) * 10,
        *(YELLOW,) * 20,
    )


def test_nothing_of_pacmans_colour_is_left_where_he_has_not_been() -> None:
    chasing = pac(12, check2=True, intensity=100)  # after the first of four power dots

    assert where(chasing, YELLOW) == list(range(6, 10))
    assert lit(chasing[10:]) == [9, 19, 29]


def test_the_blur_of_pacman_spreads_the_light() -> None:
    sharp, soft = pac(20.0), pac(20.0, custom2=255)

    assert len(lit(soft)) > len(lit(sharp))
    assert sum(map(luminance, soft)) == pytest.approx(sum(map(luminance, sharp)), rel=0.03)
    assert soft[20].red > 100


# --- Morse Code -----------------------------------------------------------------------------------

UNIT = 200  # the length of a dot at WLED's default speed
MORSE = {
    ".-.-.": "<end>",
    **{"..": "I", ".-..": "L", "---": "O", "...-": "V", ".": "E", ".--": "W", "-..": "D"},
    "-.-.--": "!",
}


def heard(light: list[bool]) -> str:
    """Read Morse code from what a light shows in each unit of time."""
    signs, text = "", ""
    runs = [(on, len(list(run))) for on, run in groupby(light)]
    for on, length in runs[:-1]:  # the last one may be cut off
        if on:
            assert length in (1, 3)
            signs += "." if length == 1 else "-"
        elif length >= 3:
            assert length in (3, 7)
            text += MORSE[signs] + (" " if length == 7 else "")
            signs = ""
    return text


def message(x: int = 0, **changes: Any) -> str:
    frames = [draw("Morse Code", (i + 0.5) * UNIT, check1=True, **changes) for i in range(400)]
    text = heard([bool(max(frame[x])) for frame in frames])
    return text[: text.index("I", 1)].strip()


def test_morse_code_flashes_wleds_message() -> None:
    assert message() == "I LOVE WLED!"
    assert message(check2=False) == "I LOVE WLED"
    assert message(check3=True) == "I LOVE WLED! <end>"


def test_morse_code_lets_the_message_run_through_the_strip() -> None:
    flashing, running = (
        [draw("Morse Code", i * UNIT, check1=on) for i in range(150)] for on in (True, False)
    )

    assert all(len(set(frame)) == 1 for frame in flashing)
    for x in range(8):
        assert [frame[x] for frame in running[: 150 - x]] == [f[0] for f in flashing[x:]]


def test_morse_code_has_a_colour_for_each_word_or_for_each_sign() -> None:
    def shown(unit: int, spacing: int) -> RGB:
        return draw("Morse Code", unit * UNIT, check1=True, custom3=spacing)[0]

    words = [color for color, _ in groupby(shown(i, 0) for i in range(300)) if max(color)]
    changes = [color for color, _ in groupby(words)]
    assert len(set(changes)) == 3
    assert changes[:4] == [*changes[:3], changes[0]]
    # Otherwise, the whole palette passes in as long as 256 dots, divided by the value.
    assert shown(64, 4) == shown(32, 8) == shown(16, 16) == shown(0, 4) == RED
    assert 120 < hues((shown(32, 4),))[0] < 240


# --- the Sinelons ---------------------------------------------------------------------------------

SWING = 4860  # the time in which a dot of Sinelon goes to the end and back


def test_sinelon_swings_to_the_end_and_back_like_a_pendulum() -> None:
    places = []
    for eighth in range(9):
        frame = draw("Sinelon", SWING * eighth / 8, length=101, intensity=0, color1=WHITE)
        light = [*map(level, frame)]
        places.append(light.index(max(light)))

    assert places == pytest.approx([0, 15, 50, 85, 100, 85, 50, 15, 0], abs=1)


@pytest.mark.parametrize(("intensity", "left"), [(0, 0), (128, 0.16), (255, 0.79)])
def test_the_trail_of_sinelon_is_how_long_it_glows(intensity: int, left: float) -> None:
    frame = draw("Sinelon", SWING / 2, length=40, intensity=intensity, color1=WHITE)
    light = [*map(level, frame)]

    assert light == sorted(light)  # the dot has come from the start
    assert (light[0], light[-1]) == pytest.approx((left, 1), abs=0.01)
    back = draw("Sinelon", SWING, length=40, intensity=intensity, color1=WHITE)
    assert back == frame[::-1]


@pytest.mark.parametrize(
    ("name", "background"),
    [("Sinelon", "color2"), ("Sinelon Dual", "color2"), ("Sinelon Rainbow", "color3")],
)
def test_the_trail_of_a_sinelon_fades_into_the_background(name: str, background: str) -> None:
    assert BLUE in draw(name, SWING / 2, length=40, intensity=0, **{background: BLUE})


@pytest.mark.parametrize("name", ["Sinelon", "Sinelon Dual"])
def test_the_trail_of_a_sinelon_does_not_turn_white_on_its_way_to_the_opposite_colour(
    name: str,
) -> None:
    look = {"length": 40, "color1": RGB(255, 255, 0), "color2": BLUE}
    colors = {color for frame in film(name, 5, step=250, **look) for color in frame}

    assert len(colors) > 100
    assert min(rgb_to_hsv(color).saturation for color in colors) > 95


@pytest.mark.parametrize("palette", ["Default", "* Color 1"])
def test_the_second_dot_of_sinelon_dual_mirrors_the_first_in_the_third_colour(palette: str) -> None:
    look = {"length": 101, "palette": PALETTES[palette], "color1": RED, "color3": GREEN}
    start, middle, end = (draw("Sinelon Dual", SWING * part / 4, **look) for part in range(3))

    assert (where(start, RED), where(start, GREEN)) == ([0], [100])
    assert (where(middle, RED), where(middle, GREEN)) == ([50], [])
    assert (where(end, RED), where(end, GREEN)) == ([100], [0])
    # Each dot covers the trail of the other one with its own.
    assert {(color.red > 0, color.green > 0) for color in end[:50]} == {(False, True)}
    assert {(color.red > 0, color.green > 0) for color in end[51:]} == {(True, False)}


def test_the_dot_of_sinelon_rainbow_goes_through_the_palette_in_two_seconds() -> None:
    frames = film("Sinelon Rainbow", 2.4, length=101, intensity=0)[3:24]
    dot = tuple(frame[lit(frame)[-2]] for frame in frames)  # it is on its way to the end

    assert abs(turned(dot)) == pytest.approx(360, abs=10)


def test_the_trail_of_sinelon_rainbow_keeps_its_colours() -> None:
    passes = SWING / 4  # the middle of the strip
    colors = [draw("Sinelon Rainbow", passes + ms, length=101)[50] for ms in (0, 500, 1000)]

    assert hues(tuple(colors)) == pytest.approx(hues(tuple(colors[:1])) * 3, abs=3)
    assert level(colors[0]) > level(colors[1]) + 0.05 > level(colors[2]) + 0.1


# --- Candle and Candle Multi ----------------------------------------------------------------------


def test_candle_lights_the_whole_strip_with_one_flame() -> None:
    frames = film("Candle", 60, step=50, color1=WHITE)
    steps = [after - before for before, after in pairwise(course(frames))]
    lows = [i for i, (one, other) in enumerate(pairwise(steps)) if one < 0 <= other]
    gaps = [(after - before) * 50 for before, after in pairwise(lows)]

    assert all(len(set(frame)) == 1 for frame in frames)
    assert 400 < mean(gaps) < 800
    assert max(gaps) > 3 * min(gaps)  # it flickers irregularly
    assert max(map(abs, steps)) < 0.3


@pytest.mark.parametrize(("intensity", "lowest"), [(0, 1), (128, 0.72), (255, 0.44)])
def test_the_intensity_of_candle_is_how_much_it_flickers(intensity: int, lowest: float) -> None:
    light = course(film("Candle", 300, length=1, intensity=intensity, color1=WHITE))

    assert (min(light), max(light)) == pytest.approx((lowest, 1), abs=0.01)


def test_every_pixel_of_candle_multi_is_a_candle_of_its_own() -> None:
    frames = film("Candle Multi", 60, step=200, color1=WHITE)
    candles = [[*map(level, light)] for light in zip(*frames, strict=True)]

    for candle in candles:
        assert (min(candle), max(candle)) == pytest.approx((0.51, 1), abs=0.04)
    for candle, other in pairwise(candles):
        assert abs(correlation(candle, other)) < 0.25


def test_the_candles_of_candle_multi_do_not_change_in_step() -> None:
    frames = film("Candle Multi", 3, step=15, length=30, intensity=255, color1=WHITE)
    changes = [
        mean(abs(level(after) - level(before)) for before, after in zip(*pair, strict=True))
        for pair in pairwise(frames)
    ]

    assert min(changes) > 0.5 * mean(changes)  # they are never all still


# --- Percent --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("percent", "first", "end"),
    [
        (0, 0, 0),
        (25, 0, 25),
        (100, 0, 100),
        (101, 1, 100),
        (150, 50, 100),
        (200, 0, 0),
        (255, 0, 0),
    ],
)
def test_percent_lights_the_strip_from_its_start_and_above_100_clears_it_again(
    percent: int, first: int, end: int
) -> None:
    assert lit(draw("Percent", 10_000, length=100, intensity=percent)) == [*range(first, end)]


def test_percent_lights_its_last_pixel_in_part() -> None:
    frame = draw("Percent", 10_000, length=5, intensity=50, color1=WHITE)

    assert [*map(luminance, frame)] == pytest.approx([1, 1, 0.5, 0, 0], abs=0.01)
    colored = draw("Percent", 10_000, length=5, intensity=50, color1=RGB(255, 255, 0), color2=BLUE)
    assert rgb_to_hsv(colored[2]).saturation > 90


@pytest.mark.parametrize(("speed", "ms"), [(64, 2000), (128, 1000), (192, 500)])
def test_the_speed_of_percent_is_how_fast_it_fills_the_strip(speed: int, ms: int) -> None:
    look = {"length": 40, "speed": speed, "intensity": 100}
    shown = [lit(draw("Percent", ms * quarter / 4, **look)) for quarter in range(5)]

    assert shown == [[*range(count)] for count in (0, 10, 20, 30, 40)]


def test_percent_goes_on_from_what_the_strip_shows() -> None:
    strip = Strip(map(str, range(10)), crossfade_ms=0)
    strip.select("FX_MODE_PERCENT")

    def after(ms: float, **changes: Any) -> list[int]:
        strip.settings = replace(strip.settings, **changes)
        return lit(strip.advance(ms).colors)

    assert after(1000, intensity=60) == [*range(6)]
    assert after(500, intensity=90) == [*range(6)]  # it passes the pixels that are lit already
    assert after(300) == [*range(8)]
    assert after(200) == [*range(9)]
    assert after(300, intensity=30) == [*range(7)]  # now it comes from the end
    assert after(700) == [*range(3)]


def test_percent_shows_the_palette_or_one_colour() -> None:
    look = {"intensity": 100, "palette": PALETTES["Rainbow"]}

    assert draw("Percent", 1000, **look) == draw("Blink", 0, palette=look["palette"], color1=BLACK)
    assert draw("Percent", 1000, check1=True, color1=RED, **look) == (RED,) * 8


# --- Plasma ---------------------------------------------------------------------------------------


def test_plasma_has_soft_bubbles_with_dark_gaps() -> None:
    frames = film("Plasma", 60, step=1000, length=100, color1=WHITE)
    levels = [[*map(level, frame)] for frame in frames]

    assert 0.1 < dark(frames) < 0.3
    assert all(min(light) < 0.1 and max(light) > 0.9 for light in levels)
    assert mean(0.2 < one < 0.9 for light in levels for one in light) > 0.5


@pytest.mark.parametrize(("phase", "count"), [(64, 6), (128, 12), (192, 23)])
def test_the_phase_of_plasma_is_how_many_bubbles_there_are(phase: int, count: int) -> None:
    frames = film("Plasma", 60, step=3000, length=200, speed=phase, color1=WHITE)

    assert mean(map(dots, frames)) == pytest.approx(count, rel=0.1)


def test_the_bubbles_of_plasma_sway_to_and_fro() -> None:
    paces = []
    for ms in range(0, 60_000, 500):
        frames = (draw("Plasma", at, length=60, color1=WHITE) for at in (ms, ms + 500))
        before, after = ([*map(level, frame)] for frame in frames)
        ways = {by: correlation(before[4 - by : 56 - by], after[4:56]) for by in range(-4, 5)}
        paces.append(max(ways, key=ways.__getitem__))

    assert (min(paces), max(paces)) == (-2, 2)
    assert abs(sum(paces)) < 0.2 * sum(map(abs, paces))


def test_the_colour_of_plasma_goes_with_its_light() -> None:
    look = {"palette": PALETTES["* Color Gradient"], "color1": RED, "color2": BLUE}
    frames = film("Plasma", 20, step=1000, length=50, **look)
    colors = sorted({color for frame in frames for color in frame if max(color) > 60}, key=level)
    turns = [hue or 360 for hue in hues(tuple(colors))]

    assert turns == pytest.approx(sorted(turns), abs=10)
    assert (turns[0], turns[-1]) == pytest.approx((240, 360), abs=5)


@pytest.mark.parametrize("intensity", [0, 64, 128])
def test_the_intensity_of_plasma_is_how_bright_it_is(intensity: int) -> None:
    pairs = zip(
        draw("Plasma", 0, length=100, color1=WHITE, intensity=intensity),
        draw("Plasma", 0, length=100, color1=WHITE, intensity=intensity + 64),
        strict=True,
    )
    light = [(luminance(one), luminance(other)) for one, other in pairs]
    ratios = [after / before for before, after in light if before > 0.2 and after < 0.99]

    assert ratios
    assert ratios == pytest.approx([2] * len(ratios), rel=0.03)


# --- Bouncing Balls, Popcorn and Drip -------------------------------------------------------------


def test_a_ball_bounces_lower_and_lower_and_jumps_up_again() -> None:
    def height(ms: float) -> float:
        return centre(draw("Bouncing Balls", ms, length=101, intensity=0, color1=WHITE))

    rise = [height(ms) for ms in (0, 450, 900, 1350, 1800)]
    assert rise == pytest.approx([0, 44, 75, 94, 100], abs=1)
    tops = [height(ms) for ms in (5076, 7763, 9966, 12_578 + 1800)]
    assert tops == pytest.approx([67, 45, 30, 100], abs=1)
    ground = [height(ms) for ms in (3600, 6552, 8973, 10_960, 12_500)]  # there it rests at last
    assert ground == pytest.approx([0] * 5, abs=1)


@pytest.mark.parametrize(
    ("length", "intensity", "balls"),
    [(8, 0, 1), (8, 128, 2), (8, 255, 3), (1, 255, 1), (3, 255, 1), (5, 255, 2), (40, 255, 3)],
)
def test_bouncing_balls_has_up_to_three_balls_and_fewer_on_a_short_strip(
    length: int, intensity: int, balls: int
) -> None:
    look = {"length": length, "intensity": intensity, "color1": WHITE}
    light = [sum(map(luminance, frame)) for frame in film("Bouncing Balls", 13, **look)]

    assert max(light) == pytest.approx(balls, rel=0.02)  # where none covers another one


def test_each_ball_has_a_colour_of_its_own() -> None:
    look = {"length": 20, "intensity": 255, "palette": PALETTES["Rainbow"]}
    shown = {rgb_to_oklab(color) for frame in film("Bouncing Balls", 13, **look) for color in frame}

    for color in draw("Blink", 0, length=4, palette=look["palette"], color1=BLACK)[:3]:
        assert min(dist(rgb_to_oklab(color), one) for one in shown) < 0.03


def test_the_kernels_of_popcorn_fly_up_and_fall_back() -> None:
    frames = film("Popcorn", 300, length=30, intensity=0, color1=WHITE)
    flights = [[*run] for up, run in groupby(frames, key=lambda f: bool(lit(f))) if up][1:-1]
    tops = []
    for flight in flights:
        if max(sum(map(luminance, frame)) for frame in flight) < 1.05:  # just one kernel
            places = [*map(centre, flight)]
            assert max(places[0], places[-1]) < 6
            assert places.index(max(places)) / len(places) == pytest.approx(0.5, abs=0.1)
            tops.append(max(places) / 29)

    assert len(tops) > 15
    assert 0.59 < min(tops) < 0.7
    assert 0.9 < max(tops) <= 1


def test_the_kernels_of_popcorn_pop_at_uneven_times_in_many_colours() -> None:
    frames = film("Popcorn", 300, length=4, intensity=0, palette=PALETTES["Rainbow"])
    pops = [
        i for i, (before, after) in enumerate(pairwise(frames)) if lit(after) and not lit(before)
    ]

    assert len({pop % 15 for pop in pops}) >= 4  # one can pop every 1.5 seconds
    assert variety([color for frame in frames for color in frame if max(color) > 200]) > 8


def test_the_intensity_of_popcorn_is_how_many_kernels_there_are() -> None:
    def kernels(intensity: int) -> float:
        """Return how many are in the air, on average."""
        frames = film("Popcorn", 300, step=500, length=20, intensity=intensity, color1=WHITE)
        return mean(sum(map(luminance, frame)) for frame in frames)

    assert [*map(kernels, (0, 128, 255))] == pytest.approx([0.35, 1.05, 1.35], rel=0.15)


def test_a_drop_of_drip_swells_and_falls_faster_and_faster() -> None:
    frames = film("Drip", 3.6, step=20, length=50, intensity=0, color1=WHITE)
    hanging = [level(frame[-1]) for frame in frames]
    lowest = [min(lit(frame)) for frame in frames]
    swollen, lands = hanging.index(max(hanging)), lowest.index(0)

    assert 45 <= swollen <= 80  # after 0.9 to 1.6 seconds
    assert hanging[: swollen + 1] == sorted(hanging[: swollen + 1])
    assert (hanging[0], hanging[swollen], hanging[-1]) == pytest.approx((0.35, 1, 0.35), abs=0.02)
    assert lands - swollen == pytest.approx(55, abs=2)
    assert lowest[(swollen + lands) // 2] == pytest.approx(0.75 * 49, abs=2)
    halfway = frames[(swollen + lands) // 2]
    tail = halfway[min(lit(halfway)) + 2 :][:4]
    assert [*map(level, tail)] == pytest.approx([0.375, 0.225, 0.075, 0], abs=0.08)


def test_a_drop_of_drip_splashes_where_it_lands() -> None:
    frames = film("Drip", 3.6, step=20, length=20, intensity=0, color1=WHITE)
    levels = [[*map(level, frame[:4])] for frame in frames]
    lands = next(i for i, light in enumerate(levels) if light[0] > 0.99)
    first, _, spark, beyond = zip(*levels[lands : lands + 36], strict=True)

    assert min(first[:15]) > 0.99
    assert first[-1] == 0
    assert 0.2 < max(spark) < 0.5
    assert 10 <= spark.index(max(spark)) <= 25  # it takes 0.7 seconds to hop up and fall back
    assert max(beyond[6:]) == 0


@pytest.mark.parametrize(("intensity", "drops"), [(0, 1), (64, 2), (128, 3), (255, 4)])
def test_the_drops_of_drip_take_turns_and_have_colours_of_their_own(
    intensity: int, drops: int
) -> None:
    look = {"intensity": intensity, "palette": PALETTES["Rainbow"]}
    first = [frame[0] for frame in film("Drip", 14.4, step=20, **look)]
    puddles = [color for color, run in groupby(first) if color != BLACK and len([*run]) >= 4]

    assert len(puddles) == pytest.approx(4 * drops, abs=1)  # each falls every 3.6 seconds, about
    assert len(set(puddles)) == drops
    assert puddles[drops:] == puddles[:-drops]


# --- Fireworks Starburst and Dancing Shadows ------------------------------------------------------


@cache
def stars(intensity: int, length: int = 16) -> list[list[Frame]]:
    """Return the frames of each star of Starburst that a strip shows alone, 100 ms a frame."""
    look = {"length": length, "speed": 0, "intensity": intensity}
    frames = film("Fireworks Starburst", 300, **look)
    lives = [[*life] for alight, life in groupby(frames, key=lambda f: bool(lit(f))) if alight]
    return [life for life in lives[1:-1] if len(life) <= 18]


def test_a_star_is_white_and_grows_and_breaks_into_coloured_fragments() -> None:
    lives = stars(255)

    assert len(lives) > 20
    for life in lives:
        sizes = [len(lit(frame)) for frame in life]
        assert sizes[:6] == sorted(sizes[:6])
        assert sizes[0] < sizes[5]
        assert dots(life[5]) == 1
        assert dots(life[12]) >= 3
        assert sizes[12] <= sizes[5] - 4
        tones = [rgb_to_hsv(max(frame, key=level)).saturation for frame in life]
        assert tones[0] < 50
        assert min(tones[4:8]) > 90
    assert variety([max(life[6], key=level) for life in lives]) > 6


def test_a_star_flies_as_far_to_both_sides_and_some_fly_further_than_others() -> None:
    reaches = []
    for life in stars(128, length=32):  # two zones, and many stars fly into the other one
        young, grown = lit(life[0]), lit(life[5])
        middle = (young[0] + young[-1]) / 2
        to_start, to_end = middle - grown[0], grown[-1] - middle
        reaches.append(max(to_start, to_end))
        assert abs(to_start - to_end) <= 1 or grown[0] == 0 or grown[-1] == 31

    assert len(reaches) > 15
    assert min(reaches) < 9
    assert 13 < max(reaches) <= 16


def young_stars(frame: Frame) -> int:
    """Return how many stars are still white, on a strip where they turn red."""
    return dots(tuple(BLACK if rgb_to_hsv(color).saturation > 60 else color for color in frame))


def test_the_stars_burst_at_uneven_times_and_everywhere() -> None:
    look = {"speed": 255, "palette": PALETTES["* Color 1"], "color1": RED}
    young = [young_stars(frame) for frame in film("Fireworks Starburst", 90, length=16, **look)]
    bursts = [i for i, (before, after) in enumerate(pairwise(young)) if after > before]
    gaps = [after - before for before, after in pairwise(bursts)]

    assert mean(gaps) == pytest.approx(18, abs=0.5)  # one every 1.8 seconds
    assert max(gaps) - min(gaps) > 6
    # On a longer strip, there are more of them, and at every moment some are young.
    counts = [
        young_stars(draw("Fireworks Starburst", ms, length=640, **look))
        for ms in range(0, 1800, 300)
    ]
    assert min(counts) > 0
    assert mean(counts) == pytest.approx(40 * mean(young), rel=0.3)


def test_the_fragments_of_a_star_are_as_many_as_its_slider_says() -> None:
    few, usual, many = (
        mean(len(lit(life[12])) for life in stars(intensity)) for intensity in (0, 128, 255)
    )

    assert 1 < few <= 2  # some fly over the end of the strip
    assert few + 1.5 < usual < many - 1.5


def test_the_chance_is_how_often_a_star_bursts() -> None:
    few, usual, many = (
        dark(film("Fireworks Starburst", 200, step=500, length=64, speed=chance))
        for chance in (0, 128, 255)
    )

    assert few > usual + 0.2 > many + 0.25


def spotlight(seconds: float, step: int, **look: Any) -> list[Frame]:
    """Return what Dancing Shadows shows with a single spotlight."""
    white = {"length": 40, "intensity": 0, "palette": PALETTES["* Color 1"], "color1": WHITE}
    return film("Dancing Shadows", seconds, step=step, **white | look)


def test_the_spotlights_of_dancing_shadows_wander_both_ways() -> None:
    places = [mean(lit(frame) or [0]) for frame in spotlight(300, 200)]
    ways = Counter(after > before for before, after in pairwise(places) if before != after)

    assert min(ways.values()) > 0.2 * sum(ways.values())


def test_every_spotlight_has_a_pace_of_its_own() -> None:
    def pace(seed: int) -> float:
        """Return how many pixels it moves in a second."""
        places = [centre(frame) for frame in spotlight(20, 500, seed=seed) if lit(frame)]
        return 2 * median(abs(after - before) for before, after in pairwise(places))

    paces = [pace(seed) for seed in range(12)]
    assert 2.5 < min(paces) < 4.5
    assert 6 < max(paces) < 11


def test_the_spotlights_have_several_widths_and_some_are_dotted() -> None:
    frames = [frame for frame in spotlight(300, 500) if lit(frame)]
    spans = {max(lit(frame)) - min(lit(frame)) for frame in frames}
    dotted = [frame for frame in frames if dots(frame) > 1]

    assert set(range(1, 9)) <= spans
    assert max(spans) <= 10  # a quarter of the strip, which touches a pixel more on its way
    assert 0.05 < len(dotted) / len(frames) < 0.4
    assert any(dots(frame) >= 4 for frame in dotted)


@pytest.mark.parametrize(("length", "widest"), [(16, 4), (80, 10)])
def test_a_spotlight_is_as_wide_as_a_quarter_of_the_strip_or_ten_pixels(
    length: int, widest: int
) -> None:
    frames = [lit(frame) for frame in spotlight(150, 500, length=length)]

    assert max(max(frame) - min(frame) for frame in frames if frame) == widest


def test_the_number_of_shadows_grows_with_its_slider_and_with_the_strip() -> None:
    def shares(length: int) -> list[float]:
        look = {"step": 500, "length": length}
        return [dark(film("Dancing Shadows", 100, intensity=v, **look)) for v in (0, 128, 255)]

    assert shares(8) == pytest.approx([0.76, 0.45, 0.26], abs=0.1)
    assert shares(48) == pytest.approx([0.9, 0.34, 0.14], abs=0.1)


def test_the_spotlights_come_in_many_colours() -> None:
    frames = film("Dancing Shadows", 100, step=500, length=20, palette=PALETTES["Rainbow"])

    assert variety([color for frame in frames for color in frame if max(color) > 100]) > 10


# --- Ripple Rainbow -------------------------------------------------------------------------------


def test_the_light_behind_ripple_rainbow_goes_through_the_palette_in_five_seconds() -> None:
    frames = film("Ripple Rainbow", 5.5, length=48, intensity=0)  # 5.4 seconds a round
    behind = tuple(Counter(frame).most_common(1)[0][0] for frame in frames)

    assert abs(turned(behind)) == pytest.approx(360, abs=5)
    assert max(map(level, behind)) < 0.31


def test_the_waves_of_ripple_rainbow_run_both_ways_and_fade() -> None:
    look = {"length": 32, "intensity": 0, "palette": PALETTES["* Color 1"], "color1": WHITE}
    levels = [[*map(level, frame)] for frame in film("Ripple Rainbow", 300, **look)]
    calm = 0.31  # the light behind them
    starts = []
    for i, (before, after) in enumerate(pairwise(levels[:-24]), 1):
        place = after.index(max(after))
        if max(before) > calm or max(after) < calm or max(levels[i + 24]) > calm:
            continue  # there are other waves before or after it
        if not 8 <= place <= 23:
            continue  # it is too near to an end
        starts.append(i)
        tops = []
        for pixels in (3, 6, 7):  # one in 300 ms
            now = levels[i + 3 * pixels]
            to_start, to_end = now[place - 8 : place + 1][::-1], now[place : place + 9]
            assert to_start == pytest.approx(to_end, abs=0.01)
            assert to_end.index(max(to_end)) == pixels
            tops.append(max(to_end))
        assert tops[0] - 0.1 > tops[1] > tops[2] > calm + 0.03

    assert len(starts) > 5
    assert len({start % 12 for start in starts}) > 2  # they do not come in step


def test_the_waves_of_ripple_rainbow_are_as_many_as_the_slider_says() -> None:
    white = {"length": 64, "palette": PALETTES["* Color 1"], "color1": WHITE}
    few, usual, many = (
        mean(
            level(color) > 0.31
            for frame in film("Ripple Rainbow", 100, step=500, intensity=number, **white)
            for color in frame
        )
        for number in (0, 128, 255)
    )

    assert few < usual - 0.15 < many - 0.25


def test_the_waves_of_ripple_rainbow_start_everywhere_in_many_colours() -> None:
    frames = film("Ripple Rainbow", 200, step=300, length=20)
    bright = [(x, color) for frame in frames for x, color in enumerate(frame) if max(color) > 140]

    assert {x for x, _ in bright} == set(range(20))
    assert variety([color for _, color in bright]) > 10


# --- Pacifica -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("intensity", "lowest", "highest"), [(0, 0.68, 0.76), (128, 0.48, 0.97), (255, 0.4, 1)]
)
def test_the_waves_of_pacifica_are_as_high_as_its_slider_says(
    intensity: int, lowest: float, highest: float
) -> None:
    look = {"length": 40, "intensity": intensity, "palette": PALETTES["* Color 1"]}
    frames = film("Pacifica", 60, step=300, color1=WHITE, **look)
    levels = [level(color) for frame in frames for color in frame]

    assert (min(levels), max(levels)) == pytest.approx((lowest, highest), abs=0.02)


def test_the_light_of_pacifica_swells_every_five_seconds() -> None:
    frames = film("Pacifica", 10.4, intensity=0, palette=PALETTES["* Color 1"], color1=WHITE)
    light = course(frames)

    assert all(len(set(frame)) == 1 for frame in frames)
    assert light[52:] == pytest.approx(light[:52], abs=0.01)
    assert (light.index(max(light)), light.index(min(light))) == pytest.approx((13, 39), abs=2)


@pytest.mark.parametrize(
    ("look", "waves"),
    [
        ({"palette": PALETTES["* Color 1"]}, [(13, 6100), (9, -4900), (6, 3700)]),
        # A calm sea is as light as its colours are.
        ({"palette": PALETTES["* Color Gradient"], "intensity": 0}, [(23, 13_000), (15, -17_000)]),
    ],
    ids=["light", "colours"],
)
def test_the_waves_of_pacifica_run_through_each_other_both_ways(
    look: dict[str, int], waves: list[tuple[int, int]]
) -> None:
    frames = film("Pacifica", 68, step=400, length=74, color1=WHITE, **look)
    levels = [[*map(level, frame)] for frame in frames]

    def strength(pixels: int, ms: int) -> float:
        """Return how strong the waves are that run on by their length in this time."""
        parts = (
            light * exp(1j * tau * (x / pixels - i * 400 / ms))
            for i, frame in enumerate(levels)
            for x, light in enumerate(frame)
        )
        return abs(sum(parts)) / 74 / len(levels)

    for pixels, ms in waves:
        assert strength(pixels, ms) > 0.02
        assert strength(pixels, -ms) < 0.01


def test_the_crests_of_pacifica_are_white_on_a_sea_in_blue_and_green() -> None:
    def white(intensity: int) -> float:
        """Return which part of the sea is white, and make sure that the rest is water."""
        look = {"step": 500, "length": 40, "intensity": intensity}
        colors = [color for frame in film("Pacifica", 60, **look) for color in frame]
        water = [color for color in colors if rgb_to_hsv(color).saturation > 60]
        assert all(90 < hue < 260 for hue in hues(tuple(water)))
        return 1 - len(water) / len(colors)

    assert [*map(white, (0, 128, 255))] == pytest.approx([0, 0.02, 0.15], abs=0.015)


# --- the effects with particles -------------------------------------------------------------------


def moves(
    name: str, seconds: float, *, length: int = 20, seed: int = 1, **changes: Any
) -> list[list[Particle]]:
    """Return the particles of an effect after each of its steps."""
    spec = BY_NAME[name]
    settings, memory, seen = replace(Settings(), **defaults(spec.meta) | changes), None, []
    for t in range(0, round(seconds * 1000), STEP_MS):
        memory = recall(spec, settings, length=length, t=t, seed=seed, memory=memory)
        assert memory is not None
        seen.append(list(memory.particles))
    return seen


def kinds(steps: list[list[Particle]], kind: int) -> list[list[Particle]]:
    """Leave out all other particles."""
    return [[particle for particle in step if particle[5] == kind] for step in steps]


def tracks(steps: list[list[Particle]], by: int = 4) -> list[list[Particle]]:
    """Follow every particle by its hue, if that is a number by chance, or by its kind (5)."""
    ways: dict[float, list[Particle]] = {}
    for step in steps:
        for particle in step:
            ways.setdefault(particle[by], []).append(particle)
    return list(ways.values())


def places(particles: Iterable[Particle]) -> list[float]:
    return [particle[0] for particle in particles]


def speeds(particles: Iterable[Particle]) -> list[float]:
    return [particle[1] for particle in particles]


def ages(particles: Iterable[Particle]) -> list[float]:
    return [particle[3] for particle in particles]


def every(
    number: Callable[[Iterable[Particle]], list[float]], steps: Iterable[Iterable[Particle]]
) -> list[float]:
    """Return a number of all particles in all of the steps."""
    return [one for step in steps for one in number(step)]


@pytest.mark.parametrize(
    ("name", "option"),
    [
        (name, option)
        for name in sorted(PARTICLES)
        for option in ("none", "check1", "check2", "check3")
        if option in ("none", *controls(BY_NAME[name].meta))
    ],
)
def test_no_particle_and_no_tail_comes_or_goes_at_once(name: str, option: str) -> None:
    look = {"palette": PALETTES["* Color 1"], "color1": WHITE, **highest(name, "Blur")}
    if option != "none":
        look[option] = not defaults(BY_NAME[name].meta).get(option)

    assert not jumps(name, length=7, **look)


def highest(name: str, *labels: str) -> dict[str, int]:
    """Return the highest value of every control that has one of these labels in WLED."""
    ends = {"custom3": 31, "check1": True, "check2": True, "check3": True}
    shown = controls(BY_NAME[name].meta).items()
    return {control: ends.get(control, 255) for control, label in shown if label in labels}


@pytest.mark.parametrize(
    ("name", "control", "most"),
    [
        (name, *one)
        for name in sorted(PARTICLES)
        for one in highest(name, "Blur", "Size", "Smooth", "Large").items()
    ],
)
def test_the_same_particles_shine_on_more_pixels_if_they_are_larger_or_have_a_tail(
    name: str, control: str, most: int
) -> None:
    spec = BY_NAME[name]
    look = defaults(spec.meta) | TOGETHER.get((name, control), {}) | {control: most}
    large = replace(Settings(), **look)
    small = replace(large, **{control: type(most)()})
    memory, shines = None, [0, 0]
    for t in range(0, 10_000, 100):
        now: dict[str, Any] = {"length": 40, "t": t, "seed": 1}
        memory = recall(spec, large, **now, memory=memory)
        for i, settings in enumerate((small, large)):
            shines[i] += len(lit(render(spec, settings, **now, strip_t=t, memory=memory)))

    assert shines[1] > 1.05 * shines[0]


# --- PS DripDrop ----------------------------------------------------------------------------------

DROP, PUDDLE, DROPLET = range(3)


@pytest.mark.parametrize(("gravity", "seconds"), [(0, 2.2), (21, 1.2), (31, 1.1)])
def test_gravity_makes_the_drops_of_ps_dripdrop_faster_on_their_way(
    gravity: int, seconds: float
) -> None:
    drop = tracks(kinds(moves("PS DripDrop", 9, intensity=0, custom3=gravity), DROP))[0]
    fast = [-v for v in speeds(drop)[:-1]]  # on the last step it stops at the first pixel

    assert places(drop)[0] == 20 > 0.5 > places(drop)[-1]  # then it is a puddle
    assert len(drop) * STEP_MS / 1000 == pytest.approx(seconds, abs=0.1)
    assert fast == sorted(fast)
    assert (fast[-1] > 1.5 * fast[0]) == (gravity > 0)


def test_a_drop_of_ps_dripdrop_splashes_in_its_own_colour_and_the_splash_falls_back() -> None:
    steps = moves("PS DripDrop", 60, intensity=0, custom1=255)
    splashes = [[p for p in step if p[5] != DROP] for step in steps]
    tops = [max(places(step), default=0) for step in splashes[:200]]
    top = tops.index(max(tops))

    assert all(len({hue for *_, hue, _ in step}) <= 1 for step in splashes)
    assert len({hue for step in splashes for *_, hue, _ in step}) > 15
    assert 3 < tops[top] < 5
    assert min(places(kinds(steps, DROPLET)[top])) < 1  # not all of them are as fast
    assert tops[top + 5] < tops[top]
    assert max(age for step in splashes for age in ages(step)) < 1100


def test_a_drop_of_ps_dripdrop_lands_right_on_the_first_pixel() -> None:
    look = {"palette": PALETTES["* Color 1"], "color1": WHITE, "custom1": 0, "length": 60}
    frames = film("PS DripDrop", 3, step=5, speed=128, intensity=0, **look)
    light = [level(frame[0]) for frame in frames]
    top = light.index(max(light))

    assert light[top] > 0.99
    assert light[:top] == sorted(light[:top])
    assert light[top:] == sorted(light[top:], reverse=True)


@pytest.mark.parametrize(("splash", "droplets", "high"), [(0, 0, 0), (100, 2, 0.6), (255, 6, 4)])
def test_the_slider_makes_the_splash_of_ps_dripdrop_bigger(
    splash: int, droplets: int, high: float
) -> None:
    steps = kinds(moves("PS DripDrop", 9, custom1=splash), DROPLET)

    assert max(map(len, steps)) == droplets
    assert max([0, *every(places, steps)]) == pytest.approx(high, abs=0.4)


def test_the_splash_of_ps_dripdrop_is_too_faint_for_a_flash() -> None:
    look = {"palette": PALETTES["* Color 1"], "color1": WHITE, "intensity": 0, "custom1": 255}
    frames = film("PS DripDrop", 9, step=20, length=20, **look)
    landed = next(i for i, frame in enumerate(frames) if level(frame[0]) > 0.95)
    splash = [luminance(color) for frame in frames[landed + 5 : landed + 40] for color in frame[1:]]

    assert 0.05 < max(splash) < 0.1


def test_the_droplets_of_ps_dripdrop_push_each_other_apart_if_they_should() -> None:
    def gap(push: bool) -> float:
        """Return how far the droplets are apart at least, half a second after the splash."""
        steps = moves("PS DripDrop", 9, intensity=0, custom1=255, check2=push)
        splash = next(step for step in kinds(steps, DROPLET) if 500 in ages(step))
        return min(b - a for a, b in pairwise(sorted(places(splash))))

    assert gap(push=True) > 0.8
    assert gap(push=False) < 0.3


def test_the_rain_of_ps_dripdrop_begins_anywhere_and_does_not_splash() -> None:
    steps = moves("PS DripDrop", 60, check1=True, intensity=128)
    begins = [x for step in kinds(steps, DROP) for x, _, _, age, *_ in step if 0 <= age < STEP_MS]

    assert not any(kinds(steps, DROPLET))
    assert max(begins) > 18
    assert min(begins) < 11


def test_the_rain_of_ps_dripdrop_changes_its_colour_on_the_way() -> None:
    look = {"intensity": 0, "length": 20, "palette": PALETTES["Rainbow"]}
    for rain in (True, False):
        drops = [
            max(frame, key=max) for frame in film("PS DripDrop", 2, step=20, check1=rain, **look)
        ]
        way = [rgb_to_hsv(color).hue for color in drops if max(color) > 150]
        turn = abs(way[-1] - way[0])
        assert (60 < turn < 300) == rain


# --- PS Pinball -----------------------------------------------------------------------------------


def test_the_balls_of_ps_pinball_are_shot_in_at_the_start_and_gravity_brings_them_back() -> None:
    free = moves("PS Pinball", 20, custom3=0)
    pulled = moves("PS Pinball", 20, custom3=20, check1=False)

    assert all(places(ball)[0] < 0 < speeds(ball)[0] for ball in tracks(free + pulled))
    assert 15 <= len(tracks(free)) <= 17  # one every 1.2 seconds
    assert min(every(speeds, free)) > 0
    assert max(every(places, free)) > 19.5  # out at the end
    assert max(every(places, pulled)) < 19
    assert min(speeds(tracks(pulled)[0])) < -5


@pytest.mark.parametrize(("bounce", "keeps"), [(0, 0.35), (255, 0.8)])
def test_a_ball_of_ps_pinball_keeps_a_part_of_its_speed_when_it_bounces(
    bounce: int, keeps: float
) -> None:
    pull = 20 * STEP_MS / 1000  # in each step
    steps = moves("PS Pinball", 40, intensity=bounce, custom3=31, check1=False)
    bounces = [
        after / (before - pull)
        for ball in tracks(steps)
        for before, after in pairwise(speeds(ball))
        if before < 0 < after
    ]

    assert len(bounces) > 5
    assert bounces == pytest.approx([-keeps] * len(bounces))


def test_a_ball_of_ps_pinball_drops_out_when_it_has_hardly_any_speed_left() -> None:
    steps = moves("PS Pinball", 40, custom3=31, check1=False)
    out = [ball for ball in tracks(steps) if ball[-1] not in steps[-1]]
    bounces = [sum(a < 0 < b for a, b in pairwise(speeds(ball))) for ball in out]

    assert len(out) > 20
    assert all(places(ball)[-1] < 0 for ball in out)
    assert 1 <= min(bounces) < max(bounces) <= 5


@pytest.mark.parametrize(("size", "width"), [(0, 1), (255, 8.5)])
def test_the_balls_of_ps_pinball_bounce_off_each_other_if_they_should(
    size: int, width: float
) -> None:
    def closest(collide: bool) -> float:
        look = {"length": 60, "custom1": size, "custom3": 20, "check1": collide}
        # Near the start, a new ball may come in on top of one that is on its way out.
        steps = [sorted(x for x in places(s) if x > 5) for s in moves("PS Pinball", 60, **look)]
        return min(b - a for step in steps for a, b in pairwise(step))

    assert closest(collide=True) > 0.95 * width
    assert closest(collide=False) < 0.3


def test_the_balls_of_ps_pinball_roll_to_and_fro_for_ever_if_they_should() -> None:
    steps = moves("PS Pinball", 120, check2=True)

    assert {len(step) for step in steps[400:]} == {3}
    for some in (steps[1000:2000], steps[3800:]):
        there = every(places, some)
        assert (min(there), max(there)) == (pytest.approx(0, abs=0.5), pytest.approx(19, abs=0.5))
        assert mean(map(abs, every(speeds, some))) > 3


def test_nothing_pulls_at_the_balls_of_ps_pinball_that_roll() -> None:
    steps = moves("PS Pinball", 60, custom3=31, check1=False, check2=True)
    fast = [{round(abs(v), 6) for v in speeds(ball)} for ball in tracks(steps)]

    assert [len(ways) for ways in fast] == [1, 1, 1]
    assert all(4 <= v <= 7.2 for (v,) in fast)  # those that are shot begin with 10 to 18


# --- PS Dancing Shadows ---------------------------------------------------------------------------


def test_every_light_of_ps_dancing_shadows_has_a_way_a_speed_and_a_colour_of_its_own() -> None:
    lights = tracks(moves("PS Dancing Shadows", 60, length=60), by=5)
    pace = [speeds(light)[0] / 60 for light in lights]

    assert all(0.2 <= abs(v) <= 0.5 for v in pace)
    assert 0.3 < mean(v > 0 for v in pace) < 0.7
    assert max(map(abs, pace)) > 2 * min(map(abs, pace))
    assert len({round(light[0][4], 3) for light in lights}) > 0.9 * len(lights) > 50


def test_the_lights_of_ps_dancing_shadows_are_bands_or_dotted() -> None:
    groups: dict[int, list[float]] = {}
    for step in moves("PS Dancing Shadows", 60, length=60):
        for light in tracks([step], by=5):
            groups.setdefault(light[0][5], sorted(places(light)))  # when it comes in
    gaps = [{round(b - a, 6) for a, b in pairwise(group)} for group in groups.values()]

    assert all(gap in (set(), {1}, {2}) for gap in gaps)
    assert 0.2 < gaps.count({2}) / (gaps.count({1}) + gaps.count({2})) < 0.6
    lines = [(len(group), gap == {2}) for group, gap in zip(groups.values(), gaps, strict=True)]
    assert {many for many, dotted in lines if not dotted} == {1, 2, 3, 4, 5, 6, 7}
    assert {many for many, dotted in lines if dotted} == {2, 3, 4}


@pytest.mark.parametrize(
    ("many", "length", "expected"), [(0, 8, 1), (128, 8, 3), (255, 8, 4), (0, 64, 1), (255, 64, 9)]
)
def test_the_slider_is_the_number_of_lights_in_ps_dancing_shadows(
    many: int, length: int, expected: int
) -> None:
    steps = moves("PS Dancing Shadows", 60, length=length, intensity=many)

    assert max(len({number for *_, number in step}) for step in steps) == expected


def test_at_most_four_lights_of_ps_dancing_shadows_begin_within_a_second() -> None:
    steps = moves("PS Dancing Shadows", 120, length=75, intensity=255)
    begins = [i for i, (before, now) in enumerate(pairwise(steps)) if max_of(now) > max_of(before)]

    assert min(fifth - first for first, fifth in zip(begins, begins[4:], strict=False)) >= 40


def max_of(step: list[Particle]) -> int:
    """Return the highest number of a particle: the newest one has it."""
    return max((kind for *_, kind in step), default=0)


@pytest.mark.parametrize(("cycle", "turn"), [(0, 0), (102, 0.16), (255, 0.4)])
def test_the_slider_is_how_fast_the_colours_of_ps_dancing_shadows_change(
    cycle: int, turn: float
) -> None:
    for light in tracks(moves("PS Dancing Shadows", 20, length=6, custom2=cycle), by=5)[:-3]:
        assert (light[40][4] - light[0][4]) % 1 == pytest.approx(turn)  # within a second


def test_smear_is_the_longest_tail_of_ps_dancing_shadows() -> None:
    assert film("PS Dancing Shadows", 9, check1=True) == film("PS Dancing Shadows", 9, custom1=255)


# --- PS Fireworks 1D ------------------------------------------------------------------------------

ROCKET, FLASH, SPARK = 1, 2, 3


@pytest.mark.parametrize(("slider", "side"), [(0, 1), (255, -1)])
def test_a_rocket_of_ps_fireworks_1d_climbs_ever_more_slowly_and_then_bursts(
    slider: int, side: int
) -> None:
    steps = moves("PS Fireworks 1D", 60, custom1=slider)
    rockets = tracks(kinds(steps, side * ROCKET))
    tops = [step[0][0] / 19 for step in kinds(steps, side * FLASH) if 0 in ages(step)]
    high = tops if side > 0 else [1 - top for top in tops]
    climb = [side * v for v in speeds(rockets[0])[1:-1]]

    assert not any(kinds(steps, -side * ROCKET))
    assert places(rockets[0])[0] == (-1.5 if side > 0 else 20.5)
    assert climb == sorted(climb, reverse=True)
    assert climb[-1] < 0.1 * climb[0]
    assert len(high) > 12
    assert all(0.4 <= top <= 0.9 for top in high)
    assert max(high) - min(high) > 0.3
    assert max(every(ages, kinds(steps, side * FLASH))) < 300


@pytest.mark.parametrize(("gravity", "ms"), [(0, 1200), (255, 700)])
def test_the_gravity_of_ps_fireworks_1d_is_how_soon_a_rocket_has_lost_its_speed(
    gravity: int, ms: int
) -> None:
    rocket = tracks(kinds(moves("PS Fireworks 1D", 3, speed=gravity, custom1=0), ROCKET))[0]

    assert len(rocket) * STEP_MS == ms


def test_ps_fireworks_1d_is_dark_for_a_moment_before_the_next_rocket() -> None:
    steps = moves("PS Fireworks 1D", 60)
    dark = [len([*some]) * STEP_MS for empty, some in groupby(not step for step in steps) if empty]

    assert 300 < mean(dark) < 900
    assert max(dark) > 5 * median(dark)


@pytest.mark.parametrize(("slider", "side"), [(0, 1), (255, -1)])
def test_the_sparks_of_ps_fireworks_1d_fly_apart_and_gravity_pulls_them_back(
    slider: int, side: int
) -> None:
    def fallen(gravity: int) -> float:
        """Return how far the middle of the sparks has gone back after 1.5 seconds."""
        look = {"length": 60, "speed": gravity, "custom1": slider, "intensity": 50, "seed": 4}
        sparks = kinds(moves("PS Fireworks 1D", 4, **look), side * SPARK)
        start, end = (next(step for step in sparks if age in ages(step)) for age in (0, 1500))
        assert len(set(places(start))) == 1
        assert max(places(end)) - min(places(end)) > 10
        return side * (mean(places(start)) - mean(places(end)))

    assert fallen(0) == pytest.approx(0, abs=2)
    assert fallen(255) > 15


def test_a_bigger_explosion_of_ps_fireworks_1d_has_more_sparks_that_fly_farther() -> None:
    many, far = [], []
    for explosion in (0, 255):
        look = {"length": 60, "intensity": explosion, "speed": 0}
        steps = kinds(moves("PS Fireworks 1D", 3, **look), SPARK)
        many.append(max(map(len, steps)))
        far.append(max(max(places(step)) - min(places(step)) for step in steps if step))

    assert many == [4, 24]
    assert far[1] > 2 * far[0]
    short, long = (
        max(map(len, kinds(moves("PS Fireworks 1D", 3, length=n, intensity=255), SPARK)))
        for n in (8, 200)
    )
    assert (short, long) == (7, 24)


def sparks(**changes: Any) -> list[RGB]:
    """Return the colours of the sparks of PS Fireworks 1D from half a second after the burst."""
    look = {"length": 40, "seed": 3, "palette": PALETTES["Rainbow"], "intensity": 255}
    frames = film("PS Fireworks 1D", 2, step=20, **look | changes)
    return [color for frame in frames[75:] for color in frame if max(color) > 30]


def shades(colors: list[RGB]) -> int:
    return len({round(rgb_to_hsv(color).hue / 30) % 12 for color in colors})


def test_the_slider_gives_the_sparks_of_ps_fireworks_1d_more_colour() -> None:
    colorful = [mean(rgb_to_hsv(c).saturation for c in sparks(custom3=n)) for n in (0, 5, 15, 16)]

    assert colorful[0] < 1
    assert colorful == sorted(colorful)
    assert colorful[3] > 80


def test_the_sparks_of_ps_fireworks_1d_have_colours_of_their_own_if_they_should() -> None:
    assert shades(sparks(check1=False)) <= 2
    assert shades(sparks(check1=True)) > 6


def test_the_sparks_of_ps_fireworks_1d_can_show_their_speed_their_age_or_their_place() -> None:
    look = {"palette": PALETTES["Rainbow"], "length": 60, "intensity": 255, "speed": 0, "seed": 3}

    def outermost(custom3: int, frame: int) -> float:
        """Return the hue of the spark that has got farthest, in a frame after the burst."""
        shot = film("PS Fireworks 1D", 3, step=20, custom3=custom3, check1=False, **look)[frame]
        return rgb_to_hsv(next(color for color in shot if max(color) > 20)).hue

    # The palette begins with red and then gets yellow, green and blue.
    speed, age = ([outermost(custom3, frame) for frame in (75, 110)] for custom3 in (27, 31))
    assert speed[0] > speed[1] + 40  # it gets slower
    assert age[0] < age[1] - 40  # it gets older
    placed = film("PS Fireworks 1D", 3, step=20, custom3=31, check1=True, **look)[75:]
    for x in (20, 30, 40):
        seen = {round(rgb_to_hsv(f[x]).hue) for f in placed if max(f[x]) > 60}
        assert max(seen) - min(seen) < 25


def test_a_rocket_of_ps_fireworks_1d_leaves_glowing_dust_behind_if_it_should() -> None:
    def glows(trail: bool) -> int:
        """Return how many pixels are orange while the first rocket climbs."""
        colors = sum(film("PS Fireworks 1D", 1, step=20, length=40, check2=trail), ())
        bright = [rgb_to_hsv(color) for color in colors if max(color) > 40]
        return sum(saturation > 60 and 5 < hue < 30 for hue, saturation, _ in bright)

    assert glows(trail=False) == 0
    assert glows(trail=True) > 100


# --- PS Sparkler ----------------------------------------------------------------------------------


def lit_by(steps: list[list[Particle]]) -> list[Particle]:
    """Return the sparks of PS Sparkler, each at the moment when it was lit."""
    return [spark for step in kinds(steps, 0) for spark in step if spark[3] == 0]


def test_a_spark_of_ps_sparkler_flares_up_and_dies_down_where_it_is() -> None:
    frames = film("PS Sparkler", 60, step=25, length=20, custom3=0)
    first = next(i for i, frame in enumerate(frames) if lit(frame))
    (x,) = lit(frames[first])
    shine = [level(frame[x]) for frame in frames[first : first + 32]]
    top = shine.index(max(shine))

    assert all(len(set(color)) == 1 for frame in frames for color in frame)  # they are white
    assert all(lit(frame) == [x] for frame in frames[first : first + 30])
    assert shine[top] > 0.85
    assert 50 <= top * 25 <= 100
    assert shine[top:] == sorted(shine[top:], reverse=True)


@pytest.mark.parametrize(("fade", "ms"), [(64, 1600), (128, 800), (192, 400)])
def test_the_intensity_of_ps_sparkler_is_how_soon_a_spark_has_faded(fade: int, ms: int) -> None:
    steps = kinds(moves("PS Sparkler", 30, intensity=fade), 0)

    assert max(every(ages, steps)) == ms - STEP_MS


def test_the_saturation_gives_the_sparks_of_ps_sparkler_colours() -> None:
    for saturation, pure in ((0, 0), (128, 45), (255, 100)):
        look = {"custom1": saturation, "palette": PALETTES["* Color 1"], "color1": BLUE}
        colors = [max(frame, key=max) for frame in film("PS Sparkler", 9, **look)]
        bright = [rgb_to_hsv(color).saturation for color in colors if max(color) > 200]
        assert mean(bright) == pytest.approx(pure, abs=12)


def test_the_sparks_of_ps_sparkler_are_where_a_sparkler_is() -> None:
    look = {"length": 60, "custom3": 1}
    slow, fast = (places(lit_by(moves("PS Sparkler", 90, speed=v, **look))) for v in (30, 255))
    leaps = [median(min((b - a) % 60, (a - b) % 60) for a, b in pairwise(x)) for x in (slow, fast)]

    assert leaps[0] < 2
    assert leaps[1] > 10
    assert max(slow) - min(slow) > 50  # it gets around


def test_the_sparklers_of_ps_sparkler_turn_round_at_the_ends_if_they_should() -> None:
    def leap(bounce: bool) -> float:
        """Return how far a sparkler gets at most in a step."""
        way = every(places, kinds(moves("PS Sparkler", 60, speed=80, check2=bounce), -1))
        return max(abs(b - a) for a, b in pairwise(way))

    assert leap(bounce=True) < 0.2
    assert leap(bounce=False) > 19


def test_the_sparks_of_ps_sparkler_turn_round_at_the_ends_as_well() -> None:
    def farthest(bounce: bool) -> float:
        look = {"length": 12, "check1": True, "check2": bounce}
        return max(every(places, kinds(moves("PS Sparkler", 60, **look), 0)))

    assert farthest(bounce=True) <= 11 < farthest(bounce=False)


def test_more_sparklers_throw_more_sparks() -> None:
    few, many = (lit_by(moves("PS Sparkler", 60, length=60, custom3=n)) for n in (1, 31))

    assert len(few) == pytest.approx(200, rel=0.1)
    assert len(many) == pytest.approx(4 * len(few), rel=0.1)


def test_every_sparkler_of_ps_sparkler_throws_sparks_and_runs_its_own_way() -> None:
    still = moves("PS Sparkler", 60, length=60, custom3=31, speed=0)
    ways = [spark[1] > 0 for spark in moves("PS Sparkler", 1, custom3=31)[-1] if spark[5] < 0]

    assert len(set(places(lit_by(still)))) > 15
    assert len(ways) == 31
    assert 8 < sum(ways) < 23
    assert len({hue for *_, hue, _ in lit_by(still)}) == len(lit_by(still))  # so do the colours


def test_the_sparks_of_ps_sparkler_slide_until_they_have_lost_their_speed() -> None:
    steps = kinds(moves("PS Sparkler", 60, length=60, check1=True), 0)
    fast = [
        mean(abs(v) for step in steps for _, v, _, age, *_ in step if age == ms)
        for ms in (0, 300, 600)
    ]

    assert fast[0] > 1.5 * fast[1] > 2.2 * fast[2] > 0
    assert set(speeds(lit_by(moves("PS Sparkler", 60)))) == {0}


def test_large_sparks_of_ps_sparkler_cover_more_pixels() -> None:
    small, large = (
        mean(len(lit(frame)) for frame in film("PS Sparkler", 30, length=60, check3=on))
        for on in (False, True)
    )

    assert large > 3 * small


# --- PS Hourglass ---------------------------------------------------------------------------------


def begins(steps: list[list[Particle]], does: int) -> list[int]:
    """Return the first step in which each grain of PS Hourglass waits, falls or goes back (0-2)."""
    grains = range(len(steps[-1]))
    return [
        next(i for i, step in enumerate(steps) if step and step[grain][5] % 4 == does)
        for grain in grains
    ]


def test_the_grains_of_ps_hourglass_fall_one_by_one_and_pile_up_at_the_start() -> None:
    frames = film("PS Hourglass", 12, step=50, length=12, custom2=0)
    bottom, top = list(range(7)), list(range(5, 12))
    steps = moves("PS Hourglass", 12, length=12)
    lands = [next(i for i, step in enumerate(steps) if step and step[x][0] == x) for x in bottom]

    assert lit(frames[18]) == top
    assert [b - a for a, b in pairwise(lands)] == [500 / STEP_MS] * 6
    rests = [i for i, frame in enumerate(frames) if lit(frame) == bottom]
    assert len(rests) * 0.05 == pytest.approx(2.3, abs=0.1)
    assert lit(frames[rests[-1] + 30]) == top  # they are back


@pytest.mark.parametrize("tenths", [2, 5, 20])
def test_the_interval_of_ps_hourglass_is_in_tenths_of_a_second(tenths: int) -> None:
    falls = begins(moves("PS Hourglass", 45, speed=tenths), 1)

    assert falls[0] * STEP_MS == 1000 + STEP_MS
    assert [b - a for a, b in pairwise(falls)] == [tenths * 100 / STEP_MS] * 12


def test_the_grains_of_ps_hourglass_fall_faster_with_more_gravity() -> None:
    def fall(gravity: int) -> int:
        """Return how many steps the first grain needs to get to the first pixel."""
        steps = moves("PS Hourglass", 9, custom3=gravity)
        return next(i for i, step in enumerate(steps) if step and step[0][0] == 0)

    assert [b - a for a, b in pairwise([fall(31), fall(4), fall(0)])] == pytest.approx(
        [32, 102], abs=3
    )


def test_no_grain_of_ps_hourglass_falls_before_it_is_started() -> None:
    assert len(set(film("PS Hourglass", 30, step=500, check2=False)[2:])) == 1


def test_ps_hourglass_fills_the_whole_strip_at_a_density_of_0() -> None:
    counts = [len(lit(frame)) for frame in film("PS Hourglass", 20, intensity=0)]

    assert counts[0] == 0
    assert counts.count(8) > 15
    assert 0 in counts[counts.index(8) :]


@pytest.mark.parametrize(("fast", "ms"), [(True, 0), (False, 400)])
def test_the_grains_of_ps_hourglass_go_back_at_once_or_one_by_one(fast: bool, ms: int) -> None:
    goes = begins(moves("PS Hourglass", 30, check3=fast), 2)

    assert [a - b for a, b in pairwise(goes)] == [ms / STEP_MS] * 12  # the topmost first


def test_a_grain_of_ps_hourglass_goes_back_without_a_jerk() -> None:
    steps = moves("PS Hourglass", 30)
    fast = [step[0][1] for step in steps if step and step[0][5] % 4 == 2][:48]

    assert max(fast) > 1.4 * mean(fast)
    assert 0 < fast[0] < 0.1 * max(fast) > fast[-1] > 0


@pytest.mark.parametrize("flips", [True, False])
def test_a_grain_of_ps_hourglass_takes_the_opposite_colour_if_it_should(flips: bool) -> None:
    look = {"length": 12, "custom1": 0, "check1": flips, "palette": PALETTES["Rainbow"]}
    frames = film("PS Hourglass", 6, custom2=0, **look)
    waits, fallen = (rgb_to_hsv(color).hue for color in (frames[9][11], frames[-1][0]))

    assert waits == 0
    assert 150 < fallen < 210 if flips else fallen == 0


@pytest.mark.parametrize(("mode", "colors"), [(0, 1), (1, 1), (2, 2), (3, 3), (4, 16), (5, 16)])
def test_the_grains_of_ps_hourglass_have_as_many_colours_as_the_slider_says(
    mode: int, colors: int
) -> None:
    look = {"length": 24, "intensity": 210, "custom1": 32 * mode + 9, "check1": False}
    frame = draw("PS Hourglass", 900, **look, palette=PALETTES["Rainbow"])

    assert len(lit(frame)) == 16
    assert len(set(frame) - {BLACK}) == colors


@pytest.mark.parametrize(("custom1", "low", "high"), [(137, 90, 180), (169, 300, 360)])
def test_the_grains_of_ps_hourglass_have_a_part_of_the_palette_or_all_of_it(
    custom1: int, low: float, high: float
) -> None:
    look = {"length": 24, "intensity": 210, "check1": False, "palette": PALETTES["Rainbow"]}
    frame = draw("PS Hourglass", 900, custom1=custom1, **look)

    assert low < (rgb_to_hsv(frame[23]).hue - rgb_to_hsv(frame[8]).hue) % 360 < high


def test_the_colours_of_ps_hourglass_can_change_with_every_turn_or_all_the_time() -> None:
    look = {"length": 4, "check1": False, "palette": PALETTES["Rainbow"]}
    still = {"check2": False, "step": 900}

    assert len(set(film("PS Hourglass", 9, custom1=200, **still, **look)[1:])) == 9
    assert len(set(film("PS Hourglass", 9, custom1=170, **still, **look)[1:])) == 1
    waits = Counter(frame[3] for frame in film("PS Hourglass", 60, custom1=40, **look))
    turns = [color for color, often in waits.items() if often > 5 and color != BLACK]
    assert len(turns) > 6
    assert len({round(hue / 5) for hue in hues(tuple(turns))}) > 5


def test_a_moving_palette_of_ps_hourglass_goes_round_in_20_seconds() -> None:
    look = {"custom1": 200, "check1": False, "check2": False, "palette": PALETTES["Rainbow"]}
    first, half, whole = shown("PS Hourglass", [900, 10_900, 20_900], **look)

    assert first == whole != half


def test_the_colour_of_a_grain_of_ps_hourglass_can_depend_on_where_it_is() -> None:
    look = {"length": 12, "check1": False, "custom2": 0, "palette": PALETTES["Rainbow"]}
    for custom1, alike in ((250, True), (180, False)):
        frames = film("PS Hourglass", 6, step=50, custom1=custom1, **look)
        above, below = frames[18], frames[-1]
        assert (lit(above)[0], lit(below)[-1]) == (5, 6)
        assert (above[5:7] == below[5:7]) == alike


# --- PS Spray 1D ----------------------------------------------------------------------------------


@pytest.mark.parametrize(("speed", "way"), [(200, 1), (60, -1)])
def test_the_drops_of_ps_spray_1d_fly_from_the_nozzle_the_way_the_slider_says(
    speed: int, way: int
) -> None:
    drops = tracks(moves("PS Spray 1D", 30, speed=speed, custom1=128))

    assert len(drops) > 30
    assert {round(places(drop)[0], 6) for drop in drops} == {round(19 * 128 / 255, 6)}
    assert all(way * v > 3 for drop in drops for v in speeds(drop))
    assert max(age for drop in drops for age in ages(drop)) < 3000


@pytest.mark.parametrize(("gravity", "pull"), [(1, 1), (16, 0), (31, -1)])
def test_the_gravity_of_ps_spray_1d_pulls_to_either_end_or_not_at_all(
    gravity: int, pull: int
) -> None:
    drops = tracks(moves("PS Spray 1D", 30, custom3=gravity, custom1=128))
    changes = {round(b - a, 6) for drop in drops for a, b in pairwise(speeds(drop))}

    assert changes == {pull * 0.3}  # 12 pixels per second per second


def test_the_drops_of_ps_spray_1d_hardly_move_with_the_slider_in_the_middle() -> None:
    fast = [speeds(drop)[0] for drop in tracks(moves("PS Spray 1D", 30, speed=128))]

    assert -1.2 <= min(fast) < -0.5 < 0.5 < max(fast) <= 1.2


def test_the_drops_of_ps_spray_1d_stay_on_the_strip_if_they_bounce() -> None:
    def end(bounce: bool) -> float:
        return max(every(places, moves("PS Spray 1D", 30, check2=bounce)))

    assert end(bounce=True) <= 19
    assert end(bounce=False) > 19
    ways = [pairwise(speeds(drop)) for drop in tracks(moves("PS Spray 1D", 30, check2=True))]
    bounces = [b / a for way in ways for a, b in way if a > 0 > b]
    assert len(bounces) > 10
    assert bounces == pytest.approx([-0.7] * len(bounces))


def test_the_colours_of_ps_spray_1d_can_show_the_age_or_the_place() -> None:
    def hue(x: int, speed: int, **changes: Any) -> float:
        """Return the hue of the drops that pass a pixel, on average."""
        look = {"palette": PALETTES["Rainbow"], "length": 30, "step": 50, "speed": speed}
        colors = [frame[x] for frame in film("PS Spray 1D", 30, **look | changes)]
        return mean(rgb_to_hsv(color).hue for color in colors if max(color) > 60)

    for x in (8, 16):
        assert hue(x, 255, check3=True) == pytest.approx(hue(x, 190, check3=True), abs=8)
        assert hue(x, 255, check1=True) < hue(x, 190, check1=True) - 20  # it is younger there


# --- PS 1D Balance --------------------------------------------------------------------------------


def test_the_balls_of_ps_1d_balance_roll_to_and_fro_and_come_to_rest_side_by_side() -> None:
    steps = moves("PS 1D Balance", 60, length=12, custom3=10)[1:]
    piles = {tuple(round(x) for x in places(step)) for step in steps}
    ends = [mean(places(step)) > 5.5 for step in steps]

    assert {len(step) for step in steps} == {4}
    assert {(0, 1, 2, 3), (8, 9, 10, 11)} <= piles
    assert min(b - a for step in steps for a, b in pairwise(places(step))) > 0.98
    assert 13 <= sum(a != b for a, b in pairwise(ends)) <= 16  # it tilts every four seconds


def test_the_balls_of_ps_1d_balance_do_not_roll_equally_fast() -> None:
    first = moves("PS 1D Balance", 1, length=60, intensity=100)[-1]

    assert max(speeds(first)) > 1.3 * min(speeds(first)) > 0


def test_the_balls_of_ps_1d_balance_roll_faster_on_a_steeper_or_longer_strip() -> None:
    def fastest(tilt: int, length: int) -> float:
        look = {"length": length, "custom3": tilt, "intensity": 0, "check2": True}  # without ends
        return max(map(abs, every(speeds, moves("PS 1D Balance", 60, **look))))

    assert fastest(31, 20) > 4 * fastest(5, 20) > 0
    assert fastest(10, 80) > 1.6 * fastest(10, 20)


def test_a_ball_of_ps_1d_balance_needs_a_moment_to_turn_round() -> None:
    steps = moves("PS 1D Balance", 9, length=20, custom3=10, intensity=0, check2=True)[1:]
    turns = next(i for i, step in enumerate(steps) if speeds(step)[0] < 0) * STEP_MS

    assert 500 < turns - (2000 + 170 * 20) < 1200  # when the strip begins to tilt to the start


@pytest.mark.parametrize(("slider", "balls"), [(0, 1), (128, 7), (255, 13)])
def test_the_slider_is_the_number_of_balls_of_ps_1d_balance(slider: int, balls: int) -> None:
    assert len(moves("PS 1D Balance", 1, intensity=slider)[-1]) == balls


def test_a_ball_of_ps_1d_balance_comes_back_at_the_other_end_if_it_should() -> None:
    def leaps(wrap: bool) -> int:
        steps = moves("PS 1D Balance", 60, intensity=0, custom3=31, check2=wrap)[1:]
        return sum(abs(b[0][0] - a[0][0]) > 10 for a, b in pairwise(steps))

    assert leaps(wrap=False) == 0
    assert leaps(wrap=True) > 10


def test_the_strip_of_ps_1d_balance_tilts_by_chance_if_it_should() -> None:
    def ends(seed: int, chance: bool) -> list[bool]:
        look = {"length": 12, "custom3": 20, "check3": chance, "seed": seed}
        return [mean(places(step)) > 5.5 for step in moves("PS 1D Balance", 90, **look)[1::20]]

    def alike(chance: bool) -> float:
        return mean(a == b for a, b in zip(ends(1, chance), ends(2, chance), strict=True))

    assert alike(chance=False) > 0.9
    assert alike(chance=True) < 0.8


def test_the_hard_balls_of_ps_1d_balance_bounce_back() -> None:
    def back(hardness: int) -> float:
        """Return how fast a ball rolls back at most while the strip is tilted to the end."""
        look = {"custom1": hardness, "custom3": 31, "intensity": 0}
        return -min(every(speeds, moves("PS 1D Balance", 5, **look)))

    assert back(255) > 5
    assert back(0) < 0.5


# --- PS Chase -------------------------------------------------------------------------------------


def test_the_lights_of_ps_chase_run_at_even_distances_and_keep_their_colours() -> None:
    steps = moves("PS Chase", 30, length=40)[1:]
    gaps = [b - a for step in steps for a, b in pairwise(sorted(places(step)))]
    lights = tracks(steps, by=5)

    assert max(gaps) - min(gaps) < 1e-6
    assert len(set(every(speeds, steps))) == 1
    assert len(lights) > 60
    assert all(len({hue for *_, hue, _ in light}) == 1 for light in lights)


def test_the_strip_is_full_of_the_lights_of_ps_chase_from_the_beginning() -> None:
    first, later = (len(step) for step in moves("PS Chase", 30, length=40)[1::1000])

    assert first == pytest.approx(later, abs=1)
    assert len(lit(draw("PS Chase", 600, length=40))) > 20


def test_the_sliders_set_the_distance_and_the_size_in_ps_chase() -> None:
    def spots(**changes: Any) -> list[int]:
        """Return how many pixels each light covers, on 64 pixels."""
        look = {"length": 64, "palette": PALETTES["* Color 1"], "color1": WHITE}
        frame = draw("PS Chase", 40_000, **look | changes)
        return [len([*run]) for bright, run in groupby(level(c) > 0.75 for c in frame) if bright]

    many = [len(spots(intensity=density, custom1=0)) for density in (0, 100, 255)]
    assert many[0] <= 1 < 5 < many[1] < many[2]
    assert many[2] == 32
    alone = moves("PS Chase", 60, intensity=0)
    assert {len(step) for step in alone[1:]} <= {1, 2}
    assert len(tracks(alone, by=5)) > 15  # there is always a next one
    assert max(spots(custom1=0)) <= 2
    assert max(spots(custom1=255)) == pytest.approx(9, abs=1)


@pytest.mark.parametrize("hue", [0, 5, 60])
def test_the_colours_of_neighbours_in_ps_chase_differ_by_the_hue(hue: int) -> None:
    lights = sorted(moves("PS Chase", 10, length=40, custom2=hue)[-1], key=lambda one: one[5])
    turns = [(b[4] - a[4] + 0.5) % 1 - 0.5 for a, b in pairwise(lights)]

    assert turns == pytest.approx([hue / 255] * len(turns))


def test_the_colours_of_ps_chase_come_by_chance_at_the_end_of_the_slider() -> None:
    lights = moves("PS Chase", 10, length=60, custom2=255, custom1=0)[-1]

    assert len({round((b[4] - a[4]) % 1, 2) for a, b in pairwise(lights)}) > 10


def test_everything_in_ps_chase_slowly_changes_if_it_is_playful() -> None:
    steps = moves("PS Chase", 60, length=40, check1=True, custom2=50)[1:]
    gaps = [b - a for step in steps for a, b in pairwise(sorted(places(step)))]
    pace = [step[0][1] for step in steps]
    lights = [light[0] for light in tracks(steps, by=5)][60:]
    turns = [(b[4] - a[4]) % 1 for a, b in pairwise(lights)]

    assert max(gaps) > 1.3 * min(gaps)
    assert max(pace) > 1.5 * min(pace)
    assert max(turns) > 1.5 * min(turns)
    assert max(abs(b - a) for a, b in pairwise(pace)) < 0.02 * max(pace)


# --- PS Starburst ---------------------------------------------------------------------------------


def test_a_star_of_ps_starburst_bursts_white_and_takes_on_a_colour_while_it_fades() -> None:
    look = {"speed": 0, "length": 30, "palette": PALETTES["Rainbow"], "step": 50}
    frames = film("PS Starburst", 30, **look)
    first = next(i for i, frame in enumerate(frames) if lit(frame))
    pure = [
        mean(rgb_to_hsv(color).saturation for color in frames[first + i] if max(color) > 30)
        for i in (1, 5, 12)
    ]
    light = [max(map(level, frame)) for frame in frames[first + 3 : first + 44]]

    assert pure[0] < 25 < pure[1] < 75 < pure[2]
    assert len(lit(frames[first + 1])) < len(lit(frames[first + 12]))  # it has flown apart
    assert light == sorted(light, reverse=True)
    assert lit(frames[first + 46]) == []


def test_the_fragments_of_ps_starburst_soon_stop() -> None:
    steps = moves("PS Starburst", 30, length=60)
    fast = [
        mean(abs(v) for step in steps for _, v, _, age, *_ in step if age == ms) for ms in (0, 900)
    ]

    assert fast[1] < 0.06 * fast[0]


def test_a_star_of_ps_starburst_bursts_anywhere_and_is_as_big_as_it_likes() -> None:
    steps = moves("PS Starburst", 90, length=100, intensity=255, custom3=31)
    stars = tracks(steps)[:-5]  # without those that are not over yet
    where = [places(star)[0] for star in stars]
    big = [max(abs(x - places(star)[0]) for x in places(star)) for star in stars]

    assert len(stars) > 40
    assert min(where) < 10 < 90 < max(where)
    assert 8 < min(big) < 20 < 35 < max(big) < 45


@pytest.mark.parametrize(("slider", "many"), [(0, 2), (128, 7), (255, 12)])
def test_the_slider_is_the_number_of_fragments_of_ps_starburst(slider: int, many: int) -> None:
    steps = moves("PS Starburst", 30, length=60, intensity=slider)

    assert {ages(step).count(0) for step in steps} == {0, many}


def test_the_sliders_say_how_often_a_star_of_ps_starburst_bursts_and_how_long_it_glows() -> None:
    def stars(chance: int) -> int:
        return sum(0 in ages(step) for step in moves("PS Starburst", 60, speed=chance))

    def glows(cooling: int) -> float:
        return max(every(ages, moves("PS Starburst", 20, custom3=cooling)))

    assert [*map(stars, (0, 128, 255))] == pytest.approx([9, 37, 148], abs=1)
    assert [glows(0), glows(31)] == [500 - STEP_MS, 3000 - STEP_MS]


def test_the_options_let_the_fragments_of_ps_starburst_fall_push_and_differ() -> None:
    look = {"length": 60, "speed": 0, "custom3": 31, "intensity": 255}
    options = ({}, {"check1": True}, {"check2": True}, {"check3": True})
    plain, falling, colorful, pushing = (
        next(step for step in moves("PS Starburst", 20, **look, **option) if 2000 in ages(step))
        for option in options
    )
    near = [min(b - a for a, b in pairwise(sorted(places(one)))) for one in (plain, pushing)]

    assert mean(places(falling)) < mean(places(plain)) - 5
    assert near[0] < 1
    assert near[1] > 4  # they are as wide as that
    assert [len({hue for *_, hue, _ in one}) for one in (plain, colorful)] == [1, 12]


# --- PS Fire 1D -----------------------------------------------------------------------------------


def test_ps_fire_1d_glows_at_the_start_and_gets_darker_and_redder_from_there() -> None:
    frames = film("PS Fire 1D", 60, length=20)
    glow = [mean(level(frame[x]) for frame in frames) for x in range(20)]
    embers, tip = ([color for frame in frames if max(color := frame[x]) > 50] for x in (0, 12))

    assert min(level(frame[0]) for frame in frames) > 0.6
    assert glow == sorted(glow, reverse=True)
    assert glow[10] > 0.15 > 0.05 > glow[19]
    assert mean(color.green / color.red for color in embers) > 0.7
    assert mean(color.green / color.red for color in tip) < 0.3


def test_the_embers_of_ps_fire_1d_flicker_and_reach_farther_on_a_longer_strip() -> None:
    def embers(length: int, t: float) -> Frame:
        """Draw the fire without any flame."""
        now: dict[str, Any] = {"length": length, "t": t, "strip_t": t, "seed": 1}
        look = Settings(palette=PALETTES["Fire"])
        return render(BY_NAME["PS Fire 1D"], look, **now, memory=Memory(int(t // STEP_MS), ()))

    assert [len(lit(embers(length, 0))) for length in (5, 20, 100)] == [2, 2, 6]
    glow = [level(embers(20, t)[0]) for t in range(0, 6000, 10)]
    assert max(glow) - min(glow) > 0.05
    assert max(abs(b - a) for a, b in pairwise(glow)) < 0.03


def test_the_flames_of_ps_fire_1d_rise_from_below_the_strip() -> None:
    for flame in tracks(moves("PS Fire 1D", 20), by=5):
        assert places(flame)[0] == -1.5
        assert places(flame) == sorted(places(flame))


def test_a_hot_fire_of_ps_fire_1d_burns_high_and_a_cooled_one_low() -> None:
    def high(heat: int, cooling: int) -> float:
        """Return how high the flames get on average, on a strip that is long enough for them."""
        steps = moves("PS Fire 1D", 60, length=80, intensity=heat, custom1=cooling)
        return mean(places(flame)[-1] for flame in tracks(steps, by=5)[:-50])

    assert high(160, 200) > 1.5 * high(0, 200)
    assert high(0, 100) > 1.8 * high(0, 255)


def test_the_faster_a_flame_of_ps_fire_1d_rises_the_higher_it_gets() -> None:
    steps = moves("PS Fire 1D", 60, length=80, intensity=0, custom1=200)
    flames = [flame for flame in tracks(steps, by=5)[:-50] if flame[0][5] > 0]  # not a small one
    fast, high = [speeds(flame)[0] for flame in flames], [places(flame)[-1] for flame in flames]

    assert len(flames) > 90
    assert correlation(fast, high) > 0.95
    assert max(high) > 1.7 * min(high)


def test_there_are_small_flames_in_ps_fire_1d_that_are_too_faint_for_a_flash() -> None:
    def light(number: int) -> float:
        """Return how light a pixel is with nothing but this flame on it, in white."""
        look = Settings(palette=PALETTES["* Color 1"], color1=WHITE)
        memory = Memory(0, ((9.0, 0.0, 9.0, 0.0, 0.4, number),))
        now: dict[str, Any] = {"length": 20, "t": 0.0, "strip_t": 0.0, "seed": 1}
        return luminance(render(BY_NAME["PS Fire 1D"], look, **now, memory=memory)[9])

    numbers = {flame[0][5] for flame in tracks(moves("PS Fire 1D", 30, length=60), by=5)}
    small = [number for number in numbers if number < 0]

    assert len(small) > 1.5 * (len(numbers) - len(small))
    assert 0.05 < light(-7) < 0.1 < 0.9 < light(7)
    begins = tracks(moves("PS Fire 1D", 30, length=60), by=5)
    assert {flame[0][4] for flame in begins if flame[0][5] < 0} == {0.4}  # They are cooler, too.
