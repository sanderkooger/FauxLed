"""The effect API: the registry, WLED's metadata, and what an effect is given."""

import json
import re
import sys
from collections.abc import Iterable
from dataclasses import fields, replace
from itertools import pairwise

import pytest

from fauxled.color import BLACK, RGB, ColorTemperature, temperature_to_rgb
from fauxled.effect import (
    WARM_UP,
    Context,
    EffectSpec,
    Memory,
    Settings,
    Step,
    controls,
    defaults,
    effect,
    from_json,
    has_speed,
    listed,
    recall,
    render,
    scale,
    to_json,
)
from fauxled.effects import EFFECTS
from fauxled.manifest import load_effects, load_palettes
from fauxled.particles import STEP_MS, Particle
from fauxled.rng import Random

BY_NAME = {entry.name: entry for entry in load_effects()}
# fmt: off
BATCHES = {
    # Phase 1
    "Solid", "Blink", "Breathe", "Wipe", "Wipe Random", "Sweep", "Rainbow", "Rainbow Runner",
    "Color Clouds", "Fireworks",
    # Phase 3, batch 1
    "Fade", "Heartbeat", "Strobe", "Strobe Rainbow", "Strobe Mega", "Running", "Saw",
    "Running Dual", "Gradient", "Loading", "Theater", "Theater Rainbow", "Chase", "Chase Rainbow",
    "Chase 2", "Sparkle", "Twinkle", "Twinklefox", "Lightning", "Juggle",
    # Phase 3, batch 2
    "Random Colors", "Dynamic", "Colorloop", "Scan", "Scan Dual", "Dissolve", "Dissolve Rnd",
    "Sparkle Dark", "Sparkle+", "Android", "Chase Random", "Chase Flash", "Chase Flash Rnd",
    "Traffic Light", "Sweep Random", "Scanner", "Chase 3", "Tri Wipe", "Tri Fade", "Scanner Dual",
    # Phase 3, batch 3
    "Blink Rainbow", "Colorful", "Aurora", "Stream", "Rain", "Pride 2015", "Colorwaves", "Tetrix",
    "Fire Flicker", "Fairy", "Two Dots", "Fairytwinkle", "ICU", "Stream 2", "Oscillate", "Palette",
    "Bpm", "Fill Noise", "Noise 1", "Noise 2",
    # Phase 3, batch 4
    "Noise 3", "Noise 4", "Colortwinkles", "Lake", "Meteor", "Railway", "Ripple", "Twinklecat",
    "Halloween Eyes", "Solid Pattern", "Solid Pattern Tri", "Spots", "Spots Fade", "Lighthouse",
    "Fire 2012", "Fireworks 1D", "Glitter", "Solid Glitter", "Multi Comet", "Rolling Balls",
    # Phase 3, the last 20 in WLED's order
    "Sunrise", "Phased", "Twinkleup", "Noise Pal", "Sine", "Phased Noise", "Flow", "Chunchun",
    "Washing Machine", "Blends", "TV Simulator", "Dynamic Smooth", "PacMan", "Slow Transition",
    "Xmas Twinkle", "Perlin Move", "Flow Stripe", "Wavesins", "Shimmer", "Morse Code",
    # Phase 3, the 14 that no other batch had
    "Fireworks Starburst", "Dancing Shadows", "Candle", "Bouncing Balls", "Popcorn", "Drip",
    "Sinelon", "Sinelon Dual", "Sinelon Rainbow", "Plasma", "Percent", "Ripple Rainbow", "Pacifica",
    "Candle Multi",
    # Phase 3, the particle systems
    "PS DripDrop", "PS Pinball", "PS Dancing Shadows", "PS Fireworks 1D", "PS Sparkler",
    "PS Hourglass", "PS Spray 1D", "PS 1D Balance", "PS Chase", "PS Starburst", "PS Fire 1D",
}
# fmt: on


def black(ctx: Context) -> RGB:
    return ctx.color3


