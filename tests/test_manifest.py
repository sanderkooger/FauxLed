"""The shipped palettes, checked against facts read by hand from the pinned WLED reference.

Behind them are the ones that are FauxLed's own.
"""

import hashlib
import json
from importlib.resources import files
from typing import Any

import pytest

REFERENCE_COMMIT = "8122976c6c2acfe03bd150af198edee12ea3be12"

# SHA-256 of the canonical serialisation. Update only together with a deliberate regeneration.
GOLDEN_SHA256 = "3d77266d01cc2124171767271348542ce7c332c17d1d0195faced9b794ef5335"
# The same without FauxLed's own palettes: what the reference gives. That was the whole file until
# version 0.7.0, so WLED's palettes are still what they were.
REFERENCE_SHA256 = "76efafd0aae455b5665090c689e325043e8dfc4071a8162fb0377a43c47161a0"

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
WLEDS_PALETTES = META_PALETTES + GRADIENT_PALETTES
# Strips have saved the number of a palette, so each of these keeps its place.
OWN_PALETTES = ["Christmas"]


def shipped() -> dict[str, Any]:
    raw = files("fauxled").joinpath("data", "palettes.json").read_bytes()
    document: dict[str, Any] = json.loads(raw)
    return document


@pytest.fixture(scope="module")
def palettes() -> list[dict[str, Any]]:
    """Return the shipped palettes in slot order."""
    entries: list[dict[str, Any]] = shipped()["palettes"]
    return entries


def canonical(document: dict[str, Any]) -> bytes:
    text = json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    return text.encode()


def test_file_is_canonical_and_matches_its_golden_hash() -> None:
    raw = files("fauxled").joinpath("data", "palettes.json").read_bytes()

    assert raw == canonical(json.loads(raw))
    assert hashlib.sha256(raw).hexdigest() == GOLDEN_SHA256


def test_wleds_palettes_are_what_the_reference_gives() -> None:
    document = shipped()
    document["palettes"] = document["palettes"][: len(WLEDS_PALETTES)]

    assert hashlib.sha256(canonical(document)).hexdigest() == REFERENCE_SHA256


def test_reference_is_recorded() -> None:
    assert shipped()["reference_repository"] == "wled/WLED"
    assert shipped()["reference_commit"] == REFERENCE_COMMIT


def test_the_palettes_are_the_only_data_that_is_shipped() -> None:
    assert [path.name for path in files("fauxled").joinpath("data").iterdir()] == ["palettes.json"]


def test_palettes_match_the_reference_order(palettes: list[dict[str, Any]]) -> None:
    assert len(palettes) == 74
    assert len(WLEDS_PALETTES) == 73
    assert [palette["index"] for palette in palettes] == list(range(74))
    assert [palette["name"] for palette in palettes] == WLEDS_PALETTES + OWN_PALETTES
    assert [p["name"] for p in palettes if p["kind"] == "meta"] == META_PALETTES
    assert [p["name"] for p in palettes if p["kind"] == "gradient"] == (
        GRADIENT_PALETTES + OWN_PALETTES
    )


def test_christmas_is_red_and_green_and_says_whose_it_is(palettes: list[dict[str, Any]]) -> None:
    red, green = [255, 0, 0], [0, 128, 0]

    assert palettes[73] == {
        "index": 73,
        "name": "Christmas",
        "kind": "gradient",
        "note": "FauxLed's own; the reference does not have it.",
        "stops": [
            {"position": 0, "rgb": red},
            {"position": 51, "rgb": green},
            {"position": 102, "rgb": red},
            {"position": 153, "rgb": green},
            {"position": 204, "rgb": red},
            {"position": 255, "rgb": green},
        ],
    }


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
        own = palette["name"] in OWN_PALETTES
        assert bool(palette["note"]) == (incomplete or own), palette["name"]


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
