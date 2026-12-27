"""Golden traces: what a native effect tells every lamp, and when, if all of them are in time.

A trace has a line for each command: the lamp, when it is told, when it has to be there, and in
which colour. There are no golden frames of these effects, because lamps do not show frames. If a
change is meant to alter an effect, look at a preview first, and then store the new traces with
``uv run python tests/test_golden_traces.py``.
"""

import json
from itertools import product
from pathlib import Path

import pytest
from bulbs import rig, steady

from fauxled.color import RGB
from fauxled.effect import Settings
from fauxled.native import DIRECTIONS, Course, Motion, Tint
from fauxled.natives import NATIVES

GOLDEN = Path(__file__).with_name("golden_traces.json")
# How long a colour stays at a lamp: usual, and so short that a fade takes several spots.
CASES = {
    f"{spec.name}, {seconds} s, {direction}": (spec, seconds, direction)
    for spec in NATIVES.values()
    for seconds, direction in product((4.0, 0.4), spec.directions or DIRECTIONS[:1])
    if seconds == 4.0 or spec.directions
}


def trace(name: str) -> list[str]:
    """Return the commands to a strip of five lamps for one and a half rounds, or the first 100."""
    spec, seconds, direction = CASES[name]
    look = Settings(color1=RGB(255, 80, 0), color2=RGB(0, 40, 120))
    on = Course(spec, look, Motion(seconds, direction), length=5, seed=1)
    events = rig(on, busy=steady(0.3)).run(1.5 * on.round * on.seconds_per_spot)
    return [
        f"{lamp} {round(departure, 3):g}-{round(arrival, 3):g} {told(target)}"
        for lamp, departure, arrival, target, *_ in events[:100]
    ]


def told(target: Tint) -> str:
    return f"#{bytes(target).hex()}" if isinstance(target, RGB) else f"{target.kelvin:.0f} K"


def golden() -> dict[str, list[str]]:
    traces: dict[str, list[str]] = json.loads(GOLDEN.read_text(encoding="utf-8"))
    return traces


def test_there_is_a_golden_trace_for_every_native_effect_and_direction() -> None:
    assert list(golden()) == [*CASES]


@pytest.mark.parametrize("name", CASES)
def test_a_native_effect_still_has_its_golden_trace(name: str) -> None:
    assert trace(name) == golden().get(name)


if __name__ == "__main__":
    new = {name: trace(name) for name in CASES}
    GOLDEN.write_text(json.dumps(new, indent=1) + "\n", encoding="utf-8")
