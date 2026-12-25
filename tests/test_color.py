"""Colour conversions match Home Assistant and published references, and report clipping."""

from itertools import pairwise, product
from math import hypot

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from fauxled.color import (
    BLACK,
    HS,
    HSV,
    RGB,
    RGBW,
    WHITE,
    XY,
    ColorTemperature,
    Oklab,
    added,
    cover,
    crossfade,
    faint,
    hs_to_rgb,
    hsv_to_rgb,
    linear_to_rgb,
    mix,
    oklab_to_rgb,
    rgb_to_hs,
    rgb_to_hsv,
    rgb_to_linear,
    rgb_to_oklab,
    rgb_to_rgbw,
    rgb_to_temperature,
    rgb_to_xy,
    rgbw_to_rgb,
    temperature_to_rgb,
    xy_to_rgb,
)

RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)
YELLOW, CYAN, MAGENTA = RGB(255, 255, 0), RGB(0, 255, 255), RGB(255, 0, 255)

channels = st.integers(0, 255)
colors = st.builds(RGB, channels, channels, channels)
amounts = st.floats(0, 1)


def furthest(one: RGB, other: RGB) -> int:
    return max(abs(a - b) for a, b in zip(one, other, strict=True))


def distance(one: RGB, other: RGB) -> float:
    a, b = rgb_to_oklab(one), rgb_to_oklab(other)
    return hypot(a.lightness - b.lightness, a.a - b.a, a.b - b.b)


def full_brightness(color: RGB) -> RGB:
    top = max(color)
    return RGB(*(round(255 * channel / top) for channel in color)) if top else WHITE


# --- Home Assistant -------------------------------------------------------------------------------


# What Home Assistant 2026.12.3 returns for these colours (homeassistant/util/color.py).
@pytest.mark.parametrize(
    ("rgb", "hs", "xy", "rgbw"),
    [
        ((255, 0, 0), (0.0, 100.0), (0.701, 0.299), (255, 0, 0, 0)),
        ((0, 255, 0), (120.0, 100.0), (0.172, 0.747), (0, 255, 0, 0)),
        ((0, 0, 255), (240.0, 100.0), (0.136, 0.04), (0, 0, 255, 0)),
        ((255, 255, 0), (60.0, 100.0), (0.444, 0.517), (255, 255, 0, 0)),
        ((255, 255, 255), (0.0, 0.0), (0.323, 0.329), (0, 0, 0, 255)),
        ((255, 160, 0), (37.647, 100.0), (0.569, 0.411), (255, 160, 0, 0)),
        ((135, 206, 235), (197.4, 42.553), (0.22, 0.293), (0, 124, 174, 235)),
        ((255, 128, 128), (0.0, 49.804), (0.524, 0.313), (253, 0, 0, 255)),
        ((12, 34, 56), (210.0, 78.571), (0.174, 0.209), (0, 28, 56, 15)),
        ((200, 10, 250), (287.5, 96.0), (0.318, 0.125), (198, 0, 250, 10)),
    ],
)
def test_conversions_match_home_assistant(
    rgb: tuple[int, int, int],
    hs: tuple[float, float],
    xy: tuple[float, float],
    rgbw: tuple[int, int, int, int],
) -> None:
    color = RGB(*rgb)

    assert rgb_to_hs(color) == pytest.approx(hs, abs=0.001)
    assert rgb_to_xy(color) == pytest.approx(xy, abs=0.002)
    assert rgb_to_rgbw(color) == rgbw


@pytest.mark.parametrize(
    ("kelvin", "rgb"),
    [
        (2000, (255, 137, 14)),
        (2700, (255, 167, 87)),
        (4000, (255, 206, 166)),
        (6500, (255, 254, 250)),
        (10000, (202, 218, 255)),
    ],
)
def test_colour_temperatures_are_close_to_home_assistants(
    kelvin: int, rgb: tuple[int, int, int]
) -> None:
    fitted = temperature_to_rgb(ColorTemperature(kelvin))

    # Not equal: Home Assistant fits a curve to the RGB values, this follows a black body.
    assert furthest(fitted.color, RGB(*rgb)) <= 8
    assert not fitted.clipped


def test_values_can_go_into_a_service_call_as_they_are() -> None:
    # Home Assistant takes plain sequences: hue 0-360 with saturation 0-100, and whole kelvins.
    assert rgb_to_hs(BLUE) == (240.0, 100.0)
    assert tuple(RGB(1, 2, 3)) == (1, 2, 3)
    assert isinstance(rgb_to_temperature(WHITE).color.kelvin, int)


# --- round trips ----------------------------------------------------------------------------------


