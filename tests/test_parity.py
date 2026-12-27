"""The parity manifest says how far FauxLed is with each effect, and what it is called."""

import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import build_parity
import pytest
from old_names import NAMES
from test_golden import frames, golden

from fauxled.catalogue import ALIASES, CATALOGUE
from fauxled.effect import shown
from fauxled.effects import EFFECTS
from fauxled.manifest import Effect, load_effects, load_parity
from fauxled.natives import NATIVES

ENTRIES = load_parity()
# FauxLed's own effects have nothing to be on a par with.
PARITY = {entry.code: (entry.status, entry.reason) for entry in ENTRIES if entry.family != "native"}


# --- the families and their names -----------------------------------------------------------------


def test_solid_comes_first_then_the_native_effects_and_then_wleds() -> None:
    families = [entry.family for entry in ENTRIES]

    assert families == ["solid", *["native"] * len(NATIVES), *["wled"] * 218]


def test_every_effect_has_an_entry_with_its_own_name() -> None:
    native = [(entry.code, entry.name) for entry in ENTRIES if entry.family == "native"]
    others = [(entry.code, entry.name) for entry in ENTRIES if entry.family != "native"]

    assert native == [(spec.code, spec.name) for spec in NATIVES.values()]
    assert len(others) == 219
    assert others == [(effect.code, effect.name) for effect in load_effects()]  # in WLED's order


def test_every_effect_has_the_name_that_people_see() -> None:
    names = {entry.code: entry.shown for entry in ENTRIES}

    assert {code: names[code] for code in CATALOGUE} == {
        code: spec.name for code, spec in CATALOGUE.items()
    }
    assert {code: names[code] for code, _, _ in NAMES} == {code: new for code, _, new in NAMES}
    # Also those that nobody sees yet.
    assert names["FX_MODE_IMAGE"] == "L-Image"
    assert all(names[effect.code] == shown(effect) for effect in load_effects())


def test_no_two_effects_share_a_name_or_an_alias() -> None:
    names = [entry.shown.casefold() for entry in ENTRIES]
    plain = {entry.name.casefold() for entry in ENTRIES if entry.family == "wled"}

    assert len(names) == len(set(names)) == 219 + len(NATIVES)
    assert not plain & set(names)
    assert {alias.casefold() for alias in ALIASES} <= plain


def test_every_native_effect_is_there() -> None:
    native = [(entry.status, entry.reason) for entry in ENTRIES if entry.family == "native"]

    assert {*native} == {("implemented", None)}


# --- how far FauxLed is with WLED's ---------------------------------------------------------------


def test_implemented_is_what_is_registered_and_draws_its_golden_frames() -> None:
    drawn = {code for code in EFFECTS if frames(code) == golden().get(code)}

    assert {code for code, (status, _) in PARITY.items() if status == "implemented"} == drawn


def hears(effect: Effect) -> bool:
    """Return whether an effect reacts to the volume or the frequencies of sound."""
    return bool({"v", "f"} & set(effect.flags_raw or ""))


def test_planned_is_every_other_effect_for_a_strip_that_needs_no_sound() -> None:
    wanted = {
        effect.code
        for effect in load_effects()
        if effect.dimension != 2 and effect.category != "copy" and not hears(effect)
    }

    assert set(EFFECTS) <= wanted
    planned = {code for code, (status, _) in PARITY.items() if status == "planned"}
    assert planned == wanted - set(EFFECTS)


REASONS: dict[str, Callable[[Effect], bool]] = {
    "2d": lambda effect: effect.dimension == 2,
    "audio": lambda effect: effect.dimension == 1 and hears(effect),
    "copy-segment": lambda effect: effect.category == "copy",
    # Only as long as it is planned. Nobody asks any more once it works.
    "undetermined-dimension": lambda effect: (
        effect.dimension is None and effect.code not in EFFECTS
    ),
}


