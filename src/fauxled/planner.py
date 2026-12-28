"""The schedule of native effects: which lamp is told what right now.

Time is a grid of ticks. When a tick begins, every lamp that the effect has come to is told how it
has to look at the end of it, and how long to take. It is told only once, and only what has changed.
Nobody waits until a lamp has answered, so a tick lasts as long as somebody wants, however slow the
lamps are. Only one that answers nothing any more is left alone. When it is back, it is told what
the tick wants that is on, as long as there is enough left of that. Otherwise it waits for the next
one. No other lamp waits for it, and nothing is made up for.

What a lamp can do decides how it gets there. One that can fade gets a single command, unless the
fade is longer than it can be. One that cannot goes in steps, as many as it can follow. For the
effect, there is no difference.

A lamp that has to go dark fades to its faintest light first, because not every lamp can fade until
it is off. With the next tick, it is switched off. docs/adr/0025 has the reasons for all of this,
docs/adr/0026 those of the boundary, and docs/adr/0027 those of the pace and of the dark.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import ceil, floor, inf
from typing import NamedTuple

from fauxled.color import BLACK, RGB, mix, turned
from fauxled.driver import Abilities, Command, Lamp
from fauxled.native import DARK, SHARPEST, Course, Look

# All times are in seconds.
SOFT = 0.75  # how long a lamp takes to come to the path, if nobody has asked for something else
_ON_TIME = 0.1  # a command that is no later than this is still on time
_NOW = 0.001  # what is due so soon is due now
# A change by the user waits for the next tick, unless that is further away than this. So does
# switching off a lamp that has faded out.
_PATIENCE = 1.5
# A lamp that cannot fade gets its next step after so many times what it takes to answer, but never
# more often than this. Until it has answered, nobody knows how quick it is, and this is the guess.
_STEP_MARGIN, _SHORTEST_STEP = 1.5, 0.1
_USUAL_BUSY = 0.6


class Cue(NamedTuple):
    """What a lamp has to be told now."""

    command: Command
    late: bool = False  # it should have been told earlier
    skipped: int = 0  # the ticks that the lamp has missed because of that


def between(start: Look, end: Look, part: float) -> Look:
    """Return what a lamp shows part of the way (0-1) from one look to another.

    A lamp that is off has no colour. So one that lights up has its new colour all the way, and one
    that goes out keeps its old one.
    """
    one, other = (
        0.0 if look.dark else 1.0 if look.light is None else look.light for look in (start, end)
    )
    light = one + (other - one) * part
    if start.dark or end.dark:
        lit = end if start.dark else start
        return DARK if lit.dark or light <= 0 else Look(lit.color, light)
    told = start.light is not None or end.light is not None
    return Look(turned(start.color, end.color, part), light if told else None)


class _Step(NamedTuple):
    """The next fade of a lamp."""

    goal: Look
    end: float  # when the lamp needs something else, in seconds from the beginning of the tick
    seconds: float | None  # that the fade takes; None if there is no time for it any more


@dataclass(slots=True)
class _Told:
    """What a lamp was told last, and when it needs something else."""

    color: RGB | None = None  # None if nobody knows
    level: float | None = None
    due: float = -inf  # the phase from which it needs something else: at once, to begin with
    tick: int | None = None  # the last one that it took part in,
    sent: int | None = None  # and the last one in which it was told something
    stop: float | None = None  # when it has to be on the path again, on the clock of the planner
    cut: bool = False  # it has to jump there


class Planner:
    """Leads the lamps of a strip through the ticks of a course.

    It remembers what every lamp was told last. It does no I/O and reads no clock: whoever owns it
    lets time pass, asks what the lamps have to be told, and learns when to ask again.
    """

    def __init__(
        self, course: Course, phase: float = 0.0, before: Sequence[RGB] | None = None
    ) -> None:
        """Start with lamps of which nobody knows what they show.

        ``phase`` is how many ticks have passed. ``before`` is what the lamps show until the effect
        comes to them, as far as anybody knows.
        """
        self.course = course
        self.phase = phase
        self._before = tuple(before or [BLACK] * course.length)
        self._clock = 0.0
        self._told = [_Told() for _ in range(course.length)]

    def _now(self) -> tuple[int, float]:
        """Return which tick it is, and for how many seconds."""
        tick = floor(self.phase + _NOW / self.course.tick)
        return tick, max((self.phase - tick) * self.course.tick, 0.0)

    @property
    def colors(self) -> tuple[RGB, ...]:
        """What the lamps would show now if all of them were on time."""
        tick, into = self._now()
        part = min(into / self.course.transition, 1)
        return tuple(self._shown(lamp, tick, part) for lamp in range(self.course.length))

    def _shown(self, lamp: int, tick: int, part: float) -> RGB:
        end, start = self.course.look(lamp, tick), self.course.look(lamp, tick - 1)
        if end is None:
            return self._before[lamp]
        if start is None:
            return mix(self._before[lamp], end.shown, part)
        return between(start, end, part).shown

    def let_pass(self, seconds: float) -> None:
        """Let time pass. The ticks go on, whatever the lamps do."""
        self._clock += seconds
        self.phase += seconds / self.course.tick

    def fill(self) -> None:
        """Go on as if the effect had come to all lamps already."""
        self.phase = max(self.phase, float(self.course.places))

    # --- changes ----------------------------------------------------------------------------------

    def follow(self, course: Course, stop: float = SOFT) -> None:
        """Go on with another course, in the same tick.

        If the lamps have to look different, they hear of it with the next tick. If that is far
        away, they have ``stop`` seconds to get there.
        """
        if course == self.course:
            return
        (tick, _), old = self._now(), self.course
        self.course = course
        if any(course.look(n, tick) != old.look(n, tick) for n in range(course.length)):
            self.disturb(stop)

    def disturb(self, stop: float | None = None, *, cut: bool = False) -> None:
        """Have the lamps take over a change by the user, in ``stop`` seconds if there is time.

        A lamp gets only one command in a tick. So one that was told something already has to wait
        for the next tick, unless that would take so long that people wonder what is wrong. ``cut``
        is for a change that no lamp can fade over (S4).
        """
        tick, into = self._now()
        soon = self.course.tick - into <= _PATIENCE
        for told in self._told:
            told.cut |= cut
            if told.sent != tick or not soon:
                told.due = -inf
                told.stop = None if stop is None else self._clock + stop

    # --- commands ---------------------------------------------------------------------------------

    def plan(
        self, lamps: Sequence[Lamp | None], level: Callable[[float], float] = lambda _: 1.0
    ) -> tuple[Cue | None, ...]:
        """Return what each lamp has to be told now, or None if it needs nothing.

        A lamp that cannot be reached is None. ``level`` returns the master level that the strip
        will have in so many seconds. Whoever asks has to tell the lamps, and to ask again when one
        of them is free again or has refused something.
        """
        # How long the network is busy with one command to each lamp.
        airtime = sum(lamp.abilities.airtime for lamp in lamps if lamp is not None)
        return tuple(self._next(number, lamp, level, airtime) for number, lamp in enumerate(lamps))

    @property
    def wake(self) -> float:
        """In how many seconds a lamp needs something else, if there is no news of one before.

        That is never less than a moment. A lamp that is not free when it is due would otherwise be
        asked for again and again, at intervals too short for any clock.
        """
        ahead = (told.due - self.phase for told in self._told if told.due > self.phase)
        return max(min(ahead, default=inf) * self.course.tick, _NOW)

    def _next(
        self, number: int, lamp: Lamp | None, level: Callable[[float], float], airtime: float
    ) -> Cue | None:
        """Decide about one lamp."""
        course = self.course
        if lamp is None:
            self._told[number] = _Told(due=inf)  # it says so when it is back
            return None
        told, (tick, into) = self._told[number], self._now()
        if not lamp.known or told.due == inf:
            told = self._told[number] = _Told(stop=told.stop)
        overdue = (self.phase - told.due) * course.tick
        if not lamp.free or overdue < -_NOW:
            return None
        look = course.look(number, tick)
        if look is None:  # the effect has not come to it
            told.due, told.stop = course.place(number), None
            return None

        step = self._step(lamp, told, course.look(number, tick - 1), look, into, airtime)
        if step.seconds is None:
            told.due = tick + step.end / course.tick
            return None
        if step.goal.dark:
            step = self._fade_out(step, lamp.abilities, told, into)
        goal, wanted, color = step.goal, 0.0, None
        if not goal.dark:
            light = 1.0 if goal.light is None else goal.light
            wanted = lamp.abilities.level(level(step.end - into) * light)
            color = goal.color if goal.color != told.color else None
        brightness = wanted if wanted != told.level else None
        news = color is not None or brightness is not None
        missed = 0 if told.tick is None else max(tick - told.tick - 1, 0)
        sent = tick if news else told.sent
        # To a lamp that is off, every colour is another one. So it is told that with its light.
        self._told[number] = _Told(goal.color, wanted, tick + step.end / course.tick, tick, sent)
        if not news:
            return None
        fading, seconds = lamp.abilities.fading, step.seconds or 0.0
        transition = None if fading is None else 0.0 if told.cut else fading.fit(seconds)
        command = Command(color, brightness, transition, anew=told.color is None)
        return Cue(command, _ON_TIME < overdue < inf or missed > 0, missed)

    def _step(
        self, lamp: Lamp, told: _Told, start: Look | None, end: Look, into: float, airtime: float
    ) -> _Step:
        """Return where a lamp goes now, on its way from one look to another in this tick.

        There is no look to start from if the effect comes to the lamp in this tick.
        """
        course, fading = self.course, lamp.abilities.fading
        if start is not None and (told.stop is not None or told.color is None):
            # It is not on the path. In a long tick, it comes to it soon and goes on from there.
            soon = SOFT if told.stop is None else told.stop - self._clock
            soon = max(soon, SOFT if told.color is None else SHARPEST)
            soon = soon if fading is None else min(soon, fading.longest)
            if course.tick - into > max(soon, _PATIENCE):
                there = min((into + soon) / course.transition, 1)
                return _Step(between(start, end, there), into + soon, soon)

        # The fade of a tick has one part, or several if the lamp cannot do it in one go.
        parts = _parts(lamp, course, airtime)
        length = course.transition / parts
        part = min(floor((into + _NOW) / length) + 1, parts)
        goal = end if part == parts or start is None else between(start, end, part / parts)
        over = length * part if part < parts else course.tick
        if into - length * (part - 1) <= _ON_TIME:
            return _Step(goal, over, length)
        # It is late, so it only has what is left. That can be too little for a fade.
        left, least = over - into, min(length, SHARPEST if fading is None else fading.shortest)
        return _Step(goal, over, min(length, left) if left > least - _NOW else None)

    def _fade_out(self, step: _Step, abilities: Abilities, told: _Told, into: float) -> _Step:
        """Return how a lamp goes dark: in two steps, if it can fade and is known to be on.

        In the first one it fades, but it is still on at the end. With the next tick it is switched
        off, and it does not have to wait that long if the fade is over much earlier.
        """
        seconds, fading = step.seconds or 0.0, abilities.fading
        if told.color is None or told.level is None or told.cut or fading is None:
            return step
        if told.level <= abilities.level(0):
            return step._replace(seconds=0.0)  # there is nothing left that could fade
        if not fading.fit(seconds):
            return step
        over = into + seconds
        end = over if self.course.tick - over > _PATIENCE else step.end
        return _Step(Look(told.color, 0.0), end, seconds)


def _parts(lamp: Lamp, course: Course, airtime: float) -> int:
    """Return in how many parts a lamp makes the fade of a tick.

    That is one, unless the fade is longer than the lamp can do, or it cannot fade at all. Then it
    goes in steps, as long as it and the network are quick enough for more than one.
    """
    if (fading := lamp.abilities.fading) is not None:
        return max(ceil(course.transition / fading.longest - 1e-9), 1)
    busy = _USUAL_BUSY if lamp.busy is None else lamp.busy
    step = max(busy * _STEP_MARGIN, _SHORTEST_STEP)
    room = course.tick / airtime if airtime else inf  # for so many commands to every lamp
    return max(floor(min(course.transition / step, room) + 1e-9), 1)