def test_oklab_matches_the_published_values() -> None:
    assert rgb_to_oklab(WHITE) == pytest.approx((1.0, 0.0, 0.0), abs=1e-6)
    assert rgb_to_oklab(BLACK) == (0.0, 0.0, 0.0)
    assert rgb_to_oklab(RED) == pytest.approx((0.62796, 0.22486, 0.12585), abs=1e-5)
    assert rgb_to_oklab(GREEN) == pytest.approx((0.86644, -0.23389, 0.17950), abs=1e-5)
    assert rgb_to_oklab(BLUE) == pytest.approx((0.45201, -0.03246, -0.31153), abs=1e-5)


def test_oklab_round_trip_is_exact() -> None:
    for channel_values in product(range(0, 256, 15), repeat=3):
        color = RGB(*channel_values)
        assert oklab_to_rgb(rgb_to_oklab(color)) == (color, False)


@given(colors)
def test_lossless_round_trips(color: RGB) -> None:
    assert oklab_to_rgb(rgb_to_oklab(color)) == (color, False)
    assert linear_to_rgb(*rgb_to_linear(color)) == (color, False)
    assert hsv_to_rgb(rgb_to_hsv(color)) == color


@given(colors)
@example(BLACK)
def test_hs_round_trip_keeps_everything_but_brightness(color: RGB) -> None:
    assert furthest(hs_to_rgb(rgb_to_hs(color)), full_brightness(color)) <= 1


@given(colors)
def test_rgbw_round_trip_is_within_two_steps(color: RGB) -> None:
    rgbw = rgb_to_rgbw(color)

    assert max(rgbw) == max(color)
    assert furthest(rgbw_to_rgb(rgbw), color) <= 2


@given(
    st.permutations([255, 0, 0]).flatmap(lambda top: st.tuples(*(st.integers(c, 255) for c in top)))
)
def test_xy_round_trip_is_within_one_step_at_full_brightness(values: tuple[int, int, int]) -> None:
    color = RGB(*values)
    back = xy_to_rgb(rgb_to_xy(color))

    assert max(back.color) == 255
    assert furthest(back.color, color) <= 1
    assert not back.clipped


def test_brightness_does_not_change_the_chromaticity() -> None:
    assert rgb_to_xy(mix(BLACK, RGB(255, 160, 0), 0.7)) == pytest.approx(
        rgb_to_xy(RGB(255, 160, 0)), abs=0.002
    )
    assert rgb_to_xy(BLACK) == pytest.approx(rgb_to_xy(WHITE))  # it has none of its own


@given(st.integers(2000, 14000))
def test_temperature_round_trips(kelvin: int) -> None:
    temperature = ColorTemperature(kelvin)
    back = rgb_to_temperature(temperature_to_rgb(temperature).color)

    assert ColorTemperature.from_mired(temperature.mired) == temperature
    # Mireds, because one 8-bit step is worth more kelvins the colder the light is.
    assert back.color.mired == pytest.approx(temperature.mired, abs=2)
    assert not back.clipped


@pytest.mark.parametrize("color", [WHITE, RGB(255, 160, 0), RGB(255, 200, 150), RGB(190, 210, 255)])
def test_no_other_temperature_is_nearer(color: RGB) -> None:
    def uv(rgb: RGB) -> tuple[float, float]:
        """Return the CIE 1960 coordinates, in which the distance to a white is defined."""
        red, green, blue = rgb_to_linear(rgb)
        x = 0.4124 * red + 0.3576 * green + 0.1805 * blue
        y = 0.2126 * red + 0.7152 * green + 0.0722 * blue
        z = 0.0193 * red + 0.1192 * green + 0.9505 * blue
        return 4 * x / (x + 15 * y + 3 * z), 6 * y / (x + 15 * y + 3 * z)

    def away(kelvin: int) -> float:
        return hypot(*(a - b for a, b in zip(uv(color), black_body(kelvin), strict=True)))

    found = rgb_to_temperature(color).color.kelvin

    assert away(found) <= min(map(away, range(1700, 15000, 10))) + 1e-4


def black_body(kelvin: int) -> tuple[float, float]:
    """Return the CIE 1960 coordinates of a black body, by Krystek's published formula."""
    return (
        (0.860117757 + 1.54118254e-4 * kelvin + 1.28641212e-7 * kelvin**2)
        / (1 + 8.42420235e-4 * kelvin + 7.08145163e-7 * kelvin**2),
        (0.317398726 + 4.22806245e-5 * kelvin + 4.20481691e-8 * kelvin**2)
        / (1 - 2.89741816e-5 * kelvin + 1.61456053e-7 * kelvin**2),
    )


def test_mired_is_a_million_over_kelvin() -> None:
    assert ColorTemperature(2000).mired == 500
    assert ColorTemperature.from_mired(153) == ColorTemperature(6536)


