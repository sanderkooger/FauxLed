"""Fixture adapters: what each kind of light is sent for a colour of the strip (C1-C5)."""

import colorsys
from itertools import pairwise
from typing import Any

import pytest
from homeassistant.util.color import color_rgbww_to_rgb, rgbww_to_color_temperature

from custom_components.fauxled.adapters import (
    Adapter,
    Calibration,
    Capabilities,
    Part,
    between,
    split,
)
from fakes import FakeLight
from fauxled.color import (
    BLACK,
    HSV,
    RGB,
    RGBW,
    WHITE,
    XY,
    ColorTemperature,
    hsv_to_rgb,
    rgb_to_linear,
    rgbw_to_rgb,
    temperature_to_rgb,
    xy_to_rgb,
)
from fauxled.driver import Abilities, Command, Fading, Mode

RED, GREEN, BLUE, ORANGE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255), RGB(255, 160, 0)
PINK = RGB(255, 128, 128)
FADES = 32  # LightEntityFeature.TRANSITION
RANGE = {"min_color_temp_kelvin": 2200, "max_color_temp_kelvin": 6500}


def probe(*modes: str, features: int = FADES, **attributes: Any) -> Capabilities:
    return Capabilities.probe(
        {"supported_color_modes": list(modes), "supported_features": features, **attributes}
    )


def adapter(*modes: str, calibration: Calibration | None = None, **options: Any) -> Adapter:
    if "color_temp" in modes:
        options = RANGE | options
    return Adapter(probe(*modes, **options), calibration or Calibration())


def sent(light: Adapter, color: RGB, level: float = 1, transition: float = 0.1) -> dict[str, Any]:
    """Return what a light is told for a colour; empty if there is nothing to send."""
    message = light.message(color, level, transition)
    return {} if message is None else dict(message.data)


def grey(color: RGB) -> float:
    """Return the value, 0-1, of the grey that is as light as a colour."""
    red, green, blue = rgb_to_linear(color)
    light = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return 12.92 * light if light <= 0.0031308 else 1.055 * light ** (1 / 2.4) - 0.055


def rainbow(saturation: float) -> list[RGB]:
    hues = [colorsys.hsv_to_rgb(hue / 360, saturation, 1) for hue in range(360)]
    return [RGB(*(round(channel * 255) for channel in hue)) for hue in hues]


# --- what a light can do (C2) ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("modes", "driven_as"),
    [
        (["rgb"], "rgb"),
        (["rgbw"], "rgbw"),
        (["rgbww"], "rgbww"),
        (["hs"], "hs"),
        (["xy"], "xy"),
        (["color_temp"], "color_temp"),
        (["brightness"], "brightness"),
        (["onoff"], None),
        (["unknown"], None),
        ([], None),
        # An effect never drives a light that can show colour by temperature, so the light never has
        # to cross from the one state to the other (S4).
        (["color_temp", "xy"], "xy"),
        (["color_temp", "hs", "xy"], "xy"),
        (["rgb", "color_temp", "rgbw"], "rgbw"),
        (["rgb", "rgbww"], "rgbww"),
        (["hs", "white"], "hs"),
    ],
)
def test_the_best_mode_of_a_light_is_used(modes: list[str], driven_as: str | None) -> None:
    assert probe(*modes).mode == driven_as


@pytest.mark.parametrize(
    ("modes", "white", "apart"),
    [
        (["color_temp"], "color_temp", False),
        (["color_temp", "xy"], "color_temp", True),
        (["rgbww", "color_temp"], "color_temp", True),
        (["rgbww"], "rgbww", True),  # one mode, but other LEDs
        (["rgbw"], None, False),  # it has a white LED, but nobody knows of which temperature
        (["rgb"], None, False),
        (["brightness"], None, False),
        ([], None, False),
    ],
)
def test_the_probe_knows_who_has_whites_of_a_temperature(
    modes: list[str], white: str | None, apart: bool
) -> None:
    light = adapter(*modes)

    # The engine only learns that there are two ways to make light, and not which ones (S4).
    assert (probe(*modes).white, light.abilities.white_apart) == (white, apart)


