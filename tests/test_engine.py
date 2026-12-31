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

from fauxled.catalogue import CATALOGUE
from fauxled.color import (
    BLACK,
    RGB,
    ColorTemperature,
    rgb_to_hsv,
    rgb_to_oklab,
    temperature_to_rgb,
)
from fauxled.effect import WARM_WHITE, Settings
from fauxled.engine import Aim, Frame, Strip, Target
from fauxled.native import Motion

RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)
ORANGE = RGB(255, 160, 0)
CODES = {spec.name: code for code, spec in CATALOGUE.items()}
MOVING = sorted(CODES.keys() - {"Solid"})
PARTY = 6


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
        Target("light.b", RGB(255, 139, 22), changed=True),
        Target("light.a", RGB(255, 139, 22), changed=True),
    )
    assert frame.colors == (RGB(255, 139, 22),) * 2


def test_a_strip_says_where_it_gets_to_and_in_what_time() -> None:
    fading = strip(length=2, crossfade_ms=3000)
    fading.settings = replace(fading.settings, color1=RED)
    fading.advance(0)
    fading.advance(3000)

    # A lamp that can do such a fade by itself needs nothing else, and no frame of it.
    fading.settings = replace(fading.settings, color1=BLUE)
    for passed, there in ((0, False), (1500, False), (1500, True), (60_000, True)):
        frame = fading.advance(passed)
        assert (frame.colors == (BLUE, BLUE)) == there
        assert fading.aim == Aim((BLUE, BLUE), None, 3)

    # The time is that of the last change. Plain white light has a temperature as well.
    fading.crossfade_ms = 500
    white = ColorTemperature(2700)
    fading.settings = replace(fading.settings, color1=white)
    fading.advance(100)
    assert fading.aim == Aim((temperature_to_rgb(white).color,) * 2, white, 0.5)


def test_a_change_that_is_a_cut_takes_no_time() -> None:
    for options in ({"crossfade_ms": 0}, {"crossfade_ms": 3000, "white_apart": True}):
        cut = strip(length=1, **options)
        cut.settings = replace(cut.settings, color1=BLUE)
        cut.advance(0)
        cut.advance(5000)

        cut.settings = replace(cut.settings, color1=ColorTemperature(2700))
        assert cut.advance(0).colors == cut.aim.colors
        assert cut.aim.seconds == 0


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
    ticking, advancing = strip("Runner Wave", clock=lambda: next(times)), strip("Runner Wave")

    assert [ticking.tick() for _ in range(3)] == [advancing.advance(ms) for ms in (0, 100, 250)]
    assert signature(Strip).parameters["clock"].default is time.monotonic


@pytest.mark.parametrize("elapsed", [-1, nan])
def test_time_never_runs_backwards(elapsed: float) -> None:
    with pytest.raises(ValueError, match="elapsed"):
        strip().advance(elapsed)


def test_the_master_speed_scales_time() -> None:
    normal, double = strip("Aurora (native)"), strip("Aurora (native)")
    double.master_speed = 2

    assert normal.advance(5000).colors == double.advance(2500).colors


def test_a_change_of_speed_never_jumps() -> None:
    aurora = strip("Aurora (native)")
    before = aurora.advance(12_345)

    aurora.master_speed = 2
    after = aurora.advance(0)

    assert after.colors == before.colors
    assert aurora.advance(100).colors != after.colors  # it goes on at once, without a crossfade


@pytest.mark.parametrize("speed", [0, 0.09, 5.1, nan])
def test_the_master_speed_has_limits(speed: float) -> None:
    with pytest.raises(ValueError, match=r"0\.1 to 5"):
        strip().master_speed = speed


# --- changes --------------------------------------------------------------------------------------


def test_an_effect_can_begin_again_with_its_settings() -> None:
    runner = strip("Runner Wave", crossfade_ms=0)
    runner.settings = replace(runner.settings, palette=PARTY)
    runner.advance(0)
    first, later = runner.advance(20_000).colors, runner.advance(8000).colors
    assert later != first

    runner.restart()

    assert runner.settings.palette == PARTY
    assert runner.advance(0).colors == later  # until the effect comes to a light
    assert runner.advance(20_000).colors == first