def test_linear_light_follows_the_srgb_curve() -> None:
    assert rgb_to_linear(RGB(0, 188, 255)) == pytest.approx((0.0, 0.5029, 1.0), abs=1e-4)
    assert linear_to_rgb(0.0, 0.5, 1.0) == (RGB(0, 188, 255), False)


# --- clipping is reported -------------------------------------------------------------------------


def test_leaving_srgb_is_reported() -> None:
    assert oklab_to_rgb(Oklab(0.7, 0.4, 0.0)).clipped
    assert linear_to_rgb(1.1, 0.5, 0.5) == (RGB(255, 188, 188), True)
    assert linear_to_rgb(-0.1, 0.5, 0.5) == (RGB(0, 188, 188), True)
    assert not linear_to_rgb(1 + 1e-9, -1e-9, 0.5).clipped  # rounding noise is not clipping


def test_an_xy_colour_no_rgb_light_can_show_is_reported() -> None:
    assert xy_to_rgb(XY(0.7, 0.25)).clipped
    assert xy_to_rgb(XY(0.05, 0.3)).clipped
    assert not xy_to_rgb(XY(0.4, 0.4)).clipped


def test_a_temperature_outside_the_model_is_reported() -> None:
    assert temperature_to_rgb(ColorTemperature(500)) == (
        temperature_to_rgb(ColorTemperature(1000)).color,
        True,
    )
    assert temperature_to_rgb(ColorTemperature(40000)).clipped
    assert temperature_to_rgb(ColorTemperature(1500)).clipped  # deeper orange than sRGB holds


@pytest.mark.parametrize("color", [RED, GREEN, BLUE, CYAN, MAGENTA, RGB(120, 0, 255)])
def test_a_colour_that_is_no_shade_of_white_is_reported(color: RGB) -> None:
    fitted = rgb_to_temperature(color)

    assert fitted.clipped
    assert 1000 <= fitted.color.kelvin <= 15000


def test_whites_get_their_temperature() -> None:
    # sRGB white is the CIE illuminant D65, whose correlated colour temperature is 6504 K.
    assert rgb_to_temperature(WHITE).color.kelvin == pytest.approx(6504, abs=10)
    assert rgb_to_temperature(RGB(60, 58, 55)).clipped is False


# --- blending -------------------------------------------------------------------------------------


@given(colors, colors, amounts)
def test_a_mix_starts_and_ends_exactly(start: RGB, end: RGB, amount: float) -> None:
    assert mix(start, end, 0) == start
    assert mix(start, end, 1) == end
    assert mix(start, start, amount) == start


def test_a_mix_is_even_to_the_eye_not_to_the_numbers() -> None:
    steps = [rgb_to_oklab(mix(BLACK, WHITE, i / 10)).lightness for i in range(11)]

    assert steps == pytest.approx([i / 10 for i in range(11)], abs=0.005)
    assert mix(BLACK, WHITE, 0.5) == RGB(99, 99, 99)  # averaging the channels would give 128


def white_share(color: RGB) -> float:
    """Return how much of a colour is white, from 0 (saturated) to 1 (grey)."""
    return min(color) / max(color) if max(color) else 1.0


@given(colors, colors, amounts)
@example(BLUE, YELLOW, 0.5)
@example(RED, CYAN, 0.6)
@example(CYAN, MAGENTA, 0.5)
@example(RGB(99, 0, 14), RGB(3, 186, 205), 0.5)
def test_a_crossfade_is_never_whiter_than_both_ends(start: RGB, end: RGB, progress: float) -> None:
    faded = crossfade(start, end, progress)
    whitest = max(white_share(start), white_share(end))

    assert min(faded) <= whitest * max(faded) + 1  # one step for rounding


def test_only_a_crossfade_keeps_white_out_between_opposites() -> None:
    # This is why crossfade exists: on a bulb, a grey half-way colour is white light.
    steps = [i / 20 for i in range(1, 20)]

    assert max(white_share(mix(RED, CYAN, step)) for step in steps) > 0.9
    assert max(white_share(crossfade(RED, CYAN, step)) for step in steps) == 0


@given(colors, colors)
def test_a_crossfade_starts_and_ends_exactly(start: RGB, end: RGB) -> None:
    assert crossfade(start, end, 0) == start
    assert crossfade(start, end, 1) == end


def test_a_crossfade_with_black_or_white_keeps_the_hue() -> None:
    for i in range(1, 10):
        dimmed, tinted = crossfade(BLACK, BLUE, i / 10), crossfade(WHITE, BLUE, i / 10)
        assert (dimmed.red, dimmed.green) == (0, 0)
        assert tinted.blue == max(tinted)
        assert len(set(crossfade(BLACK, WHITE, i / 10))) == 1


