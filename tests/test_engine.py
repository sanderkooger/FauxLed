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

from fauxled.color import (
    BLACK,
    RGB,
    WHITE,
    ColorTemperature,
    rgb_to_hsv,
    rgb_to_oklab,
    temperature_to_rgb,
)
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


def test_an_effect_can_begin_again_with_its_settings() -> None:
    wipe = strip("Wipe", crossfade_ms=0)
    wipe.settings = replace(wipe.settings, speed=200)
    first = wipe.advance(0).colors
    assert wipe.advance(500).colors != first

    wipe.restart()

    assert wipe.settings.speed == 200
    assert wipe.advance(0).colors == first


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


# --- what the strip showed before the last change -------------------------------------------------


def changing(minutes: int = 10, *, start: RGB = RED, end: RGB = BLUE, length: int = 2) -> Strip:
    """Return a strip that has just begun to change its colour slowly."""
    slow = strip("Solid", length=length, crossfade_ms=0)
    slow.settings = replace(slow.settings, color1=start)
    slow.advance(60_000)
    slow.select(CODES["Slow Transition"])
    slow.settings = replace(slow.settings, color1=end, speed=minutes)
    return slow


def test_a_slow_transition_starts_from_what_the_strip_showed() -> None:
    slow = changing(10)

    assert slow.advance(0).colors == (RED,) * 2
    assert slow.advance(599_000).colors != (BLUE,) * 2
    assert slow.advance(1000).colors == (BLUE,) * 2


def test_another_colour_starts_a_slow_transition_anew_without_a_jump() -> None:
    slow = changing(10)
    halfway = slow.advance(300_000).colors
    slow.settings = replace(slow.settings, color1=GREEN)

    assert halfway not in ((RED,) * 2, (BLUE,) * 2)
    assert slow.advance(0).colors == halfway
    assert slow.advance(599_000).colors != (GREEN,) * 2
    assert slow.advance(1000).colors == (GREEN,) * 2


def test_a_slow_transition_starts_from_the_middle_of_a_crossfade_if_that_is_shown() -> None:
    fading = strip("Solid", length=1, crossfade_ms=1000)
    fading.settings = replace(fading.settings, color1=RED)
    fading.advance(1000)
    fading.settings = replace(fading.settings, color1=BLUE)
    between = fading.advance(500).colors

    fading.crossfade_ms = 0
    fading.select(CODES["Slow Transition"])
    fading.settings = replace(fading.settings, speed=10)

    assert between not in ((RED,), (BLUE,))
    assert fading.advance(0).colors == between
    assert fading.advance(300_000).colors not in (between, (BLUE,))
    assert fading.advance(300_000).colors == (BLUE,)


def test_the_same_settings_again_do_not_start_a_slow_transition_anew() -> None:
    slow = changing(10)
    slow.advance(300_000)
    slow.settings = replace(slow.settings)

    assert slow.advance(300_000).colors == (BLUE,) * 2


def test_a_strip_that_has_not_shown_anything_comes_up_from_dark() -> None:
    fresh = strip("Slow Transition", length=1)
    fresh.settings = replace(fresh.settings, color1=WHITE, speed=1)

    assert fresh.advance(0).colors == (BLACK,)
    assert BLACK < fresh.advance(30_000).colors[0] < WHITE
    assert fresh.advance(30_000).colors == (WHITE,)


def test_a_slow_transition_goes_on_after_a_restart() -> None:
    old = changing(10)
    old.advance(200_000)
    new = Strip(old.fixtures)
    new.restore(json.loads(json.dumps(old.snapshot())))

    assert new.advance(100_000).colors == old.advance(100_000).colors
    assert new.advance(300_000).colors == (BLUE,) * 2


def test_a_restored_strip_that_is_changed_before_its_first_frame_starts_from_its_old_look() -> None:
    old = changing(10)
    old.advance(600_000)
    new = Strip(old.fixtures, crossfade_ms=0)
    new.restore(old.snapshot())
    new.settings = replace(new.settings, color1=GREEN)

    assert new.advance(0).colors == (BLUE,) * 2


def test_a_light_that_was_added_since_the_state_was_saved_comes_up_from_dark() -> None:
    state = changing(10, length=2).snapshot()
    longer, shorter = Strip("abc"), Strip("a")
    longer.restore(state)
    shorter.restore(state)

    assert longer.advance(0).colors == (RED, RED, BLACK)
    assert shorter.advance(0).colors == (RED,)


