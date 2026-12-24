"""Measure how much processor time the engine takes to draw a frame.

    uv run python tools/bench_frame.py

It prints the time per frame for every effect and several strip lengths, and what that is as a share
of one core at 10 frames a second with 8 fixtures (K5). Sending the colours to the lights is not
part of it.
"""

import argparse
import platform
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import process_time_ns

from fauxled.effects import EFFECTS
from fauxled.engine import Strip
from fauxled.palette import Meta

LENGTHS = (1, 4, 8, 16, 32)
FPS = 10
ROUNDS = 5


def main(arguments: Sequence[str] | None = None) -> None:
    """Print the benchmark."""
    parser = argparse.ArgumentParser(description="Measure the time it takes to draw a frame.")
    parser.add_argument("--frames", type=int, default=200, help="per round (default: 200)")
    frames = parser.parse_args(arguments).frames
    print(f"Python {platform.python_version()} on {_processor()}\n")

    ms = time_per_frame("FX_MODE_RAINBOW_CYCLE", 32, 10 * frames)
    print(f"Rainbow, 32 fixtures, {ROUNDS} x {10 * frames} frames: {ms:.3f} ms per frame\n")

    print(f"{'ms per frame':24}" + "".join(f"{length:8}" for length in LENGTHS) + "  8 at 10 fps")
    cases = [(spec.meta.name, code, False) for code, spec in EFFECTS.items()]
    for name, code, busy in [*cases, ("Color Clouds, busiest", "FX_MODE_COLORCLOUDS", True)]:
        times = [time_per_frame(code, length, frames, busy=busy) for length in LENGTHS]
        columns = "".join(f"{ms:8.3f}" for ms in times)
        print(f"{name:24}{columns}{share(times[LENGTHS.index(8)]):11.2f} %")
    print("\nBusiest: during a crossfade, with the palette * Random Cycle.")


def time_per_frame(code: str, length: int, frames: int, *, busy: bool = False) -> float:
    """Return the processor time per frame in ms: the median of rounds that draw the same frames."""
    rounds = []
    for _ in range(ROUNDS):
        strip = Strip([str(i) for i in range(length)], crossfade_ms=sys.maxsize)
        if busy:
            strip.advance(0)  # now there is something to fade from, so the crossfade starts here
        strip.select(code)
        if busy:
            strip.settings = replace(strip.settings, palette=Meta.RANDOM_CYCLE)
        start = process_time_ns()
        for _ in range(frames):
            strip.advance(1000 / FPS)
        rounds.append((process_time_ns() - start) / frames / 1e6)
    return median(rounds)


def share(ms_per_frame: float) -> float:
    """Return the percentage of one core that drawing takes."""
    return ms_per_frame * FPS / 1000 * 100


def _processor() -> str:
    info = Path("/proc/cpuinfo")
    lines = info.read_text(encoding="utf-8").splitlines() if info.exists() else []
    names = [line.partition(": ")[2] for line in lines if line.startswith("model name")]
    return names[0] if names else platform.machine()


if __name__ == "__main__":
    main()