# --- registry -------------------------------------------------------------------------------------


def test_all_batches_are_registered_in_wleds_order() -> None:
    names = [spec.meta.name for spec in EFFECTS.values()]

    assert set(names) >= BATCHES
    assert names == [entry.name for entry in load_effects() if entry.code in EFFECTS]


def test_every_registered_effect_is_a_strip_effect_from_the_manifest() -> None:
    # The metadata of Flow Stripe does not say what it is for, but WLED's documentation does.
    codes = {entry.code for entry in load_effects() if entry.dimension == 1}

    assert set(EFFECTS) - codes == {"FX_MODE_FLOWSTRIPE"}
    assert all(spec.meta in load_effects() for spec in EFFECTS.values())
    assert all(code == spec.meta.code for code, spec in EFFECTS.items())


def test_an_effect_is_one_file_named_after_it() -> None:
    for spec in EFFECTS.values():
        name = re.sub(r"[^a-z0-9]+", "_", spec.meta.name.lower().replace("+", " plus"))
        assert spec.function.__module__ == f"fauxled.effects.{name}"


def test_every_effect_states_its_source() -> None:
    for spec in EFFECTS.values():
        documentation = sys.modules[spec.function.__module__].__doc__ or ""
        assert documentation.startswith(f"{spec.meta.name}: ")
        assert len(re.findall(r"^Source: ", documentation, re.MULTILINE)) == 1


def test_registering_an_effect_twice_is_refused() -> None:
    with pytest.raises(ValueError, match="FX_MODE_BLINK is already registered"):
        effect("FX_MODE_BLINK")(black)


def test_registering_an_effect_wled_does_not_have_is_refused() -> None:
    with pytest.raises(ValueError, match="FX_MODE_DISCO"):
        effect("FX_MODE_DISCO")(black)
    assert "FX_MODE_DISCO" not in EFFECTS


def test_a_default_palette_must_exist() -> None:
    with pytest.raises(ValueError, match="Disco"):
        effect("FX_MODE_IMAGE", default_palette="Disco")(black)
    assert "FX_MODE_IMAGE" not in EFFECTS


def test_only_a_control_of_the_effect_can_be_idle() -> None:
    with pytest.raises(ValueError, match="Image has no control 'custom1'"):
        effect("FX_MODE_IMAGE", idle=("speed", "custom1"))(black)
    assert "FX_MODE_IMAGE" not in EFFECTS


# --- WLED's metadata ------------------------------------------------------------------------------


# Read by hand from the metadata strings in effects.json.
@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (
            "Color Clouds",
            {
                "speed": 24,
                "intensity": 32,
                "custom1": 48,
                "custom2": 64,
                "custom3": 12,
                "palette": 0,
            },
        ),
        ("Fireworks", {"intensity": 192, "palette": 11}),
        # m12 (how a matrix shows a strip effect) and si (simulated sound) are not strip settings
        (
            "PacMan",
            {
                "speed": 192,
                "intensity": 64,
                "custom1": 64,
                "custom2": 0,
                "custom3": 12,
                "check1": True,
                "check2": False,
            },
        ),
        ("Pixels", {}),
        ("Sindots", {}),
        ("Blink", {}),
        ("Solid", {}),
    ],
)
def test_defaults_come_from_the_metadata(name: str, expected: dict[str, int]) -> None:
    assert defaults(BY_NAME[name]) == expected


