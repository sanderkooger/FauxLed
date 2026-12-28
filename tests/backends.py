"""Backends that are made up: lamps that keep a log, and an engine that drives them in fake time.

No effect knows of any of this. So whatever holds here for one backend and for another shows that a
new brand needs a new backend and nothing else (docs/adr/0026).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from math import inf
from typing import NamedTuple

from fauxled.color import BLACK, RGB, dimmed
from fauxled.driver import Abilities, Command, Fading, Lamp, Mode
from fauxled.engine import Engine, Strip
from fauxled.native import DARK, Look
from fauxled.planner import Cue, Planner, between

# The bulbs that all of this was measured on, as the integration describes them.
KAJPLATS = Abilities(
    modes=frozenset({Mode.COLOR, Mode.TEMPERATURE}),
    fading=Fading(step=0.1, shortest=0.3, longest=10.0),
    levels=255,
    airtime=0.1,
)
# Another brand: it cannot fade, is quick, and knows a hundred steps of brightness.
STEPPER = Abilities(modes=frozenset({Mode.COLOR}), fading=None, levels=100, airtime=0.0)
# And one that fades for whole seconds only, and for no more than two of them.
SLUGGARD = replace(
    KAJPLATS, fading=Fading(step=1.0, shortest=1.0, longest=2.0), levels=10, airtime=0.0
)


class Clock:
    """A clock that stands still until somebody moves it."""

    now = 0.0


class Sent(NamedTuple):
    """A command that has reached a lamp, and when."""

    at: float
    command: Command


class Answer(NamedTuple):
    """What a lamp will say to a command."""

    sent: float  # when it got the command,
    at: float  # and when it answers
    refused: bool


class Fade(NamedTuple):
    """What a lamp makes of a command."""

    begin: float
    seconds: float
    start: Look
    end: Look


# So many commands in a row can be under way to a lamp. Then it is left alone until it answers one.
UNANSWERED = 3


@dataclass
class FakeDriver:
    """The way to one lamp of a backend that only exists in this file.

    What it sends is the command as it is, in a list of one. A real backend has words of its own.
    Like the bulbs that were measured, the lamp does at once what it is told, and says so later.
    """

    clock: Clock
    abilities: Abilities = KAJPLATS
    busy: float = 0.0  # how long the lamp takes to answer
    mute: float = 0.0  # and until when it says nothing at all
    log: list[Sent] = field(default_factory=list)
    there: bool = True
    known: bool = False  # somebody knows what it shows
    refuses: bool = False  # it takes no command, as a bulb does that is out of reach
    fades: list[Fade] = field(default_factory=list)
    _answers: list[Answer] = field(default_factory=list)  # that are still to come
    _heard: float = -inf  # when the last command was sent that it has answered

    def lamp(self) -> Lamp | None:
        if not self.there:
            return None
        for answer in [one for one in self._answers if one.at <= self.clock.now + 1e-9]:
            self._answers.remove(answer)
            self._heard = max(self._heard, answer.sent)
            self.known = self.known and not answer.refused
        free = not self.silent
        known, self.known = self.known, self.known or free
        return Lamp(self.abilities, free, known, self.busy or 0.01)

    @property
    def silent(self) -> bool:
        return sum(answer.sent > self._heard for answer in self._answers) >= UNANSWERED

    @property
    def news(self) -> list[float]:
        """When the lamp can be told something again that it could not be told before."""
        return [answer.at for answer in self._answers if answer.refused or self.silent]

    def translate(self, command: Command) -> list[Command] | None:
        return [command]

    def send(self, message: list[Command]) -> None:
        (command,) = message
        assert not self.silent, "a lamp that answers nothing is left alone"
        assert not (command.level == 0 and command.color), "what is off has no colour"
        now = self.clock.now
        self.log.append(Sent(now, command))
        self._answers.append(Answer(now, max(now + self.busy, self.mute), self.refuses))
        if self.refuses:
            return
        before = self.shows(now) or DARK
        color = before.color if command.color is None else command.color
        level = before.light if command.level is None else command.level
        assert level == 0 or color != BLACK, "nobody ever told the lamp a colour"
        # A bulb goes on from what it shows, and one that was off comes up in its new colour.
        end = Look(color, level) if level else DARK
        self.fades.append(Fade(now, command.transition or 0.0, before, end))

    def shows(self, at: float) -> Look | None:
        """Return the light that the lamp gives at a moment; None if it is still off."""
        fade = next((fade for fade in reversed(self.fades) if fade.begin <= at + 1e-9), None)
        if fade is None:
            return None
        part = min((at - fade.begin) / fade.seconds, 1.0) if fade.seconds else 1.0
        return between(fade.start, fade.end, part)


# A wire that has three bytes for each lamp, and no idea of fades, brightness, answers or limits.
WIRE = Abilities(modes=frozenset({Mode.COLOR}), fading=None, levels=255, airtime=0.0)


@dataclass
class WireDriver:
    """The way to one lamp of a backend that has nothing in common with the bulbs.

    Its messages are the bytes that it writes on the wire. So it has to keep the colour or the level
    of its lamp by itself, whenever a command only has the other one.
    """

    wire: bytearray
    address: int
    color: RGB = BLACK
    level: float = 0.0

    def lamp(self) -> Lamp:
        return Lamp(WIRE, busy=0.0)

    def translate(self, command: Command) -> bytes:
        self.color = command.color or self.color
        self.level = self.level if command.level is None else command.level
        return bytes(dimmed(self.color, self.level) if self.level else BLACK)

    def send(self, message: bytes) -> None:
        self.wire[3 * self.address : 3 * self.address + 3] = message


@dataclass
class House:
    """A strip over fake lamps, driven by the engine as the integration does it."""

    strip: Strip
    clock: Clock
    drivers: Sequence[FakeDriver]
    level: Callable[[float], float] = lambda _: 1.0
    cues: list[tuple[float, int, Cue]] = field(default_factory=list)  # when, and for which lamp
    rounds: int = 0  # how often the engine had to look after the lamps

    def __post_init__(self) -> None:
        self.engine = Engine(self.strip, self.drivers)
        self.begin = self.clock.now

    @property
    def planner(self) -> Planner:
        planner = self.strip._planner
        assert planner is not None
        return planner

    def run(self, seconds: float) -> None:
        """Let time pass, and look after the lamps whenever the engine or one of them wants to."""
        end = self.clock.now + seconds
        while True:
            plan = self.engine.drive(self.level)
            self.rounds += 1
            now = self.clock.now
            self.cues += [(now, lamp, cue) for lamp, cue in enumerate(plan.cues) if cue]
            news = [at for driver in self.drivers for at in driver.news if at > now + 1e-9]
            wake = min([now + plan.wake, *news])
            if wake > end - 1e-9:
                self._to(end)
                return
            self._to(wake)

    def _to(self, moment: float) -> None:
        self.strip.let_pass((moment - self.clock.now) * 1000)
        self.clock.now = moment

    def ticks(self, seconds: float = 1.0, count: int | None = None) -> list[list[list[Command]]]:
        """Return what each lamp was told in each tick since the beginning: `[tick][lamp]`."""
        last = max((sent.at for driver in self.drivers for sent in driver.log), default=0)
        count = count or round((last - self.begin) // seconds) + 1
        table: list[list[list[Command]]] = [[[] for _ in self.drivers] for _ in range(count)]
        for lamp, driver in enumerate(self.drivers):
            for at, command in driver.log:
                tick = int((at - self.begin + 0.01) // seconds)
                if tick < count:
                    table[tick][lamp].append(command)
        return table


def house(
    effect: str = "Runner Wave",
    abilities: Abilities | Sequence[Abilities] = KAJPLATS,
    *,
    length: int = 5,
    busy: float = 0.0,
    seed: int = 0,
    **controls: object,
) -> House:
    """Return a strip that begins with an effect right now, on lamps of one kind or of several."""
    strip = Strip([f"lamp {i}" for i in range(length)], seed=seed)
    motion = {name: controls[name] for name in controls if hasattr(strip.motion, name)}
    others = {name: controls[name] for name in controls if name not in motion}
    strip.motion = replace(strip.motion, **motion)  # type: ignore[arg-type]
    strip.settings = replace(strip.settings, **others)  # type: ignore[arg-type]
    strip.select(effect)
    return over(strip, abilities, busy=busy)


def over(
    strip: Strip, abilities: Abilities | Sequence[Abilities] = KAJPLATS, *, busy: float = 0.0
) -> House:
    """Put a strip over lamps of one kind or of several."""
    kinds = [abilities] * len(strip.fixtures) if isinstance(abilities, Abilities) else abilities
    clock = Clock()
    return House(strip, clock, [FakeDriver(clock, kind, busy) for kind in kinds])
