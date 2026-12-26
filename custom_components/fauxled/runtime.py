"""The frame loop of a strip.

The event loop only keeps time and sends commands. All computing, which is the engine and the
adapters, happens in one worker thread for each strip (K7). Everything here belongs to the event
loop, except the methods that say so.
"""

import logging
from asyncio import Task, gather, sleep, wait
from collections import deque
from collections.abc import Callable, Collection, Coroutine, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from math import inf
from time import monotonic
from typing import Any
from zlib import crc32

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    EventStateReportedData,
    HomeAssistant,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_state_report_event,
)
from homeassistant.helpers.start import async_at_started

from fauxled.effects import EFFECTS
from fauxled.engine import Strip, Target

from .adapters import Calibration
from .const import (
    CONF_CALIBRATION,
    CONF_DELIVERY_MODE,
    CONF_FIXTURES,
    CONF_FRAME_RATE,
    DEFAULT_FRAME_RATE,
    DOMAIN,
    READBACK,
    SEND_ONLY,
)
from .fixture import SOFT, Fixture, Order, Outcome
from .self_test import SelfTest

_LOGGER = logging.getLogger(__name__)

type FauxLedConfigEntry = ConfigEntry[Runtime]


@dataclass(frozen=True, slots=True)
class _Fade:
    """The master level on its way from one value to another."""

    start: float
    end: float
    begins: float
    seconds: float

    def at(self, now: float) -> float:
        """Return the level at a moment."""
        passed = (now - self.begins) / self.seconds if self.seconds else 1
        return self.start + (self.end - self.start) * min(max(passed, 0), 1)