@pytest.mark.parametrize("name", CODES)
def test_an_effect_keeps_what_was_set(name: str) -> None:
    changed = strip("Runner Wave")
    changed.settings = settings = Settings(palette=PARTY, color1=RED)
    changed.motion = motion = Motion(9, softness=20)
    changed.select(name)

    assert changed.effect == CODES[name]
    assert (changed.settings, changed.motion) == (settings, motion)


def test_an_effect_starts_at_its_beginning() -> None:
    runner = strip("Aurora (native)", crossfade_ms=0)
    runner.advance(5000)
    runner.select(CODES["Runner Wave"])

    assert runner.advance(6000).colors == strip("Runner Wave").advance(6000).colors


@pytest.mark.parametrize("effect", ["Disco", "", "L-Rainbow", "FX_MODE_RAINBOW_CYCLE", "Swell"])
def test_an_effect_that_is_not_there_is_refused_and_changes_nothing(effect: str) -> None:
    # Also one that was there once. Only what a strip has saved may still have it.
    unchanged = strip("Runner Wave")
    before = unchanged.snapshot()

    with pytest.raises(ValueError, match=f"there is no effect {effect!r}"):
        unchanged.select(effect)
    assert unchanged.snapshot() == before


@pytest.mark.parametrize(
    ("name", "change"), [("Solid", {"color1": BLUE}), ("Runner Wave", {"palette": PARTY})]
)
def test_a_visible_change_fades_over(name: str, change: dict[str, Any]) -> None:
    fading = strip(name, length=3)
    fading.settings, fading.motion = replace(fading.settings, color1=RED), Motion(4)
    frames = [fading.advance(15_000)]
    fading.settings = replace(fading.settings, **change)
    frames += [fading.advance(25) for _ in range(40)]

    assert 0 < largest_step(frames) < 0.1


@pytest.mark.parametrize("name", MOVING)
def test_selecting_an_effect_never_flashes(name: str) -> None:
    changing = strip("Solid", length=5)
    changing.settings = replace(changing.settings, color1=BLUE)
    frames = [changing.advance(0)]
    changing.select(CODES[name])
    frames += [changing.advance(25) for _ in range(40)]
    changing.select("Solid")
    frames += [changing.advance(25) for _ in range(40)]

    assert largest_step(frames) < 0.12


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


def test_a_change_that_does_not_show_needs_no_crossfade() -> None:
    changed, other = strip("Runner Wave"), strip("Runner Wave")
    for running in (changed, other):
        running.advance(1000)
    changed.settings = replace(changed.settings, color2=BLUE)  # its palette is made of others

    # During a crossfade, it would be behind.
    assert changed.advance(300).colors == other.advance(300).colors


def test_solid_says_how_long_it_is_on_its_way() -> None:
    strip = Strip(["a"], crossfade_ms=300)
    strip.advance(0)
    assert not strip.fading

    strip.settings = Settings(color1=RGB(255, 0, 0))
    fading = []
    for _ in range(4):
        strip.advance(100)
        fading.append(strip.fading)
    assert fading == [True, True, False, False]

    strip.crossfade_ms = 0
    strip.settings = Settings(color1=RGB(0, 0, 255))
    assert not strip.fading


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


# --- plain white light ----------------------------------------------------------------------------


WARM, COLD = ColorTemperature(2700), ColorTemperature(6000)


def turn_white(changed: Strip, white: ColorTemperature) -> None:
    changed.settings = replace(changed.settings, color1=white)


def shown(white: ColorTemperature, length: int = 8) -> tuple[RGB, ...]:
    return (temperature_to_rgb(white).color,) * length


def test_a_strip_is_plain_white_with_solid_and_a_temperature() -> None:
    white = strip()
    frame = white.advance(0)
    assert (frame.white, frame.colors) == (WARM_WHITE, shown(WARM_WHITE))  # as every new strip

    white.settings = replace(white.settings, color1=ORANGE)
    assert white.advance(750).white is None

    turn_white(white, WARM)
    frame = white.advance(750)
    assert (frame.white, frame.colors) == (WARM, shown(WARM))


@pytest.mark.parametrize("name", MOVING)
def test_no_other_effect_is_plain_white(name: str) -> None:
    moving = strip(name)
    turn_white(moving, WARM)
    moving.advance(0)

    # It may show that very colour, but a light would have to go back and forth between its modes.
    assert {moving.advance(250).white for _ in range(8)} == {None}


