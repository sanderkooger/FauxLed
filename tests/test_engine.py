"""The strip: time, changes without jumps, skipped targets, and saved state."""

import json
import time
from dataclasses import replace
from inspect import signature
from itertools import pairwise
from math import dist, nan
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from fauxled.color import BLACK, RGB, WHITE, rgb_to_hsv, rgb_to_oklab
from fauxled.effect import Settings
from fauxled.effects import EFFECTS
from fauxled.engine import Frame, Strip, Target

RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)
CODES = {spec.meta.name: code for code, spec in EFFECTS.items()}


def strip(effect: str = "Solid", *, length: int = 8, **options: Any) -> Strip:
    made = Strip([f"light.{i}" for i in range(length)], **options)
    made.select(CODES[effect])
    return made


def largest_step(frames: list[Frame]) -> float:
    """Return the largest difference in Oklab that a fixture shows from one frame to the next."""
    pairs = [zip(before.colors, after.colors, strict=True) for before, after in pairwise(frames)]
    return max(dist(rgb_to_oklab(a), rgb_to_oklab(b)) for pair in pairs for a, b in pair)


# --- frames ---------------------------------------------------------------------------------------


def test_a_frame_has_one_target_for_each_fixture_in_order() -> None:
    frame = Strip(["light.b", "light.a"]).advance(0)

    assert frame.targets == (
        Target("light.b", RGB(255, 160, 0), changed=True),
        Target("light.a", RGB(255, 160, 0), changed=True),
    )
    assert frame.colors == (RGB(255, 160, 0),) * 2


@pytest.mark.parametrize("fixtures", [[], ["light.a", "light.b", "light.a"]])
def test_a_strip_needs_fixtures_that_are_all_different(fixtures: list[str]) -> None:
    with pytest.raises(ValueError, match="fixture"):
        Strip(fixtures)


@pytest.mark.parametrize("name", CODES)
def test_the_same_seed_and_ticks_give_the_same_frames(name: str) -> None:
    ticks = [0, 100, 100, 37.5, 250, 0, 1000, 100] * 3
    one, other = strip(name, seed=5), strip(name, seed=5)

    assert [one.advance(ms) for ms in ticks] == [other.advance(ms) for ms in ticks]


# --- time -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", CODES)
def test_the_tick_rate_does_not_change_what_is_shown(name: str) -> None:
    slow, fast = strip(name), strip(name)

    for _ in range(12):
        there = slow.advance(1000)
        for _ in range(16):
            here = fast.advance(62.5)
        assert all(
            abs(a - b) <= 1
            for pair in zip(there.colors, here.colors, strict=True)
            for a, b in zip(*pair, strict=True)
        )


def test_ticks_follow_a_monotonic_clock() -> None:
    times = iter([1000.0, 1000.1, 1000.35])
    ticking, advancing = strip("Rainbow", clock=lambda: next(times)), strip("Rainbow")

    assert [ticking.tick() for _ in range(3)] == [advancing.advance(ms) for ms in (0, 100, 250)]
    assert signature(Strip).parameters["clock"].default is time.monotonic


@pytest.mark.parametrize("elapsed", [-1, nan])
def test_time_never_runs_backwards(elapsed: float) -> None:
    with pytest.raises(ValueError, match="elapsed"):
        strip().advance(elapsed)


def test_the_master_speed_scales_time() -> None:
    normal, double = strip("Rainbow"), strip("Rainbow")
    double.master_speed = 2

    assert normal.advance(500).colors == double.advance(250).colors


def test_a_change_of_speed_never_jumps() -> None:
    rainbow = strip("Rainbow")
    before = rainbow.advance(12_345)

    rainbow.settings = replace(rainbow.settings, speed=255)
    rainbow.master_speed = 5
    after = rainbow.advance(0)

    assert after.colors == before.colors
    assert rainbow.advance(10).colors != after.colors  # it goes on at once, without a crossfade


@pytest.mark.parametrize("speed", [0, 0.09, 5.1, nan])
def test_the_master_speed_has_limits(speed: float) -> None:
    with pytest.raises(ValueError, match=r"0\.1 to 5"):
        strip().master_speed = speed


# --- changes --------------------------------------------------------------------------------------


