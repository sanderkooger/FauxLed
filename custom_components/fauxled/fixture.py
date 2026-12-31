"""One light of a strip: what it has yet to hear, what it is busy with, and what has become of it.

In plain light, a light is told one thing at a time, and the next one when it has answered (S6).
What the strip wants in the meantime takes the place of what the light has yet to hear. So nothing
is ever queued, and a slow light only hears of the latest.

A light that is off is switched on first, by itself. Once it is on, it gets its colour, and then its
brightness. Some bulbs lose a colour while they are off, or lose the connection, and yet they say
that they have taken it. So FauxLed also compares what a light says with what it was told, and tells
it again. When the strip is off, nothing comes after the off. docs/adr/0003 explains the choices.

In the mode Send only, nobody waits for the light: it is busy until Home Assistant has accepted the
command. Such a command never counts as answered. docs/adr/0011 says what that is good for.

For the engine, which plays native effects, a fixture is the driver of its light: the one way to it
through Home Assistant. What such a driver promises is in ``fauxled.driver`` (docs/adr/0026). The
ticks of an effect wait for no answer, so several commands can be under way there. Only a light that
answers nothing any more is left alone (docs/adr/0027).
"""

import asyncio
import logging
from asyncio import sleep
from collections import deque
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from math import ceil, inf
from statistics import median
from time import monotonic
from typing import Any, Literal, NamedTuple

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_MODE,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_TRANSITION,
    ATTR_XY_COLOR,
)
from homeassistant.components.light.const import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import Context, HomeAssistant, State, callback

from fauxled.driver import Command, Lamp
from fauxled.planner import Cue

from .adapters import (
    ABILITIES,
    Adapter,
    Calibration,
    Capabilities,
    Change,
    Message,
    Part,
    between,
    split,
)

_LOGGER = logging.getLogger(__name__)

# All times are in seconds.
SOFT = 0.75  # how long a light takes to join in, and WLED's default for every change that shows
CALL_TIMEOUT = 10  # after which a command counts as failed
# A command that returns faster than this was only handed over. The light has answered once its new
# state arrives, or is given up on after _PATIENCE. In Send only, that does not matter.
_AT_ONCE = 0.01
_PATIENCE = 1.0
# So many commands of a native effect can be under way to a light, and it has answered none of them.
# Then it gets no more until it does. If the network cannot keep up, a higher limit would only make
# the strip lag behind further (docs/adr/0027).
_UNANSWERED = 3
# Home Assistant can make two commands of one. After so long, the second is on its way, unless the
# answer to the first was lost.
_SECOND_HALF = 2.0
# In plain light, a light hears of something new no sooner than this after its last command, or than
# it usually takes to answer. Nobody sees more steps than that, and the network has to carry them.
_PACE = 0.1
_LONGEST_PAUSE = 30  # between two attempts to reach a light that keeps failing
_WORTH_A_WARNING = 3  # failures in a row
_CORRECTIONS = 5  # so often, a light that shows something else is told the same again
_A_MOMENT = 0.001  # after which a time limit has passed for certain
_TINY = 1e-6  # for times that were added up, and miss each other by a rounding error


async def wait_for(signal: asyncio.Event, until: float) -> None:
    """Wait for a signal, but no longer than until a moment. Afterwards, it is set."""

    async def ring() -> None:
        await sleep(until - monotonic())
        signal.set()

    alarm = asyncio.create_task(ring()) if until < inf else None
    try:
        await signal.wait()
    finally:
        if alarm is not None:
            alarm.cancel()


class Order(NamedTuple):
    """What the worker thread has to know about a fixture to draw a frame for it."""

    adapter: Adapter
    busy: bool = False  # it is not done with the last frame yet
    early: bool = False  # it was told something only just now
    # Nobody knows what the light shows, so it has to be told everything. Then this is for how many
    # seconds it fades to its brightness.
    join: float | None = None
    again: bool = False  # its last target was dropped
    whole: bool = False  # it has to be told everything, and goes on from what it shows
    anew: Part = Part(0)  # what it has to be told even if it was told the same before
    transition: float = 0  # until it can be told the next frame


type Outcome = Change | Message | Literal["skipped", "dropped"] | None


class _Step(NamedTuple):
    """A part of its look that the light has yet to hear."""

    data: dict[str, Any]
    seconds: float  # how long it takes to get there,
    over: float = inf  # and when that has to be over at the latest
    waits: bool = False  # until the other part is there, however long that takes
    start: int | None = None  # the brightness that it fades from, if not from what it has
    tries: int = 0  # how often it was told this already, and did not show it