@pytest.mark.parametrize("name", ["Solid", "Runner Wave"])
def test_lights_with_a_mode_for_white_change_to_it_and_back_at_once(name: str) -> None:
    cut = strip(name, crossfade_ms=5000, white_apart=True)
    cut.settings = replace(cut.settings, color1=ORANGE)
    cut.advance(0)

    # There is no fade between a state of colour and one of colour temperature (S4).
    cut.select(CODES["Solid"])
    turn_white(cut, COLD)
    frame = cut.advance(100)
    assert (frame.white, frame.colors) == (COLD, shown(COLD))

    cut.select(CODES[name])
    cut.settings = replace(cut.settings, color1=BLUE)
    twin = strip(name)
    twin.settings = cut.settings
    # Runner Wave comes to the lights one by one. Those that wait for it stay as they are.
    seconds = 9 if cut.native else 0
    assert cut.advance(100).white is None
    frame = cut.advance(1000 * seconds)
    assert (frame.white, frame.colors) == (None, twin.advance(100 + 1000 * seconds).colors)

    # All other changes still fade.
    cut.settings = replace(cut.settings, color1=RGB(255, 0, 0), palette=2)
    assert largest_step([frame, *(cut.advance(100) for _ in range(50))]) < 0.1


def test_white_comes_at_once_whatever_was_set_on_the_way_to_it() -> None:
    cut = strip("Runner Wave", white_apart=True)
    turn_white(cut, WARM)  # Runner Wave does not show it
    cut.advance(0)

    cut.select(CODES["Solid"])
    turn_white(cut, COLD)
    assert cut.advance(100).white == COLD

    # And white stays white, although there was an effect in between that nobody has seen.
    cut.select(CODES["Runner Wave"])
    cut.select(CODES["Solid"])
    turn_white(cut, WARM)
    whites = [cut.advance(100).white for _ in range(8)]
    assert None not in whites
    assert whites[0] not in (COLD, WARM)
    assert whites[-1] == WARM


def test_a_change_of_mode_also_ends_a_fade_that_is_under_way() -> None:
    cut = strip(crossfade_ms=5000, white_apart=True)
    cut.settings = replace(cut.settings, color1=ORANGE)
    cut.advance(0)
    cut.settings = replace(cut.settings, color1=shown(WARM)[0])
    assert {*cut.advance(100).colors}.isdisjoint({ORANGE, shown(WARM)[0]})

    turn_white(cut, WARM)  # which looks like the colour that it was fading to

    frame = cut.advance(100)
    assert (frame.white, frame.colors) == (WARM, shown(WARM))


def test_a_fade_from_a_colour_to_white_ends_in_white() -> None:
    fading = strip()  # of lights that have no other mode for it
    fading.settings = replace(fading.settings, color1=ORANGE)
    fading.advance(0)
    turn_white(fading, COLD)

    frames = [fading.advance(150) for _ in range(6)]

    assert [frame.white for frame in frames] == [None] * 4 + [COLD] * 2
    assert largest_step(frames) < 0.1
    assert len(frames[4].changed) == 8
    assert not frames[5].changed


def test_a_fade_from_white_to_a_colour_leaves_white_at_once() -> None:
    fading = strip()
    turn_white(fading, WARM)
    fading.advance(0)
    fading.settings = replace(fading.settings, color1=BLUE)

    frames = [fading.advance(150) for _ in range(5)]

    assert [frame.white for frame in frames] == [None] * 5
    assert frames[-1].colors == (BLUE,) * 8


def test_a_fade_from_white_to_white_stays_white() -> None:
    fading = strip()
    turn_white(fading, WARM)
    fading.advance(0)
    turn_white(fading, COLD)

    frames = [fading.advance(150) for _ in range(5)]

    whites = [frame.white for frame in frames]
    assert whites[-1] == COLD
    mireds = [white.mired for white in whites if white is not None]
    assert len(mireds) == 5
    # In equal steps on the scale on which equal steps look equal.
    whole = WARM.mired - COLD.mired
    assert [WARM.mired - mired for mired in mireds] == pytest.approx(
        [whole * step / 5 for step in range(1, 6)], abs=1
    )
    assert [frame.colors for frame in frames] == [shown(white) for white in whites if white]


