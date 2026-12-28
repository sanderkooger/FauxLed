"""The typed loader returns exactly the shipped palettes, deeply immutable."""

import json
from dataclasses import FrozenInstanceError, asdict
from importlib.resources import files
from typing import Any

import pytest

from fauxled.manifest import Palette, PaletteStop, load_palettes


def shipped() -> list[dict[str, Any]]:
    raw = files("fauxled").joinpath("data", "palettes.json").read_bytes()
    entries: list[dict[str, Any]] = json.loads(raw)["palettes"]
    return entries


def test_palettes_are_typed_and_complete() -> None:
    palettes = load_palettes()
    stops = [stop for palette in palettes for stop in palette.stops or ()]

    assert isinstance(palettes, tuple)
    assert {type(palette) for palette in palettes} == {Palette}
    assert {type(stop) for stop in stops} == {PaletteStop}
    assert json.loads(json.dumps([asdict(p) for p in palettes])) == shipped()


def test_records_reject_assignment() -> None:
    palette = load_palettes()[13]
    assert palette.stops is not None

    with pytest.raises(FrozenInstanceError):
        palette.name = "Other"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        palette.stops[0].position = 1  # type: ignore[misc]


def test_records_are_immutable_all_the_way_down() -> None:
    # A list or dict anywhere inside a record would make it unhashable.
    assert len(set(load_palettes())) == 73