# --- particles, which an effect remembers from step to step ---------------------------------------

PARTICLES = sorted(name for name, code in CODES.items() if EFFECTS[code].step)


def places(playing: Strip) -> list[float]:
    """Return where the particles are."""
    memory = playing.snapshot()["memory"]
    assert memory is not None
    return [particle[0] for particle in memory[1]]


def busy(name: str, **options: Any) -> Strip:
    """Return a strip on which an effect has had some time, and has particles right now."""
    playing = strip(name, **options)
    playing.advance(4000)
    while not places(playing):
        playing.advance(100)
    return playing


def test_only_an_effect_with_a_step_has_a_memory() -> None:
    assert all(strip(name).snapshot()["memory"] is None for name in ("Solid", "Fire 2012"))
    assert {name for name in CODES if name.startswith("PS ")} == set(PARTICLES)


def test_a_strip_shows_the_particles_where_they_are() -> None:
    playing, seen = strip("PS Hourglass"), set()
    for _ in range(200):
        first = playing.advance(250).colors[0]
        memory = playing.snapshot()["memory"]
        if not any(v for _, v, *_ in memory[1]):  # all grains lie still, either below or above
            assert (first != BLACK) == (0 in places(playing))
            seen.add(first != BLACK)

    assert seen == {True, False}


@pytest.mark.parametrize("name", PARTICLES)
def test_no_change_of_speed_moves_a_particle(name: str) -> None:
    playing = busy(name)
    before = playing.advance(0).colors
    memory = playing.snapshot()["memory"]

    playing.master_speed = 5
    assert playing.advance(0).colors == before
    playing.settings = replace(playing.settings, speed=255 - playing.settings.speed)

    assert playing.snapshot()["memory"] == memory


@pytest.mark.parametrize(
    ("name", "change"),
    [
        ("PS Pinball", {"custom3": 31}),
        ("PS DripDrop", {"custom3": 0}),
        ("PS Starburst", {"check1": True}),
        ("PS Spray 1D", {"custom3": 31}),
    ],
)
def test_another_gravity_pulls_at_the_particles_that_there_are(
    name: str, change: dict[str, int]
) -> None:
    changed, other = strip(name), strip(name)
    for playing in (changed, other):
        playing.settings = replace(playing.settings, intensity=255)  # so that there are always some
        playing.advance(3000)
    changed.settings = replace(changed.settings, **change)

    assert changed.advance(0).colors == other.advance(0).colors  # so it needs no crossfade
    assert places(changed) == places(other)
    changed.advance(150)
    other.advance(150)
    assert places(changed) != places(other)


def test_an_effect_that_begins_again_has_forgotten_its_particles() -> None:
    playing = strip("PS Pinball")
    first = [playing.advance(100).colors for _ in range(50)]

    playing.restart()
    assert places(playing) == []
    again = [playing.advance(100).colors for _ in range(50)]
    assert again[20:] == first[20:]  # when the crossfade is over

    playing.select(CODES["PS Chase"])
    assert places(playing) == []


@pytest.mark.parametrize("name", PARTICLES)
def test_the_particles_of_a_restored_strip_go_on_from_where_they_were(name: str) -> None:
    old = busy(name, seed=7)
    new = Strip(old.fixtures)
    new.restore(json.loads(json.dumps(old.snapshot())))

    assert places(new) == places(old)
    assert [new.advance(130).colors for _ in range(40)] == [
        old.advance(130).colors for _ in range(40)
    ]


@pytest.mark.parametrize("name", PARTICLES)
@pytest.mark.parametrize("length", [1, 3, 30])
def test_the_particles_find_their_way_on_a_strip_of_another_length(name: str, length: int) -> None:
    new = Strip([str(i) for i in range(length)])
    new.restore(busy(name).snapshot())

    assert len(new.advance(0).colors) == length
    assert len({new.advance(500).colors for _ in range(40)}) > 1 or length == 1


# --- plain white light ----------------------------------------------------------------------------


WARM, COLD = ColorTemperature(2700), ColorTemperature(6000)


def turn_white(changed: Strip, white: ColorTemperature) -> None:
    changed.settings = replace(changed.settings, color1=white)


def shown(white: ColorTemperature, length: int = 8) -> tuple[RGB, ...]:
    return (temperature_to_rgb(white).color,) * length