def test_a_slow_fade_between_whites_skips_what_nobody_can_see() -> None:
    fading = strip(crossfade_ms=600_000)
    turn_white(fading, WARM)
    fading.advance(0)
    turn_white(fading, ColorTemperature(3000))  # 37 mireds away

    frames = [fading.advance(100) for _ in range(6000)]

    assert 37 <= sum(bool(frame.changed) for frame in frames) <= 39
    assert frames[-1].white == ColorTemperature(3000)
    # Steps that are too small to see add up. They are not made up for at the end.
    half = frames[3000].white
    assert half is not None
    assert half.mired == pytest.approx((WARM.mired + 1e6 / 3000) / 2, abs=1)


@pytest.mark.parametrize("kelvin", [2701, 2702, 2720])
def test_the_chosen_temperature_arrives_however_close_it_was(kelvin: int) -> None:
    fading = strip()
    turn_white(fading, WARM)
    fading.advance(0)

    turn_white(fading, ColorTemperature(kelvin))
    frames = [frame for _ in range(8) if (frame := fading.advance(100)).changed]

    assert frames[-1].white == ColorTemperature(kelvin)


def test_a_white_and_a_colour_that_look_the_same_are_not_the_same() -> None:
    white = strip()
    turn_white(white, WARM)
    white.advance(0)

    white.settings = replace(white.settings, color1=shown(WARM)[0])
    frame = white.advance(100)

    assert (frame.white, frame.colors) == (None, shown(WARM))
    assert len(frame.changed) == 8


def test_a_white_first_colour_waits_for_solid() -> None:
    white = strip("Runner Wave")
    turn_white(white, WARM)
    assert white.advance(0).white is None

    white.select(CODES["Solid"])
    white.advance(0)

    assert white.advance(750).white == WARM


def test_a_plain_white_target_that_did_not_arrive_is_sent_again() -> None:
    white = strip()
    turn_white(white, WARM)
    white.advance(0)
    assert not white.advance(100).changed

    white.resend("light.3")

    frame = white.advance(100)
    assert [target.fixture for target in frame.changed] == ["light.3"]
    assert frame.white == WARM


def test_plain_white_goes_on_after_a_restart() -> None:
    old = strip()
    turn_white(old, WARM)
    old.advance(0)
    state = json.loads(json.dumps(old.snapshot()))

    new = Strip(old.fixtures)
    new.restore(state)

    assert state["color1"] == {"kelvin": 2700}
    assert new.settings == old.settings
    assert new.advance(0).white == WARM


# --- saved state ----------------------------------------------------------------------------------


@pytest.mark.parametrize("name", CODES)
def test_the_saved_state_is_plain_json(name: str) -> None:
    state = strip(name).snapshot()

    assert json.loads(json.dumps(state, allow_nan=False)) == state
    assert state["effect"] == CODES[name]
    assert (state["palette"], state["color1"]) == (0, {"kelvin": 2000})
    names = "effect palette color1 color2 color3 native playlist master_speed seed"
    moves = "seconds_per_spot direction intensity softness depth width"
    assert state.keys() == {*names.split(), *moves.split()}


