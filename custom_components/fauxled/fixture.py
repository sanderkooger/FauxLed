"""One light of a strip: what it is busy with, and how well it keeps up.

Of the frames of Solid, a light gets one command at a time. It is busy until it has answered, and
what the strip wants to tell it in the meantime is dropped, never queued (S6). docs/adr/0003
explains the choices.

In the mode Send only, nobody waits for the light: it is busy until Home Assistant has accepted the
command. Such a command never counts as answered. docs/adr/0011 says what that is good for.

For the engine, which plays native effects, a fixture is the driver of its light: the one way to it
through Home Assistant. What such a driver promises is in ``fauxled.driver`` (docs/adr/0026). The
ticks of an effect wait for no answer, so several commands can be under way there. Only a light that
answers nothing any more is left alone (docs/adr/0027).
"""

import asyncio
import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from math import ceil, inf
from statistics import median
from time import monotonic
from typing import Any, Literal, NamedTuple

from homeassistant.components.light import ATTR_TRANSITION
from homeassistant.components.light.const import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant, State, callback

from fauxled.driver import Command, Lamp
from fauxled.planner import Cue

from .adapters import ABILITIES, Adapter, Calibration, Capabilities, Message, Part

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
_LONGEST_PAUSE = 30  # between two attempts to reach a light that keeps failing
_WORTH_A_WARNING = 3  # failures in a row
_A_MOMENT = 0.001  # after which a time limit has passed for certain


class Order(NamedTuple):
    """What the worker thread has to know about a fixture to draw a frame for it."""

    adapter: Adapter
    busy: bool = False
    join: bool = False  # nobody knows what the light shows, so it has to be told everything
    again: bool = False  # its last target was dropped
    anew: Part = Part(0)  # what it has to be told even if it was told the same before
    mixed: bool = False  # its last colour came with a fade of its brightness, and may be wrong
    transition: float = 0


type Outcome = Message | Literal["skipped", "dropped"] | None


