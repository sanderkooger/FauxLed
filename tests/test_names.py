"""The names of the effects: which ones there are, which ones there were, and which are gone.

An effect that was renamed still answers to its old name and its old code, which are all in
``old_names.py``. But FauxLed once had 134 more effects of WLED and ten more native ones.
docs/adr/0024 says why they are gone, and how a strip that has saved one of them goes on. How it
does that is in test_engine.py.
"""

from pathlib import Path

import pytest
from old_names import RENAMED

from fauxled.catalogue import ALIASES, CATALOGUE, NAMES, find, find_saved, is_gone, named
from fauxled.cli import main
from fauxled.color import RGB
from fauxled.effect import SOLID
from fauxled.engine import Strip
from fauxled.playlist import Entry, Playlist

EFFECTS = {
    "FX_MODE_STATIC": "Solid",
    "FAUXLED_AURORA": "Aurora (native)",
    "FAUXLED_AURORA_2": "Aurora 2 (native)",
    "FAUXLED_CANDLE": "Candle",
    "FAUXLED_RUNNER_DARK": "Runner Dark",
    "FAUXLED_RUNNER_RANDOM": "Runner Random",
    "FAUXLED_RUNNER_WAVE": "Runner Wave",
}
# How strips have saved an effect that is gone: always with its code, but any name was fine too.
GONE = ["FAUXLED_CURTAIN", "FAUXLED_DUET", "FAUXLED_EMBERS", "FAUXLED_HANDOVER", "FAUXLED_HORIZON"]
GONE += ["FAUXLED_SPREAD", "FAUXLED_SWELL", "FAUXLED_TIDE", "FAUXLED_TRAIL", "FAUXLED_WEATHER"]
GONE += ["FX_MODE_RAINBOW_CYCLE", "FX_MODE_AURORA", "FX_MODE_PSPINBALL", "FX_MODE_IMAGE"]
GONE += ["L-Rainbow", "l-aurora", "L-FIRE 2012", "L-Solid"]
# These were names, but nobody can tell that from the text.
NO_NAMES = ["", "Disco", "Rainbow", "Aurora", "Swell", "Solid ", "Runne", "Aurora 2"]


def test_the_catalogue_is_solid_and_then_the_native_effects_by_name() -> None:
    assert {code: spec.name for code, spec in CATALOGUE.items()} == EFFECTS
    assert [*CATALOGUE] == [*EFFECTS]
    assert all(spec.code == code for code, spec in CATALOGUE.items())


@pytest.mark.parametrize(("code", "name"), EFFECTS.items())
def test_a_name_leads_to_its_effect_in_any_case(code: str, name: str) -> None:
    for text in (name, name.lower(), name.upper()):
        assert named(text) is find(text) is find_saved(text) is CATALOGUE[code]
        assert not is_gone(text)
    assert find(code) is find_saved(code) is CATALOGUE[code]
    assert not is_gone(code)


def test_there_is_one_name_for_each_effect_besides_its_old_ones() -> None:
    old = {text: code for was, name, code, _ in RENAMED for text in (was, name)}

    assert dict(ALIASES) == old
    assert dict(NAMES) == {
        **{name.casefold(): code for code, name in EFFECTS.items()},
        **{text.casefold(): code for text, code in old.items()},
    }


@pytest.mark.parametrize("effect", [*GONE, *NO_NAMES])
def test_no_other_name_leads_anywhere(effect: str) -> None:
    for wanted in (
        lambda: named(effect),
        lambda: find(effect),
        lambda: Entry(effect),
    ):
        with pytest.raises(ValueError, match="there is no effect"):
            wanted()


def test_a_code_is_no_name() -> None:
    with pytest.raises(ValueError, match="there is no effect 'FAUXLED_RUNNER_WAVE'"):
        named("FAUXLED_RUNNER_WAVE")


@pytest.mark.parametrize("name", [*EFFECTS.values(), *(old for _, old, _, _ in RENAMED)])
def test_a_preview_can_be_asked_for_by_every_name(name: str, tmp_path: Path) -> None:
    out = tmp_path / "preview.png"
    options = ("--fixtures", "2", "--seconds", "0.2", "--out", str(out))

    assert main(["preview", "--effect", name.upper(), *options]) == 0
    assert out.exists()