LEVEL = st.integers(0, 255)
COLOR = st.builds(RGB, LEVEL, LEVEL, LEVEL)
SETTINGS = st.builds(
    Settings,
    palette=st.integers(0, 73),
    color1=COLOR | st.builds(ColorTemperature, st.integers(1000, 15000)),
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
    restored = strip("Solid")
    restored.restore({"effect": "FAUXLED_RUNNER_WAVE", "palette": 9, "from_the_future": 1})

    assert restored.effect == "FAUXLED_RUNNER_WAVE"
    assert (restored.settings, restored.motion) == (Settings(palette=9), Motion())
    assert restored.master_speed == 1


@pytest.mark.parametrize(
    "state",
    [
        {"effect": "disco"},
        {"effect": None},
        {"effect": ["FX_MODE_STATIC"]},
        {"palette": 74},
        {"color1": [1, 2]},
        {"color1": "red"},
        {"color1": 5},
        {"color1": {"kelvin": 0}},
        {"color1": {"kelvin": "warm"}},
        {"color1": {}},
        {"color2": {"kelvin": 2700}},
        {"master_speed": 9},
        {"master_speed": "fast"},
        {"seed": 1.5},
    ],
)
def test_a_damaged_state_is_refused_and_changes_nothing(state: dict[str, Any]) -> None:
    unchanged = strip("Runner Wave", seed=3)
    before = unchanged.snapshot()

    with pytest.raises(ValueError, match=next(iter(state))):
        unchanged.restore({"effect": "FAUXLED_AURORA", "palette": 4} | state)
    assert unchanged.snapshot() == before


# --- effects that are gone (ADR 0024) -------------------------------------------------------------

# What FauxLed 0.6.0 saved for a strip of two lights on which an effect with particles was on.
SAVED: dict[str, Any] = {
    **{"effect": "FX_MODE_PSPINBALL", "speed": 200, "intensity": 220},
    **{"custom1": 128, "custom2": 0, "custom3": 8, "check1": True, "check2": False},
    **{"check3": False, "palette": 11, "color1": [1, 2, 3], "color2": [4, 5, 6]},
    **{"color3": [7, 8, 9], "seconds_per_spot": 2, "direction": "backward", "softness": 30},
    **{"depth": 40, "width": 5, "native": None, "master_speed": 2, "seed": 7},
    **{"effect_ms": 1308.6, "strip_ms": 600.0, "changed_ms": 0.0},
    **{"before": [[0, 0, 0], [0, 0, 0]], "memory": [52, [[0.2, 1.26, 0.2, 1050, 0.28, 0]]]},
    "playlist": None,
}


@pytest.mark.parametrize(
    "effect",
    ["FX_MODE_PSPINBALL", "FX_MODE_RAINBOW_CYCLE", "L-Rainbow", "l-fire 2012", "FAUXLED_SWELL"],
)
def test_solid_takes_the_place_of_a_saved_effect_that_is_gone(effect: str) -> None:
    # The phase is that of a native effect. Solid has none.
    native = {"phase": 0.5, "shortest": 1.0} if effect == "FAUXLED_SWELL" else None
    restored = Strip(["light.a", "light.b"])

    restored.restore({**SAVED, "effect": effect, "native": native})

    assert (restored.effect, restored.native) == ("FX_MODE_STATIC", False)
    # Everything else is as it was, also for the next effect that somebody chooses.
    colors = [RGB(1, 2, 3), RGB(4, 5, 6), RGB(7, 8, 9)]
    assert restored.settings == Settings(11, *colors)
    assert restored.motion == Motion(2, "backward", softness=30, depth=40, width=5)
    assert restored.master_speed == 2
    assert restored.snapshot()["seed"] == 7
    assert restored.advance(0).colors == (RGB(1, 2, 3),) * 2
    # And that is what it saves from now on.
    again = Strip(["light.a", "light.b"])
    again.restore(json.loads(json.dumps(restored.snapshot())))
    assert again.snapshot() == restored.snapshot()


def test_a_saved_playlist_goes_on_with_solid_for_what_is_gone() -> None:
    entries = [
        {"effect": "FX_MODE_RAINBOW_CYCLE", "ms": 5000, "speed": 9, "color1": [255, 0, 0]},
        {"effect": "FAUXLED_SWELL", "ms": 6000, "depth": 20, "color1": [0, 0, 255]},
        {"effect": "FAUXLED_RUNNER_WAVE", "ms": 7000, "direction": "backward"},
    ]
    playlist = {"entries": entries, "repeat": 3, "crossfade_ms": 0, "entry": 1, "entry_ms": 1000.0}
    restored = Strip(["light.a", "light.b"])

    restored.restore({**SAVED, "effect": "FAUXLED_SWELL", "playlist": playlist})

    assert restored.effect == "FX_MODE_STATIC"
    # The second entry has five seconds left, and then comes the third one, as it always did.
    restored.advance(4900)
    assert restored.effect == "FX_MODE_STATIC"
    restored.advance(200)
    assert (restored.effect, restored.motion.direction) == ("FAUXLED_RUNNER_WAVE", "backward")
    # In the next round, the entries that had other effects are in the colours that were set there.
    restored.advance(7000)
    assert restored.advance(100).colors == (RED,) * 2
    restored.advance(5000)
    assert restored.advance(100).colors == (BLUE,) * 2
