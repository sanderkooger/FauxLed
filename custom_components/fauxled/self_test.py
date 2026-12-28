"""The self-test: plays effects for a moment each and notes how the lights cope (H8)."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from time import monotonic
from typing import Any

from homeassistant.util import dt as dt_util

from fauxled.color import RGB
from fauxled.effect import SOLID
from fauxled.engine import Strip
from fauxled.playlist import Entry, Playlist

from .const import SEND_ONLY
from .fixture import Fixture

SWEEP_SECONDS = 2.0  # for each effect, if the user does not say how long

# What Solid shows meanwhile: each of these colours fades into the next, without a rest.
_FADE_MS = 1000
_COLORS = Playlist(
    tuple(
        Entry(SOLID, _FADE_MS, {"color1": color})
        for color in (RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255))
    ),
    crossfade_ms=_FADE_MS,
)

# Every frame is sent, skipped or dropped, as long as the light can be reached.
_COUNTERS = ("sent", "skipped", "dropped", "accepted", "answered", "failed")


class SelfTest:
    """The results of a sweep over the effects.

    A light passes an effect if it could be reached, answered at least one command and refused none.
    Frames that were dropped are no failure: that is how a slow light keeps up. In Send only, nobody
    waits for answers. Then it is enough that Home Assistant accepted a command, and the report has
    no number of answers.
    """

    def __init__(self, fixtures: Sequence[Fixture], delivery_mode: str) -> None:
        """Prepare a test of these lights in this mode."""
        self.effects: dict[str, bool] = {}
        self._fixtures = fixtures
        self._mode = delivery_mode
        self._wanted = "accepted" if delivery_mode == SEND_ONLY else "answered"
        self._failed: list[list[str]] = [[] for _ in fixtures]  # which effects each light failed

    def begin(self) -> None:
        """Count from here on."""
        self._started, self._begin = dt_util.utcnow(), monotonic()
        self._before = [_counters(fixture) for fixture in self._fixtures]
        for fixture in self._fixtures:
            fixture.latencies.clear()

    @contextmanager
    def effect(self, name: str) -> Iterator[None]:
        """Judge the lights by what happens while an effect plays."""
        before = [_counters(fixture) for fixture in self._fixtures]
        yield
        after = [_counters(fixture) for fixture in self._fixtures]
        passed = [
            fixture.ready
            and new[self._wanted] > old[self._wanted]
            and new["failed"] == old["failed"]
            for fixture, old, new in zip(self._fixtures, before, after, strict=True)
        ]
        self.effects[name] = all(passed)
        for effects, light_passed in zip(self._failed, passed, strict=True):
            if not light_passed:
                effects.append(name)

    def report(self) -> dict[str, Any]:
        """Return the results as plain JSON values."""
        lights = zip(self._fixtures, self._before, self._failed, strict=True)
        unknown = {"answered": None} if self._mode == SEND_ONLY else {}
        return {
            "passed": all(self.effects.values()),
            "started": self._started.isoformat(),
            "seconds": round(monotonic() - self._begin, 1),
            "delivery_mode": self._mode,
            "effects": self.effects,
            "lights": [
                {
                    "entity_id": fixture.entity_id,
                    "passed": not failed,
                    "failed_effects": failed,
                    "reachable": fixture.ready,
                    **{name: count - before[name] for name, count in _counters(fixture).items()},
                    **unknown,
                    "latency_ms": milliseconds(fixture.latency),
                    "max_latency_ms": milliseconds(max(fixture.latencies, default=None)),
                    "all_colors_shown": not fixture.clipped,
                    "last_error": fixture.last_error,
                }
                for fixture, before, failed in lights
            ],
        }


def show(strip: Strip, code: str) -> None:
    """Have a strip show an effect in such a way that its lights have something to do.

    Plain light would be a single command. Frames are for its fades, so that is what a test of Solid
    has to play. And a native effect comes to the lights one by one, which a test cannot wait for.
    """
    strip.select(code)
    strip.fill()
    if code == SOLID:
        strip.advance(0)  # the first colour has to have something to fade from
        usual, strip.crossfade_ms = strip.crossfade_ms, _FADE_MS
        strip.play(_COLORS)
        strip.crossfade_ms = usual


def milliseconds(seconds: float | None) -> int | None:
    """Return a time in whole milliseconds, the way reports and sensors show it."""
    return None if seconds is None else round(seconds * 1000)


def _counters(fixture: Fixture) -> dict[str, int]:
    return {name: getattr(fixture, name) for name in _COUNTERS}
