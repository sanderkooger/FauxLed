"""A strip with native effects: time, changes to and from Solid, playlists and what it saves."""

import json
from dataclasses import replace
from typing import Any

import pytest
from backends import House, over

from fauxled.color import RGB, ColorTemperature
from fauxled.driver import Command
from fauxled.effect import Settings
from fauxled.engine import Strip
from fauxled.native import Motion
from fauxled.natives import NATIVES
from fauxled.palette import Meta
from fauxled.playlist import Entry, Playlist

RED, YELLOW, GREEN = RGB(255, 0, 0), RGB(255, 255, 0), RGB(0, 255, 0)
BLUE, WARM_WHITE = RGB(0, 0, 255), RGB(255, 139, 22)  # which is what a new strip shows
SOLID, RUNNER_WAVE, AURORA = "FX_MODE_STATIC", "FAUXLED_RUNNER_WAVE", "FAUXLED_AURORA"


def strip(effect: str = RUNNER_WAVE, *, length: int = 5, **options: Any) -> Strip:
    made = Strip([f"light.{i}" for i in range(length)], **options)
    made.select(effect)
    return made


def play(on: Strip, seconds: float) -> House:
    """Let a strip run on lamps that answer at once."""
    show = over(on)
    show.run(seconds)
    return show


def now(show: House) -> list[Command | None]:
    """Return what every lamp is told right now."""
    return [cue and cue.command for cue in show.engine.drive().cues]


def transitions(show: House) -> list[float | None]:
    return [command and command.transition for command in now(show)]


# --- what is on -----------------------------------------------------------------------------------


def test_native_effects_are_chosen_like_solid() -> None:
    on = strip(SOLID)
    assert not on.native

    on.select(RUNNER_WAVE)

    assert (on.effect, on.native, on.motion) == (RUNNER_WAVE, True, Motion(1, "forward"))
    on.select("Solid")
    assert (on.effect, on.native) == (SOLID, False)
    on.select("aurora 2 (NATIVE)")
    assert (on.effect, on.native) == ("FAUXLED_AURORA_2", True)


def test_only_a_native_effect_can_be_asked_for_commands() -> None:
    with pytest.raises(ValueError, match="Solid is made of frames"):
        strip(SOLID).plan([None] * 5)


def test_frames_show_what_the_lamps_do() -> None:
    # The previews are drawn like this.
    slow, fast = strip(), strip()

    for step in range(12):
        there = slow.advance(1000 if step else 0)
        for _ in range(8):
            here = fast.advance(125 if step else 0)
        assert here.colors == there.colors
    assert there.colors == (BLUE, RGB(0, 255, 255), GREEN, YELLOW, RED)


# --- time -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("slower", ["pace", "speed"])
def test_another_pace_moves_nothing_from_its_place(slower: str) -> None:
    on = strip(AURORA)
    show = play(on, 9.5)
    before, phase = on.advance(0).colors, on.snapshot()["native"]["phase"]

    if slower == "pace":
        on.motion = replace(on.motion, seconds_per_spot=2)
    else:
        on.master_speed = 0.5

    assert on.advance(0).colors == before
    plan = show.engine.drive()
    assert (plan.course.tick, plan.wake) == (2, pytest.approx(1))  # half of the tick is left
    assert plan.cues == (None,) * 5
    on.let_pass(2000)
    assert on.snapshot()["native"]["phase"] == pytest.approx(phase + 1)


def test_solid_does_not_notice_the_controls_of_the_native_effects() -> None:
    solid = strip(SOLID)
    solid.advance(0)

    solid.motion = Motion(2, "backward", 100)

    assert solid.motion == Motion(2, "backward", 100)
    assert not solid.advance(0).changed


def test_an_effect_begins_at_its_beginning_and_can_begin_again() -> None:
    on = strip()
    show = play(on, 9)
    assert len([command for command in now(show) if command]) == 5

    on.restart()

    assert on.snapshot()["native"]["phase"] == 0
    # The lamps come in one by one again. All others stay as they are until then.
    first, *others = now(show)
    assert first == Command(RED, 1.0, 1.0, anew=True)
    assert others == [None] * 4