def test_the_probe_reads_transitions_and_temperatures() -> None:
    assert probe("xy").transition
    assert not probe("xy", features=4).transition

    white = probe("color_temp", **RANGE)
    assert (white.min_kelvin, white.max_kelvin) == (2200, 6500)


@pytest.mark.parametrize("nothing", [{}, {"supported_color_modes": None, **dict.fromkeys(RANGE)}])
def test_the_probe_copes_with_a_light_that_says_nothing(nothing: dict[str, Any]) -> None:
    capabilities = Capabilities.probe(nothing)

    assert capabilities.mode is None
    assert not capabilities.transition
    assert (capabilities.min_kelvin, capabilities.max_kelvin) == (2000, 6535)


# --- each colour mode (C1, C3) --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "color", "expected"),
    [
        ("rgb", ORANGE, {"rgb_color": (255, 160, 0)}),
        ("rgb", WHITE, {"rgb_color": (255, 255, 255)}),
        ("rgbw", ORANGE, {"rgbw_color": (255, 160, 0, 0)}),
        ("rgbw", PINK, {"rgbw_color": (253, 0, 0, 255)}),
        ("rgbw", WHITE, {"rgbw_color": (0, 0, 0, 255)}),
        ("rgbww", RED, {"rgbww_color": (255, 0, 0, 0, 0)}),
        ("rgbww", WHITE, {"rgbww_color": (0, 76, 141, 255, 255)}),
        ("hs", ORANGE, {"hs_color": (37.65, 100.0)}),
        ("hs", WHITE, {"hs_color": (0.0, 0.0)}),
        ("xy", RED, {"xy_color": (0.701, 0.299)}),
        ("xy", WHITE, {"xy_color": (0.323, 0.329)}),
        ("color_temp", WHITE, {"color_temp_kelvin": 6500}),
        ("brightness", WHITE, {}),
    ],
)
def test_a_colour_in_the_terms_of_each_mode(
    mode: str, color: RGB, expected: dict[str, Any]
) -> None:
    assert sent(adapter(mode), color) == {**expected, "brightness": 255, "transition": 0.1}


@pytest.mark.parametrize("color", [RED, GREEN, BLUE, ORANGE, PINK, RGB(90, 200, 140), WHITE])
@pytest.mark.parametrize("mode", ["rgb", "rgbw", "rgbww", "hs", "xy"])
def test_every_colour_mode_ends_up_at_the_same_colour(mode: str, color: RGB) -> None:
    back = {
        "rgb": lambda value: RGB(*value),
        "rgbw": lambda value: rgbw_to_rgb(RGBW(*value)),
        "rgbww": lambda value: RGB(*color_rgbww_to_rgb(*value, 2000, 6535)),
        "hs": lambda value: hsv_to_rgb(HSV(*value, 100)),
        "xy": lambda value: xy_to_rgb(XY(*value)).color,
    }
    data = sent(adapter(mode), color)
    top = max(color)

    shown = back[mode](data[f"{mode}_color"])

    assert data["brightness"] == top
    # Read back at the brightness it was sent with; xy is rounded to three places, as in the UI.
    assert shown == pytest.approx([channel * 255 / top for channel in color], abs=4)


def test_the_white_leds_take_over_what_is_white_in_a_colour() -> None:
    light = adapter("rgbw")

    assert sent(light, RGB(255, 200, 200))["rgbw_color"][3] > 200
    assert sent(light, RED)["rgbw_color"] == (255, 0, 0, 0)


def test_rgbww_lights_use_their_own_range_of_whites() -> None:
    warm = adapter("rgbww", "color_temp", min_color_temp_kelvin=2000, max_color_temp_kelvin=3000)

    assert sent(warm, WHITE)["rgbww_color"] != sent(adapter("rgbww"), WHITE)["rgbww_color"]


# --- lights that only have white ------------------------------------------------------------------


@pytest.mark.parametrize("kelvin", [2200, 2700, 4000, 6500])
def test_a_shade_of_white_becomes_its_temperature_at_full_level(kelvin: int) -> None:
    color = temperature_to_rgb(ColorTemperature(kelvin)).color
    light = adapter("color_temp")

    data = sent(light, color)

    assert data["color_temp_kelvin"] == pytest.approx(kelvin, rel=0.01)
    assert data["brightness"] >= 253
    assert not light.clipped


