#!/usr/bin/env python3
"""Generate FauxLed's manifest of palettes: WLED's, from a WLED clone, and then FauxLed's own.

Usage: tools/build_manifest.py <wled_ref_dir> --out data/

Only the names and the colours of the palettes are read, and no file with effects is opened. The
same clone always gives the same bytes. PARSE_NOTES.md explains each rule and how it was verified.
Anything the rules do not recognise is an error or an explicit null, never a guess.
"""

import argparse
import json
import re
from collections.abc import Iterable, Sequence
from itertools import batched
from pathlib import Path

type Record = dict[str, object]

REPOSITORY = "wled/WLED"

META_NOTE = "Computed at run time; the reference defines no colour stops."
SIXTEEN_NOTE = "Sixteen evenly indexed colours; the reference gives no positions."
UNCLEAN_NOTE = "The reference's colour data for this slot could not be parsed cleanly."
OWN_NOTE = "FauxLed's own; the reference does not have it."

# FauxLed's own palettes, as rows of position, red, green and blue. A strip saves the number of its
# palette, so a new one comes last here, and none of them ever gets another number.
OWN_PALETTES = {
    "Christmas": (
        (0, 255, 0, 0),
        (51, 0, 128, 0),
        (102, 255, 0, 0),
        (153, 0, 128, 0),
        (204, 255, 0, 0),
        (255, 0, 128, 0),
    ),
}

# These patterns name the tables they look for; that is all they share with the WLED sources.
LITERAL_OR_COMMENT = re.compile(
    r"""  "(?:\\.|[^"\\\n])*"  |  '(?:\\.|[^'\\\n])+'  |  //[^\n]*  |  /\*.*?\*/  """,
    re.DOTALL | re.VERBOSE,
)
PALETTE_NAMES = re.compile(
    r'\bJSON_palette_names\[\]\s*PROGMEM\s*=\s*R"([^()\s]*)\((.*?)\)\1"', re.S
)
ARRAY = re.compile(r"\b(\w+)\s*(?:\[\])?\s*PROGMEM\s*=\s*\{([^{}]*)\}\s*;")
NAMED_COLOR = re.compile(r"\b(\w+)\s*=\s*0x([0-9A-Fa-f]{6})\b")


class ManifestError(ValueError):
    """The reference does not have the shape the parse rules were verified on."""


def strip_comments(source: str) -> str:
    """Replace each C++ comment with a space, leaving string and character literals alone."""
    return LITERAL_OR_COMMENT.sub(lambda m: m[0] if m[0][0] in "\"'" else " ", source)


def parse_palettes(names_source: str, palettes_source: str, colors_source: str) -> list[Record]:
    """Return one record per palette slot, pairing names with colour tables by slot as WLED does."""
    match = PALETTE_NAMES.search(names_source)
    if not match:
        raise ManifestError("palette names not found")
    names = json.loads(match[2])
    arrays = _unique(ARRAY.findall(strip_comments(palettes_source)))
    colors = dict(NAMED_COLOR.findall(strip_comments(colors_source)))

    slots: list[tuple[str, list[Record] | None, str | None]] = []
    for symbol in _items(arrays.get("fastledPalettes", "")):
        stops = _sixteen_colors(arrays.get(symbol.removeprefix("&"), ""), colors)
        slots.append(("gradient", stops, SIXTEEN_NOTE if stops else UNCLEAN_NOTE))
    for symbol in _items(arrays.get("gGradientPalettes", "")):
        stops = _gradient(arrays.get(symbol, ""))
        slots.append(("gradient", stops, None if stops else UNCLEAN_NOTE))
    if not slots or len(slots) > len(names):
        raise ManifestError(f"{len(slots)} colour tables do not fit {len(names)} palette names")

    # The names that come before the first colour table are the palettes WLED computes.
    slots = [("meta", None, META_NOTE)] * (len(names) - len(slots)) + slots
    return [
        {"index": index, "name": name, "kind": kind, "stops": stops, "note": note}
        for index, (name, (kind, stops, note)) in enumerate(zip(names, slots, strict=True))
    ]