def test_selecting_an_effect_starts_it_with_wleds_defaults() -> None:
    fireworks = strip("Fireworks")

    assert fireworks.effect == "FX_MODE_FIREWORKS"
    assert (fireworks.settings.intensity, fireworks.settings.palette) == (192, 11)


def test_an_effect_without_defaults_keeps_what_was_set() -> None:
    changed = strip("Solid")
    changed.settings = replace(changed.settings, intensity=7, color1=RED)
    changed.select(CODES["Blink"])

    assert (changed.settings.intensity, changed.settings.color1) == (7, RED)


def test_an_effect_starts_at_its_beginning() -> None:
    wipe = strip("Rainbow", crossfade_ms=0)
    wipe.advance(5000)
    wipe.select(CODES["Wipe"])

    assert wipe.advance(0).colors == strip("Wipe").advance(0).colors


def test_an_effect_that_is_not_there_yet_is_refused_and_changes_nothing() -> None:
    unchanged = strip("Rainbow")
    before = unchanged.snapshot()

    with pytest.raises(ValueError, match="FX_MODE_IMAGE"):
        unchanged.select("FX_MODE_IMAGE")
    assert unchanged.snapshot() == before


@pytest.mark.parametrize("change", [{"color1": BLUE}, {"palette": 11}])
def test_a_visible_change_fades_over(change: dict[str, Any]) -> None:
    fading = strip("Breathe", length=3)
    fading.settings = replace(fading.settings, color1=RED)
    frames = [fading.advance(1000)]
    fading.settings = replace(fading.settings, **change)
    frames += [fading.advance(25) for _ in range(40)]

    assert largest_step(frames) < 0.1


@pytest.mark.parametrize("name", sorted(CODES.keys() - {"Solid Glitter"}))  # it has the next test
def test_selecting_an_effect_never_flashes(name: str) -> None:
    changing = strip("Solid", length=5)
    changing.settings = replace(changing.settings, color1=BLUE)
    frames = [changing.advance(0)]
    changing.select(CODES[name])
    frames += [changing.advance(25) for _ in range(20)]  # not the end, where sparks may flash again

    assert largest_step(frames) < 0.12


def test_an_effect_that_looks_like_the_one_before_it_needs_no_crossfade() -> None:
    changing = strip("Solid", length=5)
    changing.settings = replace(changing.settings, color1=BLUE)
    changing.advance(0)
    changing.select(CODES["Solid Glitter"])
    frames = [changing.advance(25).colors for _ in range(80)]

    assert set(frames[0]) == {BLUE}
    assert {color for frame in frames for color in frame} == {BLUE, WHITE}  # its own sparkles


def test_a_crossfade_takes_the_set_time_and_never_shows_white() -> None:
    fading = strip("Solid", length=1, crossfade_ms=750)
    fading.settings = replace(fading.settings, color1=RED)
    fading.advance(0)
    fading.settings = replace(fading.settings, color1=GREEN)
    colors = [fading.advance(50).colors[0] for _ in range(15)]

    assert colors[-2] != GREEN
    assert colors[-1] == GREEN
    assert all(rgb_to_hsv(color).saturation > 95 for color in colors)
    assert len(set(colors)) == 15


def test_a_crossfade_can_be_a_cut() -> None:
    cutting = strip("Solid", crossfade_ms=0)
    cutting.advance(0)
    cutting.settings = replace(cutting.settings, color1=GREEN)

    assert set(cutting.advance(0).colors) == {GREEN}


def test_nothing_fades_before_the_first_frame() -> None:
    fresh = strip("Solid")
    fresh.settings = replace(fresh.settings, color1=GREEN)

    assert set(fresh.advance(0).colors) == {GREEN}


def test_a_change_that_does_not_show_yet_needs_no_crossfade() -> None:
    blinking = strip("Blink")
    blinking.advance(100)
    blinking.settings = replace(blinking.settings, color2=BLUE)  # Blink now shows its first colour

    assert set(blinking.advance(1300).colors) == {BLUE}


# --- skipped targets ------------------------------------------------------------------------------


def test_a_target_that_did_not_change_is_skipped() -> None:
    still = strip("Solid")

    assert len(still.advance(0).changed) == 8
    assert still.advance(100).changed == ()