def test_a_temperature_stays_within_the_range_of_the_light() -> None:
    light = adapter("color_temp", min_color_temp_kelvin=2700, max_color_temp_kelvin=5000)
    candle = temperature_to_rgb(ColorTemperature(2200)).color
    sky = temperature_to_rgb(ColorTemperature(6500)).color

    assert 2700 <= sent(light, candle)["color_temp_kelvin"] < 2900
    assert 4500 < sent(light, sky)["color_temp_kelvin"] <= 5000


@pytest.mark.parametrize("color", [GREEN, BLUE, RED, RGB(255, 0, 255)])
def test_a_colour_that_is_no_white_is_shown_by_its_lightness(color: RGB) -> None:
    light = adapter("color_temp")

    data = sent(light, color)

    assert data["color_temp_kelvin"] == 3287  # the middle of 2200-6500 K in mireds
    assert data["brightness"] == pytest.approx(255 * grey(color), abs=1)
    assert light.clipped


@pytest.mark.parametrize("saturation", [1, 0.6, 0.3, 0.1])
def test_neighbouring_colours_give_neighbouring_whites(saturation: float) -> None:
    looks = [sent(adapter("color_temp"), color) for color in rainbow(saturation)]

    for one, next_one in pairwise([*looks, looks[0]]):
        assert abs(one["brightness"] - next_one["brightness"]) <= 13  # one degree of hue
        mireds = [1e6 / look["color_temp_kelvin"] for look in (one, next_one)]
        assert abs(mireds[0] - mireds[1]) <= 20


def test_a_dimmable_light_gets_the_same_level_as_a_white_one() -> None:
    dimmable = adapter("brightness", **RANGE)

    for color in rainbow(1)[::20]:
        assert sent(dimmable, color) == {
            "brightness": sent(adapter("color_temp"), color)["brightness"],
            "transition": 0.1,
        }
        dimmable.forget()
    assert dimmable.clipped


@pytest.mark.parametrize("mode", ["rgb", "rgbw", "rgbww", "hs", "xy"])
def test_a_colour_light_never_reports_clipping(mode: str) -> None:
    light = adapter(mode)

    for color in rainbow(1)[::30]:
        sent(light, color)

    assert not light.clipped


# --- plain white light (ADR 0010) -----------------------------------------------------------------


def white(light: Adapter, kelvin: int, level: float = 1) -> dict[str, Any]:
    """Return what a light is told for plain white light; empty if there is nothing to send."""
    temperature = ColorTemperature(kelvin)
    message = light.message(temperature_to_rgb(temperature).color, level, 0.1, temperature)
    return {} if message is None else dict(message.data)


@pytest.mark.parametrize(
    ("modes", "expected"),
    [
        (["color_temp"], {"color_temp_kelvin": 3000}),
        (["color_temp", "xy"], {"color_temp_kelvin": 3000}),
        (["hs", "color_temp"], {"color_temp_kelvin": 3000}),
        (["color_temp", "rgbw"], {"color_temp_kelvin": 3000}),
        (["rgbww", "color_temp"], {"color_temp_kelvin": 3000}),
        (["rgbww"], {"rgbww_color": (0, 0, 0, 238, 255)}),
        # The others have no white of a temperature, and mix it as the colour that it is.
        (["rgbw"], {"rgbw_color": (255, 131, 0, 190)}),
        (["rgb"], {"rgb_color": (255, 184, 109)}),
        (["hs"], {"hs_color": (30.82, 57.25)}),
        (["xy"], {"xy_color": (0.4894, 0.3918)}),
        (["brightness"], {}),
    ],
)
def test_plain_white_in_the_terms_of_each_light(modes: list[str], expected: dict[str, Any]) -> None:
    light = adapter(*modes)

    assert white(light, 3000) == {**expected, "brightness": 255, "transition": 0.1}
    assert not light.clipped