def test_the_defaults_of_every_effect_are_valid_settings() -> None:
    for entry in load_effects():
        replace(Settings(), **defaults(entry))  # raises if one is out of range


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Solid", {"color1": "Fx"}),
        (
            "Blink",
            {
                "speed": "Effect speed",
                "intensity": "Duty cycle",
                "color1": "Fx",
                "color2": "Bg",
                "palette": "Color palette",
            },
        ),
        ("Rainbow", {"speed": "Effect speed", "intensity": "Size", "palette": "Color palette"}),
        ("Pride 2015", {"speed": "Effect speed"}),
        (
            "Oscillate",
            {
                "speed": "Effect speed",
                "intensity": "Effect intensity",
                "color1": "Fx",
                "color2": "Bg",
                "color3": "Cs",
                "palette": "Color palette",
            },
        ),
        (
            "Color Clouds",
            {
                "speed": "Effect speed",
                "intensity": "Effect intensity",
                "custom1": "Clouds",
                "custom2": "Colors",
                "custom3": "Distance",
                "check3": "Cozy",
                "palette": "Color palette",
            },
        ),
        (
            "Dissolve",
            {
                "speed": "Repeat speed",
                "intensity": "Dissolve speed",
                "check1": "Random",
                "check2": "Complete",
                "color1": "Fx",
                "color2": "Bg",
                "palette": "Color palette",
            },
        ),
        ("Solid Pattern Tri", {"intensity": "Size", "color1": "1", "color2": "2", "color3": "3"}),
    ],
)
def test_controls_are_the_ones_wled_shows(name: str, expected: dict[str, str]) -> None:
    assert controls(BY_NAME[name]) == expected


# --- settings -------------------------------------------------------------------------------------


def test_settings_start_at_wleds_defaults() -> None:
    settings = Settings()

    assert (settings.speed, settings.intensity, settings.palette) == (128, 128, 0)
    assert (settings.custom1, settings.custom2, settings.custom3) == (128, 128, 16)
    assert (settings.color1, settings.color2, settings.color3) == (RGB(255, 160, 0), BLACK, BLACK)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("speed", 256),
        ("intensity", -1),
        ("custom3", 32),  # WLED's third custom slider has 32 steps
        ("palette", 73),
        ("speed", 12.5),
        ("speed", "fast"),
        ("speed", True),
        ("check1", 1),
        ("color1", RGB(256, 0, 0)),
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
    white = Settings(color1=ColorTemperature(2700), color2=RGB(1, 2, 3))

    assert white.color1 == ColorTemperature(2700)
    # Effects and palettes know nothing of temperatures.
    warm = temperature_to_rgb(ColorTemperature(2700)).color
    assert white.colors == (warm, RGB(1, 2, 3), BLACK)
    assert Settings().colors == (RGB(255, 160, 0), BLACK, BLACK)
    assert white != Settings(color1=warm, color2=RGB(1, 2, 3))


def test_an_effect_draws_a_white_like_the_colour_that_it_has() -> None:
    warm = temperature_to_rgb(ColorTemperature(2700)).color

    for name in ("Solid", "Breathe", "Chase 3"):
        by_temperature, by_color = (
            render(
                next(spec for spec in EFFECTS.values() if spec.meta.name == name),
                Settings(color1=color),
                length=5,
                t=700,
                strip_t=700,
                seed=1,
            )
            for color in (ColorTemperature(2700), warm)
        )
        assert by_temperature == by_color, name


@pytest.mark.parametrize("color", [RGB(1, 2, 3), ColorTemperature(2700)])
def test_a_first_colour_survives_as_json(color: RGB | ColorTemperature) -> None:
    assert from_json(json.loads(json.dumps(to_json(color)))) == color


# --- lists ----------------------------------------------------------------------------------------


def test_lists_begin_with_solid_and_go_on_by_name() -> None:
    first, *others = [entry.name for entry in listed(load_effects())]

    assert first == "Solid"
    assert others == sorted(others)
    assert len(others) == 218


# --- time and place -------------------------------------------------------------------------------


def test_a_slider_scales_from_a_quarter_to_four_times() -> None:
    assert [scale(value) for value in (0, 64, 128, 192)] == [0.25, 0.5, 1.0, 2.0]
    assert scale(255) == pytest.approx(4, rel=0.02)


