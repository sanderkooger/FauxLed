"""The self-test: plays every effect for a moment and notes how the lights cope (H8)."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from .fixture import Fixture

SWEEP_SECONDS = 2.0  # for each effect

_COUNTERS = ("sent", "answered", "dropped", "failed")


class SelfTest:
    """The results of a sweep over the effects.

    A light passes an effect if it could be reached, answered at least one command and refused none.
    Frames that were dropped are no failure: that is how a slow light keeps up.
    """

    def __init__(self, fixtures: Sequence[Fixture]) -> None:
        """Start a test of these lights."""
        self.effects: dict[str, bool] = {}
        self._fixtures = fixtures
        self._started = dt_util.utcnow()
        self._ended: datetime | None = None
        self._before = [_counters(fixture) for fixture in fixtures]
        self._passed = [True] * len(fixtures)
        for fixture in fixtures:
            fixture.latencies.clear()

    @contextmanager
    def effect(self, name: str) -> Iterator[None]:
        """Judge the lights by what happens while an effect plays."""
        before = [_counters(fixture) for fixture in self._fixtures]
        yield
        after = [_counters(fixture) for fixture in self._fixtures]
        passed = [
            fixture.ready and new["answered"] > old["answered"] and new["failed"] == old["failed"]
            for fixture, old, new in zip(self._fixtures, before, after, strict=True)
        ]
        self.effects[name] = all(passed)
        self._passed = [a and b for a, b in zip(self._passed, passed, strict=True)]

    def report(self) -> dict[str, Any]:
        """Return the results as plain JSON values."""
        lights = zip(self._fixtures, self._before, self._passed, strict=True)
        return {
            "passed": all(self._passed),
            "started": self._started.isoformat(),
            "seconds": round((dt_util.utcnow() - self._started).total_seconds(), 1),
            "effects": self.effects,
            "lights": [
                {
                    "entity_id": fixture.entity_id,
                    "passed": passed,
                    "reachable": fixture.ready,
                    **{name: count - before[name] for name, count in _counters(fixture).items()},
                    "latency_ms": milliseconds(fixture.latency),
                    "max_latency_ms": milliseconds(max(fixture.latencies, default=None)),
                    "all_colors_shown": not fixture.clipped,
                    "last_error": fixture.last_error,
                }
                for fixture, before, passed in lights
            ],
        }


def milliseconds(seconds: float | None) -> int | None:
    """Return a time in whole milliseconds, the way reports and sensors show it."""
    return None if seconds is None else round(seconds * 1000)


def _counters(fixture: Fixture) -> dict[str, int]:
    return {name: getattr(fixture, name) for name in _COUNTERS}
