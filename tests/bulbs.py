"""Bulbs that fade by themselves, and a strip of them that is led by a planner, in simulated time.

Nobody can see in the state of a bulb how it gets from one colour to another. So these bulbs know
every way in which real ones may take a command that comes while they are fading.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from math import inf
from random import Random
from typing import NamedTuple

from fauxled.color import BLACK, RGB, mix
from fauxled.native import USUAL_BUSY, Course, Edge, NativeSpec, Tint, seen
from fauxled.natives import NATIVES
from fauxled.planner import Fade, Lamp, Planner

LENGTHS = (1, 2, 3, 5, 10, 50)
RUNNING = tuple(spec for spec in NATIVES.values() if not spec.still)


def lengths(spec: NativeSpec) -> list[int]:
    """Return the lengths to try an effect on; Duet is for a few lamps only."""
    return [length for length in LENGTHS if spec.least <= length <= spec.most]


# Every running effect on every strip that it suits.
STRIPS = [(spec, length) for spec in RUNNING for length in lengths(spec)]


def _stairs(course: Course, lamp: int, phase: float) -> Edge:
    places = range(0, course.period, course.spots)
    return course.wave(lamp, phase, places, lambda k, w: course.palette(k / len(places), w))


# A wave that has a knot at every spot, or at every second one if that is too fast, and so on. No
# native effect is as regular, so this one is for what is easier to see with round numbers.
STAIRS = replace(
    NATIVES["FAUXLED_RUNNER"],
    code="STAIRS",
    name="Stairs",
    edge=_stairs,
    knots=5,
    fades=5,
    along=False,
    follows=False,
)


# What a bulb does with a command that comes while it is fading.
MANNERS = TURNS, *_ = (
    "turns",  # it goes on from the colour that it has; what one hopes for
    "jumps",  # to the end of the old fade, and then it begins the new one
    "finishes",  # the old fade first
    "ignores",  # the command
    "cuts",  # to the new colour at once
)


@dataclass
class Bulb:
    """A bulb, and all that it was told. Times are in seconds."""

    manner: str = TURNS
    fades: list[tuple[float, float, RGB, RGB]] = field(default_factory=list)  # with both ends

    def color(self, now: float) -> RGB:
        """Return the light that it gives at a moment."""
        shown = BLACK
        for begin, end, origin, target in self.fades:
            if begin <= now:
                part = (now - begin) / (end - begin) if end > begin else 1
                shown = mix(origin, target, part)
        return shown

    def told(self, now: float, tint: Tint, transition: float) -> None:
        """Take a command."""
        origin, begin, target = self.color(now), now, seen(tint)
        if self.fades and now < self.fades[-1][1]:
            _, end, _, old = self.fades[-1]
            match self.manner:
                case "jumps":
                    origin = old
                case "finishes":
                    origin, begin = old, end
                case "ignores":
                    return
                case "cuts":
                    transition = 0
        self.fades.append((begin, begin + transition, origin, target))


class Event(NamedTuple):
    """A command to one lamp."""

    lamp: int
    departure: float
    arrival: float  # when the lamp has to be there
    target: Tint
    fade: Fade
    answer: float  # when it can be told something else


type Busy = Callable[[int, float], float]  # how long a lamp takes to answer, at a moment


def steady(seconds: float) -> Busy:
    """Return lamps that always take the same time."""
    return lambda _lamp, _now: seconds


def stalling(seed: int, chance: float = 0.05, usual: float = 0.5, stall: float = 6.0) -> Busy:
    """Return lamps that usually are quick, and sometimes hang for a while."""
    random = Random(seed)

    def busy(_lamp: int, _now: float) -> float:
        return stall if random.random() < chance else random.uniform(0.6, 1.4) * usual

    return busy


@dataclass
class Rig:
    """A strip of bulbs. It asks the planner when that wants it, and when a bulb has answered."""

    planner: Planner
    busy: Busy = field(default_factory=lambda: steady(0.0))
    manner: str = TURNS
    usual: float = USUAL_BUSY  # what the planner believes of all lamps,
    slow: Mapping[int, float] = field(default_factory=dict)  # except for these
    now: float = 0.0
    events: list[Event] = field(default_factory=list)
    wakes: int = 0

    def __post_init__(self) -> None:
        self.bulbs = [Bulb(self.manner) for _ in range(self.planner.course.length)]
        self.answers = [0.0] * len(self.bulbs)
        self.joins: list[float | None] = [None] * len(self.bulbs)

    @property
    def lamps(self) -> Sequence[Lamp | None]:
        """What the planner is told of the bulbs."""
        return [
            Lamp(self.now >= answer, self.slow.get(number, self.usual), join=join)
            for number, (answer, join) in enumerate(zip(self.answers, self.joins, strict=True))
        ]

    def look(self) -> None:
        """Ask the planner what has to be told now, and tell it."""
        self.wakes += 1
        for number, fade in enumerate(self.planner.plan(self.lamps)):
            if fade is None:
                continue
            assert self.now >= self.answers[number], "a lamp has only one command under way"
            answer = self.now + self.busy(number, self.now)
            arrival = self.now + fade.seconds
            self.events.append(Event(number, self.now, arrival, fade.target, fade, answer))
            self.answers[number], self.joins[number] = answer, None
            self.bulbs[number].told(self.now, fade.target, fade.transition)

    def run(self, seconds: float) -> list[Event]:
        """Go on for so many seconds, and return what the lamps were told in the meantime."""
        end, known = self.now + seconds, len(self.events)
        self.look()
        while (ahead := self._next()) <= end:
            self._to(ahead)
            self.look()
        self._to(end)
        return self.events[known:]

    def _next(self) -> float:
        answers = [answer for answer in self.answers if answer > self.now]
        return min([self.now + self.planner.wake, *answers], default=inf)

    def _to(self, moment: float) -> None:
        self.planner.let_pass(moment - self.now)
        self.now = moment


def rig(course: Course, phase: float = 0.0, **others: object) -> Rig:
    """Return a strip whose bulbs do not know anything yet."""
    return Rig(Planner(course, phase), **others)  # type: ignore[arg-type]
