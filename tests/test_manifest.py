"""The shipped manifests, checked against facts read by hand from the pinned WLED reference."""

import hashlib
import json
from collections import Counter
from importlib.resources import files
from typing import Any

import pytest

REFERENCE_COMMIT = "8122976c6c2acfe03bd150af198edee12ea3be12"

# SHA-256 of the canonical serialisation. Update only together with a deliberate regeneration.
GOLDEN_SHA256 = {
    "effects.json": "008ad41c8b44424c210204fdd6428b6d5e03f1fd737cfba47dceebf81a3b6316",
    "palettes.json": "76efafd0aae455b5665090c689e325043e8dfc4071a8162fb0377a43c47161a0",
}

META_PALETTES = [
    "Default",
    "* Random Cycle",
    "* Color 1",
    "* Colors 1&2",
    "* Color Gradient",
    "* Colors Only",
]
# fmt: off
GRADIENT_PALETTES = [
    "Party", "Cloud", "Lava", "Ocean", "Forest", "Rainbow", "Rainbow Bands", "Sunset",
    "Rivendell", "Breeze", "Red & Blue", "Yellowout", "Analogous", "Splash", "Pastel",
    "Sunset 2", "Beach", "Vintage", "Departure", "Landscape", "Beech", "Sherbet", "Hult",
    "Hult 64", "Drywet", "Jul", "Grintage", "Rewhi", "Tertiary", "Fire", "Icefire", "Cyane",
    "Light Pink", "Autumn", "Magenta", "Magred", "Yelmag", "Yelblu", "Orange & Teal",
    "Tiamat", "April Night", "Orangery", "C9", "Sakura", "Aurora", "Atlantica", "C9 2",
    "C9 New", "Temperature", "Aurora 2", "Retro Clown", "Candy", "Toxy Reaf", "Fairy Reaf",
    "Semi Blue", "Pink Candy", "Red Reaf", "Aqua Flash", "Yelblu Hot", "Lite Light",
    "Red Flash", "Blink Red", "Red Shift", "Red Tide", "Candy2", "Traffic Light", "Fireworks",
]
# fmt: on


def shipped(name: str) -> dict[str, Any]:
    document: dict[str, Any] = json.loads(files("fauxled").joinpath("data", name).read_bytes())
    return document


@pytest.fixture(scope="module")
def effects() -> dict[str, dict[str, Any]]:
    """Return the shipped effects by name, in registry order."""
    return {effect["name"]: effect for effect in shipped("effects.json")["effects"]}


@pytest.fixture(scope="module")
def palettes() -> list[dict[str, Any]]:
    """Return the shipped palettes in slot order."""
    entries: list[dict[str, Any]] = shipped("palettes.json")["palettes"]
    return entries