def test_a_strip_is_plain_white_with_solid_and_a_temperature() -> None:
    white = strip()
    assert white.advance(0).white is None  # orange

    turn_white(white, WARM)
    frame = white.advance(750)

    assert (frame.white, frame.colors) == (WARM, shown(WARM))


@pytest.mark.parametrize("name", sorted(CODES.keys() - {"Solid"}))
def test_no_other_effect_is_plain_white(name: str) -> None:
    moving = strip(name)
    turn_white(moving, WARM)
    moving.advance(0)

    # It may show that very colour, but a light would have to go back and forth between its modes.
    assert {moving.advance(250).white for _ in range(8)} == {None}


@pytest.mark.parametrize("name", ["Solid", "Rainbow"])
def test_lights_with_a_mode_for_white_change_to_it_and_back_at_once(name: str) -> None:
    cut = strip(name, crossfade_ms=5000, white_apart=True)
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
    frame = cut.advance(100)
    assert (frame.white, frame.colors) == (None, twin.advance(100).colors)

    # All other changes still fade.
    cut.settings = replace(cut.settings, color1=RGB(255, 0, 0), palette=2)
    assert largest_step([frame, *(cut.advance(100) for _ in range(50))]) < 0.1


def test_white_comes_at_once_whatever_was_set_on_the_way_to_it() -> None:
    cut = strip("Rainbow", white_apart=True)
    turn_white(cut, WARM)  # Rainbow does not show it
    cut.advance(0)

    cut.select(CODES["Solid"])
    turn_white(cut, COLD)
    assert cut.advance(100).white == COLD

    # And white stays white, although there was an effect in between that nobody has seen.
    cut.select(CODES["Rainbow"])
    cut.select(CODES["Solid"])
    turn_white(cut, WARM)
    whites = [cut.advance(100).white for _ in range(8)]
    assert None not in whites
    assert whites[0] not in (COLD, WARM)
    assert whites[-1] == WARM


def test_a_change_of_mode_also_ends_a_fade_that_is_under_way() -> None:
    cut = strip(crossfade_ms=5000, white_apart=True)
    cut.advance(0)
    cut.settings = replace(cut.settings, color1=shown(WARM)[0])
    cut.advance(100)

    turn_white(cut, WARM)  # which looks like the colour that it was fading to

    frame = cut.advance(100)
    assert (frame.white, frame.colors) == (WARM, shown(WARM))


def test_a_fade_from_a_colour_to_white_ends_in_white() -> None:
    fading = strip()  # of lights that have no other mode for it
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
    white = strip("Breathe")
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


@pytest.mark.parametrize("name", PARTICLES)
def test_the_particles_are_saved_as_plain_json(name: str) -> None:
    state = busy(name).snapshot()

    assert json.loads(json.dumps(state, allow_nan=False)) == state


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
        {"color1": {"kelvin": 0}},
        {"color1": {"kelvin": "warm"}},
        {"color1": {}},
        {"color2": {"kelvin": 2700}},
        {"master_speed": 9},
        {"master_speed": "fast"},
        {"effect_ms": -1},
        {"strip_ms": None},
        {"before": "red"},
        {"before": [[1, 2]]},
        {"before": [[1, 2, 300]]},
        {"changed_ms": -1},
        {"changed_ms": 1},  # later than the strip time, which is 0 here
        {"seed": 1.5},
        {"memory": "red"},
        {"memory": [1]},
        {"memory": [-1, []]},
        {"memory": [0.5, []]},
        {"memory": [0, [[1, 2, 3]]]},
        {"memory": [0, [[0, 0, 0, 0, 0, "red"]]]},
        {"memory": [0, [[0, 0, 0, 0, 0, 1.5]]]},
        {"memory": [0, [[nan, 0, 0, 0, 0, 0]]]},
        {"memory": [0, [[1e300, 0, 0, 0, 0, 0]]]},
    ],
)
def test_a_damaged_state_is_refused_and_changes_nothing(state: dict[str, Any]) -> None:
    unchanged = strip("Rainbow", seed=3)
    before = unchanged.snapshot()

    with pytest.raises(ValueError, match=next(iter(state))):
        unchanged.restore({"effect": "FX_MODE_BLINK", "palette": 4} | state)
    assert unchanged.snapshot() == before