def test_small_changes_are_skipped_until_they_add_up() -> None:
    drifting = strip("Solid", length=1, crossfade_ms=0, tolerance=2)
    sent = []
    for red in range(100, 110):
        drifting.settings = replace(drifting.settings, color1=RGB(red, 0, 0))
        sent += [target.color.red for target in drifting.advance(100).changed]

    assert sent == [100, 103, 106, 109]


def test_black_is_never_skipped() -> None:
    fading = strip("Solid", length=1, crossfade_ms=0, tolerance=2)
    fading.settings = replace(fading.settings, color1=RGB(1, 0, 0))
    fading.advance(0)
    fading.settings = replace(fading.settings, color1=BLACK)

    assert [target.color for target in fading.advance(0).changed] == [BLACK]
    assert fading.advance(0).changed == ()


def test_a_target_that_did_not_arrive_is_sent_again() -> None:
    still = strip("Solid")
    still.advance(0)
    still.resend("light.3")

    assert [target.fixture for target in still.advance(0).changed] == ["light.3"]
    assert still.advance(0).changed == ()


def test_only_a_fixture_of_the_strip_can_be_sent_again() -> None:
    with pytest.raises(ValueError, match=r"light\.99"):
        strip().resend("light.99")


# --- saved state ----------------------------------------------------------------------------------


def test_the_saved_state_is_plain_json() -> None:
    state = strip("Fireworks").snapshot()

    assert json.loads(json.dumps(state)) == state
    assert state["effect"] == "FX_MODE_FIREWORKS"
    assert (state["palette"], state["speed"], state["intensity"]) == (11, 128, 192)
    assert state["color1"] == [255, 160, 0]


LEVEL = st.integers(0, 255)
COLOR = st.builds(RGB, LEVEL, LEVEL, LEVEL)
SETTINGS = st.builds(
    Settings,
    speed=LEVEL,
    intensity=LEVEL,
    custom3=st.integers(0, 31),
    check3=st.booleans(),
    palette=st.integers(0, 72),
    color1=COLOR,
    color2=COLOR,
)


@given(
    name=st.sampled_from(sorted(CODES)),
    settings=SETTINGS,
    speed=st.floats(0.1, 5),
    seed=st.integers(0, 2**64),
    elapsed=st.floats(0, 1e7),
)
def test_a_restored_strip_goes_on_where_it_was(
    name: str, settings: Settings, speed: float, seed: int, elapsed: float
) -> None:
    old = strip(name, seed=seed)
    old.settings, old.master_speed = settings, speed
    old.advance(elapsed)
    state = json.loads(json.dumps(old.snapshot()))

    new = Strip(old.fixtures)
    new.restore(state)

    assert new.snapshot() == old.snapshot()
    assert new.advance(100).colors == old.advance(100).colors


def test_every_fixture_is_sent_its_target_after_a_restore() -> None:
    restored = strip("Solid")
    restored.advance(0)
    restored.restore(restored.snapshot())

    assert len(restored.advance(0).changed) == 8


def test_what_a_saved_state_does_not_mention_starts_afresh() -> None:
    restored = strip("Rainbow")
    restored.restore({"effect": "FX_MODE_BLINK", "speed": 9, "from_the_future": 1})

    assert restored.effect == "FX_MODE_BLINK"
    assert restored.settings == Settings(speed=9)
    assert restored.master_speed == 1


@pytest.mark.parametrize(
    "state",
    [
        {"effect": "FX_MODE_DISCO"},
        {"effect": None},
        {"speed": 256},
        {"color1": [1, 2]},
        {"color1": "red"},
        {"color1": 5},
        {"master_speed": 9},
        {"master_speed": "fast"},
        {"effect_ms": -1},
        {"strip_ms": None},
        {"seed": 1.5},
    ],
)
def test_a_damaged_state_is_refused_and_changes_nothing(state: dict[str, Any]) -> None:
    unchanged = strip("Rainbow", seed=3)
    before = unchanged.snapshot()

    with pytest.raises(ValueError, match=next(iter(state))):
        unchanged.restore({"effect": "FX_MODE_BLINK", "palette": 4} | state)
    assert unchanged.snapshot() == before
