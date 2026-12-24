"""The typed loaders return exactly the shipped data, deeply immutable."""

import json
from dataclasses import FrozenInstanceError, asdict
from importlib.resources import files
from typing import Any

import pytest

from fauxled.manifest import Effect, Palette, PaletteStop, load_effects, load_palettes


def shipped(name: str, key: str) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = json.loads(
        files("fauxled").joinpath("data", name).read_bytes()
    )[key]
    return entries


def test_effects_are_typed_and_complete() -> None:
    effects = load_effects()

    assert isinstance(effects, tuple)
    assert {type(effect) for effect in effects} == {Effect}
    assert json.loads(json.dumps([asdict(e) for e in effects])) == shipped(
        "effects.json", "effects"
    )


def test_palettes_are_typed_and_complete() -> None:
    palettes = load_palettes()
    stops = [stop for palette in palettes for stop in palette.stops or ()]

    assert isinstance(palettes, tuple)
    assert {type(palette) for palette in palettes} == {Palette}
    assert {type(stop) for stop in stops} == {PaletteStop}
    assert json.loads(json.dumps([asdict(p) for p in palettes])) == shipped(
        "palettes.json", "palettes"
    )


def test_records_reject_assignment() -> None:
    effect, palette = load_effects()[2], load_palettes()[13]
    assert palette.stops is not None

    with pytest.raises(FrozenInstanceError):
        effect.name = "Other"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        palette.name = "Other"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        palette.stops[0].position = 1  # type: ignore[misc]


def test_records_are_immutable_all_the_way_down() -> None:
    # A list or dict anywhere inside a record would make it unhashable.
    assert len(set(load_effects())) == 219
    assert len(set(load_palettes())) == 73
