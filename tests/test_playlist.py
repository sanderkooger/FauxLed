"""Playlists: which entry is on at which moment, and how a strip goes from one to the next (H3)."""

import json
from dataclasses import replace
from itertools import pairwise
from math import dist
from typing import Any

import pytest

from fauxled.catalogue import CATALOGUE
from fauxled.color import BLACK, RGB, rgb_to_oklab
from fauxled.effect import Settings
from fauxled.engine import Frame, Strip
from fauxled.native import Motion
from fauxled.playlist import MAX_ENTRIES, Entry, Playlist

RED, GREEN, BLUE = RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255)
CODES = {spec.name: code for code, spec in CATALOGUE.items()}


def entry(effect: str = "Solid", ms: int = 1000, **changes: Any) -> Entry:
    return Entry(CODES[effect], ms, changes)


def signals(*rounds: int, crossfade_ms: float = 0) -> Playlist:
    """Return red for 1 second, green for 2 and blue for 3."""
    entries = [entry(ms=i * 1000, color1=c) for i, c in enumerate((RED, GREEN, BLUE), 1)]
    return Playlist(entries, *rounds, crossfade_ms=crossfade_ms)


def strip() -> Strip:
    return Strip([f"light.{i}" for i in range(3)], crossfade_ms=0)


def playing(playlist: Playlist) -> Strip:
    made = strip()
    made.play(playlist)
    return made


def shown(frame: Frame) -> RGB:
    (color,) = set(frame.colors)
    return color


# --- the entries ----------------------------------------------------------------------------------


def test_an_entry_is_a_complete_look() -> None:
    runner = entry("Runner Wave", palette=11, color2=BLUE, depth=20)

    # What it does not mention is as on a new strip.
    assert runner.settings == Settings(palette=11, color2=BLUE)
    assert runner.motion == Motion(depth=20)


def test_an_entry_stays_ten_seconds_unless_it_says_more() -> None:
    assert Entry(CODES["Solid"]).ms == 10_000  # like WLED


@pytest.mark.parametrize(
    ("values", "says"),
    [
        ({"effect": "L-Rainbow"}, "there is no effect 'L-Rainbow'"),
        ({"ms": 999}, "1000"),  # so that a playlist cannot flash by itself
        ({"ms": 1000.5}, "whole"),
        ({"ms": True}, "whole"),
        ({"changes": {"palette": 74}}, "palette"),
        ({"changes": {"depth": 101}}, "depth"),
        ({"changes": {"brightness": 3}}, "brightness"),
    ],
)
def test_an_impossible_entry_is_refused(values: dict[str, Any], says: str) -> None:
    with pytest.raises(ValueError, match=says):
        Entry(**{"effect": "Runner Wave", "ms": 1000, "changes": {}} | values)


@pytest.mark.parametrize(
    ("entries", "options", "says"),
    [
        ([], {}, "entries"),
        ([entry()] * (MAX_ENTRIES + 1), {}, "entries"),
        ([entry()], {"repeat": -1}, "repeat"),
        ([entry()], {"repeat": 1.5}, "repeat"),
        ([entry()], {"crossfade_ms": -1}, "crossfade"),
        ([entry()], {"crossfade_ms": float("nan")}, "crossfade"),
    ],
)
def test_an_impossible_playlist_is_refused(
    entries: list[Entry], options: dict[str, Any], says: str
) -> None:
    with pytest.raises(ValueError, match=says):
        Playlist(entries, **options)


# --- which entry is on ----------------------------------------------------------------------------


def test_every_entry_stays_as_long_as_it_says_and_then_the_list_begins_again() -> None:
    signal = playing(signals())

    seconds = [shown(signal.advance(0))] + [shown(signal.advance(1000)) for _ in range(12)]

    assert seconds == [RED, GREEN, GREEN, BLUE, BLUE, BLUE] * 2 + [RED]


@pytest.mark.parametrize("rounds", [1, 2])
def test_after_the_last_round_the_strip_stays_on_the_last_entry(rounds: int) -> None:
    signal = playing(signals(rounds))
    signal.advance(rounds * 6000 - 1)
    assert signal.playlist is not None

    assert shown(signal.advance(1)) == BLUE
    assert signal.playlist is None
    assert shown(signal.advance(60_000)) == BLUE


