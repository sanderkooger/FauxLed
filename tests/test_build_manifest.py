"""The generator's parse rules, on made-up inputs shaped like the WLED sources."""

import json
import os
import subprocess
import sys
from pathlib import Path

import build_manifest
import pytest

ROOT = Path(__file__).parents[1]
REFERENCE = Path(os.environ.get("FAUXLED_WLED_REF", ROOT / ".wled-ref"))
COMMIT = "0123456789abcdef0123456789abcdef01234567"

COLORS = "typedef enum { Red=0xFF0000, /* Ink=0xFFFFFF, */ Ink=0x000010 } HTMLColorCode;"
NAMES = """
const char JSON_palette_names[] PROGMEM = R"=====([
"Default","Dusk","Coals",
"Odd"])=====";
"""
PALETTES = """
const TProgmemRGBPalette16 Dusk_p PROGMEM = {
  CRGB::Red, CRGB::Ink, 0x0A0B0C, 0x000000, CRGB::Red, CRGB::Red, CRGB::Red, CRGB::Red,
  CRGB::Red, CRGB::Red, CRGB::Red, CRGB::Red, CRGB::Red, CRGB::Red, CRGB::Red, CRGB::Ink
};
  const uint8_t coals_gp[] PROGMEM = {
    0,  10, 20, 30, // from 47, 61,126
  128,   1,  2,  3,
  128,   4,  5,  6,
  255,   7,  8,  9,
};// done
const byte odd_gp[] PROGMEM = {ODD_DATA};
const TProgmemRGBPalette16 *const fastledPalettes[] PROGMEM = { &Dusk_p };
const uint8_t* const gGradientPalettes[] PROGMEM = {
  coals_gp, // 2 Coals
  odd_gp    // 3 Odd
};
"""


def parse_palettes(odd_data: str = "0,1,2,3, 255,4,5,6") -> list[dict[str, object]]:
    return build_manifest.parse_palettes(NAMES, PALETTES.replace("ODD_DATA", odd_data), COLORS)


def test_comments_are_stripped_but_literals_are_kept() -> None:
    source = """a = "//x"; b = '"'; // gone "\nc = "/*y*/"; /* gone\n */ d"""

    assert build_manifest.strip_comments(source) == """a = "//x"; b = '"';  \nc = "/*y*/";   d"""


def test_palettes_pair_names_with_colour_tables_by_slot() -> None:
    palettes = parse_palettes()

    assert [(p["index"], p["name"], p["kind"]) for p in palettes] == [
        (0, "Default", "meta"),
        (1, "Dusk", "gradient"),
        (2, "Coals", "gradient"),
        (3, "Odd", "gradient"),
    ]
    assert palettes[0]["stops"] is None
    assert palettes[0]["note"]


def test_gradient_stops_ignore_numbers_in_comments_and_keep_hard_edges() -> None:
    coals = parse_palettes()[2]

    assert coals["note"] is None
    assert coals["stops"] == [
        {"position": 0, "rgb": [10, 20, 30]},
        {"position": 128, "rgb": [1, 2, 3]},
        {"position": 128, "rgb": [4, 5, 6]},
        {"position": 255, "rgb": [7, 8, 9]},
    ]


def test_sixteen_entry_palettes_resolve_colours_without_inventing_positions() -> None:
    dusk = parse_palettes()[1]
    stops = dusk["stops"]

    assert isinstance(stops, list)
    assert len(stops) == 16
    assert [stop["rgb"] for stop in stops[:4]] == [[255, 0, 0], [0, 0, 16], [10, 11, 12], [0, 0, 0]]
    assert {stop["position"] for stop in stops} == {None}
    assert dusk["note"]