@dataclass(eq=False, slots=True)
class _Told:
    """What the light was told last about a part of its look; Part.ALL stands for an off."""

    start: dict[str, Any]  # what it showed by then, as far as anybody knows
    end: dict[str, Any]
    seconds: float  # how long it takes to get there
    begins: float  # since when it is on its way there: since the command has arrived
    tries: int
    arrived: bool = False

    @property
    def over(self) -> float:
        """When the light has got there."""
        return self.begins + self.seconds

    def at(self, moment: float) -> dict[str, Any]:
        """Return what the light shows at a moment, if it does not get there at once."""
        part = (moment - self.begins) / self.seconds
        return between(self.start, self.end, min(max(part, 0), 1))


@dataclass(eq=False, slots=True)
class _Sent:
    """A command that is under way: until the light has answered it, or nobody waits any more."""

    at: float
    switches_off: bool
    told: Sequence[_Told]
    context: Context  # by which Home Assistant says what a new state comes from
    task: asyncio.Task[None] = field(init=False)
    returned: bool = False  # Home Assistant has handed it over, and the light has yet to report
    reported: bool = False  # or the light was even quicker than that
    called_off: bool = False  # because it took too long


class Fixture:
    """The connection to one light. It belongs to the event loop; the worker uses the adapter."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry[Any],
        entity_id: str,
        calibration: Calibration,
        *,
        send_only: bool,
        news: Callable[[], None],
    ) -> None:
        """Start without knowing anything about the light.

        ``news`` is called when a native effect has to look after the light: when it can be told
        something again, or has refused a command.
        """
        self.entity_id = entity_id
        self.name = entity_id  # what people call the light, as soon as that is known
        self.calibration = calibration
        self.capabilities: Capabilities | None = None
        self.sent = self.skipped = self.dropped = self.failed = 0
        self.accepted = 0  # by Home Assistant, which did not report an error
        self.answered = 0  # by the light, if somebody waited for that
        self.corrected = 0  # because the light showed something else than it was told
        self.fades = self.late_fades = self.ticks_skipped = 0  # of native effects
        self.last_error: str | None = None
        # The usual time that a command takes, which is the median of the last ones: until the light
        # answers or, in Send only, until Home Assistant has accepted it.
        self.latency: float | None = None
        self.latencies: deque[float] = deque(maxlen=50)

        self._hass = hass
        self._entry = entry
        self._send_only = send_only
        self._news = news
        self.adapter: Adapter | None = None  # none if nobody knows yet how to drive the light
        self._abilities: tuple[Any, ...] | None = None  # the attributes that say what it can do
        self._clipping_logged = False

        # What the light says: whether it can be reached, whether it is on, and its attributes.
        self._available = False
        self._lit = False
        self._says: Mapping[str, Any] = {}
        self._heard = False  # whether it has ever said anything since FauxLed has started

        # Whether it can be told a colour or a brightness, and whether it has to be switched on for
        # that even if it says that it is on. Then how often it was, and has not come on.
        self._on = False
        self._wake = False
        self._ons = 0
        self._woken = Part(0)  # what it has not been told yet of its look since it has come on

        self._joining: float | None = SOFT  # how long the light takes to join in, if it has to
        self._engine_knows = False  # whether the engine has heard that it has to
        self._again = self._whole = False
        self._anew = Part(0)

        # What the light has yet to hear, what it was told, and what of that nobody has compared yet
        # with what it says. While there is any of the first or the last, `_look_after` is running.
        self._steps: dict[Part, _Step] = {}
        self._then: Message | None = None  # an off that comes after that
        self._told: dict[Part, _Told] = {}
        self._unsure: set[Part] = set()
        self._looked_after = False
        self._stir = asyncio.Event()  # that something has changed for it
        self._given_up = False  # whether the light has not shown something, however often

        # Whether the strip is off and this light has to be too, whether it has yet to take that,
        # and how often it was told since it was off, and until when the last time takes.
        self._held = False
        self._owed = False
        self._offs = 0
        self._off_over = 0.0

        self._under_way: list[_Sent] = []  # in the order in which they were sent
        self._sent_at = 0.0  # the last one of all,
        self._returned_at = 0.0  # when Home Assistant was done with the last one,
        self._heard_at = 0.0  # and the last one that the light has answered
        self._rests_until = 0.0
        self._failures = 0  # in a row
        self._failed_at = 0.0  # when the last one of them was known

    # --- what is known about the light ------------------------------------------------------------

    @property
    def ready(self) -> bool:
        """Whether the light can be reached and driven."""
        return self._available and self.adapter is not None

    @property
    def clipped(self) -> bool:
        """Whether the light was asked for a colour it cannot show (C3)."""
        return self.adapter is not None and self.adapter.clipped

    @property
    def quiet_at(self) -> float:
        """When the light has had its time to report what it was told last."""
        return self._sent_at + _PATIENCE

    @callback
    def observe(self, state: State | None, *, by_hand: bool = False) -> bool:
        """Take over a new state; return whether the light came, went or can do something else.

        ``by_hand`` is for one that comes from an action of Home Assistant for the light itself.
        """
        before = self.ready, self.capabilities
        first, was_there = self._abilities is None, self._available
        self._available = state is not None and state.state != STATE_UNAVAILABLE
        if state is not None:
            self.name = state.name
            # A light reports a new state after every command, and almost never a new ability.
            abilities = tuple(map(state.attributes.get, ABILITIES))
            if abilities != self._abilities:
                self._abilities = abilities
                self._take_over(Capabilities.probe(state.attributes))
        if self._available and not (was_there or first):
            self._wake = True  # nobody knows what has happened to it
        if state is not None and self._available:
            self._listen(state, by_hand)
            self._heard |= was_there
            self._report()  # getting lost is not an answer
        else:
            self._lit = self._on = False
        if before == (self.ready, self.capabilities):
            return False
        self.hush()
        self._told.clear()
        self.join()
        return True

    def _take_over(self, capabilities: Capabilities) -> None:
        if capabilities != self.capabilities:
            self.capabilities = capabilities
            drivable = capabilities.mode is not None
            self.adapter = Adapter(capabilities, self.calibration) if drivable else None

    def _listen(self, state: State, by_hand: bool) -> None:
        """Take over what the light says that it shows."""
        lit, says = state.state == STATE_ON, state.attributes
        if by_hand:
            # That stays until the strip has something new for it (ADR 0023).
            if lit != self._lit:
                self._unsure.clear()
                self._steps = self._steps if lit else {}
            for part in self._changed(says) if lit == self._lit else ():
                self._unsure.discard(part)
                self._steps.pop(part, None)
                self._woken &= ~part
            if lit:
                self._held = self._owed = False
        if lit != self._lit:
            self._lit, self._on = lit, lit and not self._wake
            self._ons = 0 if self._on or not lit else self._ons
        if not lit:
            self._owed, self._offs = False, 0  # it is off, whoever told it
        self._says = says
        self._stir.set()

    def _changed(self, says: Mapping[str, Any]) -> Part:
        """Return which parts of its look are different from what the light has said before."""
        changed = Part(0)
        if says.get(ATTR_BRIGHTNESS) != self._says.get(ATTR_BRIGHTNESS):
            changed |= Part.BRIGHTNESS
        colors = (ATTR_COLOR_MODE, ATTR_COLOR_TEMP_KELVIN, ATTR_XY_COLOR)
        if any(says.get(name) != self._says.get(name) for name in colors):
            changed |= Part.COLOR
        return changed

    @callback
    def reported(self) -> None:
        """Note that the light has said once more what it has said before."""
        self._heard = True
        self._report()

    def _report(self) -> None:
        """Take a report of the light as the answer to its oldest command without one."""
        self._give_up()
        command = next((command for command in self._under_way if not command.reported), None)
        if command is not None:
            command.reported = True
            if command.returned:
                self._answered(command)

    @callback
    def change_mode(self, *, send_only: bool) -> None:
        """Wait for the light or not, from the next command on; what is under way stays as it is."""
        if send_only == self._send_only:
            return
        self._send_only = send_only
        self.latencies.clear()  # they say something else now
        self.latency = None
        if not send_only:
            # The light may still report what it was told before. That is not an answer to what it
            # is told next, so it first gets the time to do so.
            self._rests_until = max(self._rests_until, self.quiet_at)

    # --- plain light ------------------------------------------------------------------------------

    @callback
    def join(self, transition: float = SOFT) -> None:
        """Have the light told everything, because nobody knows what it shows (S1, S8).

        It gets its colour at once, and fades to its brightness for so many seconds.
        """
        self._joining, self._anew, self._engine_knows = transition, Part(0), False

    @callback
    def renew(self) -> None:
        """Have the light told its whole look with the next frame, whatever it was told before.

        A bulb that can fade only one thing at a time may not show what it was told, and would never
        say so.
        """
        self._whole = True

    @callback
    def forsaken(self) -> None:
        """Note that nobody sends what was decided for the light. It counts as told all the same."""
        if self._joining is None:
            self.join()

    @callback
    def remind(self, parts: Part) -> None:
        """Let the next frame tell the light these, even if it was told the same before."""
        self._anew |= parts

    @callback
    def order(self, tick: float, *, measuring: bool = False) -> Order | None:
        """Say what the next frame needs to know; None leaves the fixture out.

        ``tick`` is the time from one frame to the next. A self-test is ``measuring`` how many of
        them the light can take, so there it gets as many as it can.
        """
        self._give_up()
        if self.adapter is None or not self._available:
            return None
        now, pace = monotonic(), max(self.latency or 0, 0 if measuring else _PACE)
        # The light can only be told something at a tick, so its next command follows after this
        # many. The transition lasts until then (S2).
        transition = round(max(ceil(pace / tick - _TINY), 1) * tick, 3)
        # One that joins in fades for longer than that. It hears of the next frame when it is there.
        joins = not (self._whole or self._joining is not None) and any(
            told.seconds > transition and now + _TINY < told.over <= now + SOFT + _TINY
            for told in self._told.values()
        )
        order = Order(
            self.adapter,
            busy=bool(self._under_way or self._steps) or joins or now < self._rests_until,
            early=not measuring and now < self._sent_at + pace - tick / 2,
            join=self._joining,
            again=self._again,
            whole=self._whole,
            anew=self._anew,
            transition=transition,
        )
        self._joining, self._again, self._whole, self._anew = None, False, False, Part(0)
        return order

    @callback
    def take(self, order: Order | None, outcome: Outcome) -> None:
        """Carry out what the frame has for the fixture, and count it."""
        if order is None:
            return
        if isinstance(outcome, Message):
            self.send(outcome)
        elif isinstance(outcome, Change):
            self.change(outcome)
        else:
            self.skipped += outcome == "skipped"
            self.dropped += outcome == "dropped"
            # The next frame needs to know all of that again.
            self._again |= order.again or outcome == "dropped"
            self._whole |= order.whole
            self._anew |= order.anew
            self._joining = order.join if self._joining is None else self._joining

    # --- the driver of the light, for the engine --------------------------------------------------

    @callback
    def lamp(self) -> Lamp | None:
        """Say how the light is doing; None if it cannot be reached or driven."""
        self._give_up()
        if self.adapter is None or not self._available:
            return None
        free = not self._silent and monotonic() >= self._rests_until
        self._engine_knows = self._joining is not None
        return Lamp(self.adapter.abilities, free, self._joining is None, self.latency)

    def translate(self, command: Command) -> Message | None:
        """Put a command in the words of Home Assistant; runs in the worker thread."""
        return None if self.adapter is None else self.adapter.translate(command)

    @callback
    def send(self, message: Message) -> None:
        """Set a translated command on its way.

        A light that is on gets it as it is, whether or not it has answered the last one, unless the
        two could change places. One that comes on for it is told one thing after the other. All of
        that has to be over when the command would have been.
        """
        if self._engine_knows:
            self._joining = None  # because this has everything
        if message.service == SERVICE_TURN_OFF and self._steps:
            # It should have shown its light by now. If it never did, nobody would see the spot of
            # an effect in which all other lights are off. And it has to be faint before it goes
            # off, because it comes on again as it was.
            self._then = message
        elif message.service == SERVICE_TURN_OFF:
            self._go_dark(message, patience=SOFT)  # the fade before it is always just about over
        elif self._dim or self._would_overtake(message):
            seconds = message.data.get(ATTR_TRANSITION, 0)
            self._plan(Change(message, seconds, seconds), over=monotonic() + seconds)
        else:
            # What it has yet to hear about another part of its look comes along.
            told = split(message.data)
            rest = [step.data for part, step in self._steps.items() if part not in told]
            self._steps.clear()
            self._then = None
            data = {name: value for one in (*rest, message.data) for name, value in one.items()}
            self._send(message._replace(data=data))
        self._look_after_it()

    @callback
    def count(self, cue: Cue, *, sent: bool) -> bool:
        """Count what the engine had for the light, and return whether that was on time.

        That has nothing to do with its answers. A light that has to be told again is late, because
        it did not take the last command. Nothing is sent if the difference is too small for it.
        """
        late = cue.late or self._failures > 0
        self.fades += 1
        self.late_fades += late
        self.ticks_skipped += cue.skipped
        self.skipped += not sent
        return not late

    @property
    def next_look(self) -> float:
        """When to look after the light again, even if there is no news of it by then."""
        moments = [self._rests_until]
        for command in self._under_way:
            if not (command.returned or command.called_off):
                moments.append(command.at + CALL_TIMEOUT)
            elif command.returned and self._silent:
                moments.append(command.at + _PATIENCE)
        now = monotonic()
        return min((when for when in moments if when > now), default=inf) + _A_MOMENT

    # --- one thing after the other ----------------------------------------------------------------

    @property
    def _dim(self) -> bool:
        """Whether nobody has told the light how bright it has to be since it was off."""
        return not self._on or Part.BRIGHTNESS in self._woken

    @callback
    def change(self, change: Change) -> None:
        """Have the light get to another look by itself, one part after the other.

        What it has yet to hear about these parts is out of date, and is never sent.
        """
        if change.message.service == SERVICE_TURN_OFF:
            self._go_dark(change.message)
        else:
            self._plan(change)
        self._look_after_it()

    @callback
    def hush(self) -> None:
        """Forget what the light has yet to hear, and what nobody has compared yet."""
        self._steps.clear()
        self._then = None
        self._unsure.clear()
        self._ons = 0
        self._stir.set()

    def _would_overtake(self, message: Message) -> bool:
        """Whether a part of a command that is under way could arrive after this one.

        Home Assistant can make two commands of one: the colour, and once the light has answered
        that, the brightness. Another brightness in between would be the one that does not stay.
        """
        since = monotonic() - _SECOND_HALF + _TINY
        return Part.COLOR not in split(message.data) and any(
            len(command.told) == 2 and command.at > since for command in self._under_way
        )

    def _plan(self, change: Change, over: float = inf) -> None:
        """Have the light told a change, which can be a part of an effect and ``over`` in time."""
        seconds = {Part.COLOR: change.color, Part.BRIGHTNESS: change.brightness}
        steps = {
            part: _Step(data, seconds[part], over)
            for part, data in split(change.message.data).items()
        }
        self._then = None
        if (bright := steps.get(Part.BRIGHTNESS)) is not None:
            start, late = change.start, self._steps.get(Part.BRIGHTNESS)
            if over < inf and late is not None and self._dim:
                # It should have been brighter by now, and fade down from there.
                before, after = late.data[ATTR_BRIGHTNESS], bright.data[ATTR_BRIGHTNESS]
                start = before if before > after else None
            steps[Part.BRIGHTNESS] = bright._replace(start=start)
        self._line_up(steps)

    def _line_up(self, steps: dict[Part, _Step]) -> None:
        """Have the light told these, the colour first, instead of what it has yet to hear of them.

        There are bulbs that can fade only one thing at a time. The colour of such a one would stand
        still as soon as it is told a brightness. So that waits for a colour which comes before it.

        One that has had a colour since it came on gets its brightness next. An effect can have
        another colour for it in every tick, and a slow light would never hear of anything else.
        """
        self._steps = {} if len(steps) == 2 else self._steps
        parts = [Part.COLOR, Part.BRIGHTNESS]
        for part in reversed(parts) if self._woken == Part.BRIGHTNESS else parts:
            if part in steps:
                self._steps[part] = steps[part]
        first, color = next(iter(self._steps)), self._steps.get(Part.COLOR)
        if Part.BRIGHTNESS in steps and first is Part.COLOR and color and not color.waits:
            self._steps[Part.BRIGHTNESS] = steps[Part.BRIGHTNESS]._replace(waits=True)

    def _look_after_it(self) -> None:
        """Have somebody work on what the light has yet to hear, and compare what it says."""
        if self._steps:
            self._stir.set()
        if (self._steps or self._unsure) and not self._looked_after:
            self._looked_after = True
            name = f"{self._entry.title} looks after {self.entity_id}"
            self._entry.async_create_background_task(self._hass, self._look_after(), name)

    async def _look_after(self) -> None:
        try:
            self._stir.clear()
            while (moment := self._go_on()) is not None:
                await wait_for(self._stir, moment)
                self._stir.clear()
        finally:
            self._looked_after = False

    def _go_on(self) -> float | None:
        """Do what the light is ready for now.

        Return the moment until which there is nothing else to do, unless there is news of the
        light. Return None if it has heard everything, and shows it.
        """
        while self._steps or self._then or self._unsure:
            self._give_up()
            now = monotonic()
            if not (self._steps or self._then):
                moment = self._compare(now)
            elif self._under_way:
                return min(map(_time_limit, self._under_way))
            elif now < self._rests_until - _TINY:
                return self._rests_until
            elif self._then and not self._steps:
                self._go_dark(self._then, patience=SOFT)
                moment = now
            else:
                moment = self._tell(now) if self._on else self._switch_on(now)
            if moment > now + _TINY:
                return moment
        return None

    def _switch_on(self, now: float) -> float:
        """Switch the light on by itself, and wait until it says that it is on.

        Return when to go on. Nobody waits for ever for a light that has never said anything, or in
        Send only.
        """
        if self._ons:
            enough = self._send_only or (self._ons > 1 and not self._heard)
            patience = self._returned_at + _PATIENCE
            if not enough:
                again = self._sent_at + min(2 ** (self._ons - 1), _LONGEST_PAUSE)
                patience = max(patience, again)
            if not self._lit and now < patience - _TINY:
                return patience
            if self._lit or enough:
                self._on, self._wake, self._ons = True, False, 0
                return now
        # It may have lost its look, so it is told all of it.
        self._ons += 1
        self._woken = Part.ALL
        over = max(step.over for step in self._steps.values())
        known = {part: _Step(told.end, SOFT, over) for part, told in self._told.items() if told.end}
        self._line_up({**known, **self._steps})
        self._send(Message(SERVICE_TURN_ON, {}))
        return now

    def _tell(self, now: float) -> float:
        """Tell the light the next part of its look, or return when it is ready for that."""
        assert self.adapter is not None  # because nothing is planned for a light without one
        ready = {part: self._ready_at(part, now) for part in self._steps}
        part = min(ready, key=lambda one: ready[one])  # the first one, if both of them are ready
        if ready[part] > now + _TINY:
            return ready[part]
        other = part ^ Part.ALL
        step, pending = self._steps.pop(part), self._steps.get(other)
        data, seconds, way = step.data, self._seconds(part, step, now), self._told.get(other)
        if step.start is not None:
            self._steps[part] = step._replace(start=None)
            data, seconds = {ATTR_BRIGHTNESS: step.start}, 0
        elif pending is not None and not (seconds or pending.seconds or self._woken):
            data = {**data, **self._steps.pop(other).data}  # there is no fade that could go wrong
        elif pending is not None and pending.waits and seconds:
            # They have the time together that the longer one of them would have by itself.
            both = max(seconds, pending.seconds)
            fading = self.adapter.abilities.fading
            seconds = (
                min(seconds, both / 2) if fading is None else fading.fit(min(seconds, both / 2))
            )
            self._steps[other] = pending._replace(seconds=both - seconds)
        if pending is None and way is not None and way.over > now + SOFT:
            # The other part is still on its way, and could stand still from now on. So the light is
            # told that once more, for as long as is left by then.
            self._steps[other] = _Step(way.end, inf, way.over, waits=True)
        self._woken &= ~part
        self._send(Message(SERVICE_TURN_ON, self.adapter.timed(data, seconds)), step.tries)
        return now

    def _ready_at(self, part: Part, now: float) -> float:
        """Return from when on the light can hear of a part of its look."""
        step, other = self._steps[part], part ^ Part.ALL
        if step.waits and other in self._steps and part is not next(iter(self._steps)):
            return inf  # that one comes first
        way = self._told.get(other)
        if way is not None and (step.waits or way.over <= now + SOFT + _TINY):
            return max(way.over, now)  # so that it does not stand still on its way
        return now

    def _seconds(self, part: Part, step: _Step, now: float) -> float:
        """Return how long the light takes for a part of its look, if it is told that now."""
        if part is Part.COLOR and part in self._woken:
            return 0  # nobody knows what it fades from (S4)
        if step.over == inf:
            return step.seconds
        fading = None if self.adapter is None else self.adapter.abilities.fading
        return 0 if fading is None else fading.fit(min(step.seconds, step.over - now))

    def _compare(self, now: float) -> float:
        """Compare what the light says with what it was told, once it has had the time for that.

        Return when the next part is due. A light that shows something else is told once more. The
        pauses get longer, and after some times it is left alone.
        """
        self._unsure &= self._told.keys()
        told = {part: self._told[part] for part in self._unsure}
        dues = {
            part: one.over + _PATIENCE * 2**one.tries if one.arrived else inf
            for part, one in told.items()
        }
        due = {part for part, moment in dues.items() if moment <= now + _TINY}
        if not self._heard and due < self._unsure:
            return max(dues.values())  # a light that may never say anything is not disturbed
        if not due:
            return min(dues.values(), default=now)
        self._unsure -= due
        wrong = {part for part in due if not self._shows(part)}
        if not wrong:
            self._given_up &= bool(self._unsure)
        elif any(told[part].tries >= (_CORRECTIONS if self._heard else 1) for part in wrong):
            self._leave_alone()
        else:
            self.corrected += 1
            self._correct(wrong)
        return now

    def _correct(self, wrong: set[Part]) -> None:
        """Tell the light once more what it was told, and does not show."""
        if Part.ALL in wrong:
            self._send(Message(SERVICE_TURN_OFF, {}), self._told[Part.ALL].tries + 1)
            return
        if not self._lit:
            self._on, wrong = False, {*self._told}
        steps = {}
        for part in wrong:
            told, seconds = self._told[part], 0 if part is Part.COLOR else SOFT
            steps[part] = _Step(told.end, seconds, tries=told.tries + 1)
        self._line_up(steps)

    def _shows(self, part: Part) -> bool:
        """Whether the light says that it has a part of the look that it was told."""
        if part is Part.ALL:
            return not self._lit
        assert self.adapter is not None  # because the light was told something
        return self._lit and self.adapter.shows(self._says, self._told[part].end)

    def _leave_alone(self) -> None:
        """Give up on a light that shows something else, until there is something new for it."""
        if not self._given_up:
            self._given_up = True
            if self._heard:
                _LOGGER.warning(
                    "%s takes the commands of the strip %s and shows something else, however often "
                    "it is told",
                    self.entity_id,
                    self._entry.title,
                )
            else:
                _LOGGER.info(
                    "%s never says what it shows, so FauxLed takes it at its word", self.entity_id
                )

    # --- off --------------------------------------------------------------------------------------

    @property
    def owes_off(self) -> bool:
        """Whether the strip is off, and this light has yet to be told so or is on all the same.

        A light that somebody has switched on by itself since then may be on (ADR 0023).
        """
        # A light that never says anything may be off for a long time already.
        lit = self._lit and (self._heard or self._offs <= _CORRECTIONS)
        return self._held and (self._owed or lit)

    @property
    def off_due(self) -> float:
        """When to tell the light that the strip is off; without any news of it, that is never."""
        if not (self.owes_off and self.ready):
            return inf
        if self._owed or not self._offs:
            return self._rests_until
        pause = min(2 ** (self._offs - 1), _LONGEST_PAUSE)
        return max(self._rests_until, self._off_over + pause)

    @callback
    def forget_off(self) -> None:
        """Let the light be on again, because the strip is not off any more."""
        self._held = self._owed = False
        self._offs = 0

    async def switch_off(self, transition: float | None = None) -> None:
        """Switch the light off as soon as it has finished what it is doing.

        Nothing that was planned for it comes after that. With no transition, it is told plainly.
        """
        self.hush()
        self._held = self._owed = True
        await self.finish()
        if self.adapter is not None and self._available:
            self._offs += 1
            self._off_over = monotonic() + (transition or 0)
            self._go_dark(Message(SERVICE_TURN_OFF, self.adapter.timed({}, transition)))
            await self.finish()

    async def stay_off(self) -> None:
        """Switch the light off again whenever it owes that, until somebody stops this.

        That is a light that could not be reached, has refused the off, has only answered it, or
        comes on by itself later.
        """
        while True:
            self._stir.clear()
            if self.off_due <= monotonic() + _TINY:
                await self.switch_off()
            else:
                await wait_for(self._stir, self.off_due)

    def _go_dark(self, message: Message, patience: float | None = None) -> None:
        """Switch the light off, and let no fade go on behind that.

        There are bulbs that stay lit if they are switched off in the middle of one, and say that
        they are off. So the off waits until a fade is over, but for no longer than ``patience``:
        any other one has to end where it is. To tell the light so takes until it answers, so that
        is how long the off waits if nothing else is said.
        """
        self.hush()
        now, latency = monotonic(), self.latency or 0
        latest = now + (latency if patience is None else patience) + _TINY
        fades = [
            told for part, told in self._told.items() if part is not Part.ALL and told.over > now
        ]
        if self.adapter is not None and any(told.over > latest for told in fades):
            still = {key: value for told in fades for key, value in told.at(now + latency).items()}
            self._send(Message(SERVICE_TURN_ON, self.adapter.timed(still, 0)))
            fades = []
        self._send(message, behind=fades)

    async def finish(self) -> None:
        """Wait for the commands that are under way, but for none longer than its time limit."""
        while calls := self._calls:
            left = calls[0].at + CALL_TIMEOUT - monotonic()
            _, late = await asyncio.wait([calls[0].task], timeout=max(left, 0))
            if late:
                self._call_off(calls[0])
        if late := {command.task for command in self._under_way if command.called_off}:
            await asyncio.wait(late, timeout=1)  # they only have to notice

    # --- commands ---------------------------------------------------------------------------------

    @property
    def _calls(self) -> list[_Sent]:
        """The commands that Home Assistant is still working on."""
        return [one for one in self._under_way if not (one.returned or one.called_off)]

    def has_sent(self, context: Context) -> bool:
        """Whether an action of Home Assistant is a command that is under way to this light."""
        return any(command.context.id == context.id for command in self._under_way)

    def _send(self, message: Message, tries: int = 0, behind: Sequence[_Told] = ()) -> None:
        """Set a command on its way, and remember what the light was told with it.

        It is sent as soon as the fades that it comes behind are over.
        """
        now, off = monotonic(), message.service == SERVICE_TURN_OFF
        seconds = message.data.get(ATTR_TRANSITION, 0)
        parts = {Part.ALL: {}} if off else split(message.data)
        told = {
            part: _Told(self._shown(part, data, now), data, seconds, now, tries)
            for part, data in parts.items()
        }
        if off:
            self._told.clear()
            self._on, self._wake, self._ons = False, True, 0
        self._told.pop(Part.ALL, None)
        self._told.update(told)
        if not self._held and (self._heard or not self._given_up):
            self._unsure |= parts.keys()

        self.sent += 1
        self._sent_at = now
        command = _Sent(now, off, tuple(told.values()), Context())
        # To switch a light on can take several steps, and the last one of them does it. If it was
        # switched off in between, it would stay on. So these two never overtake each other.
        calls = self._calls
        apart = off or any(call.switches_off for call in calls)
        before = [call.task for call in calls] if apart else []
        self._under_way.append(command)
        command.task = self._entry.async_create_background_task(
            self._hass,
            self._perform(command, message, before, behind, self._send_only),
            f"{self._entry.title} to {self.entity_id}",
        )
        if self.clipped and not self._clipping_logged:
            self._clipping_logged = True
            _LOGGER.warning(
                "%s cannot show all colours of the strip %s; it shows the nearest white",
                self.entity_id,
                self._entry.title,
            )

    def _shown(self, part: Part, end: Mapping[str, Any], now: float) -> dict[str, Any]:
        """Return what the light shows now of what it is told next, as far as anybody knows."""
        way = self._told.get(part)
        if way is not None and way.over > now:
            return way.at(now + (self.latency or 0))  # because it goes on until it hears of that
        says = {name: self._says.get(name) for name in end}
        return {} if None in says.values() else says

    @property
    def _silent(self) -> bool:
        """Whether the light has answered none of its last commands."""
        return sum(command.at > self._heard_at for command in self._under_way) >= _UNANSWERED

    def _give_up(self) -> None:
        """Stop waiting for what has taken too long.

        A timer for each command would do this too, but cost more (docs/adr/0008).
        """
        now = monotonic() + _TINY
        for command in [*self._under_way]:
            if not command.returned and now - command.at >= CALL_TIMEOUT:
                self._call_off(command)
            elif command.returned and now - command.at >= _PATIENCE:
                self._under_way.remove(command)

    def _call_off(self, command: _Sent) -> None:
        if not command.called_off:  # only once, so that it can clean up behind it
            command.called_off = True
            command.task.cancel()

    async def _perform(
        self,
        command: _Sent,
        message: Message,
        before: Collection[asyncio.Task[None]],
        behind: Sequence[_Told],
        send_only: bool,
    ) -> None:
        try:
            if before:
                await asyncio.wait(before)
            for fade in behind:
                await sleep(fade.over - monotonic())
            if before or behind:
                command.at = monotonic()
            await self._hass.services.async_call(
                LIGHT_DOMAIN,
                message.service,
                {ATTR_ENTITY_ID: self.entity_id, **message.data},
                blocking=True,
                context=command.context,
            )
        except asyncio.CancelledError:
            if not command.called_off:
                self._under_way.remove(command)
                raise  # Home Assistant is stopping, or the strip is being removed
            self._failed(command, TimeoutError(f"no answer within {CALL_TIMEOUT} seconds"))
            return
        except Exception as err:
            self._failed(command, err)
            return
        if self._failures >= _WORTH_A_WARNING:
            _LOGGER.info("%s takes commands again", self.entity_id)
        self._failures = 0
        self.accepted += 1
        if command.switches_off:
            self._owed = False
        command.returned = True
        self._returned_at = monotonic()
        for told in command.told:
            told.begins, told.arrived = self._returned_at, True
        if send_only:
            self._measure(command, send_only)
            self._under_way.remove(command)
            self._stir.set()
        elif command.reported or self._returned_at - command.at >= _AT_ONCE:
            self._answered(command)

    def _answered(self, command: _Sent) -> None:
        silent = self._silent
        self.answered += 1
        self._heard_at = max(self._heard_at, command.at)
        self._measure(command, send_only=False)
        self._under_way.remove(command)
        self._stir.set()
        if silent and not self._silent:
            self._news()

    def _measure(self, command: _Sent, send_only: bool) -> None:
        """Note how long a command took, unless the mode has changed since it was sent."""
        if send_only == self._send_only:
            self.latencies.append(monotonic() - command.at)
            self.latency = median(self.latencies)

    def _failed(self, command: _Sent, err: Exception) -> None:
        self._under_way.remove(command)
        self.failed += 1
        self.last_error = f"{type(err).__name__}: {err}"
        self._stir.set()
        self._news()
        if command.at < self._failed_at:
            return  # it is the same trouble, and since then the light was told everything anew
        self._failed_at = monotonic()
        self._failures += 1
        # One lost command is no reason to pause, but a light in trouble gets some rest.
        pause = min(2 ** (self._failures - 2), _LONGEST_PAUSE) if self._failures > 1 else 0
        self._rests_until = self._failed_at + pause
        self.hush()
        self.join()
        if self._failures == _WORTH_A_WARNING:
            _LOGGER.warning(
                "%s does not take commands (%s); FauxLed keeps trying", self.entity_id, err
            )


def _time_limit(command: _Sent) -> float:
    """Return until when to wait for a command, if there is no news of it."""
    if command.called_off:
        return inf  # it only has to notice
    return command.at + (_PATIENCE if command.returned else CALL_TIMEOUT)
