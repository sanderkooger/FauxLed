"""Typed, read-only access to the manifests shipped with FauxLed.

Two describe WLED's effects and palettes: ``tools/build_manifest.py`` generates them and
``tools/PARSE_NOTES.md`` documents them. Fields ending in ``_raw`` hold WLED's metadata verbatim:
``None`` means WLED leaves the field out, an empty string or tuple means the field is there but
empty. The third says how far FauxLed is with each effect, and has the native ones too; see
``docs/parity.md``.
"""

import json
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from typing import Any, Literal


@dataclass(frozen=True, slots=True)
class Effect:
    """One effect registered in the WLED reference."""

    index: int  # position in WLED's registry, which is not WLED's numeric effect ID
    code: str
    name: str
    metadata_raw: str
    params_raw: tuple[str, ...] | None
    colors_raw: tuple[str, ...] | None
    palette_raw: str | None
    flags_raw: str | None
    defaults_raw: str | None
    dimension: Literal[1, 2] | None  # 1: runs on a strip, 2: needs a matrix, None: undetermined
    category: Literal["standard", "particle", "copy"] | None


@dataclass(frozen=True, slots=True)
class PaletteStop:
    """One colour of a palette, exactly as WLED stores it (no gamma conversion)."""

    position: int | None  # 0-255; None for the sixteen-colour palettes, which have no positions
    rgb: tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class Palette:
    """One WLED palette slot; the index is WLED's palette ID."""

    index: int
    name: str
    kind: Literal["meta", "gradient"]
    stops: tuple[PaletteStop, ...] | None
    note: str | None


@dataclass(frozen=True, slots=True)
class Parity:
    """Which family an effect belongs to, what it is called, and how far FauxLed is with it."""

    code: str
    name: str  # as WLED has it, unless it is a native effect
    family: Literal["solid", "native", "wled"]  # Solid is one of WLED's, but suits both
    shown: str  # the name that people see, also if FauxLed does not have the effect yet
    status: Literal["implemented", "planned", "partial", "out_of_scope"]
    # Why it is not simply one of the effects that FauxLed has or will get next.
    reason: Literal["2d", "audio", "copy-segment", "particle", "undetermined-dimension"] | None


@cache
def load_effects() -> tuple[Effect, ...]:
    """Return every effect registered in the WLED reference, in registry order."""
    return tuple(Effect(**_frozen(record)) for record in _records("effects.json", "effects"))


@cache
def load_palettes() -> tuple[Palette, ...]:
    """Return every built-in WLED palette, in slot order."""
    palettes = []
    for record in _records("palettes.json", "palettes"):
        if record["stops"] is not None:
            record["stops"] = [PaletteStop(**_frozen(stop)) for stop in record["stops"]]
        palettes.append(Palette(**_frozen(record)))
    return tuple(palettes)


@cache
def load_parity() -> tuple[Parity, ...]:
    """Return the status of every effect: Solid, the native ones, and WLED's in registry order."""
    return tuple(Parity(**record) for record in _records("parity.json", "effects"))


def _frozen(record: dict[str, Any]) -> dict[str, Any]:
    """Return the record with its lists turned into tuples."""
    return {key: tuple(v) if isinstance(v, list) else v for key, v in record.items()}


def _records(name: str, key: str) -> list[dict[str, Any]]:
    text = files("fauxled").joinpath("data", name).read_text(encoding="utf-8")
    records: list[dict[str, Any]] = json.loads(text)[key]
    return records