@pytest.mark.parametrize(
    "data",
    [
        "0,1,2,3, 255,4,5",  # incomplete stop
        "0,1,2,3, 255,4,5,256",  # not a byte
        "0,1,2,3, 9,4,5,6, 8,4,5,6, 255,4,5,6",  # positions run backwards
        "1,1,2,3, 255,4,5,6",  # does not start at 0
        "0,1,2,3, 254,4,5,6",  # does not end at 255
        "0,1,2,3, 255,4,5,SIX",  # not a number
    ],
)
def test_unclean_gradient_data_gives_null_stops_and_a_note(data: str) -> None:
    odd = parse_palettes(data)[3]

    assert odd["stops"] is None
    assert odd["note"]


def test_fauxleds_own_palettes_follow_after_those_of_the_reference() -> None:
    (christmas,) = build_manifest.own_palettes(4)

    assert (christmas["index"], christmas["name"], christmas["kind"]) == (
        4,
        "Christmas",
        "gradient",
    )
    # They have the same form as the others, so whoever reads the file need not tell them apart.
    assert christmas.keys() == parse_palettes()[2].keys()
    assert "FauxLed's own" in str(christmas["note"])


def test_missing_palette_table_fails_loudly() -> None:
    with pytest.raises(build_manifest.ManifestError, match="palette names"):
        build_manifest.parse_palettes("", PALETTES, COLORS)


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    """Create a miniature WLED clone with a detached HEAD."""
    root = tmp_path / "clone"
    for name, content in {
        ".git/HEAD": f"{COMMIT}\n",
        "wled00/FX_fcn.cpp": NAMES,
        "wled00/palettes.cpp": PALETTES,
        "wled00/src/dependencies/fastled_slim/fastled_slim.h": COLORS,
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


@pytest.mark.parametrize("argument", [".", "wled00"])
def test_cli_writes_a_deterministic_manifest(clone: Path, tmp_path: Path, argument: str) -> None:
    outputs = [tmp_path / "first", tmp_path / "second"]
    for out in outputs:
        build_manifest.main([str(clone / argument), "--out", str(out)])

    first, second = ((out / "palettes.json").read_bytes() for out in outputs)
    document = json.loads(first)
    assert first == second
    assert document["reference_commit"] == COMMIT
    assert document["reference_repository"] == "wled/WLED"
    assert document["palettes"][:4] == parse_palettes("ODD_DATA")
    assert [palette["name"] for palette in document["palettes"][4:]] == ["Christmas"]
    # WLED's effects are none of its business any more (ADR 0024).
    assert [path.name for path in outputs[0].iterdir()] == ["palettes.json"]


@pytest.mark.parametrize("ref_file", ["refs/heads/main", "packed-refs"])
def test_commit_is_resolved_through_a_branch(clone: Path, ref_file: str) -> None:
    (clone / ".git/HEAD").write_text("ref: refs/heads/main\n")
    path = clone / ".git" / ref_file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{COMMIT} refs/heads/main\n" if ref_file == "packed-refs" else f"{COMMIT}\n")

    assert build_manifest.read_commit(clone) == COMMIT


def test_unknown_commit_fails_loudly(clone: Path) -> None:
    (clone / ".git/HEAD").write_text("ref: refs/heads/gone\n")

    with pytest.raises(build_manifest.ManifestError, match="commit"):
        build_manifest.read_commit(clone)


def test_cli_rejects_a_directory_that_is_not_a_wled_clone(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="not a WLED clone"):
        build_manifest.main([str(tmp_path), "--out", str(tmp_path / "out")])


@pytest.mark.skipif(
    "FAUXLED_WLED_REF" not in os.environ and not REFERENCE.exists(),
    reason="no WLED checkout, see 'Regenerating the manifest' in AGENTS.md",
)
def test_the_shipped_manifest_regenerates_byte_for_byte(tmp_path: Path) -> None:
    tool = ROOT / "tools" / "build_manifest.py"
    subprocess.run(
        [sys.executable, "-I", str(tool), str(REFERENCE), "--out", str(tmp_path)], check=True
    )

    shipped = ROOT / "data" / "palettes.json"
    assert (tmp_path / "palettes.json").read_bytes() == shipped.read_bytes()
