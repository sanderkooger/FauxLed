"""Golden traces: what a native effect tells every lamp, and when, if all of them are in time.

A trace has a line for each tick, with whatever the lamps are told in it: the number of the lamp,
its colour, its brightness of 255, and the seconds that it takes. A brightness of 0 switches it off.
Whatever a line leaves out stays as it is. There are no golden frames of these effects, because
lamps do not show frames. If a change is meant to alter an effect, look at a preview first, and then
store the new traces with ``uv run python tests/test_golden_traces.py``.
"""

import json
from pathlib import Path

import pytest
from backends import house

from fauxled.color import RGB
from fauxled.driver import Command
from fauxled.natives import NATIVES

GOLDEN = Path(__file__).with_name("golden_traces.json")
TICKS = 40
# A glide at the usual pace, and a snap at twice of it.
CASES = {
    f"{spec.name}, {seconds} s, intensity {intensity}, {direction}": (
        spec.name,
        {"seconds_per_spot": seconds, "intensity": intensity, "direction": direction},
    )
    for spec in NATIVES.values()
    for seconds, intensity in ((1.0, 0), (0.5, 255))
    for direction in spec.directions
}


def line(lamp: int, command: Command) -> str:
    color = command.color and f"#{bytes(command.color).hex()}"
    level = None if command.level is None else f"{command.level * 255:.0f}"
    return " ".join(filter(None, (f"{lamp}:", color, level, f"{command.transition:g}s")))


def trace(name: str) -> list[str]:
    """Return the commands to a strip of five lamps in its first ticks."""
    effect, controls = CASES[name]
    show = house(effect, seed=1, color1=RGB(255, 80, 0), color2=RGB(120, 0, 0), **controls)
    seconds = show.strip.motion.seconds_per_spot
    show.run(TICKS * seconds - 0.01)
    return [
        ", ".join(line(lamp, command) for lamp, told in enumerate(lamps) for command in told)
        for lamps in show.ticks(seconds, TICKS)
    ]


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