@pytest.mark.parametrize("kelvin", [2000, 2700, 3287, 4500, 6535])
def test_rgbww_lights_mix_a_temperature_from_their_two_whites(kelvin: int) -> None:
    channels = white(adapter("rgbww"), kelvin)["rgbww_color"]

    assert channels[:3] == (0, 0, 0)
    assert max(channels) == 255  # as in every other colour, so that a fade ends without a jump
    assert rgbww_to_color_temperature(channels, 2000, 6535)[0] == pytest.approx(kelvin, rel=0.01)


@pytest.mark.parametrize("kelvin", [1000, 2700, 10_000])
def test_a_dimmable_light_shows_every_plain_white_at_full_level(kelvin: int) -> None:
    light = adapter("brightness")

    assert white(light, kelvin, level=0.5) == {"brightness": 128, "transition": 0.1}
    assert not light.clipped


def test_plain_white_and_colours_take_turns() -> None:
    light = adapter("xy", "color_temp")
    warm = temperature_to_rgb(ColorTemperature(3000)).color

    assert sent(light, warm).keys() == {"xy_color", "brightness", "transition"}
    # The very same colour is told again, because it is made in another way. No light can fade from
    # the one to the other, so that is always a cut (S4).
    assert white(light, 3000) == {"color_temp_kelvin": 3000, "transition": 0}
    assert white(light, 3000) == {}
    assert white(light, 4000) == {"color_temp_kelvin": 4000, "transition": 0.1}
    back = sent(light, warm)
    assert back.keys() == {"xy_color", "transition"}
    assert back["transition"] == 0


@pytest.mark.parametrize(
    ("data", "color", "brightness"),
    [
        (
            {"brightness": 38, "xy_color": (0.3, 0.3), "transition": 0.75},
            {"xy_color": (0.3, 0.3)},
            {"brightness": 38},
        ),
        ({"color_temp_kelvin": 2000, "transition": 0}, {"color_temp_kelvin": 2000}, None),
        ({"brightness": 38}, None, {"brightness": 38}),
        ({"transition": 0.75}, None, None),
        ({}, None, None),
    ],
)
def test_a_command_has_two_parts_and_the_colour_comes_first(
    data: dict[str, Any], color: dict[str, Any] | None, brightness: dict[str, Any] | None
) -> None:
    parts = [(Part.COLOR, color), (Part.BRIGHTNESS, brightness)]

    assert [*split(data).items()] == [(part, told) for part, told in parts if told]


@pytest.mark.parametrize(
    ("start", "end", "half"),
    [
        ({"brightness": 1}, {"brightness": 255}, {"brightness": 128}),
        ({"rgb_color": (255, 0, 0)}, {"rgb_color": (0, 0, 9)}, {"rgb_color": (128, 0, 4)}),
        ({"xy_color": (0.7, 0.3)}, {"xy_color": (0.1, 0.05)}, {"xy_color": (0.4, 0.175)}),
        # 500 and 100 mireds. In kelvins, it would be 6000 halfway, which is nearly cold already.
        ({"color_temp_kelvin": 2000}, {"color_temp_kelvin": 10000}, {"color_temp_kelvin": 3333}),
        # Nobody knows the way from the one to the other, or from something unknown.
        ({"color_temp_kelvin": 2000}, {"xy_color": (0.1, 0.05)}, {"xy_color": (0.1, 0.05)}),
        ({}, {"brightness": 255}, {"brightness": 255}),
    ],
)
def test_a_light_on_its_way_is_somewhere_between(
    start: dict[str, Any], end: dict[str, Any], half: dict[str, Any]
) -> None:
    assert between(start, end, 0.5) == half
    assert between(start, end, 1) == end
    assert start.keys() != end.keys() or between(start, end, 0) == start


def reports(**attributes: Any) -> dict[str, Any]:
    """Return what Home Assistant says of a light that is on and reports a colour."""
    return {"color_mode": "xy", "brightness": 100, **attributes}


