"""The scheduling rule of native effects: which lamp needs which fade right now.

A lamp is told something when a knot has reached it, when it has answered too late for that, and
when somebody has changed something. It is then aimed at the first knot that is at least one busy
time ahead, and arrives there together with the path. So a lamp that was late skips what it has
missed. Nothing is stretched, and no other lamp waits for it. docs/adr/0015 has the reasons.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from math import inf
from typing import NamedTuple

from fauxled.color import RGB
from fauxled.native import USUAL_BUSY, Course

# All times are in seconds.
OVERLAP = 0.2  # how much longer a lamp fades, so that it still does when its next command arrives
SOFT = 0.75  # how long a lamp takes to come to the path, if nobody has asked for something else
_LEAST_LEAD = 0.1  # the shortest fade that a lamp is given, however quickly it answers
_ON_TIME = 0.1  # a fade that begins no later than this still counts as on time
_NOW = 0.001  # what is due so soon is due now
# The knots only move closer together again if the lamps are this much quicker than that needs.
# Otherwise they would go to and fro.
_SLACK = 1.25


class Lamp(NamedTuple):
    """What the planner has to know of a lamp at the moment."""

    free: bool = True  # it has answered, so it can be told something
    busy: float = USUAL_BUSY  # how long it usually takes to answer
    fades: bool = True  # it can fade by itself; if not, it jumps from knot to knot
    join: float | None = None  # nobody knows what it shows, and it has this long to come in


class Fade(NamedTuple):
    """What a lamp has to be told now."""

    target: RGB
    level: float  # the master level at its end, 0-1
    seconds: float  # until the lamp has to be there; 0 for a jump
    anew: bool = False  # it has to be told everything, even if it was told the same before
    late: bool = False  # the fade should have begun earlier
    skipped: int = 0  # the knots that the lamp has missed because of that

    @property
    def transition(self) -> float:
        """The transition to ask for, in the steps of 0.1 s in which many lights count."""
        return round(self.seconds + OVERLAP, 1) if self.seconds else 0


class Aim(NamedTuple):
    """Where a lamp has to go: a colour, and the phase at which it has to be there."""

    target: RGB
    phase: float


def aim(course: Course, lamp: int, phase: float, busy: float, stop: float | None = None) -> Aim:
    """Return where a lamp has to go that is free at a phase.

    That is the first knot that is at least one busy time ahead. ``stop`` is given if the lamp is
    not on the path, or shines too brightly for it: so many seconds it has to get there. If the knot
    comes much later than that, the lamp first goes to the place that the path will have reached.
    """
    lead = max(busy, _LEAST_LEAD) / course.seconds_per_spot
    edge = course.spec.edge(course, lamp, phase + lead)
    if stop is not None:
        there = max(stop / course.seconds_per_spot, lead)
        if edge.end - phase > there + lead:
            place = phase + there
            return Aim(edge.at(place), place)
    return Aim(edge.target, edge.end)


@dataclass(slots=True)
class _Told:
    """What a lamp was told last, and when it needs something else."""

    target: RGB | None = None  # None if nobody knows
    level: float = 0.0
    arrival: float = -inf  # when its fade ends, on the clock of the planner
    due: float = -inf  # the phase from which it needs something else: at once, to begin with
    stop: float | None = None  # when it has to be on the path again, on that clock
    cut: bool = False  # it has to jump there


class Planner:
    """Leads the lamps of a strip along a course.

    It remembers what every lamp was told last. It does no I/O and reads no clock: whoever owns it
    lets time pass, asks for the fades that are needed, and learns when to ask again.
    """

    def __init__(self, course: Course, phase: float = 0.0) -> None:
        """Start with lamps of which nobody knows what they show."""
        self.course = course
        self.phase = phase
        self._clock = 0.0
        self._shortest = course.shortest
        self._told = [self._stranger() for _ in range(course.length)]

    def _stranger(self) -> _Told:
        """Return what is known of a lamp that may show anything: it has to come to the path."""
        return _Told(stop=self._clock + SOFT)

    @property
    def colors(self) -> tuple[RGB, ...]:
        """What the lamps would show now if all of them were on time."""
        course, phase = self.course, self.phase
        edges = (course.spec.edge(course, lamp, phase) for lamp in range(course.length))
        return tuple(edge.at(phase) for edge in edges)

    def let_pass(self, seconds: float) -> None:
        """Let time pass. The path moves on, whatever the lamps do."""
        self._clock += seconds
        self.phase += seconds / self.course.seconds_per_spot

    # --- changes ----------------------------------------------------------------------------------

    def follow(self, course: Course, stop: float = SOFT) -> None:
        """Go on with another course from the place that the path has come to.

        The lamps are on it with their next knot. In an effect that stands still, no knot ever comes
        by, so there they have ``stop`` seconds.
        """
        if course != self.course:
            self.phase = course.carry(self.course, self.phase)
            self.course = course
            self.disturb(stop if course.spec.still else None)

    def disturb(self, stop: float | None = None, *, cut: bool = False) -> None:
        """Give every lamp a new aim as soon as it is free, because something was changed.

        ``stop`` is how many seconds the lamps have to be where they should be by then. Without it,
        they are there with the next knot. ``cut`` is for a change that no lamp can fade over (S4).
        """
        for told in self._told:
            told.due = -inf
            told.cut |= cut
            if stop is not None:
                told.stop = self._clock + stop

    def measure(self, shortest: float) -> None:
        """Take note of how many seconds a fade has to last at least, which can have changed.

        The knots move apart as soon as that is necessary, and closer together only once it is
        clearly possible.
        """
        if shortest == self._shortest or self.course.spec.still:
            return
        self._shortest = shortest
        wider = replace(self.course, shortest=shortest)
        closer = replace(self.course, shortest=shortest * _SLACK)
        if wider.spots > self.course.spots:
            self.follow(wider)
        elif closer.spots < self.course.spots:
            self.follow(closer)

    # --- fades ------------------------------------------------------------------------------------

    def plan(
        self, lamps: Sequence[Lamp | None], level: Callable[[float], float] = lambda _: 1.0
    ) -> tuple[Fade | None, ...]:
        """Return what each lamp has to be told now, or None if it needs nothing.

        A lamp that cannot be reached is None. ``level`` returns the master level that the strip
        will have in so many seconds. Whoever asks has to tell the lamps, and to ask again when one
        of them has answered.
        """
        return tuple(self._next(number, lamp, level) for number, lamp in enumerate(lamps))

    @property
    def wake(self) -> float:
        """In how many seconds one of the lamps that are on their way needs something else.

        That is never less than a moment. A lamp that is still busy when its knot is due would
        otherwise be asked for again and again, at intervals too short for any clock.
        """
        ahead = (told.due - self.phase for told in self._told if told.due > self.phase)
        return max(min(ahead, default=inf) * self.course.seconds_per_spot, _NOW)

    def _next(self, number: int, lamp: Lamp | None, level: Callable[[float], float]) -> Fade | None:
        """Decide about one lamp."""
        course, pace = self.course, self.course.seconds_per_spot
        if lamp is None:
            self._told[number] = self._stranger()
            return None
        if lamp.join is not None:
            pending = self._told[number].stop or 0
            self._told[number] = _Told(stop=max(self._clock + lamp.join, pending))
        told = self._told[number]
        left = (told.due - self.phase) * pace
        if left > _NOW or not lamp.free:
            return None

        now = max(self.phase, told.due)
        here = course.spec.edge(course, number, now)
        there = told.arrival <= self._clock + _NOW
        rests = here.origin == here.target == told.target
        if there and rests and level((here.end - now) * pace) == told.level:
            told.due, told.stop = here.end, None  # nothing to do before the next knot
            return None

        stop = None if told.stop is None else max(told.stop - self._clock, 0)
        if not lamp.fades:
            # It goes from knot to knot, always a little behind the others.
            target, end, seconds, bright = here.origin, here.end, 0.0, level(inf)
        elif told.cut:
            lead = max(lamp.busy, _LEAST_LEAD) / pace
            target, end, seconds, bright = here.at(now), now + lead, 0.0, level(0)
        else:
            target, end = aim(course, number, now, lamp.busy, stop)
            seconds = (end - now) * pace
            bright = level(seconds)

        known = target == told.target and bright == told.level
        late = -inf < left < -_ON_TIME
        skipped = self._missed(number, told.due, end) if late else 0
        # Knots can come by before the lamp has to be on the path again. Then that still holds.
        far = stop is not None and seconds and seconds < stop - lamp.busy
        arrival = self._clock + seconds
        fresh = _Told(target, bright, arrival, end, told.stop if far else None)
        self._told[number] = fresh
        if known and (there or abs(arrival - told.arrival) <= _ON_TIME):
            fresh.arrival = told.arrival  # it is there, or will be in time
            return None
        # A lamp that knows the target does not know yet that it has another time to get there.
        return Fade(target, bright, seconds, known or told.target is None, late, skipped)

    def _missed(self, number: int, begin: float, end: float) -> int:
        """Return how many knots with a change of colour lie between two others."""
        missed = 0
        while (edge := self.course.spec.edge(self.course, number, begin)).end < end:
            missed += edge.origin != edge.target
            begin = edge.end
        return missed
