"""Playlists: looks that a strip shows one after another, each for a while (H3).

A playlist is a plan and never changes. The strip keeps where it is in it, and carries it out. What
it can do and what it leaves out is explained in docs/adr/0007.
"""

from bisect import bisect_right
from collections.abc import Mapping, Set
from dataclasses import dataclass, field, fields
from itertools import accumulate
from typing import Any, Self

from fauxled.catalogue import find, find_saved
from fauxled.effect import Settings, from_json, to_json
from fauxled.native import Motion

MAX_ENTRIES = 100
# The shortest time keeps a playlist from flashing by itself, whatever is in it. The longest is a
# day: what depends on the calendar is a job for an automation.
MIN_MS, MAX_MS = 1000, 86_400_000

_MOTION = frozenset(control.name for control in fields(Motion))
_CONTROLS = _MOTION | {control.name for control in fields(Settings)}
# The controls that went with the effects of WLED. Playlists from before may have saved them.
_GONE = {"speed", "custom1", "custom2", "custom3", "check1", "check2", "check3"}


@dataclass(frozen=True, slots=True)
class Entry:
    """A complete look, and how long it stays.

    Raises ``ValueError`` for an effect, a time or a control that does not exist.
    """

    effect: str  # its code; a name will do as well, and turns into the code
    ms: int = 10_000  # of real time, whatever the master speed; the default is WLED's
    changes: Mapping[str, Any] = field(default_factory=dict)  # controls that are not as usual
    settings: Settings = field(init=False)  # the palette and the colours
    motion: Motion = field(init=False)  # and all that native effects have besides

    def __post_init__(self) -> None:
        """Check every value and work out the look.

        A control that is not mentioned is as it is at first. So an entry looks the same in every
        round, whatever was shown before it.
        """
        if not _is_whole(self.ms, MIN_MS, MAX_MS):
            raise ValueError(f"an entry lasts a whole number of ms, from {MIN_MS} to {MAX_MS}")
        if unknown := self.changes.keys() - _CONTROLS:
            raise ValueError(f"an entry of a playlist has no control called {min(unknown)}")
        motion = {name: value for name, value in self.changes.items() if name in _MOTION}
        others = {name: value for name, value in self.changes.items() if name not in _MOTION}
        object.__setattr__(self, "effect", find(self.effect).code)
        object.__setattr__(self, "settings", Settings(**others))
        object.__setattr__(self, "motion", Motion(**motion))


@dataclass(frozen=True, slots=True)
class Playlist:
    """Entries that are played from the first to the last, once or more often.

    An entry has a number that counts on from round to round: in a list of three, the number 4 is
    the second entry in its second round.
    """

    entries: tuple[Entry, ...]
    repeat: int = 0  # how often the list is played; 0 is without end, as in WLED
    crossfade_ms: float = 750  # how long one entry fades over to the next
    saved: dict[str, Any] = field(init=False, repr=False, compare=False)  # as plain JSON values
    _starts: tuple[int, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Check every value, and add up when each entry begins."""
        if not 1 <= len(self.entries) <= MAX_ENTRIES:
            raise ValueError(f"a playlist needs from 1 to {MAX_ENTRIES} entries")
        if not _is_whole(self.repeat, 0, MAX_MS):
            raise ValueError("repeat must be a whole number, 0 for a playlist without end")
        if not isinstance(self.crossfade_ms, int | float) or not 0 <= self.crossfade_ms <= MAX_MS:
            raise ValueError(f"crossfade_ms must be a number from 0 to {MAX_MS}")
        entries = [
            {"effect": entry.effect, "ms": entry.ms}
            | {name: to_json(value) for name, value in entry.changes.items()}
            for entry in self.entries
        ]
        saved = {"entries": entries, "repeat": self.repeat, "crossfade_ms": self.crossfade_ms}
        object.__setattr__(self, "saved", saved)
        # The last one is when the next round begins.
        starts = (0, *accumulate(entry.ms for entry in self.entries))
        object.__setattr__(self, "_starts", starts)

    @classmethod
    def load(cls, saved: object, *, without: Set[str] = frozenset()) -> Self:
        """Return the playlist from the values in ``saved``; raises ``ValueError`` for others.

        Solid takes the place of an effect that FauxLed does not have any more (ADR 0024).
        ``without`` are controls that meant something else when the playlist was saved.
        """
        match saved:
            case {"entries": [*entries], **rest}:
                others: dict[str, Any] = {
                    name: rest[name] for name in ("repeat", "crossfade_ms") if name in rest
                }
                return cls(tuple(_entry(entry, without) for entry in entries), **others)
        raise ValueError("a playlist must have a list of entries")

    @property
    def last(self) -> int | None:
        """The number of the last entry, or None if there is no end."""
        return self.repeat * len(self.entries) - 1 if self.repeat else None

    def entry(self, number: int) -> Entry:
        """Return the entry with a number."""
        return self.entries[number % len(self.entries)]

    def place(self, number: int, ms: float) -> tuple[int, float]:
        """Return which entry is on ``ms`` after another one began, and how long it has been on.

        After the end, that is still the last one.
        """
        if ms < self.entry(number).ms:
            return number, ms  # as in almost every frame
        passed = self._begin(number) + ms
        rounds, into = divmod(passed, self._starts[-1])
        now = int(rounds) * len(self.entries) + bisect_right(self._starts, into) - 1
        if self.last is not None:
            now = min(now, self.last)
        return now, passed - self._begin(now)

    def _begin(self, number: int) -> int:
        """Return how many ms after the first entry another one begins."""
        rounds, index = divmod(number, len(self.entries))
        return rounds * self._starts[-1] + self._starts[index]


def _entry(saved: object, without: Set[str]) -> Entry:
    match saved:
        case {"effect": effect, "ms": ms, **changes}:
            kept = changes.keys() - _GONE - without
            controls = {str(name): from_json(v) for name, v in changes.items() if name in kept}
            return Entry(find_saved(effect).code, ms, controls)
    raise ValueError("an entry of a playlist must have an effect and a time")


def _is_whole(value: object, low: int, high: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high