def test_a_first_slider_that_is_named_after_a_speed_sets_the_pace() -> None:
    assert has_speed(BY_NAME["Rainbow"], Settings())
    assert has_speed(BY_NAME["Oscillate"], Settings())  # no metadata: WLED's default sliders
    assert has_speed(BY_NAME["Dissolve"], Settings())  # "Repeat speed"
    assert has_speed(BY_NAME["Blends"], Settings())  # "Shift speed"
    assert has_speed(BY_NAME["PacMan"], Settings())  # "Speed"
    assert has_speed(BY_NAME["Blink Rainbow"], Settings())  # "Frequency"
    assert has_speed(BY_NAME["Colortwinkles"], Settings())  # "Fade speed"
    assert not has_speed(BY_NAME["Fireworks"], Settings())  # WLED hides the slider
    assert not has_speed(BY_NAME["Spots"], Settings())  # here the first slider is called "Spread"
    assert not has_speed(BY_NAME["Plasma"], Settings())  # and here "Phase"
    assert not has_speed(BY_NAME["Fireworks Starburst"], Settings())  # and here "Chance"
    assert not has_speed(BY_NAME["Frizzles"], Settings())  # and here "X frequency", of a pattern


def test_the_spread_of_spots_fade_is_a_speed_with_the_wrong_name() -> None:
    assert controls(BY_NAME["Spots Fade"])["speed"] == "Spread"  # if this fails, WLED renamed it
    assert has_speed(BY_NAME["Spots Fade"], Settings())


def test_gravity_is_a_speed_where_all_that_moves_falls() -> None:
    assert has_speed(BY_NAME["Bouncing Balls"], Settings())
    assert has_speed(BY_NAME["Drip"], Settings())
    assert not has_speed(BY_NAME["Fireworks 1D"], Settings())  # its rockets climb first


@pytest.mark.parametrize("animated", [False, True])
def test_the_shift_of_palette_is_a_speed_while_it_is_animated(animated: bool) -> None:
    settings = Settings(speed=192, check1=animated)
    spec = EffectSpec(BY_NAME["Palette"], black, default_palette=2)

    assert has_speed(spec.meta, settings) == animated
    assert spec.pace(settings) == (2 if animated else 1)


def test_an_effect_is_asked_for_each_pixel_in_turn() -> None:
    seen: list[Context] = []

    def probe(ctx: Context) -> RGB:
        seen.append(ctx)
        return RGB(ctx.x, 0, 0)

    settings = Settings(
        1, 2, 3, 4, 5, True, False, True, 6, RGB(7, 0, 0), RGB(8, 0, 0), RGB(9, 0, 0)
    )
    spec = EffectSpec(BY_NAME["Blink"], probe, default_palette=2)
    colors = render(spec, settings, length=5, t=1500, strip_t=3000, seed=1)

    assert colors == tuple(RGB(x, 0, 0) for x in range(5))
    assert [ctx.along for ctx in seen] == [0, 0.25, 0.5, 0.75, 1]
    assert {(ctx.length, ctx.t, ctx.strip_t) for ctx in seen} == {(5, 1500, 3000)}
    for field in fields(Settings):
        if field.name != "palette":  # an effect gets the palette itself instead of its number
            assert {getattr(ctx, field.name) for ctx in seen} == {getattr(settings, field.name)}


def test_an_effect_is_told_what_its_pixel_showed_before_the_last_change() -> None:
    first, second = RGB(1, 2, 3), RGB(4, 5, 6)
    seen: list[tuple[RGB, float]] = []

    def probe(ctx: Context) -> RGB:
        seen.append((ctx.before, ctx.since))
        return BLACK

    spec = EffectSpec(BY_NAME["Blink"], probe, default_palette=2)
    times = {"t": 1500, "strip_t": 3000}
    render(spec, Settings(), length=2, seed=1, **times, before=(first, second), since=200)
    render(spec, Settings(), length=1, seed=1, **times)  # a strip that comes up from dark

    assert seen == [(first, 200), (second, 200), (BLACK, 3000)]


