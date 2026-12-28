"""Typed, read-only access to the palettes shipped with FauxLed.

They are WLED's, and after them come FauxLed's own. ``tools/build_manifest.py`` generates the
manifest and ``tools/PARSE_NOTES.md`` documents it.
"""

import json
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from typing import Any, Literal


@dataclass(frozen=True, slots=True)
class PaletteStop:
    """One colour of a palette; WLED's are exactly as WLED stores them (no gamma conversion)."""

    position: int | None  # 0-255; None for the sixteen-colour palettes, which have no positions
    rgb: tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class Palette:
    """One palette. Strips save its index, and for one of WLED's that is its ID there."""

    index: int
    name: str
    kind: Literal["meta", "gradient"]
    stops: tuple[PaletteStop, ...] | None
    note: str | None


@cache
def load_palettes() -> tuple[Palette, ...]:
    """Return every built-in palette: WLED's in slot order, and then FauxLed's own."""
    text = files("fauxled").joinpath("data", "palettes.json").read_text(encoding="utf-8")
    palettes = []
    for record in json.loads(text)["palettes"]:
        if record["stops"] is not None:
            record["stops"] = [PaletteStop(**_frozen(stop)) for stop in record["stops"]]
        palettes.append(Palette(**_frozen(record)))
    return tuple(palettes)


def _frozen(record: dict[str, Any]) -> dict[str, Any]:
    """Return the record with its lists turned into tuples."""
    return {key: tuple(v) if isinstance(v, list) else v for key, v in record.items()}
