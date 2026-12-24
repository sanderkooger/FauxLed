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

EFFECTS = """
static const char _data_FX_MODE_RIVER[] PROGMEM = "River@!,Width,,Depth;Bg,!;!;12;sx=64"; // wide
//static const char _data_FX_MODE_LAMP[] PROGMEM = "Old Lamp@Stale";
static const char _data_FX_MODE_LAMP[] PROGMEM = "Lamp";
static const char _data_FX_MODE_HILL[] PROGMEM = "PS Hill@;;;;";

  fxList.add(FX_MODE_LAMP, &mode_lamp, _data_FX_MODE_LAMP); // a "quoted" remark
  //fxList.add(FX_MODE_GONE, &mode_gone, _data_FX_MODE_GONE);
  /* fxList.add(FX_MODE_LOST, &mode_lost, _data_FX_MODE_LOST); */
  #ifdef SOME_BUILD_OPTION
  fxList.add(FX_MODE_RIVER, &mode_river, _data_FX_MODE_RIVER);
  #endif
  fxList.add(FX_MODE_PSHILL, &mode_hill, _data_FX_MODE_HILL);
"""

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


def test_effects_follow_registration_order_and_skip_commented_out_code() -> None:
    effects = build_manifest.parse_effects(EFFECTS)

    assert [(e["index"], e["code"], e["name"]) for e in effects] == [
        (0, "FX_MODE_LAMP", "Lamp"),
        (1, "FX_MODE_RIVER", "River"),
        (2, "FX_MODE_PSHILL", "PS Hill"),
    ]


def test_metadata_is_split_into_raw_fields() -> None:
    _, river, _ = build_manifest.parse_effects(EFFECTS)

    assert river == {
        "index": 1,
        "code": "FX_MODE_RIVER",
        "name": "River",
        "metadata_raw": "River@!,Width,,Depth;Bg,!;!;12;sx=64",
        "params_raw": ["!", "Width", "", "Depth"],
        "colors_raw": ["Bg", "!"],
        "palette_raw": "!",
        "flags_raw": "12",
        "defaults_raw": "sx=64",
        "dimension": 1,
        "category": "standard",
    }


def test_absent_fields_are_null_and_empty_fields_are_empty() -> None:
    lamp, _, hill = build_manifest.parse_effects(EFFECTS)
    fields = ("params_raw", "colors_raw", "palette_raw", "flags_raw", "defaults_raw")

    assert [lamp[field] for field in fields] == [None, None, None, None, None]
    assert [hill[field] for field in fields] == [[], [], "", "", ""]


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("", "no effect registrations"),
        ("fxList.add(FX_MODE_X, &mode_x, _data_FX_MODE_X);", "FX_MODE_X has no metadata"),
        ("fxList.add(pick(3), &mode_x, _data_FX_MODE_X);", "unreadable registration"),
        (
            'static const char _data_FX_MODE_X[] PROGMEM = "X@a;b;c;1;d=1;e";\n'
            "fxList.add(FX_MODE_X, &mode_x, _data_FX_MODE_X);",
            "more than five fields",
        ),
    ],
)
def test_unexpected_effect_source_fails_loudly(source: str, message: str) -> None:
    with pytest.raises(build_manifest.ManifestError, match=message):
        build_manifest.parse_effects(source)


@pytest.mark.parametrize(
    ("flags", "expected"),
    [
        (None, 1),
        ("", 1),
        ("1", 1),
        ("01v", 1),
        ("12", 1),
        ("2", 2),
        ("2f", 2),
        ("0", None),
        ("pal=11", None),  # contains a "1", but is not a flags field
    ],
)
def test_dimension_comes_from_well_formed_flags_only(
    flags: str | None, expected: int | None
) -> None:
    assert build_manifest.dimension(flags) == expected


@pytest.mark.parametrize(
    ("code", "name", "expected"),
    [
        ("FX_MODE_COPY", "Copy Segment", "copy"),
        ("FX_MODE_PARTICLEFIRE", "PS Fire", "particle"),
        ("FX_MODE_PSCHASE", "PS Chase", "particle"),
        ("FX_MODE_RAINBOW", "Rainbow", "standard"),
        ("FX_MODE_PSYCHEDELIC", "Psychedelic", None),  # code says particle, name does not
        ("FX_MODE_CHASE", "PS Chase", None),  # name says particle, code does not
    ],
)
def test_category_needs_code_and_name_to_agree(code: str, name: str, expected: str | None) -> None:
    assert build_manifest.category(code, name) == expected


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


def test_missing_palette_table_fails_loudly() -> None:
    with pytest.raises(build_manifest.ManifestError, match="palette names"):
        build_manifest.parse_palettes("", PALETTES, COLORS)


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    """Create a miniature WLED clone with a detached HEAD."""
    root = tmp_path / "clone"
    for name, content in {
        ".git/HEAD": f"{COMMIT}\n",
        "wled00/FX.cpp": EFFECTS,
        "wled00/FX_fcn.cpp": NAMES,
        "wled00/palettes.cpp": PALETTES,
        "wled00/src/dependencies/fastled_slim/fastled_slim.h": COLORS,
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


@pytest.mark.parametrize("argument", [".", "wled00"])
def test_cli_writes_deterministic_manifests(clone: Path, tmp_path: Path, argument: str) -> None:
    outputs = [tmp_path / "first", tmp_path / "second"]
    for out in outputs:
        build_manifest.main([str(clone / argument), "--out", str(out)])

    for name, key, count in [("effects.json", "effects", 3), ("palettes.json", "palettes", 4)]:
        first, second = ((out / name).read_bytes() for out in outputs)
        document = json.loads(first)
        assert first == second
        assert document["reference_commit"] == COMMIT
        assert document["reference_repository"] == "wled/WLED"
        assert len(document[key]) == count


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
def test_shipped_manifests_regenerate_byte_for_byte(tmp_path: Path) -> None:
    tool = ROOT / "tools" / "build_manifest.py"
    subprocess.run(
        [sys.executable, "-I", str(tool), str(REFERENCE), "--out", str(tmp_path)], check=True
    )

    for name in ("effects.json", "palettes.json"):
        assert (tmp_path / name).read_bytes() == (ROOT / "data" / name).read_bytes(), name