def test_a_single_pixel_is_at_the_start() -> None:
    spec = EffectSpec(BY_NAME["Blink"], lambda ctx: RGB(int(ctx.along), 0, 0), default_palette=2)

    assert render(spec, Settings(), length=1, t=0, strip_t=0, seed=1) == (BLACK,)


def test_the_default_palette_is_the_effects_own() -> None:
    party = next(palette for palette in load_palettes() if palette.name == "Party")
    spec = EffectSpec(BY_NAME["Blink"], lambda ctx: ctx.palette(0.3), default_palette=party.index)

    def drawn(palette: int) -> tuple[RGB, ...]:
        return render(spec, Settings(palette=palette), length=1, t=0, strip_t=0, seed=1)

    assert drawn(0) == drawn(party.index) != drawn(party.index + 1)


def test_where_wled_names_a_default_palette_the_effect_uses_it() -> None:
    """The defaults field of WLED's metadata (pal=N, N>0) decides what "Default" means there."""
    by_name = {spec.meta.name: spec for spec in EFFECTS.values()}
    by_index = {palette.index: palette.name for palette in load_palettes()}
    checked = 0
    for entry in load_effects():
        match = re.search(r"pal=(\d+)", entry.defaults_raw or "")
        number = int(match[1]) if match else 0
        if number == 0 or entry.name not in by_name:
            continue
        spec = by_name[entry.name]
        assert spec.default_palette == number, (
            f"{entry.name}: {by_index[spec.default_palette]}, WLED names {by_index[number]}"
        )
        checked += 1
    assert checked >= 20, "WLED names a default palette for about a tenth of its effects"


def test_an_effect_can_have_a_colour_for_the_default_palette() -> None:
    palettes = {palette.name: palette.index for palette in load_palettes()}
    first, second = RGB(255, 0, 0), RGB(0, 0, 255)
    spec = EffectSpec(
        BY_NAME["Chase"], lambda ctx: ctx.palette_or(ctx.color2), palettes["* Color 1"]
    )

    def drawn(palette: str) -> tuple[RGB, ...]:
        settings = Settings(palette=palettes[palette], color1=first, color2=second)
        return render(spec, settings, length=2, t=0, strip_t=0, seed=1)

    assert drawn("Default") == (second, second)
    assert drawn("* Color 1") == (first, first)  # chosen by hand, it is a palette like any other
    assert drawn("* Colors 1&2") == (first, second)  # spread along the strip


# --- effects with a memory ------------------------------------------------------------------------


def count(now: Step, particles: tuple[Particle, ...]) -> Iterable[Particle]:
    """Add a particle in every step, and let the others get older."""
    grown = [(x, v, tail, age + 1, hue, kind) for x, v, tail, age, hue, kind in particles]
    return [*grown, (float(now.length), 0.0, 0.0, 0.0, now.random(now.number), now.number)]


COUNTING = EffectSpec(BY_NAME["PS Chase"], black, default_palette=2, step=count)


def remembered(t: float, memory: Memory | None = None, *, seed: int = 1) -> Memory:
    after = recall(COUNTING, Settings(), length=3, t=t, seed=seed, memory=memory)
    assert after is not None
    return after


def test_an_effect_without_a_step_remembers_nothing() -> None:
    spec = EffectSpec(BY_NAME["Blink"], black, default_palette=2)

    assert recall(spec, Settings(), length=3, t=1e6, seed=1) is None


def test_a_memory_goes_on_in_steps_of_the_same_length() -> None:
    memory = remembered(4 * STEP_MS + 1)

    assert memory.step == 4
    assert [(age, kind) for _, _, _, age, _, kind in memory.particles] == [
        (3, 1),
        (2, 2),
        (1, 3),
        (0, 4),
    ]