@pytest.mark.parametrize(
    ("told", "says", "shows"),
    [
        # Lights count in steps of their own, so what they report is a little off.
        ({"brightness": 100}, reports(brightness=100), True),
        ({"brightness": 100}, reports(brightness=109), True),
        ({"brightness": 100}, reports(brightness=115), False),
        ({"brightness": 1}, reports(brightness=3), True),
        ({"brightness": 1}, reports(brightness=100), False),
        ({"color_temp_kelvin": 2000}, reports(color_temp_kelvin=2016), True),
        ({"color_temp_kelvin": 2000}, reports(color_temp_kelvin=2702), False),
        # A light in a colour has no temperature at all.
        ({"color_temp_kelvin": 2000}, reports(color_temp_kelvin=None), False),
        # The same red in the words of every kind of light, and a purple that is no red at all.
        ({"xy_color": (0.69, 0.31)}, reports(xy_color=(0.701, 0.299)), True),
        ({"rgb_color": (255, 0, 0)}, reports(xy_color=(0.701, 0.299)), True),
        ({"rgbw_color": (255, 0, 0, 0)}, reports(xy_color=(0.701, 0.299)), True),
        ({"rgbww_color": (255, 0, 0, 0, 0)}, reports(xy_color=(0.701, 0.299)), True),
        ({"hs_color": (0.0, 100.0)}, reports(xy_color=(0.701, 0.299)), True),
        ({"rgb_color": (255, 0, 0)}, reports(xy_color=(0.35, 0.15)), False),
        ({"xy_color": (0.69, 0.31)}, reports(xy_color=(0.35, 0.15)), False),
        # A light that does not say is taken at its word.
        ({"brightness": 100}, {}, True),
        ({"color_temp_kelvin": 2000}, {}, True),
        ({"rgb_color": (255, 0, 0)}, {"color_mode": None, "xy_color": None}, True),
    ],
)
def test_what_a_light_reports_is_compared_with_what_it_was_told(
    told: dict[str, Any], says: dict[str, Any], shows: bool
) -> None:
    light = adapter("color_temp", "xy", "rgbww")

    assert light.shows(says, told) is shows


@pytest.mark.parametrize("mode", ["rgb", "rgbw", "rgbww", "hs", "xy"])
def test_a_light_shows_every_colour_that_it_reports_in_its_own_mode(mode: str) -> None:
    # Home Assistant adds the point in xy to the report of a light, whatever its mode is. All of
    # them have to be the colour that the light was told, or it would be told so for ever.
    light, entity = adapter(mode), FakeLight("a", modes=(mode,), on=True)
    for color in [*rainbow(1)[::10], *rainbow(0.4)[::10], WHITE]:
        light.forget()
        told = split(sent(light, color))[Part.COLOR]
        ((name, value),) = told.items()
        setattr(entity, f"_attr_{name}", value)
        says = entity.state_attributes
        assert says is not None
        assert says["color_mode"] == mode
        assert says["xy_color"] is not None
        assert light.shows(says, told), color


def test_what_is_in_doubt_is_told_again_and_nothing_else() -> None:
    light = adapter("xy", "color_temp")
    assert white(light, 2000) == {"color_temp_kelvin": 2200, "brightness": 255, "transition": 0.1}

    light.doubt(Part(0))
    assert white(light, 2000) == {}
    light.doubt(Part.COLOR)
    assert white(light, 2000) == {"color_temp_kelvin": 2200, "transition": 0.1}
    light.doubt(Part.BRIGHTNESS)
    assert white(light, 2000) == {"brightness": 255, "transition": 0.1}
    light.doubt(Part.ALL)
    assert white(light, 2000).keys() == {"color_temp_kelvin", "brightness", "transition"}

    assert light.message(BLACK, 1, 0.1) == ("turn_off", {"transition": 0.1})
    light.doubt(Part.BRIGHTNESS)
    assert light.message(BLACK, 1, 0.1) is None
    light.doubt(Part.COLOR)
    assert light.message(BLACK, 1, 0.1) == ("turn_off", {"transition": 0.1})


def test_the_level_of_plain_white_goes_into_the_brightness_only() -> None:
    light = adapter("xy", "color_temp", calibration=Calibration(brightness=50))

    assert white(light, 3000, level=0.5)["brightness"] == 64
    assert white(light, 3000, level=0.2) == {"brightness": 26, "transition": 0.1}


