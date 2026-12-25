"""The parity manifest says how far FauxLed is with each of WLED's effects, and it is true."""

import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import build_parity
import pytest
from test_golden import frames, golden

from fauxled.effects import EFFECTS
from fauxled.manifest import Effect, load_effects, load_parity

PARITY = {entry.code: (entry.status, entry.reason) for entry in load_parity()}


def test_every_effect_has_an_entry_in_wleds_order() -> None:
    entries = [(entry.code, entry.name) for entry in load_parity()]

    assert len(entries) == 219
    assert entries == [(effect.code, effect.name) for effect in load_effects()]


def test_implemented_is_what_is_registered_and_draws_its_golden_frames() -> None:
    drawn = {code for code in EFFECTS if frames(code) == golden().get(code)}

    assert {code for code, (status, _) in PARITY.items() if status == "implemented"} == drawn


def hears(effect: Effect) -> bool:
    """Return whether an effect reacts to the volume or the frequencies of sound."""
    return bool({"v", "f"} & set(effect.flags_raw or ""))


def test_planned_is_every_other_effect_for_a_strip_that_needs_no_sound_or_particles() -> None:
    wanted = {
        effect.code
        for effect in load_effects()
        if effect.dimension != 2 and effect.category == "standard" and not hears(effect)
    }

    assert set(EFFECTS) <= wanted
    planned = {code for code, (status, _) in PARITY.items() if status == "planned"}
    assert planned == wanted - set(EFFECTS)


REASONS: dict[str, Callable[[Effect], bool]] = {
    "2d": lambda effect: effect.dimension == 2,
    "audio": lambda effect: effect.dimension == 1 and hears(effect),
    "particle": lambda effect: (
        effect.dimension == 1 and effect.category == "particle" and not hears(effect)
    ),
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
        ("partial", "particle"),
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
        ("PS Fire 1D", "partial", "particle"),
        ("PS Fire", "out_of_scope", "2d"),
        ("PS GEQ 1D", "out_of_scope", "audio"),
        ("Copy Segment", "out_of_scope", "copy-segment"),
        ("Flow Stripe", "implemented", None),
        ("Morse Code", "implemented", None),
        ("Candle Multi", "implemented", None),
    ],
)
def test_an_effect_that_was_looked_up_by_hand(name: str, status: str, reason: str | None) -> None:
    (entry,) = (entry for entry in load_parity() if entry.name == name)

    assert (entry.status, entry.reason) == (status, reason)


def test_the_numbers_add_up() -> None:
    counts = Counter(status for status, _ in PARITY.values())

    assert counts["out_of_scope"] == 54 + 28 + 1  # 2-D, sound and Copy Segment
    assert counts["partial"] == 11
    assert counts["implemented"] == len(EFFECTS)
    assert counts["implemented"] + counts["planned"] == 125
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
    assert [entry["code"] for entry in json.loads(raw)["effects"]] == [*PARITY]
    before, start, table, end, after = document.read_text(encoding="utf-8").split("\n\n")
    assert (before, after) == ("Before", "After\n")
    assert (start, end) == (build_parity.START, build_parity.END)
    for name in ("Solid", "Image", "PS Fire 1D", "Matrix", "Flow Stripe"):
        assert name in table


def test_a_document_without_its_markers_is_refused() -> None:
    with pytest.raises(ValueError, match="marker"):
        build_parity.updated("# Parity\n")