@pytest.mark.parametrize("tick", [100, 370, 1000, 5500, 30_000, 2 * 86_400_000])
def test_the_tick_rate_does_not_change_which_entry_is_on(tick: int) -> None:
    signal = playing(signals())
    expected = [RED] + [GREEN] * 2 + [BLUE] * 3

    for frame in range(1, 30):
        assert shown(signal.advance(tick)) == expected[frame * tick // 1000 % 6]


def test_a_gap_in_which_a_playlist_ends_leads_to_its_last_entry() -> None:
    signal = playing(signals(2))

    assert shown(signal.advance(3_600_000)) == BLUE
    assert signal.playlist is None


def test_the_times_of_a_playlist_are_real_ones_at_any_speed() -> None:
    signal = playing(signals())
    signal.master_speed = 5

    assert [shown(signal.advance(990)), shown(signal.advance(20))] == [RED, GREEN]


# --- what an entry looks like ---------------------------------------------------------------------


def test_an_entry_begins_at_its_own_moment_and_not_at_the_next_frame() -> None:
    looks = [entry("Aurora (native)", 1000), entry("Runner Wave", 9000, palette=11)]
    late = playing(Playlist(looks, crossfade_ms=0))
    late.advance(970)

    runner = strip()
    runner.select(CODES["Runner Wave"])
    runner.settings = replace(looks[1].settings)

    late.advance(400)
    runner.advance(370)
    # When it has come to all lights, both of them are at the same place.
    assert late.advance(6000).colors == runner.advance(6000).colors


def test_an_entry_looks_the_same_in_every_round() -> None:
    show = playing(Playlist([entry("Runner Wave", palette=11), entry(color1=RED)]))
    show.settings = replace(show.settings, color2=BLUE)  # by hand, until the next entry
    show.motion = Motion(9)
    assert show.settings == Settings(palette=11, color2=BLUE)

    show.advance(2000)

    assert (show.settings, show.motion) == (Settings(palette=11), Motion())


def test_an_effect_goes_on_from_one_entry_to_the_next() -> None:
    show = playing(Playlist([entry("Runner Wave", 3000), entry("Runner Wave", 3000, color3=RED)]))
    show.advance(2500)
    before = show.snapshot()["native"]["phase"]

    show.advance(1000)

    assert show.settings.color3 == RED
    assert show.snapshot()["native"]["phase"] == pytest.approx(before + 1)


def test_a_playlist_starts_with_the_beginning_of_its_first_entry() -> None:
    show = strip()
    show.select(CODES["Runner Wave"])
    show.advance(5000)

    show.play(Playlist([entry("Runner Wave", 3000)]))

    assert show.snapshot()["native"]["phase"] == 0


def test_one_look_fades_over_to_the_next() -> None:
    show = playing(signals(crossfade_ms=500))
    frames = [show.advance(25) for _ in range(60)]

    lab = [rgb_to_oklab(shown(frame)) for frame in frames]
    assert max(dist(a, b) for a, b in pairwise(lab)) < 0.12
    assert [shown(frames[39]), shown(frames[59])] == [RED, GREEN]
    assert shown(frames[45]) not in (RED, GREEN)


def test_a_fade_takes_no_longer_than_the_entry() -> None:
    signal = playing(signals(1, crossfade_ms=60_000))
    colors = [shown(signal.advance(100)) for _ in range(60)]

    assert colors[0] == RED  # nothing was shown before it
    assert colors[-2] != BLUE
    assert colors[-1] == BLUE


# --- by hand --------------------------------------------------------------------------------------


def test_one_can_skip_to_the_next_entry_and_back() -> None:
    signal = playing(signals())
    seen = [shown(signal.advance(0))]
    for steps in (1, 1, 1, -1, -1, -1):
        signal.skip(steps)
        seen.append(shown(signal.advance(0)))

    assert seen == [RED, GREEN, BLUE, RED, BLUE, GREEN, RED]


def test_the_entry_before_the_first_one_is_the_last() -> None:
    signal = playing(signals(1))
    signal.skip(-1)

    assert shown(signal.advance(0)) == BLUE
    assert signal.playlist is not None


def test_skipping_the_last_entry_of_the_last_round_ends_the_playlist() -> None:
    signal = playing(signals(1))
    for _ in range(3):
        signal.skip(1)

    assert signal.playlist is None
    assert shown(signal.advance(0)) == BLUE


def test_an_entry_that_was_skipped_to_stays_for_its_whole_time() -> None:
    signal = playing(signals())
    signal.advance(900)
    signal.skip(1)

    assert [shown(signal.advance(1999)), shown(signal.advance(1))] == [GREEN, BLUE]


def test_without_a_playlist_there_is_nothing_to_skip() -> None:
    with pytest.raises(ValueError, match="playlist"):
        strip().skip(1)


def test_a_playlist_can_be_ended() -> None:
    signal = playing(signals())
    signal.advance(1500)

    signal.play(None)

    assert signal.playlist is None
    assert shown(signal.advance(60_000)) == GREEN


@pytest.mark.parametrize("choose", [lambda s: s.select(CODES["Solid"]), lambda s: s.restart()])
def test_choosing_an_effect_ends_a_playlist(choose: Any) -> None:
    signal = playing(signals())
    signal.advance(1500)

    choose(signal)

    assert signal.playlist is None
    assert shown(signal.advance(60_000)) == GREEN


# --- saved state ----------------------------------------------------------------------------------


@pytest.mark.parametrize("elapsed", [0, 500, 1000, 8700])
@pytest.mark.parametrize("rounds", [0, 2])
def test_a_restored_strip_goes_on_with_its_playlist(elapsed: int, rounds: int) -> None:
    old = playing(signals(rounds, crossfade_ms=300))
    old.advance(elapsed)
    state = json.loads(json.dumps(old.snapshot()))

    new = Strip(old.fixtures)
    new.restore(state)

    assert new.snapshot() == old.snapshot()
    assert new.advance(0).colors == old.advance(0).colors
    for _ in range(20):
        assert new.advance(700).colors == old.advance(700).colors
    assert (new.playlist is None) == (old.playlist is None)


def test_the_saved_playlist_tells_what_was_asked_for_and_where_it_is() -> None:
    show = playing(Playlist([entry("Runner Wave", 2000, color2=RED, depth=30), entry()], repeat=9))
    show.advance(5500)

    assert show.snapshot()["playlist"] == {
        "entries": [
            {"effect": "FAUXLED_RUNNER_WAVE", "ms": 2000, "color2": [255, 0, 0], "depth": 30},
            {"effect": "FX_MODE_STATIC", "ms": 1000},
        ],
        "repeat": 9,
        "crossfade_ms": 750,
        "entry": 3,  # counted from 0 through all rounds
        "entry_ms": 500,
    }


def test_a_state_from_before_there_were_playlists_can_be_restored() -> None:
    state = strip().snapshot()
    assert state.pop("playlist") is None
    signal = playing(signals())

    signal.restore(state)

    assert signal.playlist is None


SAVED: dict[str, Any] = {"entries": [{"effect": "FAUXLED_RUNNER_WAVE", "ms": 2000}], "repeat": 2}


@pytest.mark.parametrize(
    "damage",
    [
        "red",
        [],
        {},
        {**SAVED, "entries": []},
        {**SAVED, "entries": 5},
        {**SAVED, "entries": ["FAUXLED_RUNNER_WAVE"]},
        {**SAVED, "entries": [{"ms": 2000}]},
        {**SAVED, "entries": [{"effect": "Disco", "ms": 2000}]},
        {**SAVED, "entries": [{"effect": "FAUXLED_RUNNER_WAVE", "ms": 2}]},
        {**SAVED, "entries": [{"effect": "FAUXLED_RUNNER_WAVE", "ms": 2000, "depth": "low"}]},
        {**SAVED, "entries": [{"effect": "FAUXLED_RUNNER_WAVE", "ms": 2000, "color1": [1, 2]}]},
        {**SAVED, "entries": [{"effect": "FAUXLED_RUNNER_WAVE", "ms": 2000, "from": "elsewhere"}]},
        {**SAVED, "repeat": "often"},
        {**SAVED, "crossfade_ms": None},
        {**SAVED, "entry": -1},
        {**SAVED, "entry": 2},  # there are only the entries 0 and 1 in two rounds of one
        {**SAVED, "entry": 0.5},
        {**SAVED, "entry_ms": -1},
        {**SAVED, "entry_ms": "late"},
    ],
)
def test_a_damaged_playlist_is_refused_and_changes_nothing(damage: Any) -> None:
    unchanged = playing(signals())
    unchanged.advance(1500)
    before = unchanged.snapshot()

    with pytest.raises(ValueError, match=r"playlist|entr|Disco|depth|color1|repeat|cross"):
        unchanged.restore({"effect": "FAUXLED_AURORA", "playlist": damage})
    assert unchanged.snapshot() == before
    assert BLACK not in unchanged.advance(0).colors