@pytest.mark.parametrize("modes", [["color_temp"], ["color_temp", "xy"], ["rgbww", "color_temp"]])
def test_a_white_out_of_range_is_the_nearest_one_and_no_secret(modes: list[str]) -> None:
    light = adapter(*modes, min_color_temp_kelvin=2700, max_color_temp_kelvin=5000)

    # Lights count in whole mireds, so limits that differ by a few kelvins are the same.
    assert white(light, 2690)["color_temp_kelvin"] == 2700
    assert not light.clipped

    assert white(light, 6500)["color_temp_kelvin"] == 5000
    assert light.clipped


# --- light and dark -------------------------------------------------------------------------------


def test_a_dark_colour_is_the_full_colour_at_a_lower_brightness() -> None:
    assert sent(adapter("rgb"), RGB(100, 50, 0)) == {
        "rgb_color": (255, 128, 0),
        "brightness": 100,
        "transition": 0.1,
    }


def test_the_level_of_the_strip_scales_the_brightness_only() -> None:
    data = sent(adapter("rgb"), RGB(100, 50, 0), level=0.5)

    assert (data["rgb_color"], data["brightness"]) == ((255, 128, 0), 50)


@pytest.mark.parametrize("mode", ["rgb", "rgbw", "rgbww", "xy", "hs"])
def test_a_full_colour_gets_exactly_the_brightness_of_the_strip(mode: str) -> None:
    for brightness in range(1, 256):
        data = sent(adapter(mode), ORANGE, level=brightness / 255)
        assert data["brightness"] == brightness


def test_black_switches_the_light_off() -> None:
    light = adapter("rgb")

    message = light.message(BLACK, 1, 0.1)

    assert message is not None
    assert (message.service, message.data) == ("turn_off", {"transition": 0.1})
    assert light.message(BLACK, 0.5, 0.1) is None


def test_a_light_that_was_off_is_told_everything() -> None:
    light = adapter("rgb")
    everything = sent(light, RED)
    sent(light, BLACK)

    assert sent(light, RED) == everything


def test_only_black_is_off() -> None:
    assert sent(adapter("rgb"), RGB(1, 0, 0), level=0.01)["brightness"] == 1
    assert sent(adapter("rgb"), RED, level=0)["brightness"] == 1


# --- what is left out (S5, S7) --------------------------------------------------------------------


def test_a_new_colour_does_not_mention_the_brightness() -> None:
    light = adapter("rgb")
    sent(light, RED)

    assert sent(light, BLUE) == {"rgb_color": (0, 0, 255), "transition": 0.1}


def test_a_new_level_does_not_mention_the_colour() -> None:
    light = adapter("rgb")
    sent(light, RED)

    assert sent(light, RED, level=0.5) == {"brightness": 128, "transition": 0.1}
    assert sent(light, RGB(51, 0, 0)) == {"brightness": 51, "transition": 0.1}


def test_nothing_is_sent_twice() -> None:
    light = adapter("rgb")
    sent(light, RED)

    assert light.message(RED, 1, 0.1) is None


def test_a_white_light_is_not_bothered_with_colours_that_look_the_same_on_it() -> None:
    light = adapter("brightness")
    sent(light, RGB(0, 255, 0))

    assert light.message(RGB(0, 255, 3), 1, 0.1) is None


def test_everything_is_sent_again_after_forgetting() -> None:
    light = adapter("rgb")
    everything = sent(light, RED)

    light.forget()

    assert sent(light, RED) == everything


def test_a_colour_that_fades_to_black_keeps_its_hue() -> None:
    light = adapter("rgb")
    sent(light, ORANGE)

    # Whole numbers cannot hold the exact orange at such low values: (3, 2, 0) at full value is
    # (255, 170, 0). Sending that would make the hue wander in the dark.
    for value in range(254, 0, -1):
        dark = RGB(*(round(channel * value / 255) for channel in ORANGE))
        assert "rgb_color" not in sent(light, dark), value


def test_small_steps_add_up_to_a_new_colour() -> None:
    light = adapter("rgb")
    sent(light, RGB(255, 100, 0))

    changes = [sent(light, RGB(255, green, 0)) for green in range(101, 111)]

    assert [bool(change) for change in changes] == [False, True] * 5


# --- calibration (C5) -----------------------------------------------------------------------------


