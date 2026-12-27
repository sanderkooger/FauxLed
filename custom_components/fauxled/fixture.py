"""One light of a strip: what it is busy with, and how well it keeps up.

A light gets one command at a time. It is busy until it has answered, and what the strip wants to
tell it in the meantime is dropped, never queued (S6). docs/adr/0003 explains the choices.

In the mode Send only, nobody waits for the light: it is busy until Home Assistant has accepted the
command. Such a command never counts as answered. docs/adr/0011 says what that is good for.

A native effect gives the light fades instead of frames. Then it says by itself when it can be told
something again, because the next frame that would ask it can be a minute away (docs/adr/0015).
"""

import asyncio
import logging
from collections import deque
from collections.abc import Callable
from math import ceil, inf
from statistics import median
from time import monotonic
from typing import Any, Literal, NamedTuple

from homeassistant.components.light import ATTR_TRANSITION
from homeassistant.components.light.const import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_TURN_OFF, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, State, callback

from fauxled.native import USUAL_BUSY, NativeSpec
from fauxled.planner import Fade, Lamp

from .adapters import ABILITIES, Adapter, Calibration, Capabilities, Command

_LOGGER = logging.getLogger(__name__)

# All times are in seconds.
SOFT = 0.75  # how long a light takes to join in, and WLED's default for every change that shows
CALL_TIMEOUT = 10  # after which a command counts as failed
# A command that returns faster than this was only handed over. The light has answered once its new
# state arrives, or is given up on after _PATIENCE. In Send only, that does not matter.
_AT_ONCE = 0.01
_PATIENCE = 1.0
_LONGEST_PAUSE = 30  # between two attempts to reach a light that keeps failing
_WORTH_A_WARNING = 3  # failures in a row
_A_MOMENT = 0.001  # after which a time limit has passed for certain


class Order(NamedTuple):
    """What the worker thread has to know about a fixture to draw a frame for it."""

    adapter: Adapter
    busy: bool = False
    join: bool = False  # nobody knows what the light shows, so it has to be told everything
    again: bool = False  # its last target was dropped
    transition: float = 0