class Runtime:
    """Animates the lights of one strip."""

    def __init__(self, hass: HomeAssistant, entry: FauxLedConfigEntry) -> None:
        """Prepare a strip that is off."""
        self.on = False
        self.brightness = 255  # the master level, which only the user changes (S5)
        self.report: dict[str, Any] | None = None  # of the last self-test

        self._hass = hass
        self._entry = entry
        ids: list[str] = entry.options[CONF_FIXTURES]
        calibration: dict[str, Any] = entry.options.get(CONF_CALIBRATION, {})
        send_only = self.delivery_mode == SEND_ONLY
        self.fixtures = [
            Fixture(
                hass,
                entry,
                entity_id,
                Calibration(**calibration.get(entity_id, {})),
                send_only=send_only,
            )
            for entity_id in ids
        ]
        # The seed keeps two strips from flashing in step.
        self._strip = Strip(ids, seed=crc32(entry.entry_id.encode()))
        self.look: dict[str, Any] = self._strip.snapshot()  # what the worker's strip shows

        self._worker = ThreadPoolExecutor(1, thread_name_prefix=f"fauxled {entry.title}")
        self._work: Task[None] | None = None  # animating, switching off or testing: one at a time
        self._testing = False
        self._listeners: list[Callable[[], None]] = []
        self._level = _Fade(0, 0, 0, 0)
        self._drawn_level = 0.0
        self._ticks: deque[float] = deque(maxlen=50)

    @callback
    def async_start(self) -> None:
        """Follow the states of the lights until the config entry is unloaded."""
        by_id = {fixture.entity_id: fixture for fixture in self.fixtures}
        for entity_id, fixture in by_id.items():
            fixture.observe(self._hass.states.get(entity_id))

        @callback
        def changed(event: Event[EventStateChangedData]) -> None:
            if by_id[event.data["entity_id"]].observe(event.data["new_state"]):
                self.async_tell()

        @callback
        def reported(event: Event[EventStateReportedData]) -> None:
            by_id[event.data["entity_id"]].confirm()

        for stop in (
            async_track_state_change_event(self._hass, by_id, changed),
            async_track_state_report_event(self._hass, by_id, reported),
            self._hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._stopping),
        ):
            self._entry.async_on_unload(stop)

    @callback
    def async_listen(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call the listener after every change of the strip, until told otherwise."""
        self._listeners.append(listener)

        @callback
        def stop() -> None:
            self._listeners.remove(listener)

        return stop

    @callback
    def async_tell(self) -> None:
        """Let all entities know that the strip has changed."""
        for listener in self._listeners:
            listener()

    async def _stopping(self, _event: Event) -> None:
        # Home Assistant waits for every command, so one that never ends has to be called off.
        await gather(self.async_close(), *(fixture.finish() for fixture in self.fixtures))

    async def async_close(self) -> None:
        """Stop the animation and the worker thread; the lights stay as they are."""
        if self._work is not None and not self._work.done():
            self._work.cancel()
            await wait([self._work])
        self._ticks.clear()
        await self._hass.async_add_executor_job(self._worker.shutdown)

    # --- on, off and what is shown ----------------------------------------------------------------

    @callback
    def async_turn_on(self, brightness: int | None = None, fade: float | None = None) -> None:
        """Switch the strip on, or change its level; ``fade`` is in seconds."""
        now = monotonic()
        if self.on and self._work is not None and not self._testing:
            if brightness is not None:
                seconds = SOFT if fade is None else fade
                self._level = _Fade(self._level.at(now), brightness / 255, now, seconds)
                self.brightness = brightness
            return
        self.on = True
        self.brightness = brightness or self.brightness
        # Without a transition, each light fades by itself from whatever it shows to its first
        # colour. With one, the strip comes up from dark, already moving.
        self._level = _Fade(0, self.brightness / 255, now, 0 if fade is None else fade)
        self._animate_from_here(SOFT if fade is None else self._tick)

    async def async_turn_off(self, fade: float | None = None) -> None:
        """Stop the animation and switch the lights off."""
        self.on = False
        self.async_tell()
        await self._switch_off(SOFT if fade is None else fade)

    async def async_change(
        self, change: Callable[[Strip], None], fade: float | None = None
    ) -> None:
        """Change what the strip shows. While it is on, the lights fade over.

        Whoever asks for the change calls ``async_tell`` once everything is changed.
        """
        seconds = 0 if not self.on else SOFT if fade is None else fade
        known = (fixture.capabilities for fixture in self.fixtures)
        apart = any(light is not None and light.white_apart for light in known)
        self.look = await self._in_worker(self._changed, change, seconds * 1000, apart)

    async def async_set(self, *, master_speed: float | None = None, **settings: Any) -> None:
        """Change controls of the strip; their names are those of ``Settings``."""

        def change(strip: Strip) -> None:
            strip.settings = replace(strip.settings, **settings)
            if master_speed is not None:
                strip.master_speed = master_speed

        await self.async_change(change)
        self.async_tell()

    def _animate_from_here(self, transition: float) -> None:
        for fixture in self.fixtures:
            fixture.join(transition)
        self._do(self._animate(self._strip))

    async def _switch_off(self, transition: float) -> None:
        async def all_lights() -> None:
            await gather(*(fixture.switch_off(transition) for fixture in self.fixtures))

        # This takes the place of the animation, and the next animation can take its place in turn.
        # So switching on does not have to wait until a slow light is off.
        await wait([self._do(all_lights())])

    def _do(self, work: Coroutine[Any, Any, None]) -> Task[None]:
        """Do this from now on, instead of what the strip was doing."""
        if self._work is not None:
            self._work.cancel()
        self._ticks.clear()
        self._work = self._entry.async_create_background_task(
            self._hass, self._guarded(work), f"{self._entry.title}: animation"
        )
        return self._work

    async def _guarded(self, work: Coroutine[Any, Any, None]) -> None:
        try:
            await work
        except Exception:
            _LOGGER.exception("The strip %s stopped because of an error", self._entry.title)
            self._ticks.clear()
            self.on = False
            self.async_tell()

    # --- frames -----------------------------------------------------------------------------------

    @property
    def frame_rate(self) -> int:
        """How many frames per second the user wants (K5)."""
        rate: int = self._entry.options.get(CONF_FRAME_RATE, DEFAULT_FRAME_RATE)
        return rate

    @callback
    def async_set_frame_rate(self, rate: int) -> None:
        """Change the frame rate from the next frame on, and remember it.

        What a frame shows depends on the time alone, so nothing jumps (R5).
        """
        options = {**self._entry.options, CONF_FRAME_RATE: rate}
        self._hass.config_entries.async_update_entry(self._entry, options=options)
        self._ticks.clear()
        self.async_tell()

    @property
    def delivery_mode(self) -> str:
        """Whether a light is waited for before it gets its next command (S6)."""
        mode: str = self._entry.options.get(CONF_DELIVERY_MODE, READBACK)
        return mode

    @callback
    def async_set_delivery_mode(self, mode: str) -> None:
        """Change the mode from the next command of each light on, and remember it.

        A self-test cannot change it on its way, because its report is about one mode.
        """
        if mode == self.delivery_mode:
            return
        if self._testing:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="test_running")
        options = {**self._entry.options, CONF_DELIVERY_MODE: mode}
        self._hass.config_entries.async_update_entry(self._entry, options=options)
        for fixture in self.fixtures:
            fixture.change_mode(send_only=mode == SEND_ONLY)
        self.async_tell()

    @property
    def _tick(self) -> float:
        """The seconds from one frame to the next."""
        return 1 / self.frame_rate

    @property
    def tick_rate(self) -> float:
        """The frames per second that there really were, over the last 50 frames."""
        if len(self._ticks) < 2:
            return 0
        return (len(self._ticks) - 1) / (self._ticks[-1] - self._ticks[0])

    async def _animate(self, strip: Strip, seconds: float = inf) -> None:
        """Send a frame at every tick of a monotonic clock (S2)."""
        begin = due = last = monotonic()
        while last - begin < seconds:
            now, tick = monotonic(), self._tick
            self._ticks.append(now)
            orders = [fixture.order(tick) for fixture in self.fixtures]
            outcomes, look = await self._in_worker(
                self._draw, strip, (now - last) * 1000, self._level.at(now), orders
            )
            for fixture, order, outcome in zip(self.fixtures, orders, outcomes, strict=True):
                fixture.take(order, outcome)
            if strip is self._strip:
                before, self.look = self.look, look
                if _entry_on(before) != _entry_on(look):
                    self.async_tell()
            last = now
            due = max(due + tick, monotonic())  # a late frame is not made up for
            await sleep(due - monotonic())

    # --- self-test (H8) ---------------------------------------------------------------------------

    async def async_self_test(self, codes: Collection[str], seconds: float) -> dict[str, Any]:
        """Play each of the effects for so many seconds, and report how the lights coped.

        Afterwards the strip goes on with what it was doing. Switching it on or off ends the test.
        """
        if self._testing:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="test_running")
        self._testing = True
        test = SelfTest(self.fixtures, self.delivery_mode)
        try:
            await wait([self._do(self._sweep(test, codes, seconds))])
            if len(test.effects) < len(codes):
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="test_stopped")
        finally:
            self._testing = False
        self.report = test.report()
        if self.on:
            self._animate_from_here(SOFT)
        else:
            await self._switch_off(SOFT)
        return self.report

    async def _sweep(self, test: SelfTest, codes: Collection[str], seconds: float) -> None:
        # A strip of its own, so that the one the user sees stays as it is.
        strip = Strip(self._strip.fixtures)
        level = self.brightness / 255
        self._level = _Fade(level, level, 0, 0)
        # The answers to what the lights were told before are not a part of the test. One that comes
        # late would count for the first command, and that one's for the second, until the end.
        await gather(*(fixture.finish() for fixture in self.fixtures))
        await sleep(max(fixture.quiet_at for fixture in self.fixtures) - monotonic())
        test.begin()
        for code in codes:
            await self._in_worker(strip.select, code)
            for fixture in self.fixtures:
                fixture.join(self._tick)
            with test.effect(EFFECTS[code].meta.name):
                await self._animate(strip, seconds)
                await gather(*(fixture.finish() for fixture in self.fixtures))

    # --- in the worker thread ---------------------------------------------------------------------

    async def _in_worker[*Ts, T](self, function: Callable[[*Ts], T], *args: *Ts) -> T:
        return await self._hass.loop.run_in_executor(self._worker, function, *args)

    def _changed(
        self, change: Callable[[Strip], None], fade_ms: float, white_apart: bool = False
    ) -> dict[str, Any]:
        """Change the strip; runs in the worker."""
        self._strip.crossfade_ms, self._strip.white_apart = fade_ms, white_apart
        change(self._strip)
        return self._strip.snapshot()

    def _draw(
        self, strip: Strip, elapsed_ms: float, level: float, orders: list[Order | None]
    ) -> tuple[list[Outcome], dict[str, Any]]:
        """Draw a frame and decide what each fixture has to be told; runs in the worker."""
        for entity_id, order in zip(strip.fixtures, orders, strict=True):
            if order is not None and (order.join or order.again):
                strip.resend(entity_id)
                if order.join:
                    order.adapter.forget()
        frame = strip.advance(elapsed_ms)
        new_level = level != self._drawn_level
        self._drawn_level = level

        def outcome(target: Target, order: Order | None) -> Outcome:
            if order is None:
                return None
            if not (target.changed or new_level):
                return "skipped"
            if order.busy:
                return "dropped"
            told = order.adapter.command(target.color, level, order.transition, frame.white)
            return told or "skipped"

        return list(map(outcome, frame.targets, orders)), strip.snapshot()

    # --- saved state ------------------------------------------------------------------------------

    @property
    def saved(self) -> dict[str, Any]:
        """Everything that has to survive a restart, as plain JSON values (S9, H5)."""
        return {"on": self.on, "brightness": self.brightness, "strip": self.look}

    async def async_restore(self, saved: Mapping[str, Any]) -> None:
        """Go on from a saved state; a damaged one is reported and ignored."""
        try:
            on, brightness = saved["on"], saved["brightness"]
            if not isinstance(on, bool) or brightness not in range(1, 256):
                raise ValueError("impossible values")
            self.look = await self._in_worker(self._changed, lambda s: s.restore(saved["strip"]), 0)
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            _LOGGER.warning("The strip %s starts afresh: %s", self._entry.title, err)
            return
        self.on, self.brightness = on, brightness

        # While Home Assistant starts, it waits until no command is under way any more. A running
        # animation always has some, so it has to wait until Home Assistant is ready.
        @callback
        def begin(_hass: HomeAssistant) -> None:
            if self.on and self._work is None:
                self.async_turn_on()

        self._entry.async_on_unload(async_at_started(self._hass, begin))


def _entry_on(look: Mapping[str, Any]) -> int | None:
    """Return the number of the entry that is on, if a playlist is being played."""
    playlist: Mapping[str, Any] | None = look["playlist"]
    return None if playlist is None else playlist["entry"]