@dataclass(eq=False, slots=True)
class _Sent:
    """A command that is under way: until the light has answered it, or nobody waits any more."""

    at: float
    switches_off: bool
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
        self._available = False
        self._lit = False  # whether it is on, as far as anybody knows
        self._owed = False  # whether the strip is off and it has yet to hear that
        self._abilities: tuple[Any, ...] | None = None  # the attributes that say what it can do
        self._clipping_logged = False

        self._joining: float | None = SOFT  # how long the light takes to join in, if it has to
        self._then: Message | None = None  # the second step of that, once the first is done
        self._again = False
        self._anew = Part(0)
        self._mixed = False  # whether its last colour came with a fade of its brightness

        self._under_way: list[_Sent] = []  # in the order in which they were sent
        self._sent_at = 0.0  # the last one of all,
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

    @property
    def owes_off(self) -> bool:
        """Whether the strip is off and this light has yet to be told so.

        It owes an off when the strip was switched off and the light could not be told, or would
        not take it. Whoever keeps the strip off tells it again when it can be reached.
        """
        return self._owed

    @callback
    def forget_off(self) -> None:
        """Forget an off that the light owes, because the strip is not off any more."""
        self._owed = False

    @property
    def resting(self) -> bool:
        """Whether the light refused a command, and is left alone for a while."""
        return monotonic() < self._rests_until

    @callback
    def observe(self, state: State | None) -> bool:
        """Take over a new state; return whether the light came, went or can do something else."""
        before = self.ready, self.capabilities
        self._available = state is not None and state.state != STATE_UNAVAILABLE
        self._lit = state is not None and state.state == STATE_ON
        if self._available and state is not None and state.state == STATE_OFF:
            self._owed = False  # it is off, whoever told it
        if self._available:
            self.reported()  # getting lost is not an answer
        if state is not None:
            self.name = state.name
            # A light reports a new state after every command, and almost never a new ability.
            abilities = tuple(map(state.attributes.get, ABILITIES))
            if abilities != self._abilities:
                self._abilities = abilities
                self._take_over(Capabilities.probe(state.attributes))
        if before == (self.ready, self.capabilities):
            return False
        self.join()
        return True

    def _take_over(self, capabilities: Capabilities) -> None:
        if capabilities != self.capabilities:
            self.capabilities = capabilities
            drivable = capabilities.mode is not None
            self.adapter = Adapter(capabilities, self.calibration) if drivable else None

    @callback
    def reported(self) -> None:
        """Note that the light reported its state: the answer to its oldest command without one."""
        self._give_up()
        command = next((command for command in self._under_way if not command.reported), None)
        if command is not None:
            command.reported = True
            if command.returned:
                self._answered(command)

    @callback
    def change_mode(self, *, send_only: bool) -> None:
        """Wait for the light or not, from the next command on; what is under way stays as it is.

        The light joins in again: its pace is unknown, and so is what became of commands that nobody
        has waited for.
        """
        if send_only == self._send_only:
            return
        self._send_only = send_only
        self.latencies.clear()  # they say something else now
        self.latency = None
        if not send_only:
            # The light may still report what it was told before. That is not an answer to what it
            # is told next, so it first gets the time to do so.
            self._rests_until = max(self._rests_until, self.quiet_at)
        self.join()

    # --- frames -----------------------------------------------------------------------------------

    @callback
    def join(self, transition: float = SOFT) -> None:
        """Have the light told everything, because nobody knows what it shows (S1, S8).

        It gets its colour at once, and fades to its brightness for so many seconds.
        """
        self._joining, self._anew = transition, Part(0)

    @callback
    def remind(self, parts: Part) -> None:
        """Let the next frame tell the light these, even if it was told the same before."""
        self._anew |= parts

    @callback
    def order(self, tick: float) -> Order | None:
        """Say what the next frame needs to know; None leaves the fixture out.

        ``tick`` is the time from one frame to the next.
        """
        busy = self._busy()
        if self.adapter is None or not self._available:
            return None
        if busy:
            return Order(self.adapter, busy=True)
        joining, self._joining = self._joining, None
        again, self._again = self._again, False
        anew, self._anew = self._anew, Part(0)
        if joining is not None:
            return Order(self.adapter, join=True, transition=joining)
        # The light can only be told something at a tick, so its next command follows after this
        # many. The transition lasts until then (S2). There is none from a colour nobody knows (S4).
        ticks = max(ceil((self.latency or 0) / tick - 1e-6), 1)
        transition = 0 if Part.COLOR in anew else round(ticks * tick, 3)
        return Order(self.adapter, again=again, anew=anew, mixed=self._mixed, transition=transition)

    @callback
    def take(self, order: Order | None, outcome: Outcome) -> None:
        """Carry out what the frame has for the fixture, and count it."""
        if order is None or outcome is None:
            return
        if isinstance(outcome, Message) and self._busy():
            outcome = "dropped"  # the mode has changed while the frame was drawn
        if outcome == "skipped":
            self.skipped += 1
        elif outcome == "dropped":
            self.dropped += 1
            self._again = True
        elif order.join and order.adapter.fades:
            self._mixed = False
            first, then = outcome.in_steps(dark=not self._lit)
            self.send(first, order.transition, then)
        else:
            if Part.COLOR in outcome.parts:
                self._mixed = outcome.fades_both
            self.send(outcome)

    # --- the driver of the light, for the engine --------------------------------------------------

    @callback
    def lamp(self) -> Lamp | None:
        """Say how the light is doing; None if it cannot be reached or driven."""
        self._give_up()
        if self.adapter is None or not self._available:
            return None
        free = not self._silent and monotonic() >= self._rests_until
        known = self._joining is None
        if free:
            self._joining = None  # because now the engine will tell it everything
        return Lamp(self.adapter.abilities, free, known, self.latency)

    def translate(self, command: Command) -> Message | None:
        """Put a command in the words of Home Assistant; runs in the worker thread."""
        return None if self.adapter is None else self.adapter.translate(command)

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

    async def switch_off(self, transition: float) -> None:
        """Switch the light off as soon as it has finished what it is doing.

        A light that cannot be reached is told when it is back, and one that refuses is tried
        again, until it has heard that the strip is off or the strip is switched on.
        """
        self._then = None
        self._owed = True
        await self.finish()
        if self.adapter is not None and self._available:
            data = {ATTR_TRANSITION: transition} if self.adapter.fades else {}
            self.send(Message(SERVICE_TURN_OFF, data))
            await self.finish()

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

    @callback
    def send(self, message: Message, rest: float = 0, then: Message | None = None) -> None:
        """Set a command on its way, and another one as soon as it is done.

        Afterwards the light rests for so many seconds.
        """
        self._then = then  # and nothing else that was planned before
        self.sent += 1
        self._sent_at = monotonic()
        self._rests_until = self._sent_at + rest
        command = _Sent(self._sent_at, message.service == SERVICE_TURN_OFF)
        # To switch a light on can take several steps, and the last one of them does it. If it was
        # switched off in between, it would stay on. So these two never overtake each other.
        calls = self._calls
        apart = command.switches_off or any(call.switches_off for call in calls)
        before = [call.task for call in calls] if apart else []
        self._under_way.append(command)
        command.task = self._entry.async_create_background_task(
            self._hass,
            self._perform(command, message, before, self._send_only),
            f"{self._entry.title} to {self.entity_id}",
        )
        if self.clipped and not self._clipping_logged:
            self._clipping_logged = True
            _LOGGER.warning(
                "%s cannot show all colours of the strip %s; it shows the nearest white",
                self.entity_id,
                self._entry.title,
            )

    def _busy(self) -> bool:
        """Whether a frame has to leave the light alone: it has not answered yet, or it rests."""
        self._give_up()
        return bool(self._under_way) or monotonic() < self._rests_until

    @property
    def _silent(self) -> bool:
        """Whether the light has answered none of its last commands."""
        return sum(command.at > self._heard_at for command in self._under_way) >= _UNANSWERED

    def _give_up(self) -> None:
        """Stop waiting for what has taken too long.

        A timer for each command would do this too, but cost more (docs/adr/0008).
        """
        now = monotonic()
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
        before: list[asyncio.Task[None]],
        send_only: bool,
    ) -> None:
        try:
            if before:
                await asyncio.wait(before)
                command.at = monotonic()
            await self._hass.services.async_call(
                LIGHT_DOMAIN,
                message.service,
                {ATTR_ENTITY_ID: self.entity_id, **message.data},
                blocking=True,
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
        self._lit = not command.switches_off  # the light may say so only later
        if command.switches_off:
            self._owed = False
        command.returned = True
        if send_only:
            self._measure(command, send_only)
            self._under_way.remove(command)
        elif command.reported or monotonic() - command.at >= _AT_ONCE:
            self._answered(command)
        if self._then is not None:
            self.send(self._then, self._then.data[ATTR_TRANSITION])

    def _answered(self, command: _Sent) -> None:
        silent = self._silent
        self.answered += 1
        self._heard_at = max(self._heard_at, command.at)
        self._measure(command, send_only=False)
        self._under_way.remove(command)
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
        self._news()
        if command.at < self._failed_at:
            return  # it is the same trouble, and since then the light was told everything anew
        self._failed_at = monotonic()
        self._failures += 1
        # One lost command is no reason to pause, but a light in trouble gets some rest.
        pause = min(2 ** (self._failures - 2), _LONGEST_PAUSE) if self._failures > 1 else 0
        self._rests_until = self._failed_at + pause
        self.join()
        if self._failures == _WORTH_A_WARNING:
            _LOGGER.warning(
                "%s does not take commands (%s); FauxLed keeps trying", self.entity_id, err
            )