def own_palettes(first: int) -> list[Record]:
    """Return a record for each of FauxLed's own palettes; ``first`` is the number of the first."""
    return [
        {
            "index": index,
            "name": name,
            "kind": "gradient",
            "stops": [{"position": position, "rgb": rgb} for position, *rgb in rows],
            "note": OWN_NOTE,
        }
        for index, (name, rows) in enumerate(OWN_PALETTES.items(), start=first)
    ]


def _sixteen_colors(body: str, colors: dict[str, str]) -> list[Record] | None:
    """Read sixteen named or hexadecimal colours; None unless every one is understood."""
    codes = [
        colors.get(item.removeprefix("CRGB::"), item.removeprefix("0x")) for item in _items(body)
    ]
    if len(codes) != 16 or not all(re.fullmatch("[0-9A-Fa-f]{6}", code) for code in codes):
        return None
    return [{"position": None, "rgb": list(bytes.fromhex(code))} for code in codes]


def _gradient(body: str) -> list[Record] | None:
    """Read (position, red, green, blue) rows; None unless they cleanly span 0 to 255."""
    items = _items(body)
    if not items or len(items) % 4 or not all(i.isdecimal() and int(i) <= 255 for i in items):
        return None
    rows = list(batched(map(int, items), 4, strict=True))
    positions = [row[0] for row in rows]
    # Equal neighbours are valid: they are hard colour edges.
    if positions != sorted(positions) or (positions[0], positions[-1]) != (0, 255):
        return None
    return [{"position": position, "rgb": rgb} for position, *rgb in rows]


def _items(body: str) -> list[str]:
    return [item.strip() for item in body.split(",") if item.strip()]


def _unique(pairs: Iterable[tuple[str, str]]) -> dict[str, str]:
    table: dict[str, str] = {}
    for symbol, value in pairs:
        if symbol in table:
            raise ManifestError(f"{symbol} is defined more than once")
        table[symbol] = value
    return table


def read_commit(clone: Path) -> str:
    """Return the commit a clone has checked out, without needing git."""
    git = clone / ".git"
    try:
        commit = (git / "HEAD").read_text(encoding="utf-8").strip()
        if commit.startswith("ref: "):
            ref = commit.removeprefix("ref: ")
            if (git / ref).is_file():
                commit = (git / ref).read_text(encoding="utf-8").strip()
            else:
                packed = (git / "packed-refs").read_text(encoding="utf-8").splitlines()
                commit = next(line.split()[0] for line in packed if line.endswith(f" {ref}"))
    except (OSError, StopIteration):
        commit = ""
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ManifestError(f"cannot determine the commit checked out in {clone}")
    return commit


def render(document: Record) -> str:
    """Return the canonical serialisation: sorted keys, two-space indent, final newline."""
    return json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def build(clone: Path, out: Path) -> str:
    """Write the manifest to a directory and return a summary of one line."""
    source = clone / "wled00"
    if not (source / "palettes.cpp").is_file():
        raise ManifestError(f"{clone} is not a WLED clone")

    def read(name: str) -> str:
        return (source / name).read_text(encoding="utf-8")

    palettes = parse_palettes(
        read("FX_fcn.cpp"),
        read("palettes.cpp"),
        read("src/dependencies/fastled_slim/fastled_slim.h"),
    )
    palettes += own_palettes(len(palettes))
    document: Record = {
        "reference_repository": REPOSITORY,
        "reference_commit": read_commit(clone),
        "palettes": palettes,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "palettes.json").write_text(render(document), encoding="utf-8", newline="\n")

    unclean = sum(palette["note"] == UNCLEAN_NOTE for palette in palettes)
    return f"{len(palettes)} palettes: {unclean} with unparsed colour data"


def main(argv: Sequence[str] | None = None) -> None:
    """Run the command line."""
    parser = argparse.ArgumentParser(description="Generate FauxLed's manifest from a WLED clone.")
    parser.add_argument("wled_ref_dir", type=Path, help="WLED clone, or its wled00 directory")
    parser.add_argument("--out", type=Path, required=True, help="directory for palettes.json")
    args = parser.parse_args(argv)

    clone = args.wled_ref_dir.resolve()
    try:
        print(build(clone.parent if clone.name == "wled00" else clone, args.out))
    except ManifestError as error:
        raise SystemExit(f"error: {error}") from error


if __name__ == "__main__":
    main()