# --- changes --------------------------------------------------------------------------------------


def test_a_native_effect_comes_to_the_lights_of_solid_one_by_one() -> None:
    on = strip(SOLID)
    assert on.advance(0).colors == (WARM_WHITE,) * 5
    on.select(RUNNER_WAVE)

    show = over(on)
    show.run(3.5)

    assert [len(driver.log) for driver in show.drivers] == [4, 3, 2, 1, 0]
    # A picture shows the same: the last light is as it was, and the one before it is on its way.
    *_, fourth, last = on.advance(0).colors
    assert last == WARM_WHITE
    assert fourth not in (WARM_WHITE, RED)


def test_the_lights_fade_over_from_a_native_effect_to_solid() -> None:
    on = strip(crossfade_ms=1000)
    play(on, 10)
    before = on.advance(0).colors

    on.select(SOLID)

    half = on.advance(500)
    # Nobody knows how far a light has come, so all of them are told where to go.
    assert all(target.changed for target in half.targets)
    assert {*half.colors}.isdisjoint({WARM_WHITE, *before})
    assert {*on.advance(500).colors} == {WARM_WHITE}


def test_frames_go_on_from_what_the_lights_show_by_now() -> None:
    on, other = strip(SOLID, crossfade_ms=1000), strip()
    on.advance(0)
    on.select(RUNNER_WAVE)
    for running in (on, other):
        play(running, 100.5)  # and nobody has drawn a frame for all this time

    on.select(SOLID)

    pairs = zip(on.advance(0.1).colors, other.advance(0).colors, strict=True)
    assert all(abs(a - b) <= 3 for one, other in pairs for a, b in zip(one, other, strict=True))


def test_the_first_frame_after_a_native_effect_is_news_for_every_light() -> None:
    on = strip(SOLID, crossfade_ms=0)
    on.advance(0)
    on.select(RUNNER_WAVE)
    play(on, 10)

    on.select(SOLID)

    targets = on.advance(0).targets
    assert {target.color for target in targets} == {WARM_WHITE}  # as in the last frame, but the
    assert all(target.changed for target in targets)  # lights have been elsewhere since


def test_a_strip_that_has_shown_nothing_yet_does_not_fade_over() -> None:
    on = strip()
    on.select(SOLID)

    assert {*on.advance(0).colors} == {WARM_WHITE}


@pytest.mark.parametrize(
    ("crossfade", "apart", "jumps"), [(0, False, True), (750, True, True), (750, False, False)]
)
def test_a_light_jumps_to_the_effect_if_it_must_or_cannot_fade(
    crossfade: float, apart: bool, jumps: bool
) -> None:
    on = strip(SOLID, crossfade_ms=crossfade, white_apart=apart)
    on.settings = replace(on.settings, color1=ColorTemperature(3000))
    assert on.advance(0).white is not None
    on.select(RUNNER_WAVE)
    show = over(on)
    for driver in show.drivers:
        driver.known = True  # it shows the white of Solid

    show.run(8)

    for driver in show.drivers:
        times = [command.transition for _, command in driver.log]
        assert times == [0.0 if jumps else 1.0, *[1.0] * (len(times) - 1)]
    # And back to white at once, or over a fade.
    on.select(SOLID)
    assert (on.advance(100).white is not None) == jumps


def test_another_colour_shows_with_the_next_tick() -> None:
    on = strip(AURORA)
    on.settings = Settings(palette=Meta.COLOR_1, color1=RED)
    show = play(on, 9.5)

    on.settings = replace(on.settings, color1=BLUE)

    assert now(show) == [None] * 5
    show.run(0.5)
    assert [command and command.color for command in now(show)] == [BLUE] * 5
    assert [command and command.transition for command in now(show)] == [None] * 5  # only once


def resting(color: RGB) -> House:
    """Return a strip whose lights are at rest, because its palette has one colour."""
    on = strip()
    on.settings, on.motion = Settings(palette=Meta.COLOR_1, color1=color), Motion(60)
    on.fill()
    show = play(on, 100)
    assert [len(driver.log) for driver in show.drivers] == [1] * 5
    return show