@pytest.mark.parametrize("reason", REASONS)
def test_a_reason_is_given_where_it_applies_and_nowhere_else(reason: str) -> None:
    given = {code for code, (_, why) in PARITY.items() if why == reason}

    assert given == {effect.code for effect in load_effects() if REASONS[reason](effect)}


def test_the_status_goes_with_the_reason() -> None:
    possible = {
        ("implemented", None),
        ("planned", None),
        ("planned", "undetermined-dimension"),
        ("out_of_scope", "2d"),
        ("out_of_scope", "audio"),
        ("out_of_scope", "copy-segment"),
    }

    assert set(PARITY.values()) <= possible


# Looked up in WLED's list of effects, https://kno.wled.ge/features/effects/. Copy Segment is named
# there, but has no entry.
@pytest.mark.parametrize(
    ("name", "status", "reason"),
    [
        ("Solid", "implemented", None),
        ("Aurora", "implemented", None),
        ("Lake", "implemented", None),
        ("Image", "planned", None),  # it shows a picture file, which FauxLed cannot be given
        ("Matrix", "out_of_scope", "2d"),
        ("Gravimeter", "out_of_scope", "audio"),
        ("PS Fire 1D", "implemented", None),
        ("PS Fire", "out_of_scope", "2d"),
        ("PS GEQ 1D", "out_of_scope", "audio"),
        ("Copy Segment", "out_of_scope", "copy-segment"),
        ("Flow Stripe", "implemented", None),
        ("Morse Code", "implemented", None),
        ("Candle Multi", "implemented", None),
    ],
)
def test_an_effect_that_was_looked_up_by_hand(name: str, status: str, reason: str | None) -> None:
    (entry,) = (entry for entry in ENTRIES if entry.name == name)

    assert (entry.status, entry.reason) == (status, reason)


def test_the_numbers_add_up() -> None:
    counts = Counter(status for status, _ in PARITY.values())

    assert counts["out_of_scope"] == 54 + 28 + 1  # 2-D, sound and Copy Segment
    assert counts["implemented"] == len(EFFECTS)
    assert counts["implemented"] + counts["planned"] == 136
    assert counts.total() == 219


# --- the tool that writes it ----------------------------------------------------------------------


def test_the_manifest_and_the_document_are_up_to_date() -> None:
    document = build_parity.DOCUMENT.read_text(encoding="utf-8")

    assert build_parity.MANIFEST.read_text(encoding="utf-8") == build_parity.manifest()
    assert document == build_parity.updated(document)


def test_the_tool_writes_both(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manifest, document = tmp_path / "parity.json", tmp_path / "parity.md"
    document.write_text(f"Before\n\n{build_parity.START}\nold\n{build_parity.END}\n\nAfter\n")
    monkeypatch.setattr(build_parity, "MANIFEST", manifest)
    monkeypatch.setattr(build_parity, "DOCUMENT", document)

    build_parity.main()

    raw = manifest.read_text(encoding="utf-8")
    assert raw == json.dumps(json.loads(raw), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    assert [entry["code"] for entry in json.loads(raw)["effects"]] == [
        entry.code for entry in ENTRIES
    ]
    before, start, families, table, end, after = document.read_text(encoding="utf-8").split("\n\n")
    assert (before, after) == ("Before", "After\n")
    assert (start, end) == (build_parity.START, build_parity.END)
    # In the order of the list in Home Assistant.
    rows = [[cell.strip() for cell in line.split("|")[1:-1]] for line in families.splitlines()[2:]]
    assert [(row[0], row[1]) for row in rows] == [
        ("`solid`", "1"),
        ("`native`", str(len(NATIVES))),
        ("`wled`", str(len(EFFECTS) - 1)),
    ]
    assert rows[1][2] == ", ".join(spec.name for spec in NATIVES.values())
    for name in ("Solid", "Image", "PS Fire 1D", "Matrix", "Flow Stripe"):
        assert name in table  # by WLED's name
    assert "L-" not in table


def test_a_document_without_its_markers_is_refused() -> None:
    with pytest.raises(ValueError, match="marker"):
        build_parity.updated("# Parity\n")
