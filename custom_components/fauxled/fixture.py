"""One light of a strip: what it is busy with, and how well it keeps up.

A light gets one command at a time. It is busy until it has answered, and what the strip wants to
tell it in the meantime is dropped, never queued (S6). docs/adr/0003 explains the choices.
"""

import asyncio
import logging
from collections import deque
from math import ceil
from statistics import median
from time import monotonic
from typing import Any, Literal, NamedTuple

from homeassistant.components.light import ATTR_TRANSITION
from homeassistant.components.light.const import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID, SERVICE_TURN_OFF, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, State, callback

from .adapters import Adapter, Calibration, Capabilities, Command

_LOGGER = logging.getLogger(__name__)

# All times are in seconds.
TICK = 0.1  # from one frame to the next
SOFT = 0.75  # how long a light takes to join in, and WLED's default for every change that shows
CALL_TIMEOUT = 10  # after which a command counts as failed
# A command that returns faster than this was only handed over. The light has answered once its new
# state arrives, or is given up on after _PATIENCE.
_AT_ONCE = 0.01
_PATIENCE = 1.0
_LONGEST_PAUSE = 30  # between two attempts to reach a light that keeps failing
_WORTH_A_WARNING = 3  # failures in a row


class Order(NamedTuple):
    """What the worker thread has to know about a fixture to draw a frame for it."""

    adapter: Adapter
    busy: bool = False
    join: bool = False  # nobody knows what the light shows, so it has to be told everything
    again: bool = False  # its last target was dropped
    transition: float = TICK


type Outcome = Command | Literal["skipped", "dropped"] | None


class Fixture:
    """The connection to one light. It belongs to the event loop; the worker uses the adapter."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry[Any],
        entity_id: str,
        calibration: Calibration,
    ) -> None:
        """Start without knowing anything about the light."""
        self.entity_id = entity_id
        self.calibration = calibration
        self.capabilities: Capabilities | None = None
        self.sent = self.answered = self.skipped = self.dropped = self.failed = 0
        self.last_error: str | None = None
        self.latencies: deque[float] = deque(maxlen=50)

        self._hass = hass
        self._entry = entry
        self._adapter: Adapter | None = None
        self._available = False
        self._clipping_logged = False

        self._joining: float | None = SOFT  # the transition of the command that joins the light in
        self._again = False
        self._pace = TICK

        self._command: asyncio.Task[None] | None = None
        self._sent_at = 0.0
        self._confirmed = False  # the light reported a state since the last command
        self._waiting = False  # the last command returned at once, and nothing was reported yet
        self._rests_until = 0.0
        self._failures = 0  # in a row

    # --- what is known about the light ------------------------------------------------------------

    @property
    def ready(self) -> bool:
        """Whether the light can be reached and driven."""
        return self._available and self._adapter is not None

    @property
    def clipped(self) -> bool:
        """Whether the light was asked for a colour it cannot show (C3)."""
        return self._adapter is not None and self._adapter.clipped

    @property
    def latency(self) -> float | None:
        """The median time it takes to answer, over the last commands."""
        return median(self.latencies) if self.latencies else None

    @callback
    def observe(self, state: State | None) -> bool:
        """Take over a new state; return whether the light came, went or can do something else."""
        before = self.ready, self.capabilities
        self._available = state is not None and state.state != STATE_UNAVAILABLE
        if self._available:
            self.confirm()  # getting lost is not an answer
        if state is not None:
            capabilities = Capabilities.probe(state.attributes)
            if capabilities != self.capabilities:
                self.capabilities = capabilities
                drivable = capabilities.mode is not None
                self._adapter = Adapter(capabilities, self.calibration) if drivable else None
        if before == (self.ready, self.capabilities):
            return False
        self.join()
        return True

    @callback
    def confirm(self) -> None:
        """Note that the light reported its state, which ends the wait for an answer."""
        self._confirmed = True
        if self._waiting:
            self._answered()

    # --- frames -----------------------------------------------------------------------------------

    @callback
    def join(self, transition: float = SOFT) -> None:
        """Let the next command tell the light everything, with this transition (S1, S8)."""
        self._joining = transition

    @callback
    def order(self) -> Order | None:
        """Say what the next frame needs to know; None leaves the fixture out."""
        if self._adapter is None or not self._available:
            return None
        if self._busy():
            return Order(self._adapter, busy=True)
        joining, self._joining = self._joining, None
        again, self._again = self._again, False
        if joining is None:
            return Order(self._adapter, again=again, transition=self._pace)
        return Order(self._adapter, join=True, transition=joining)

    @callback
    def take(self, order: Order | None, outcome: Outcome) -> None:
        """Carry out what the frame has for the fixture, and count it."""
        if order is None or outcome is None:
            return
        if outcome == "skipped":
            self.skipped += 1
        elif outcome == "dropped":
            self.dropped += 1
            self._again = True
        else:
            self._send(outcome, rest=order.transition if order.join and order.adapter.fades else 0)
            if order.adapter.clipped and not self._clipping_logged:
                self._clipping_logged = True
                _LOGGER.warning(
                    "%s cannot show all colours of the strip %s; it shows the nearest white",
                    self.entity_id,
                    self._entry.title,
                )

    async def switch_off(self, transition: float) -> None:
        """Switch the light off as soon as it has finished what it is doing."""
        await self.finish()
        if self._adapter is not None and self._available:
            data = {ATTR_TRANSITION: transition} if self._adapter.fades else {}
            self._send(Command(SERVICE_TURN_OFF, data))
            await self.finish()

    async def finish(self) -> None:
        """Wait for the command that is under way; it cannot take longer than its time limit."""
        if self._command is not None and not self._command.done():
            await asyncio.wait([self._command])

    # --- commands ---------------------------------------------------------------------------------

    def _busy(self) -> bool:
        now = monotonic()
        if self._waiting and now - self._sent_at >= _PATIENCE:
            self._waiting = False
        under_way = self._command is not None and not self._command.done()
        return under_way or self._waiting or now < self._rests_until

    def _send(self, command: Command, rest: float = 0) -> None:
        self.sent += 1
        self._sent_at = monotonic()
        self._rests_until = self._sent_at + rest
        self._confirmed = self._waiting = False
        self._command = self._entry.async_create_background_task(
            self._hass, self._perform(command), f"{self._entry.title} to {self.entity_id}"
        )

    async def _perform(self, command: Command) -> None:
        try:
            async with asyncio.timeout(CALL_TIMEOUT):
                await self._hass.services.async_call(
                    LIGHT_DOMAIN,
                    command.service,
                    {ATTR_ENTITY_ID: self.entity_id, **command.data},
                    blocking=True,
                )
        except Exception as err:
            self._failed(err)
            return
        if self._failures >= _WORTH_A_WARNING:
            _LOGGER.info("%s takes commands again", self.entity_id)
        self._failures = 0
        if self._confirmed or monotonic() - self._sent_at >= _AT_ONCE:
            self._answered()
        else:
            self._waiting = True

    def _answered(self) -> None:
        """Measure the latency, and match the transitions to it (S2)."""
        self._waiting = False
        self.answered += 1
        self.latencies.append(monotonic() - self._sent_at)
        # A light can only be told something at a tick, so the next command follows after this:
        self._pace = round(max(ceil(median(self.latencies) / TICK - 1e-6), 1) * TICK, 3)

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
