"""The loop of a strip.

The event loop only keeps time and sends commands. All computing, which is the engine and the
adapters, happens in one worker thread for each strip (K7). Everything here belongs to the event
loop, except the methods that say so.

WLED's effects get a frame at every tick. A native effect has no ticks: the loop sleeps until a
light needs a fade, has answered or was given something else to show (ADR 0013).
"""

import logging
from asyncio import Event as Signal
from asyncio import Task, create_task, gather, sleep, wait
from collections import deque
from collections.abc import Awaitable, Callable, Collection, Coroutine, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, fields, replace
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
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_state_report_event,
)
from homeassistant.helpers.start import async_at_started

from fauxled.catalogue import CATALOGUE
from fauxled.color import RGB
from fauxled.effect import SOLID
from fauxled.engine import Plan, Strip, Target
from fauxled.native import USUAL_WHITES, Motion, UnfitError, seen
from fauxled.natives import NATIVES
from fauxled.planner import Lamp

from .adapters import Adapter, Calibration, Command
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

_MOTION = {field.name for field in fields(Motion)}
_A_WHILE = 60  # seconds, over which the commands of a native effect are counted
# What to tell the user if an effect does not suit the strip, for each reason that the core has.
_REFUSALS = {"few": "too_few_lights", "many": "too_many_lights", "white": "no_adjustable_white"}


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

    def left(self, now: float) -> float:
        """Return how many seconds it is still on its way."""
        return max(self.begins + self.seconds - now, 0)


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
        self._news = Signal()  # that a native effect waits for
        self.fixtures = [
            Fixture(
                hass,
                entry,
                entity_id,
                Calibration(**calibration.get(entity_id, {})),
                send_only=send_only,
                news=self._news.set,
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
        self._ticks: deque[float] = deque(maxlen=50)
        self.plan: Plan | None = None  # of the native effect that is being played
        self._on_time: deque[bool] = deque(maxlen=100)  # whether each of its last fades was
        self._told: deque[float] = deque(maxlen=1000)  # when it has sent its last commands,
        self._counts_from = 0.0  # and since when they are counted

        # These belong to the worker: the level that it knows of, and until when time has passed.
        self._drawn_level = 0.0
        self._known_level = self._level
        self._played_until = 0.0

    @callback
    def async_start(self) -> None:
        """Follow the states of the lights until the config entry is unloaded."""
        by_id = {fixture.entity_id: fixture for fixture in self.fixtures}
        for entity_id, fixture in by_id.items():
            fixture.observe(self._hass.states.get(entity_id))

        @callback
        def changed(event: Event[EventStateChangedData]) -> None:
            fixture = by_id[event.data["entity_id"]]
            name = fixture.name
            if fixture.observe(event.data["new_state"]):
                self._news.set()
                self.async_tell()
            elif fixture.name != name:
                self.async_tell()  # and the light needs no command for that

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

    # --- which effects suit the strip (ADR 0018) --------------------------------------------------

    @property
    def whites(self) -> tuple[int, int] | None:
        """The warmest and the coolest white that all lights have, or None if some have only one.

        Nobody knows that of a light that was not there yet, so only the others count.
        """
        known = [fixture.capabilities for fixture in self.fixtures if fixture.capabilities]
        if any(light.white is None for light in known):
            return None
        if not known:
            return USUAL_WHITES
        ends = max(light.min_kelvin for light in known), min(light.max_kelvin for light in known)
        return min(ends), max(ends)

    def unfit(self, code: str) -> UnfitError | None:
        """Return why the strip cannot show an effect, or None if it can."""
        try:
            if code in NATIVES:
                NATIVES[code].check(len(self.fixtures), self.whites)
        except UnfitError as err:
            return err
        return None

    def refusal(self, err: UnfitError) -> ServiceValidationError:
        """Say in the words of the user why the strip cannot show an effect."""
        only_one = [
            f.entity_id for f in self.fixtures if f.capabilities and not f.capabilities.white
        ]
        return ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key=_REFUSALS[err.why],
            translation_placeholders={
                "effect": err.spec.name,
                "least": str(err.spec.least),
                "most": str(err.spec.most),
                "count": str(len(self.fixtures)),
                "lights": ", ".join(only_one),
            },
        )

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
                self._news.set()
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

        Whoever asks for the change calls ``async_tell`` once everything is changed. Nothing is, if
        the lights cannot show it.
        """
        seconds = 0 if not self.on else SOFT if fade is None else fade
        playing = self.on and self._work is not None and not self._testing
        now = monotonic() if playing else None
        try:
            self.look = await self._change(change, seconds * 1000, now)
        except UnfitError as err:
            raise self.refusal(err) from err
        self._news.set()

    async def async_set(self, *, master_speed: float | None = None, **controls: Any) -> None:
        """Change controls of the strip; their names are those of ``Settings`` and ``Motion``."""
        motion = {name: value for name, value in controls.items() if name in _MOTION}
        settings = {name: value for name, value in controls.items() if name not in _MOTION}

        def change(strip: Strip) -> None:
            strip.settings = replace(strip.settings, **settings)
            strip.motion = replace(strip.motion, **motion)
            if master_speed is not None:
                strip.master_speed = master_speed

        await self.async_change(change)
        self.async_tell()

    def _animate_from_here(self, transition: float) -> None:
        for fixture in self.fixtures:
            fixture.join(transition)
        self._do(self._animate(self._strip, native=self.look["native"] is not None))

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
        self.plan = None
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
            self.plan = None
            self.on = False
            self.async_tell()

    # --- pace -------------------------------------------------------------------------------------

    @property
    def fading(self) -> bool:
        """Whether a native effect is on. It has no frames, and always waits for its lights."""
        return self.on and self.look["native"] is not None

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
        """Whether the user wants a light to answer before it gets its next command (S6)."""
        mode: str = self._entry.options.get(CONF_DELIVERY_MODE, READBACK)
        return mode

    @property
    def delivery_mode_now(self) -> str:
        """The mode that is in use. A native effect cannot do without the answers."""
        return READBACK if self.fading else self.delivery_mode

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
        self._use_mode(native=self.fading)
        self.async_tell()

    def _use_mode(self, *, native: bool) -> None:
        for fixture in self.fixtures:
            fixture.change_mode(send_only=self.delivery_mode == SEND_ONLY and not native)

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

    @property
    def fades_on_time(self) -> float | None:
        """The part of the last 100 fades that began on time, 0-1; None if there were none."""
        return sum(self._on_time) / len(self._on_time) if self._on_time else None

    @property
    def commands_per_second(self) -> float | None:
        """How many commands a native effect really sends to all lights together, on average.

        That is over the last minute, or since it was changed. What the change itself has cost does
        not count. None if there is no such effect on.
        """
        if self.plan is None:
            return None
        now = monotonic()
        begin = max(self._counts_from, now - _A_WHILE)
        return sum(moment > begin for moment in self._told) / max(now - begin, 1)

    # --- playing ----------------------------------------------------------------------------------

    async def _animate(self, strip: Strip, native: bool, seconds: float = inf) -> None:
        """Play what a strip shows, frames or fades, for so many seconds."""
        begin = monotonic()
        await self._in_worker(self._start_clock, begin)
        self._use_mode(native=native)
        while not await (self._fades if native else self._frames)(strip, begin, seconds):
            native = not native  # because of a playlist, or of what the user has chosen
            self._use_mode(native=native)
            for fixture in self.fixtures:
                if not native:
                    fixture.join(self._tick)  # nobody knows how far its last fade has come

    async def _frames(self, strip: Strip, begin: float, seconds: float) -> bool:
        """Send a frame at every tick of a monotonic clock (S2).

        Return true when the time is up, and false if there is something to play that has fades.
        """
        due = last = monotonic()
        while last - begin < seconds:
            now, tick = monotonic(), self._tick
            self._ticks.append(now)
            orders = [fixture.order(tick) for fixture in self.fixtures]
            drawn = await self._in_worker(self._draw, strip, now, self._level, orders)
            if drawn is None:
                return False
            outcomes, look = drawn
            for fixture, order, outcome in zip(self.fixtures, orders, outcomes, strict=True):
                fixture.take(order, outcome)
            self._note(strip, look)
            last = now
            due = max(due + tick, monotonic())  # a late frame is not made up for
            await sleep(due - monotonic())
        return True

    async def _fades(self, strip: Strip, begin: float, seconds: float) -> bool:
        """Send each light its next fade when a knot is due, and as soon as it has answered.

        Return true when the time is up, and false if there is something to play that has frames.
        """
        self._ticks.clear()
        end = begin + seconds
        while (now := monotonic()) < end:
            self._news.clear()
            lamps = [fixture.lamp() for fixture in self.fixtures]
            adapters = [fixture.adapter for fixture in self.fixtures]
            times = [latency for fixture in self.fixtures for latency in fixture.latencies]
            planned = await self._in_worker(
                self._planned, strip, now, self._level, lamps, adapters, times
            )
            if planned is None:
                self.plan = None
                return False
            before, (self.plan, commands, look) = self.plan, planned
            for fixture, fade, command in zip(
                self.fixtures, self.plan.fades, commands, strict=True
            ):
                if fade is not None:
                    self._on_time.append(fixture.begin(fade, command))
                if command is not None:
                    self._told.append(now)
                fixture.warn_if_left_out(self.plan.course.spec)
            self._note(strip, look)
            if before is None or before.course != self.plan.course:
                self._counts_from = now
                self.async_tell()  # it goes at another pace now, or its lights need longer fades
            looks = (fixture.next_look for fixture in self.fixtures)
            await self._until(min(now + self.plan.wake, end, *looks))
        return True

    async def _until(self, moment: float) -> None:
        """Wait for a moment, but no longer than until there is news."""

        async def ring() -> None:
            await sleep(moment - monotonic())
            self._news.set()

        alarm = create_task(ring()) if moment < inf else None
        try:
            await self._news.wait()
        finally:
            if alarm is not None:
                alarm.cancel()

    @callback
    def _note(self, strip: Strip, look: dict[str, Any]) -> None:
        """Remember what the strip shows now, unless it is only one for a test."""
        if strip is self._strip:
            before, self.look = self.look, look
            if _entry_on(before) != _entry_on(look):
                self.async_tell()

    # --- self-test (H8) ---------------------------------------------------------------------------

    async def async_self_test(self, codes: Collection[str], seconds: float) -> dict[str, Any]:
        """Play each of the effects for so many seconds, and report how the lights coped.

        Afterwards the strip goes on with what it was doing. Switching it on or off ends the test.
        """
        if self._testing:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="test_running")
        for err in filter(None, map(self.unfit, codes)):
            raise self.refusal(err) from err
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
        strip = Strip(self._strip.fixtures, whites=self.whites)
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
            with test.effect(CATALOGUE[code].name):
                await self._animate(strip, code in NATIVES, seconds)
                await gather(*(fixture.finish() for fixture in self.fixtures))

    # --- in the worker thread ---------------------------------------------------------------------

    async def _in_worker[*Ts, T](self, function: Callable[[*Ts], T], *args: *Ts) -> T:
        return await self._hass.loop.run_in_executor(self._worker, function, *args)

    def _start_clock(self, now: float) -> None:
        """Let time begin for what is played from now on; runs in the worker."""
        self._played_until = now

    def _elapsed_ms(self, now: float) -> float:
        """Return how much time has passed since this was asked last; runs in the worker."""
        elapsed, self._played_until = now - self._played_until, now
        return max(elapsed, 0) * 1000

    def _change(
        self, change: Callable[[Strip], None], fade_ms: float, now: float | None = None
    ) -> Awaitable[dict[str, Any]]:
        """Have the worker change the strip, which has to know its lights for that."""
        known = [fixture.capabilities for fixture in self.fixtures if fixture.capabilities]
        apart = any(light.white_apart for light in known)
        return self._in_worker(self._changed, change, fade_ms, apart, self.whites, now)

    def _changed(
        self,
        change: Callable[[Strip], None],
        fade_ms: float,
        white_apart: bool,
        whites: tuple[int, int] | None,
        now: float | None,
    ) -> dict[str, Any]:
        """Change the strip; runs in the worker. While it is played, ``now`` is the time."""
        strip = self._strip
        strip.crossfade_ms, strip.white_apart, strip.whites = fade_ms, white_apart, whites
        if now is not None and strip.native:
            # It was asked last when a light needed something. That can be a while ago, and what
            # has passed since belongs to the old look.
            strip.let_pass(self._elapsed_ms(now))
        change(strip)
        return strip.snapshot()

    def _planned(
        self,
        strip: Strip,
        now: float,
        level: _Fade,
        lamps: Sequence[Lamp | None],
        adapters: Sequence[Adapter | None],
        times: Collection[float],
    ) -> tuple[Plan, list[Command | None], dict[str, Any]] | None:
        """Decide which fades the lights need now; runs in the worker.

        Return None if the strip shows something that has frames.
        """
        if strip.native:
            strip.let_pass(self._elapsed_ms(now))
        if not strip.native:
            return None
        if level is not self._known_level:
            self._known_level = level
            strip.aim_again(level.left(now))
        plan = strip.plan(lamps, lambda ahead: level.at(now + ahead), times=times)
        commands: list[Command | None] = []
        for fade, adapter in zip(plan.fades, adapters, strict=True):
            command = None
            if fade is not None and adapter is not None:
                if fade.anew:
                    adapter.forget()
                white = None if isinstance(fade.target, RGB) else fade.target
                command = adapter.command(seen(fade.target), fade.level, fade.transition, white)
            commands.append(command)
        return plan, commands, strip.snapshot()

    def _draw(
        self, strip: Strip, now: float, fade: _Fade, orders: list[Order | None]
    ) -> tuple[list[Outcome], dict[str, Any]] | None:
        """Draw a frame and decide what each fixture has to be told; runs in the worker.

        Return None if the strip shows something that has fades.
        """
        if strip.native:
            return None
        for entity_id, order in zip(strip.fixtures, orders, strict=True):
            if order is not None and (order.join or order.again):
                strip.resend(entity_id)
                if order.join:
                    order.adapter.forget()
        frame = strip.advance(self._elapsed_ms(now))
        if strip.native:
            return None  # a playlist has gone on to it
        level = fade.at(now)
        new_level = level != self._drawn_level
        self._drawn_level, self._known_level = level, fade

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
        """Go on from a saved state; a damaged one is reported and ignored.

        If somebody has changed the lights so that they cannot show the effect any more, the strip
        has plain light instead, and everything else as it was.
        """
        try:
            on, brightness = saved["on"], saved["brightness"]
            if not isinstance(on, bool) or brightness not in range(1, 256):
                raise ValueError("impossible values")
            try:
                self.look = await self._change(lambda s: s.restore(saved["strip"]), 0)
            except UnfitError as err:
                _LOGGER.warning("The strip %s goes on with Solid: %s", self._entry.title, err)
                plain = {**saved["strip"], "effect": SOLID, "playlist": None, "memory": None}
                self.look = await self._change(lambda s: s.restore(plain), 0)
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
