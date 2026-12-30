"""What a user can set on every strip, and Solid, the effect that is made of frames."""

import json
import sys

import pytest

from fauxled.color import BLACK, RGB, WHITE, ColorTemperature, temperature_to_rgb
from fauxled.effect import SOLID, WARM_WHITE, Settings, from_json, plain_white, to_json
from fauxled.effects import EFFECTS
from fauxled.engine import Strip

RED, BLUE = RGB(255, 0, 0), RGB(0, 0, 255)
WARM = ColorTemperature(2700)

# --- settings -------------------------------------------------------------------------------------


def test_a_new_strip_is_warm_white() -> None:
    settings = Settings()

    assert settings.palette == 0
    # That is a temperature and no colour, so lights show it with their white LEDs (ADR 0010).
    assert (settings.color1, settings.color2, settings.color3) == (WARM_WHITE, BLACK, BLACK)
    assert ColorTemperature(2000) == WARM_WHITE
    assert plain_white(SOLID, settings.color1) == WARM_WHITE


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("palette", 74),
        ("palette", -1),
        ("palette", 12.5),
        ("palette", "Party"),
        ("palette", True),
        ("color1", RGB(256, 0, 0)),
        ("color1", RGB(0, -1, 0)),
        ("color1", ColorTemperature(0)),
        ("color1", ColorTemperature(True)),
        ("color1", ColorTemperature(2700.5)),  # type: ignore[arg-type]
        ("color2", ColorTemperature(2700)),  # only the first colour is that of the light
        ("color2", (1, 2)),
        ("color3", None),
    ],
)
def test_a_setting_outside_its_range_is_refused(name: str, value: object) -> None:
    with pytest.raises(ValueError, match=name):
        Settings(**{name: value})  # type: ignore[arg-type]


def test_the_first_colour_can_be_a_white_of_a_temperature() -> None:
    white = Settings(color1=WARM, color2=RGB(1, 2, 3))

    assert white.color1 == WARM
    # Effects and palettes know nothing of temperatures.
    warm = temperature_to_rgb(WARM).color
    assert white.colors == (warm, RGB(1, 2, 3), BLACK)
    assert Settings().colors == (RGB(255, 139, 22), BLACK, BLACK)
    assert white != Settings(color1=warm, color2=RGB(1, 2, 3))


@pytest.mark.parametrize("color", [RGB(1, 2, 3), WARM])
def test_a_first_colour_survives_as_json(color: RGB | ColorTemperature) -> None:
    assert from_json(json.loads(json.dumps(to_json(color)))) == color


# --- Solid ----------------------------------------------------------------------------------------


def test_solid_is_the_only_effect_that_is_made_of_frames() -> None:
    (spec,) = EFFECTS.values()

    assert {SOLID: spec} == EFFECTS
    assert (spec.code, spec.name) == ("FX_MODE_STATIC", "Solid")
    # Of all controls, only the first colour matters to it.
    assert spec.controls == {"color1": "Fx"}
    documentation = sys.modules[spec.draw.__module__].__doc__ or ""
    assert documentation.startswith("Solid: ")
    assert documentation.count("\nSource: ") == 1


@pytest.mark.parametrize("length", [1, 8])
def test_solid_is_the_first_colour_everywhere_and_always(length: int) -> None:
    solid = Strip(map(str, range(length)), crossfade_ms=0)
    solid.settings = Settings(palette=11, color1=RED, color2=BLUE, color3=WHITE)

    assert {solid.advance(100).colors for _ in range(100)} == {(RED,) * length}


def test_solid_draws_a_white_like_the_colour_that_it_has() -> None:
    draw = EFFECTS[SOLID].draw

    assert draw(Settings(color1=WARM), 5) == (temperature_to_rgb(WARM).color,) * 5


def test_only_solid_in_a_white_that_was_chosen_by_its_temperature_is_plain_white() -> None:
    assert plain_white(SOLID, WARM) == WARM
    assert plain_white(SOLID, temperature_to_rgb(WARM).color) is None
    assert plain_white(SOLID, WHITE) is None
    assert plain_white("FAUXLED_RUNNER_WAVE", WARM) is None