def test_a_crossfade_taken_in_steps_is_even_and_arrives() -> None:
    # The engine fades from what is on show now, covering 1/n of the way with n steps to go.
    shown, path = RED, [RED]
    for steps_left in range(8, 0, -1):
        shown = crossfade(shown, BLUE, 1 / steps_left)
        path.append(shown)
    strides = [distance(one, other) for one, other in pairwise(path)]

    assert shown == BLUE
    assert max(strides) < 1.6 * min(strides)


@given(colors, colors, amounts)
def test_a_pixel_that_is_covered_or_not_shows_one_colour(
    under: RGB, over: RGB, part: float
) -> None:
    assert cover(under, over, 0) == under
    assert cover(under, over, 1) == over
    assert cover(under, under, part) == under


def luminance(color: RGB) -> float:
    red, green, blue = rgb_to_linear(color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


@pytest.mark.parametrize("ground", [BLACK, RGB(60, 60, 60), BLUE, RGB(255, 160, 0)])
@pytest.mark.parametrize("light", [WHITE, YELLOW, GREEN, RED])
def test_a_pixel_gives_as_much_light_as_its_two_parts(ground: RGB, light: RGB) -> None:
    brighter = max(luminance(ground), luminance(light))
    for part in (i / 20 for i in range(21)):
        parts = luminance(ground) * (1 - part) + luminance(light) * part
        covered = luminance(cover(ground, light, part, mix))
        assert covered == pytest.approx(parts, abs=0.1 * brighter)

    # This is why it exists: evenly blended, a light between two black pixels almost goes out.
    assert 2 * luminance(mix(BLACK, light, 0.5)) < 0.3 * luminance(light)


def test_a_covered_pixel_does_not_light_up_at_once() -> None:
    # A hundredth of the light of white looks a fifth as light as white.
    levels = [rgb_to_oklab(cover(BLACK, WHITE, i / 100)).lightness for i in range(101)]

    assert levels[1] < 0.1
    assert max(after - before for before, after in pairwise(levels)) < 0.07


@pytest.mark.parametrize("light", [WHITE, YELLOW, GREEN, RED, BLUE, RGB(130, 0, 255)])
def test_on_black_both_blends_cover_a_pixel_alike(light: RGB) -> None:
    for i in range(1, 20):
        assert furthest(cover(BLACK, light, i / 20), cover(BLACK, light, i / 20, mix)) <= 1


@given(colors, colors, amounts)
def test_it_does_not_matter_which_colour_covers_the_other(
    one: RGB, other: RGB, part: float
) -> None:
    assert furthest(cover(one, other, part), cover(other, one, 1 - part)) <= 2


def test_colours_that_are_equally_light_share_a_pixel_evenly() -> None:
    red, green = RGB(200, 60, 60), RGB(0, 141, 55)
    assert rgb_to_oklab(red).lightness == pytest.approx(rgb_to_oklab(green).lightness, abs=0.01)

    for blend in (mix, crossfade):
        assert furthest(cover(red, green, 0.3, blend), blend(red, green, 0.3)) <= 2


@given(colors)
def test_a_pixel_without_lights_stays_as_it_is(color: RGB) -> None:
    assert added(color, []) == color
    assert added(color, [(WHITE, 0)]) == color
    assert added(BLACK, [(color, 1)]) == color


def test_light_adds_up() -> None:
    assert added(BLACK, [(RED, 1), (GREEN, 1)]) == YELLOW
    assert added(RED, [(BLUE, 1)]) == MAGENTA
    assert added(BLACK, [(WHITE, 0.5)]) == RGB(188, 188, 188)  # half the light, not half the value
    assert added(BLACK, [(WHITE, 0.25)] * 4) == WHITE


def test_too_much_light_keeps_its_hue() -> None:
    orange = RGB(255, 160, 0)

    assert added(BLACK, [(orange, 1)] * 5) == orange
    assert added(WHITE, [(orange, 1)]).red == 255
    assert rgb_to_hsv(added(BLACK, [(RED, 3), (BLUE, 1)])).saturation == 100


def test_faint_light_is_less_than_a_tenth_of_that_of_white() -> None:
    assert faint(WHITE) == pytest.approx(0.09)
    assert faint(GREEN) == pytest.approx(0.126, abs=0.001)
    assert faint(RED) == pytest.approx(0.423, abs=0.001)
    assert faint(BLUE) == 1  # all of its light is less
    assert faint(BLACK) == 1


# --- types ----------------------------------------------------------------------------------------


def test_channels_have_names() -> None:
    assert RGB(1, 2, 3)._fields == ("red", "green", "blue")
    assert RGBW(1, 2, 3, 4).white == 4
    assert HS(200.0, 50.0).saturation == 50
    assert HSV(200.0, 50.0, 25.0).value == 25