def test_calibration_dims_one_light() -> None:
    light = adapter("rgb", calibration=Calibration(brightness=40))

    assert sent(light, RED)["brightness"] == 102
    assert sent(light, RED, level=0.5)["brightness"] == 51


@pytest.mark.parametrize(
    "light",
    [adapter("rgb", calibration=Calibration(transition=False)), adapter("rgb", features=0)],
    ids=["switched off by the user", "not supported by the light"],
)
def test_a_light_can_do_without_transitions(light: Adapter) -> None:
    assert not light.fades
    assert "transition" not in sent(light, RED)
    assert sent(light, BLACK) == {}
    light.forget()
    message = light.message(BLACK, 1, 0.1)
    assert message is not None
    assert message.data == {}


# --- for the engine (docs/adr/0026) ---------------------------------------------------------------


def test_the_engine_hears_what_was_measured_on_real_bulbs() -> None:
    # Five KAJPLATS bulbs of IKEA over Matter, on 28 December 2026.
    assert adapter("color_temp", "xy").abilities == Abilities(
        modes=frozenset({Mode.COLOR, Mode.TEMPERATURE}),
        fading=Fading(step=0.1, shortest=0.3, longest=10.0),
        levels=255,
        airtime=0.1,
    )


@pytest.mark.parametrize(
    ("modes", "known"),
    [
        (["rgb"], {Mode.COLOR}),
        (["color_temp", "hs"], {Mode.COLOR, Mode.TEMPERATURE}),
        (["rgbww"], {Mode.COLOR, Mode.TEMPERATURE}),
        (["color_temp"], {Mode.TEMPERATURE}),
        (["brightness"], {Mode.WHITE}),
    ],
)
def test_the_engine_hears_which_kinds_of_light_there_are(
    modes: list[str], known: set[Mode]
) -> None:
    assert adapter(*modes).abilities.modes == known


def test_the_engine_hears_that_a_light_cannot_fade() -> None:
    assert adapter("rgb", features=0).abilities.fading is None
    assert adapter("rgb", calibration=Calibration(transition=False)).abilities.fading is None


def test_a_command_becomes_a_message_with_nothing_that_it_does_not_have() -> None:
    light = adapter("rgb")

    def told(command: Command) -> dict[str, Any] | None:
        message = light.translate(command)
        return None if message is None else message.data

    first = Command(RED, 0.5, 1.0, anew=True)
    everything = {"rgb_color": (255, 0, 0), "brightness": 128, "transition": 1.0}
    assert told(first) == everything
    assert told(Command(color=GREEN, transition=1.0)) == {
        "rgb_color": (0, 255, 0),
        "transition": 1.0,
    }
    assert told(Command(level=1, transition=0.0)) == {"brightness": 255, "transition": 0.0}
    assert told(Command(color=GREEN, transition=1.0)) is None  # which it shows already
    assert told(first) == everything
    assert told(first) == everything  # because nobody knows what the light shows


def test_a_level_of_nothing_switches_the_light_off() -> None:
    light = adapter("rgb")
    lit = Command(GREEN, 0.5, 1.0)
    whole = ("turn_on", {"rgb_color": GREEN, "brightness": 128, "transition": 1.0})
    assert light.translate(lit) == whole

    # Home Assistant has no brightness of 0. It would make the same of that.
    assert light.translate(Command(level=0.0, transition=0.0)) == ("turn_off", {"transition": 0.0})

    assert light.translate(Command(level=0.0, transition=0.0)) is None  # it is off already
    assert light.translate(lit) == whole  # so it is told everything, although that was the last


def test_a_light_can_be_switched_off_although_nobody_knows_what_it_shows() -> None:
    off = Command(level=0.0, transition=1.0, anew=True)
    light = adapter("rgb")

    assert light.translate(off) == ("turn_off", {"transition": 1.0})
    assert light.translate(off) == ("turn_off", {"transition": 1.0})  # nobody knows it again
    assert adapter("rgb", features=0).translate(off) == ("turn_off", {})  # it cannot fade


def test_a_light_that_was_exchanged_is_not_told_half_of_a_command() -> None:
    # The next one will have everything, as soon as the engine knows of it.
    assert adapter("rgb").translate(Command(color=GREEN, transition=1.0)) is None
