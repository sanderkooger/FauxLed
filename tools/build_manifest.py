#!/usr/bin/env python3
"""Generate FauxLed's effect and palette manifests from a WLED clone.

Usage: tools/build_manifest.py <wled_ref_dir> --out data/

Only names, metadata strings and palette colours are read. The same clone always gives the same
bytes. PARSE_NOTES.md explains each rule and how it was verified. Anything the rules do not
recognise is an error or an explicit null, never a guess.
"""

import argparse
import json
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from itertools import batched
from pathlib import Path

type Record = dict[str, object]

REPOSITORY = "wled/WLED"
FLAGS = frozenset("012vf")

META_NOTE = "Computed at run time; the reference defines no colour stops."
SIXTEEN_NOTE = "Sixteen evenly indexed colours; the reference gives no positions."
UNCLEAN_NOTE = "The reference's colour data for this slot could not be parsed cleanly."

# These patterns name the tables they look for; that is all they share with the WLED sources.
LITERAL_OR_COMMENT = re.compile(
    r"""  "(?:\\.|[^"\\\n])*"  |  '(?:\\.|[^'\\\n])+'  |  //[^\n]*  |  /\*.*?\*/  """,
    re.DOTALL | re.VERBOSE,
)
METADATA = re.compile(r'\b(_data_\w+)\s*\[\]\s*PROGMEM\s*=\s*"([^"\\]*)"\s*;')
REGISTRATION = re.compile(r"\bfxList\.add\(\s*(FX_MODE_\w+)\s*,\s*&\w+\s*,\s*(_data_\w+)\s*\)\s*;")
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


def dimension(flags: str | None) -> int | None:
    """Return 1 if the effect runs on a strip, 2 if it needs a matrix, None if undetermined."""
    if not flags:
        return 1  # WLED treats absent or empty flags as 1-D
    if not FLAGS.issuperset(flags):
        return None
    return 1 if "1" in flags else 2 if "2" in flags else None


def category(code: str, name: str) -> str | None:
    """Classify an effect; None when its code and its name disagree about the particle system."""
    if code == "FX_MODE_COPY":
        return "copy"
    by_code = code.startswith(("FX_MODE_PARTICLE", "FX_MODE_PS"))
    by_name = name.startswith("PS ")
    if by_code != by_name:
        return None
    return "particle" if by_code else "standard"


def parse_effects(source: str) -> list[Record]:
    """Return one record per live effect registration, in registry order."""
    source = strip_comments(source)
    metadata = _unique(METADATA.findall(source))
    registrations = REGISTRATION.findall(source)
    calls = source.count("fxList.add(")
    if not calls:
        raise ManifestError("no effect registrations found")
    if len(registrations) != calls:
        raise ManifestError(f"{calls - len(registrations)} unreadable registration(s)")

    effects = []
    for index, (code, symbol) in enumerate(registrations):
        if symbol not in metadata:
            raise ManifestError(f"{code} has no metadata string")
        effects.append(_effect(index, code, metadata[symbol]))
    return effects


def _effect(index: int, code: str, raw: str) -> Record:
    name, marker, rest = raw.partition("@")
    fields: list[str | None] = [*rest.split(";")] if marker else []
    if len(fields) > 5:
        raise ManifestError(f"{code} has more than five fields: {raw!r}")
    params, colors, palette, flags, defaults = fields + [None] * (5 - len(fields))
    return {
        "index": index,
        "code": code,
        "name": name,
        "metadata_raw": raw,
        "params_raw": _slots(params),
        "colors_raw": _slots(colors),
        "palette_raw": palette,
        "flags_raw": flags,
        "defaults_raw": defaults,
        "dimension": dimension(flags),
        "category": category(code, name),
    }


def _slots(field: str | None) -> list[str] | None:
    """Split a field on commas. Slot order carries meaning, so empty slots are kept."""
    if field is None:
        return None
    return field.split(",") if field else []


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
    """Write both manifests to a directory and return a one-paragraph summary."""
    source = clone / "wled00"
    if not (source / "FX.cpp").is_file():
        raise ManifestError(f"{clone} is not a WLED clone")

    def read(name: str) -> str:
        return (source / name).read_text(encoding="utf-8")

    effects = parse_effects(read("FX.cpp"))
    palettes = parse_palettes(
        read("FX_fcn.cpp"),
        read("palettes.cpp"),
        read("src/dependencies/fastled_slim/fastled_slim.h"),
    )
    reference: Record = {
        "reference_repository": REPOSITORY,
        "reference_commit": read_commit(clone),
    }
    out.mkdir(parents=True, exist_ok=True)
    for name, document in {
        "effects.json": reference | {"effects": effects},
        "palettes.json": reference | {"palettes": palettes},
    }.items():
        (out / name).write_text(render(document), encoding="utf-8", newline="\n")

    dimensions = Counter(effect["dimension"] for effect in effects)
    unclean = sum(palette["note"] == UNCLEAN_NOTE for palette in palettes)
    return (
        f"{len(effects)} effects: {dimensions[1]} 1-D, {dimensions[2]} 2-D, "
        f"{dimensions[None]} undetermined\n"
        f"{len(palettes)} palettes: {unclean} with unparsed colour data"
    )


def main(argv: Sequence[str] | None = None) -> None:
    """Run the command line."""
    parser = argparse.ArgumentParser(description="Generate FauxLed's manifests from a WLED clone.")
    parser.add_argument("wled_ref_dir", type=Path, help="WLED clone, or its wled00 directory")
    parser.add_argument("--out", type=Path, required=True, help="directory to write the JSON to")
    args = parser.parse_args(argv)

    clone = args.wled_ref_dir.resolve()
    try:
        print(build(clone.parent if clone.name == "wled00" else clone, args.out))
    except ManifestError as error:
        raise SystemExit(f"error: {error}") from error


if __name__ == "__main__":
    main()