# --- effects that were renamed --------------------------------------------------------------------


@pytest.mark.parametrize(("was", "old", "code", "name"), RENAMED)
def test_an_old_name_and_an_old_code_lead_to_the_effect_of_today(
    was: str, old: str, code: str, name: str
) -> None:
    for text in (old, old.lower(), old.upper(), was, was.lower()):
        assert named(text) is find(text) is find_saved(text) is CATALOGUE[code]
        assert not is_gone(text)
    assert CATALOGUE[code].name == name


def test_no_effect_has_what_was_the_name_or_the_code_of_another_one() -> None:
    # Whoever still means the old one would silently get this one.
    today = {text.casefold() for code, spec in CATALOGUE.items() for text in (code, spec.name)}

    assert not today & {text.casefold() for text in ALIASES}


@pytest.mark.parametrize(("was", "old", "code"), [effect[:3] for effect in RENAMED])
def test_a_strip_goes_on_with_an_effect_that_was_renamed(was: str, old: str, code: str) -> None:
    look = {"palette": 6, "direction": "backward", "seconds_per_spot": 2, "seed": 3}
    entry = {"effect": was, "ms": 60_000, **look}
    del entry["seed"]
    playlist = {"entries": [entry], "repeat": 0, "crossfade_ms": 750.0}
    saved = {**look, "native": {"phase": 7.5}, "playlist": {**playlist, "entry_ms": 15_000.0}}
    same, renamed, by_name = (Strip(["a", "b", "c"]) for _ in range(3))

    same.restore({"effect": code, **saved})
    renamed.restore({"effect": was, **saved})
    by_name.restore({"effect": old, **saved})  # which nobody ever saved, but it would do

    # It is in the same place, looks the same from there on, and is saved with the code of today.
    for _ in range(100):
        assert same.advance(300) == renamed.advance(300) == by_name.advance(300)
    assert same.snapshot() == renamed.snapshot() == by_name.snapshot()
    assert renamed.snapshot()["effect"] == code
    assert renamed.snapshot()["playlist"]["entries"][0]["effect"] == code


# --- what was saved -------------------------------------------------------------------------------


@pytest.mark.parametrize("effect", GONE)
def test_solid_takes_the_place_of_an_effect_that_is_gone(effect: str) -> None:
    assert is_gone(effect)
    assert find_saved(effect) is CATALOGUE[SOLID]


@pytest.mark.parametrize("effect", [*NO_NAMES, None, 3, ["L-Rainbow"], "MODE_FX_", " L-Rainbow"])
def test_what_never_was_an_effect_is_still_refused(effect: object) -> None:
    assert not is_gone(effect)
    with pytest.raises(ValueError, match="there is no effect"):
        find_saved(effect)
    with pytest.raises(ValueError, match="there is no effect"):
        Playlist.load({"entries": [{"effect": effect, "ms": 1000}]})


@pytest.mark.parametrize("effect", GONE)
def test_an_entry_of_a_saved_playlist_keeps_its_time_and_colours_without_its_effect(
    effect: str,
) -> None:
    kept = {"palette": 9, "color1": [1, 2, 3], "seconds_per_spot": 2, "depth": 30}
    gone = {"speed": 200, "intensity": 9, "custom1": 1, "custom2": 2, "custom3": 3}
    gone |= {"check1": True, "check2": False, "check3": True}
    entry = {"effect": effect, "ms": 2500, **kept, **gone}

    # The effects have an intensity now, but it is not the one that WLED's had. A strip knows that
    # from the rest of what it has saved.
    saved = {"entries": [entry], "repeat": 2, "crossfade_ms": 500.0}
    playlist = Playlist.load(saved, without={"intensity"})

    changes = kept | {"color1": RGB(1, 2, 3)}
    assert playlist == Playlist((Entry("Solid", 2500, changes),), 2, 500.0)
    assert playlist.saved["entries"] == [{"effect": SOLID, "ms": 2500, **kept}]


@pytest.mark.parametrize("name", ["speed", "custom3", "check1"])
def test_a_new_entry_cannot_have_a_control_that_is_gone(name: str) -> None:
    with pytest.raises(ValueError, match=f"no control called {name}"):
        Entry("Runner Wave", 1000, {name: 1})