@pytest.mark.parametrize("name", sorted(GOLDEN_SHA256))
def test_file_is_canonical_and_matches_its_golden_hash(name: str) -> None:
    raw = files("fauxled").joinpath("data", name).read_bytes()
    canonical = json.dumps(json.loads(raw), ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    assert raw == canonical.encode()
    assert hashlib.sha256(raw).hexdigest() == GOLDEN_SHA256[name]


@pytest.mark.parametrize("name", sorted(GOLDEN_SHA256))
def test_reference_is_recorded(name: str) -> None:
    assert shipped(name)["reference_repository"] == "wled/WLED"
    assert shipped(name)["reference_commit"] == REFERENCE_COMMIT


def test_there_are_219_effects_in_registry_order() -> None:
    # Not 220: a line count of the registry also counts one commented-out registration
    # (see tools/PARSE_NOTES.md, "Effect count").
    entries = shipped("effects.json")["effects"]

    assert len(entries) == 219
    assert [entry["index"] for entry in entries] == list(range(219))
    assert [entry["name"] for entry in entries[:3]] == ["Solid", "Copy Segment", "Blink"]
    assert entries[-1]["name"] == "PS Springy"


def test_effect_names_and_codes_are_unique_and_not_empty() -> None:
    entries = shipped("effects.json")["effects"]

    for field in ("name", "code"):
        values = [entry[field] for entry in entries]
        assert all(value.strip() for value in values)
        assert len(set(values)) == len(values)


def test_raw_fields_reassemble_into_the_metadata(effects: dict[str, dict[str, Any]]) -> None:
    for effect in effects.values():
        params, colors = effect["params_raw"], effect["colors_raw"]
        fields = [
            None if params is None else ",".join(params),
            None if colors is None else ",".join(colors),
            effect["palette_raw"],
            effect["flags_raw"],
            effect["defaults_raw"],
        ]
        present = [field for field in fields if field is not None]
        rebuilt = effect["name"] + ("@" + ";".join(present) if present else "")
        assert rebuilt == effect["metadata_raw"]


def test_dimension_classes_cover_every_effect(effects: dict[str, dict[str, Any]]) -> None:
    split = Counter(effect["dimension"] for effect in effects.values())
    print(f"dimension split: 1-D {split[1]}, 2-D {split[2]}, undetermined {split[None]}")

    assert split[1] + split[2] + split[None] == len(effects)
    assert split == {1: 164, 2: 54, None: 1}


def test_category_classes_cover_every_effect(effects: dict[str, dict[str, Any]]) -> None:
    split = Counter(effect["category"] for effect in effects.values())
    particle = Counter(e["dimension"] for e in effects.values() if e["category"] == "particle")

    assert split == {"standard": 187, "particle": 31, "copy": 1}
    assert particle == {1: 15, 2: 16}


# Hard rule 6: every parse rule is verified on at least three entries read by hand.
@pytest.mark.parametrize(
    ("name", "field", "expected"),
    [
        ("Blink", "params_raw", ["!", "Duty cycle"]),
        ("Chase", "params_raw", ["!", "Width"]),
        (
            "Dissolve",
            "params_raw",
            ["Repeat speed", "Dissolve speed", "", "", "", "Random", "Complete"],
        ),
        ("Rocktaves", "params_raw", []),
        ("Solid", "params_raw", None),
        ("Oscillate", "params_raw", None),
        ("Running Dual", "colors_raw", ["L", "!", "R"]),
        ("Two Dots", "colors_raw", ["1", "2", "Bg"]),
        ("Akemi", "colors_raw", ["Head palette", "Arms & Legs", "Eyes & Mouth"]),
        ("Rainbow", "colors_raw", []),
        ("Blink", "palette_raw", "!"),
        ("Akemi", "palette_raw", "Face palette"),
        ("Matrix", "palette_raw", ""),
        ("Blink", "flags_raw", "01"),
        ("Rain", "flags_raw", "12"),
        ("Matrix", "flags_raw", "2"),
        ("Pixels", "flags_raw", "1v"),
        ("Twinkle", "flags_raw", ""),
        ("Rainbow", "flags_raw", None),
        ("Rain", "defaults_raw", "ix=128,pal=0"),
        ("Juggle", "defaults_raw", "sx=64,ix=128"),
        ("Candle", "defaults_raw", "sx=96,ix=224,pal=0"),
        ("Sindots", "defaults_raw", ""),
        ("Blink", "defaults_raw", None),
        # flags say 1-D capable
        ("Blink", "dimension", 1),
        ("Meteor", "dimension", 1),
        ("Rain", "dimension", 1),
        # no flags: 1-D is WLED's default
        ("Rainbow", "dimension", 1),
        ("Scan", "dimension", 1),
        ("Twinkle", "dimension", 1),
        # flags say 2-D only
        ("Matrix", "dimension", 2),
        ("Game Of Life", "dimension", 2),
        ("PS Fire", "dimension", 2),
        ("PS Fire", "category", "particle"),
        ("PS Chase", "category", "particle"),
        ("PS Springy", "category", "particle"),
        ("Copy Segment", "category", "copy"),
        ("Rainbow", "category", "standard"),
    ],
)
def test_known_effect_fields(
    effects: dict[str, dict[str, Any]], name: str, field: str, expected: object
) -> None:
    assert effects[name][field] == expected


def test_malformed_flags_stay_raw_and_undetermined(effects: dict[str, dict[str, Any]]) -> None:
    undetermined = [e["name"] for e in effects.values() if e["dimension"] is None]

    assert undetermined == ["Flow Stripe"]
    assert effects["Flow Stripe"]["flags_raw"] == "pal=11"
    assert effects["Flow Stripe"]["defaults_raw"] is None


def test_palettes_match_the_reference_order(palettes: list[dict[str, Any]]) -> None:
    assert len(palettes) == 73
    assert [palette["index"] for palette in palettes] == list(range(73))
    assert [palette["name"] for palette in palettes] == META_PALETTES + GRADIENT_PALETTES
    assert [p["name"] for p in palettes if p["kind"] == "meta"] == META_PALETTES
    assert [p["name"] for p in palettes if p["kind"] == "gradient"] == GRADIENT_PALETTES


def test_every_gradient_palette_has_stops(palettes: list[dict[str, Any]]) -> None:
    assert [p["stops"] for p in palettes[:6]] == [None] * 6

    for palette in palettes[6:13]:
        assert [stop["position"] for stop in palette["stops"]] == [None] * 16, palette["name"]

    for palette in palettes[13:]:
        positions = [stop["position"] for stop in palette["stops"]]
        assert positions == sorted(positions), palette["name"]
        assert (positions[0], positions[-1]) == (0, 255), palette["name"]

    channels = [c for p in palettes[6:] for stop in p["stops"] for c in stop["rgb"]]
    assert all(0 <= channel <= 255 for channel in channels)


def test_null_stops_and_missing_positions_are_explained(palettes: list[dict[str, Any]]) -> None:
    for palette in palettes:
        incomplete = palette["stops"] is None or palette["stops"][0]["position"] is None
        assert bool(palette["note"]) == incomplete, palette["name"]


@pytest.mark.parametrize(
    ("index", "name", "count", "samples"),
    [
        (6, "Party", 16, {0: (None, "9b00d5"), 15: (None, "0032fc")}),
        (7, "Cloud", 16, {0: (None, "0000ff"), 10: (None, "87ceeb"), 13: (None, "ffffff")}),
        (12, "Rainbow Bands", 16, {0: (None, "ff0000"), 1: (None, "000000")}),
        (13, "Sunset", 7, {0: (0, "b50000"), 3: (85, "d3554d"), 6: (255, "0000cf")}),
        (45, "Tiamat", 11, {1: (33, "020523"), 10: (255, "fff9ff")}),
        (64, "Yelblu Hot", 7, {0: (0, "2b1e39"), 6: (255, "f6f71b")}),
        (72, "Fireworks", 14, {0: (0, "ff2800"), 13: (255, "ffffb4")}),
        # The reference names slots 22 and 26 the other way round from its colour tables. Stops
        # follow the slot, because that is how WLED looks them up. Not a bug to fix here.
        (22, "Beach", 15, {0: (0, "fffeec"), 4: (28, "c0c37c"), 5: (28, "b0ffe7")}),
        (26, "Beech", 6, {0: (0, "0c2d00"), 5: (255, "052707")}),
    ],
)
def test_known_palette_stops(
    palettes: list[dict[str, Any]],
    index: int,
    name: str,
    count: int,
    samples: dict[int, tuple[int | None, str]],
) -> None:
    palette = palettes[index]
    stops = palette["stops"]

    assert palette["name"] == name
    assert len(stops) == count
    assert {i: (stops[i]["position"], bytes(stops[i]["rgb"]).hex()) for i in samples} == samples
