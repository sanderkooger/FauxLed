"""The names of the effects: which ones people see, which ones they may write, and what is saved.

``old_names.py`` has those that WLED's effects had before the prefix came. docs/adr/0020 has the
rules. How the names work in Home Assistant is in ha/test_names_on_a_strip.py.
"""

import re
from pathlib import Path
from typing import Any

import pytest
from old_names import NAMES

from fauxled.catalogue import ALIASES, CATALOGUE, find, named
from fauxled.cli import main
from fauxled.effect import PREFIX, SOLID, shown
from fauxled.effects import EFFECTS
from fauxled.engine import Strip
from fauxled.manifest import load_effects
from fauxled.natives import NATIVES
from fauxled.playlist import Entry, Playlist

ROOT = Path(__file__).parents[1]
RAINBOW = "FX_MODE_RAINBOW_CYCLE"


# --- what people see ------------------------------------------------------------------------------


def test_the_table_has_every_effect_that_ever_had_an_old_name() -> None:
    codes = [code for code, _, _ in NAMES]

    assert len(codes) == len(set(codes)) == 135
    # What comes later never had another name, so it does not need to be there.
    assert set(codes) <= EFFECTS.keys()


@pytest.mark.parametrize(("code", "old", "new"), NAMES)
def test_an_effect_of_wled_is_shown_with_the_prefix_and_keeps_wleds_name(
    code: str, old: str, new: str
) -> None:
    spec = EFFECTS[code]

    assert (spec.code, spec.meta.name, spec.name) == (code, old, new)


def test_solid_is_the_only_effect_of_wled_without_the_prefix() -> None:
    without = [entry.code for entry in load_effects() if not shown(entry).startswith(PREFIX)]

    assert without == [SOLID]
    assert all(shown(entry).removeprefix(PREFIX) == entry.name for entry in load_effects())
    assert not any(spec.name.startswith(PREFIX) for spec in NATIVES.values())


def test_the_list_is_solid_the_native_effects_and_then_wleds_in_their_old_order() -> None:
    natives = [spec.name for spec in NATIVES.values()]

    names = [spec.name for spec in CATALOGUE.values()]

    assert names == ["Solid", *natives, *(new for _, _, new in NAMES[1:])]


def test_the_prefix_is_written_down_only_once() -> None:
    files = [
        path
        for name in ("src", "custom_components", "tools")
        for path in ROOT.glob(f"{name}/**/*.py")
    ]
    places = [
        (path.name, line)
        for path in files
        for line in path.read_text(encoding="utf-8").splitlines()
        if re.search(rf"""["']{PREFIX}""", line)
    ]

    assert places == [("effect.py", f'PREFIX = "{PREFIX}"')]


# --- what people may write ------------------------------------------------------------------------


@pytest.mark.parametrize(("code", "old", "new"), NAMES)
def test_the_old_name_and_the_new_one_lead_to_the_same_effect_in_any_case(
    code: str, old: str, new: str
) -> None:
    for name in (old, new, old.lower(), new.lower(), old.upper(), new.upper()):
        assert named(name) is EFFECTS[code]


def test_an_old_name_is_never_listed() -> None:
    names = [spec.name.casefold() for spec in CATALOGUE.values()]

    assert ALIASES.items() >= {old: code for code, old, new in NAMES if old != new}.items()
    assert len(names) == len(set(names))
    assert not {old.casefold() for old in ALIASES} & set(names)


def test_aurora_stays_the_name_of_wleds_effect() -> None:
    assert named("Aurora") is named("L-Aurora") is EFFECTS["FX_MODE_AURORA"]
    assert named("Aurora (native)") is NATIVES["FAUXLED_AURORA"]


@pytest.mark.parametrize(
    "name",
    ["", PREFIX, "L-Solid", "L-Runner", "L-L-Rainbow", "Rainbo", " Rainbow", RAINBOW, "L-Image"],
)
def test_nothing_else_is_a_name(name: str) -> None:
    with pytest.raises(ValueError, match="there is no effect"):
        named(name)


def test_a_preview_can_be_asked_for_by_every_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chosen: list[str] = []
    select = Strip.select

    def spy(strip: Strip, code: str) -> None:
        chosen.append(code)
        select(strip, code)

    monkeypatch.setattr(Strip, "select", spy)
    for code, old, new in NAMES:
        chosen.clear()
        pictures = []
        for name in (old, new):
            out = tmp_path / f"{len(pictures)}.png"
            options = ("--fixtures", "2", "--seconds", "0.2", "--out", str(out))
            assert main(["preview", "--effect", name, *options]) == 0
            pictures.append(out.read_bytes())

        assert chosen == [code, code]
        assert pictures[0] == pictures[1]


# --- what is saved --------------------------------------------------------------------------------


@pytest.mark.parametrize(("code", "old", "new"), NAMES)
def test_what_is_saved_has_the_code_and_may_have_any_name(code: str, old: str, new: str) -> None:
    for name in (code, old, new):
        strip = Strip(["a"])

        strip.restore({"effect": name})
        playlist = Playlist.load({"entries": [{"effect": name, "ms": 1000}]})

        assert find(name) is EFFECTS[code]
        assert strip.effect == strip.snapshot()["effect"] == code
        assert playlist == Playlist((Entry(code, 1000),))
        assert playlist.saved["entries"] == [{"effect": code, "ms": 1000}]


@pytest.mark.parametrize(
    "names",
    [
        ("FX_MODE_AURORA", "FX_MODE_STATIC", RAINBOW),  # what every version has saved so far
        ("Aurora", "Solid", "Rainbow"),
        ("L-Aurora", "Solid", "L-Rainbow"),
    ],
)
def test_a_playlist_from_before_the_prefix_plays_unchanged(names: tuple[str, str, str]) -> None:
    def saved(aurora: str, solid: str, rainbow: str) -> dict[str, Any]:
        """Return a state as version 0.3.0 saved it, in the middle of the second entry."""
        entries = [
            {"effect": aurora, "ms": 4000, "palette": 50, "speed": 200},
            {"effect": solid, "ms": 1000, "color1": [255, 0, 0]},
            {"effect": rainbow, "ms": 2500, "intensity": 7, "check1": True},
        ]
        playlist = {"entries": entries, "repeat": 2, "crossfade_ms": 500.0}
        return {
            "effect": solid,
            "color1": [255, 0, 0],
            "seed": 7,
            "strip_ms": 4600.0,
            "playlist": {**playlist, "entry": 1, "entry_ms": 600.0},
        }

    strips = [Strip(["a", "b", "c"]) for _ in range(2)]
    strips[0].restore(saved("FX_MODE_AURORA", "FX_MODE_STATIC", RAINBOW))
    strips[1].restore(saved(*names))

    effects = []
    for _ in range(200):  # 20 seconds, so both rounds
        one, other = (strip.advance(100) for strip in strips)
        assert one == other
        effects.append(strips[1].effect)
    assert strips[0].snapshot() == strips[1].snapshot()
    changes = [effect for i, effect in enumerate(effects) if i == 0 or effect != effects[i - 1]]
    assert changes == [SOLID, RAINBOW, "FX_MODE_AURORA", SOLID, RAINBOW]


@pytest.mark.parametrize("unknown", ["FX_MODE_DISCO", "Disco", "", None, 3, ["Rainbow"]])
def test_whatever_is_saved_has_to_exist(unknown: object) -> None:
    with pytest.raises(ValueError, match="is not implemented"):
        find(unknown)
    with pytest.raises(ValueError, match="is not implemented"):
        Playlist.load({"entries": [{"effect": unknown, "ms": 1000}]})