@pytest.mark.parametrize(("asked", "takes"), [(0, 0.3), (300, 0.3), (5000, 5), (15_000, 10)])
def test_lights_in_a_long_tick_take_as_long_for_a_change_as_they_were_asked_to(
    asked: float, takes: float
) -> None:
    show = resting(RED)

    show.strip.crossfade_ms = asked
    show.strip.settings = replace(show.strip.settings, color1=BLUE)

    # As far as they can fade: nobody has measured what is longer or shorter.
    assert transitions(show) == [takes] * 5
    show.run(30)
    assert {driver.log[-1].command.color for driver in show.drivers} == {BLUE}


def test_lights_fade_from_one_entry_of_a_playlist_to_the_next() -> None:
    look = {"palette": Meta.COLOR_1, "seconds_per_spot": 60}
    entries = tuple(Entry(RUNNER_WAVE, 30_000, {**look, "color1": color}) for color in (RED, BLUE))
    on = strip(SOLID)
    on.advance(0)
    on.play(Playlist(entries, crossfade_ms=8000))
    on.fill()
    show = play(on, 29.9)

    show.run(0.1)

    assert now(show) == [Command(BLUE, None, 8.0)] * 5


def test_all_lights_can_be_told_another_brightness() -> None:
    fast, slow = strip(), strip()
    slow.motion = Motion(30)
    slow.fill()
    shows = [play(fast, 8.5), play(slow, 38)]
    for show in shows:
        show.level = lambda _: 0.5

        show.strip.aim_again(1)

    assert now(shows[0]) == [None] * 5  # the next tick is soon enough
    shows[0].run(1.4)
    assert [driver.log[-1].command.level for driver in shows[0].drivers] == [128 / 255] * 5
    levels = [cue and cue.command for cue in shows[1].engine.drive(shows[1].level).cues]
    assert [command and command.level for command in levels] == [128 / 255] * 5

    solid = strip(SOLID)
    solid.aim_again(1)  # frames have it anyway
    assert not solid.native


def test_no_change_and_no_slow_light_has_a_say_in_the_pace() -> None:
    on = strip(AURORA)
    on.motion = Motion(0.5)
    show = over(on, busy=1.4)

    show.run(20)
    on.settings = replace(on.settings, palette=Meta.COLORS_ONLY)
    show.run(20)

    assert show.planner.course.tick == 0.5
    assert not any(cue.late for _, _, cue in show.cues)


# --- playlists ------------------------------------------------------------------------------------


def test_a_playlist_has_solid_and_native_effects() -> None:
    entries = (
        Entry(RUNNER_WAVE, 5000, {"seconds_per_spot": 2, "direction": "backward", "intensity": 90}),
        Entry(SOLID, 3000),
        Entry(AURORA, 6000, {"color1": RED}),
    )
    on = strip(SOLID)
    on.advance(0)

    on.play(Playlist(entries))

    assert on.motion == Motion(2, "backward", 90)
    show = play(on, 4.5)
    # The next entry comes before the next tick does.
    assert show.engine.drive().wake == pytest.approx(0.5)
    on.let_pass(500)
    assert (on.effect, on.native) == (SOLID, False)
    on.advance(3500)
    assert (on.effect, on.motion, on.settings.color1) == (AURORA, Motion(), RED)
    assert on.snapshot()["native"]["phase"] == pytest.approx(0.5)


def test_an_entry_has_all_controls() -> None:
    entry = Entry(RUNNER_WAVE, 5000, {"direction": "edges_in", "palette": 6})

    assert entry.motion == Motion(1, "edges_in")
    assert entry.settings == Settings(palette=6)
    saved = Playlist((entry,)).saved
    assert saved["entries"] == [
        {"effect": RUNNER_WAVE, "ms": 5000, "direction": "edges_in", "palette": 6}
    ]
    assert Playlist.load(saved).entries == (entry,)
    controls = {"softness": 50, "depth": 60, "width": 3, "intensity": 255, "color2": BLUE}
    aurora = Entry(AURORA, 5000, controls)
    assert aurora.motion == Motion(softness=50, depth=60, width=3, intensity=255)
    assert aurora.settings == Settings(color2=BLUE)
    with pytest.raises(ValueError, match="direction"):
        Entry(RUNNER_WAVE, 5000, {"direction": "up"})