@pytest.mark.parametrize("stops", [[], [10], [2 * STEP_MS, 2 * STEP_MS, 210], range(0, 400, 7)])
def test_what_is_remembered_does_not_depend_on_how_often_one_asks(stops: Iterable[float]) -> None:
    memory = None
    for t in stops:
        memory = remembered(t, memory)

    assert remembered(400, memory) == remembered(400)


def test_nothing_can_change_a_memory() -> None:
    assert hash(remembered(100))  # which would fail if there were a list anywhere in it


def test_the_seed_decides_what_is_remembered() -> None:
    assert remembered(100, seed=1) != remembered(100, seed=2)


def test_a_frame_that_is_drawn_on_its_own_has_a_memory_of_the_last_ten_seconds() -> None:
    late = remembered(1e10)

    assert late.step == 1e10 / STEP_MS
    assert len(late.particles) == WARM_UP == 10_000 / STEP_MS
    assert late == remembered(1e10)


def test_a_gap_is_made_up_for_unless_it_is_longer_than_100_seconds() -> None:
    before, late = remembered(1000), 101_000

    assert len(remembered(late, before).particles) == late / STEP_MS
    assert remembered(late + STEP_MS, before) == remembered(late + STEP_MS)


def test_a_memory_of_the_future_is_forgotten() -> None:
    assert remembered(100, remembered(5000)) == remembered(100)


def test_an_effect_is_told_what_it_remembers_and_how_long_ago_the_last_step_was() -> None:
    seen: list[Context] = []

    def probe(ctx: Context) -> RGB:
        seen.append(ctx)
        return BLACK

    spec = EffectSpec(BY_NAME["PS Chase"], probe, default_palette=2, step=count)
    t = 30_010  # so late that a frame on its own knows less
    memory = remembered(t, remembered(0))
    render(spec, Settings(), length=3, t=t, strip_t=t, seed=1, memory=memory)
    render(spec, Settings(), length=3, t=t, strip_t=t, seed=1)

    assert [len(ctx.particles) for ctx in seen] == [1200] * 3 + [WARM_UP] * 3
    assert seen[0].particles == memory.particles
    assert {ctx.lag for ctx in seen} == {10}


def test_a_step_is_given_the_settings_of_the_moment() -> None:
    seen: list[Step] = []

    def probe(now: Step, particles: tuple[Particle, ...]) -> Iterable[Particle]:
        seen.append(now)
        return particles

    spec = EffectSpec(BY_NAME["PS Chase"], black, default_palette=2, step=probe)
    memory = recall(spec, Settings(custom1=5), length=2, t=2 * STEP_MS, seed=1)
    recall(spec, Settings(custom1=9), length=2, t=3 * STEP_MS, seed=1, memory=memory)

    assert [(now.number, now.settings.custom1, now.length) for now in seen] == [
        (1, 5, 2),
        (2, 5, 2),
        (3, 9, 2),
    ]


@pytest.mark.parametrize("every", [400, 505, 1600])
def test_what_is_due_now_and_then_never_happens_four_times_in_a_second(every: float) -> None:
    steps = [Step(number, 3, Settings(), Random(5)) for number in range(16_000)]
    happened = [now.number * STEP_MS for now in steps if now.due(every)]
    gaps = [after - before for before, after in pairwise(happened)]

    assert len(happened) == pytest.approx(16_000 * STEP_MS / every, abs=1)
    assert len(set(gaps)) > 5  # by chance
    assert all(
        fourth - first >= 1000 for first, fourth in zip(happened, happened[3:], strict=False)
    )
    assert happened != [now.number * STEP_MS for now in steps if now.due(every, 1)]


def test_the_two_directions_of_a_speed_are_no_pace() -> None:
    assert controls(BY_NAME["PS Spray 1D"])["speed"] == "Speed(+/-)"
    assert not has_speed(BY_NAME["PS Spray 1D"], Settings())
    assert has_speed(BY_NAME["PS Pinball"], Settings())  # "Speed"
    assert not has_speed(BY_NAME["PS Hourglass"], Settings())  # "Interval"