type Outcome = Command | Literal["skipped", "dropped"] | None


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

        ``news`` is called when the light has taken a command, has answered or has failed.
        """
        self.entity_id = entity_id
        self.name = entity_id  # what people call the light, as soon as that is known
        self.calibration = calibration
        self.capabilities: Capabilities | None = None
        self.sent = self.skipped = self.dropped = self.failed = 0
        self.accepted = 0  # by Home Assistant, which did not report an error
        self.answered = 0  # by the light, if somebody waited for that
        self.fades = self.late_fades = self.knots_skipped = 0  # of native effects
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
        self._abilities: tuple[Any, ...] | None = None  # the attributes that say what it can do
        self._clipping_logged = False
        self._left_out_logged = False

        self._joining: float | None = SOFT  # the transition of the command that joins the light in
        self._again = False

        self._command: asyncio.Task[None] | None = None
        self._late = False  # the command was called off, because it took too long
        self._sent_at = 0.0
        self._confirmed = False  # the light reported a state since the last command
        self._waiting = False  # the last command returned at once, and nothing was reported yet
        self._rests_until = 0.0
        self._failures = 0  # in a row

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
    def observe(self, state: State | None) -> bool:
        """Take over a new state; return whether the light came, went or can do something else."""
        before = self.ready, self.capabilities
        self._available = state is not None and state.state != STATE_UNAVAILABLE
        if self._available:
            self.confirm()  # getting lost is not an answer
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
    def confirm(self) -> None:
        """Note that the light reported its state, which ends the wait for an answer."""
        self._confirmed = True
        if self._waiting:
            self._answered()
            self._news()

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
        """Let the next command tell the light everything, with this transition (S1, S8)."""
        self._joining = transition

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
        if joining is not None:
            return Order(self.adapter, join=True, transition=joining)
        # The light can only be told something at a tick, so its next command follows after this
        # many. The transition lasts until then (S2).
        ticks = max(ceil((self.latency or 0) / tick - 1e-6), 1)
        return Order(self.adapter, again=again, transition=round(ticks * tick, 3))

    @callback
    def take(self, order: Order | None, outcome: Outcome) -> None:
        """Carry out what the frame has for the fixture, and count it."""
        if order is None or outcome is None:
            return
        if isinstance(outcome, Command) and self._busy():
            outcome = "dropped"  # the mode has changed while the frame was drawn
        if outcome == "skipped":
            self.skipped += 1
        elif outcome == "dropped":
            self.dropped += 1
            self._again = True
        else:
            self._send(outcome, rest=order.transition if order.join and order.adapter.fades else 0)
            self._warn_if_clipped()

    def _warn_if_clipped(self) -> None:
        if self.clipped and not self._clipping_logged:
            self._clipping_logged = True
            _LOGGER.warning(
                "%s cannot show all colours of the strip %s; it shows the nearest white",
                self.entity_id,
                self._entry.title,
            )

    # --- fades ------------------------------------------------------------------------------------

    @callback
    def lamp(self) -> Lamp | None:
        """Say what the planner of a native effect has to know; None leaves the fixture out."""
        busy = self._busy()
        if self.adapter is None or not self._available:
            return None
        joining = self._joining
        if not busy:
            self._joining = None  # because now it will be told
        white = self.capabilities is not None and self.capabilities.white is not None
        return Lamp(not busy, self.latency or USUAL_BUSY, self.adapter.fades, joining, white)

    @callback
    def warn_if_left_out(self, spec: NativeSpec) -> None:
        """Say so if an effect is made of whites, and this light has only one (ADR 0018).

        Nobody could know that when the effect was chosen, or it would have been refused.
        """
        if not spec.white or self.capabilities is None or self.capabilities.white is not None:
            return
        if not self._left_out_logged:
            self._left_out_logged = True
            _LOGGER.warning(
                "%s has no adjustable white, so the strip %s leaves it out of %s",
                self.entity_id,
                self._entry.title,
                spec.name,
            )

    @callback
    def begin(self, fade: Fade, command: Command | None) -> bool:
        """Let the light begin a fade, and count it; return whether that is on time.

        The command is None if the light needs none, because the difference is too small for it. A
        fade that has to be told again is late, because the light did not take the last command.
        """
        late = fade.late or self._failures > 0
        self.fades += 1
        self.late_fades += late
        self.knots_skipped += fade.skipped
        if command is None:
            self.skipped += 1
        else:
            self._send(command)
            self._warn_if_clipped()
        return not late

    @property
    def next_look(self) -> float:
        """When to look after the light again, even if there is no news of it by then."""
        if self._command is not None and not self._command.done():
            when = inf if self._late else self._sent_at + CALL_TIMEOUT
        else:
            when = self._sent_at + _PATIENCE if self._waiting else self._rests_until
        return when + _A_MOMENT if when > monotonic() else inf

    async def switch_off(self, transition: float) -> None:
        """Switch the light off as soon as it has finished what it is doing."""
        await self.finish()
        if self.adapter is not None and self._available:
            data = {ATTR_TRANSITION: transition} if self.adapter.fades else {}
            self._send(Command(SERVICE_TURN_OFF, data))
            await self.finish()

    async def finish(self) -> None:
        """Wait for the command that is under way, but no longer than its time limit."""
        if self._command is not None and not self._command.done():
            left = self._sent_at + CALL_TIMEOUT - monotonic()
            _, late = await asyncio.wait([self._command], timeout=max(left, 0))
            if late:
                self._call_off(self._command)
                await asyncio.wait(late, timeout=1)  # it only has to notice

    # --- commands ---------------------------------------------------------------------------------

    def _busy(self) -> bool:
        now = monotonic()
        if self._command is not None and not self._command.done():
            # A timer for each command would do this too, but cost more (docs/adr/0008).
            if now - self._sent_at >= CALL_TIMEOUT:
                self._call_off(self._command)
            return True
        if self._waiting and now - self._sent_at >= _PATIENCE:
            self._waiting = False
        return self._waiting or now < self._rests_until

    def _call_off(self, command: asyncio.Task[None]) -> None:
        if not self._late:  # only once, so that it can clean up behind it
            self._late = True
            command.cancel()

    def _send(self, command: Command, rest: float = 0) -> None:
        self.sent += 1
        self._sent_at = monotonic()
        self._rests_until = self._sent_at + rest
        self._confirmed = self._waiting = self._late = False
        self._command = self._entry.async_create_background_task(
            self._hass,
            self._perform(command, self._send_only),
            f"{self._entry.title} to {self.entity_id}",
        )

    async def _perform(self, command: Command, send_only: bool) -> None:
        try:
            await self._carry_out(command, send_only)
        finally:
            self._news()

    async def _carry_out(self, command: Command, send_only: bool) -> None:
        try:
            await self._hass.services.async_call(
                LIGHT_DOMAIN,
                command.service,
                {ATTR_ENTITY_ID: self.entity_id, **command.data},
                blocking=True,
            )
        except asyncio.CancelledError:
            if not self._late:
                raise  # the strip is being removed
            self._failed(TimeoutError(f"no answer within {CALL_TIMEOUT} seconds"))
            return
        except Exception as err:
            self._failed(err)
            return
        if self._failures >= _WORTH_A_WARNING:
            _LOGGER.info("%s takes commands again", self.entity_id)
        self._failures = 0
        self.accepted += 1
        if send_only:
            self._measure(send_only)
        elif self._confirmed or monotonic() - self._sent_at >= _AT_ONCE:
            self._answered()
        else:
            self._waiting = True

    def _answered(self) -> None:
        self._waiting = False
        self.answered += 1
        self._measure(send_only=False)

    def _measure(self, send_only: bool) -> None:
        """Note how long the command took, unless the mode has changed since it was sent."""
        if send_only == self._send_only:
            self.latencies.append(monotonic() - self._sent_at)
            self.latency = median(self.latencies)

    def _failed(self, err: Exception) -> None:
        self.failed += 1
        self.last_error = f"{type(err).__name__}: {err}"
        self._failures += 1
        # One lost command is no reason to pause, but a light in trouble gets some rest.
        pause = min(2 ** (self._failures - 2), _LONGEST_PAUSE) if self._failures > 1 else 0
        self._rests_until = monotonic() + pause
        self.join()
        if self._failures == _WORTH_A_WARNING:
            _LOGGER.warning(
                "%s does not take commands (%s); FauxLed keeps trying", self.entity_id, err
            )