# --- saved state ----------------------------------------------------------------------------------


@pytest.mark.parametrize("effect", NATIVES)
def test_a_restored_strip_goes_on_where_it_was(effect: str) -> None:
    on = strip(effect, seed=5)
    motion = Motion(1.5, "back_and_forth", 77, softness=60, depth=40, width=3)
    on.motion = motion
    on.settings = replace(on.settings, palette=Meta.RANDOM_CYCLE)
    on.master_speed = 2
    over(on, busy=1.9).run(47.3)
    state = json.loads(json.dumps(on.snapshot()))
    assert state["native"] == {"phase": pytest.approx(47.3 / 0.8, abs=0.01)}

    restored = strip(SOLID, crossfade_ms=0)
    restored.restore(state)

    assert restored.snapshot() == state
    assert restored.motion == motion
    for _ in range(20):
        assert restored.advance(700).colors == on.advance(700).colors
    # All lamps go on at once, because the effect has come to all of them before.
    assert len([command for command in now(over(restored)) if command]) == 5


def test_a_state_from_before_there_were_native_effects_is_fine() -> None:
    state = strip(SOLID).snapshot()
    for name in ("seconds_per_spot", "direction", "softness", "depth", "width", "native"):
        del state[name]
    on = strip()
    on.motion = Motion(2)

    on.restore(state)

    assert (on.effect, on.native, on.motion) == (SOLID, False, Motion())
    on.restore({"effect": RUNNER_WAVE})
    assert (on.effect, on.native) == (RUNNER_WAVE, True)


@pytest.mark.parametrize("least", [0.7, 2.1, 5000, "long", None])
def test_a_strip_from_before_does_not_keep_the_pace_of_its_slow_lights(least: object) -> None:
    # In 0.7.0, the answers of the lights made the ticks longer, and a strip saved by how much.
    on = strip(SOLID)

    on.restore(
        {"effect": RUNNER_WAVE, "seconds_per_spot": 0.5, "native": {"phase": 7, "least": least}}
    )

    assert on.snapshot()["native"] == {"phase": 7}
    assert over(on).planner.course.tick == 0.5


def test_the_state_of_an_older_release_is_fine() -> None:
    # The intensity was one of WLED's there, and 128 as long as nobody touched it. It would make a
    # snap of half of the glide. And how short a fade could be is not what a tick is about.
    entry = {
        "effect": RUNNER_WAVE,
        "ms": 5000,
        "speed": 128,
        "intensity": 128,
        "direction": "backward",
    }
    state = {
        "effect": RUNNER_WAVE,
        "speed": 128,
        "intensity": 128,
        "seconds_per_spot": 4.0,
        "native": {"phase": 12.5, "shortest": 1.0},
        "playlist": {"entries": [entry], "crossfade_ms": 750, "entry": 0, "entry_ms": 100},
    }
    on = strip(SOLID)

    on.restore(state)

    assert on.motion == Motion(4)
    assert on.snapshot()["native"] == {"phase": 12.5}
    assert on.playlist is not None
    assert on.playlist.entry(0).motion == Motion(direction="backward")
    # What a strip saves from now on has its own intensity.
    on.motion = Motion(4, intensity=128)
    other = strip(SOLID)
    other.restore(on.snapshot())
    assert other.motion.intensity == 128


@pytest.mark.parametrize(
    "damage",
    [
        {"seconds_per_spot": 0},
        {"direction": "up"},
        {"intensity": 256},
        {"softness": 101},
        {"width": "wide"},
        {"native": 5},
        {"native": {"phase": -1}},
        {"native": {"phase": float("nan")}},
        {"native": {"least": 1}},
        {"native": {"phase": "1"}},
    ],
)
def test_a_damaged_state_is_refused_and_changes_nothing(damage: dict[str, Any]) -> None:
    on = strip()
    before = on.snapshot()

    with pytest.raises(ValueError, match="must"):
        on.restore({**strip(AURORA).snapshot(), **damage})

    assert on.snapshot() == before


def test_solid_has_no_ticks_to_save() -> None:
    assert strip(SOLID).snapshot()["native"] is None
