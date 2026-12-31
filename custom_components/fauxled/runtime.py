"""The loop of a strip.

The event loop only keeps time and sends commands. All computing, which is the engine and the
adapters, happens in one worker thread for each strip (K7). Everything here belongs to the event
loop, except the methods that say so.

Solid is made of frames, and of each frame only what the lights do not know yet is sent. A native
effect is made of ticks, which are much longer. There the loop sleeps until the next one begins, or
until there is news: another look, or a light that is back. The engine of the core decides what each
of them is told (ADR 0025 and 0026). No tick waits for an answer (ADR 0027).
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
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_state_report_event,
)
from homeassistant.helpers.start import async_at_started

from fauxled.catalogue import CATALOGUE, is_gone
from fauxled.color import RGB, ColorTemperature
from fauxled.driver import Lamp
from fauxled.effect import SOLID
from fauxled.engine import Engine, Plan, Round, Strip, Target
from fauxled.native import Motion, NativeSpec
from fauxled.natives import NATIVES

from .adapters import Calibration, Message, Part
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
from .self_test import SelfTest, show

_LOGGER = logging.getLogger(__name__)

type FauxLedConfigEntry = ConfigEntry[Runtime]

_MOTION = {field.name for field in fields(Motion)}
_A_WHILE = 60  # seconds, over which the commands of a native effect are counted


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
        # The seed gives two strips other colours in a palette that leaves them to chance.
        self._strip = Strip(ids, seed=crc32(entry.entry_id.encode()))
        self.look: dict[str, Any] = self._strip.snapshot()  # what the worker's strip shows

        self._worker = ThreadPoolExecutor(1, thread_name_prefix=f"fauxled {entry.title}")
        self._work: Task[None] | None = None  # animating, switching off or testing: one at a time
        self._off_watch: Task[None] | None = None  # telling lights that have not heard yet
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
            by_id[event.data["entity_id"]].reported()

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
        for task in (self._work, self._off_watch):
            if task is not None and not task.done():
                task.cancel()
                await wait([task])
        self._ticks.clear()
        await self._hass.async_add_executor_job(self._worker.shutdown)

    # --- on, off and what is shown ----------------------------------------------------------------

    @property
    def whites(self) -> tuple[int, int] | None:
        """The warmest and the coolest white that one of the lights has, in kelvins."""
        known = [fixture.capabilities for fixture in self.fixtures if fixture.capabilities]
        ranges = [(c.min_kelvin, c.max_kelvin) for c in known if c.white is not None]
        if not ranges:
            return None
        warmest, coolest = zip(*ranges, strict=True)
        return min(warmest), max(coolest)

    @property
    def _playing(self) -> bool:
        """Whether the lights are shown what the user wants, and not a test."""
        return self.on and self._work is not None and not self._testing

    @callback
    def async_turn_on(self, brightness: int | None = None, fade: float | None = None) -> None:
        """Switch the strip on, or change its level; ``fade`` is in seconds."""
        now = monotonic()
        if self._playing:
            if brightness is not None:
                if brightness == self.brightness:
                    self._remind(Part.BRIGHTNESS)
                seconds = SOFT if fade is None else fade
                self._level = _Fade(self._level.at(now), brightness / 255, now, seconds)
                self.brightness = brightness
                self._news.set()
            return
        self.on = True
        self.brightness = brightness or self.brightness
        for fixture in self.fixtures:
            fixture.forget_off()  # the offs that went before are done with
        # Without a transition, each light joins in by itself, from whatever it shows. With one, the
        # strip comes up from dark, already moving.
        self._level = _Fade(0, self.brightness / 255, now, 0 if fade is None else fade)
        self._animate_from_here(SOFT if fade is None else 0)

    async def async_turn_off(self, fade: float | None = None) -> None:
        """Stop the animation and switch the lights off."""
        self.on = False
        self.async_tell()
        await self._switch_off(SOFT if fade is None else fade)

    async def async_change(
        self,
        change: Callable[[Strip], None],
        fade: float | None = None,
        color1: RGB | ColorTemperature | None = None,
    ) -> None:
        """Change what the strip shows. While it is on, the lights fade over.

        ``color1`` is the first colour, if the user has chosen that. Whoever asks for the change
        calls ``async_tell`` once everything is changed.
        """
        seconds = 0 if not self.on else SOFT if fade is None else fade
        now = monotonic() if self._playing else None
        before = self.look["color1"]
        self.look = await self._change(change, seconds * 1000, now)
        if color1 is not None and before == self.look["color1"]:
            self._remind(Part.COLOR)
        if self._playing and self.fading and self.plan is None:
            # The next frame can be a second away, but the first tick begins right now.
            self._do(self._animate(self._strip, native=True))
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

        await self.async_change(change, color1=settings.get("color1"))
        self.async_tell()

    @callback
    def _remind(self, part: Part) -> None:
        """Tell all lights something once more that the user has chosen, and the strip has already.

        One of them can have been set by hand in the meantime, and nobody compares. An effect takes
        no notice of this, because it tells them something all the time (ADR 0023).
        """
        if self._playing:
            for fixture in self.fixtures:
                fixture.remind(part)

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
        if not self.on and any(fixture.owes_off for fixture in self.fixtures):
            self._hold_off(transition)

    @callback
    def _hold_off(self, transition: float) -> None:
        """Keep after the lights that have yet to hear that the strip is off."""
        self._stop_holding_off()
        self._off_watch = self._entry.async_create_background_task(
            self._hass, self._guarded(self._keep_off(transition)), f"{self._entry.title}: off"
        )

    @callback
    def _stop_holding_off(self) -> None:
        """Leave the lights that owe an off alone, because the strip is not off any more."""
        if self._off_watch is not None:
            self._off_watch.cancel()
            self._off_watch = None

    async def _keep_off(self, transition: float) -> None:
        """Tell the lights again that the strip is off, until each of them has heard it.

        A light owes an off when it could not be reached or would not take it. It may take a while
        before it can be told: it then waits as it does for any command that failed.
        """
        while owed := [fixture for fixture in self.fixtures if fixture.owes_off]:
            self._news.clear()
            await gather(
                *(fixture.switch_off(transition) for fixture in owed if not fixture.resting)
            )
            owed = [fixture for fixture in self.fixtures if fixture.owes_off]
            if owed:
                await self._until(min(fixture.next_look for fixture in owed))

    def _do(self, work: Coroutine[Any, Any, None]) -> Task[None]:
        """Do this from now on, instead of what the strip was doing."""
        if self._work is not None:
            self._work.cancel()
        self._stop_holding_off()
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
        """Whether a native effect is on. It has no frames, and waits for no answer."""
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
        """The mode that is in use. A native effect listens to the answers, but does not wait."""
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
                    fixture.join(0)  # nobody knows how far its last fade has come

    async def _frames(self, strip: Strip, begin: float, seconds: float) -> bool:
        """Send a frame at every tick of a monotonic clock (S2).

        Return true when the time is up, and false if there is something to play that has fades.
        """
        due = last = monotonic()
        while last - begin < seconds:
            now, tick = monotonic(), self._tick
            self._ticks.append(now)
            orders = [fixture.order(tick) for fixture in self.fixtures]
            drawn = await self._in_worker(self._draw, strip, now, self._level, orders, self.whites)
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
        """Have the engine look after the lights at every tick, and whenever there is news of one.

        Return true when the time is up, and false if there is something to play that has frames.
        """
        self._ticks.clear()
        engine = Engine(strip, self.fixtures)
        end = begin + seconds
        while (now := monotonic()) < end:
            self._news.clear()
            planned = await self._in_worker(self._planned, engine, now, self._level, engine.ask())
            if planned is None:
                self.plan = None
                return False
            round_, look = planned
            engine.tell(round_)
            for fixture, cue, message in zip(
                self.fixtures, round_.plan.cues, round_.messages, strict=True
            ):
                if cue is not None:
                    self._on_time.append(fixture.count(cue, sent=message is not None))
                if message is not None:
                    self._told.append(now)
            self._note(strip, look)
            before, self.plan = _pace(self.plan), round_.plan
            if before != _pace(self.plan):
                self._counts_from = now
                self.async_tell()  # the user wants another pace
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
            await self._in_worker(show, strip, code)
            for fixture in self.fixtures:
                fixture.join(0)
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
        apart = any(f.adapter.abilities.white_apart for f in self.fixtures if f.adapter)
        return self._in_worker(self._changed, change, fade_ms, apart, now)

    def _changed(
        self,
        change: Callable[[Strip], None],
        fade_ms: float,
        white_apart: bool,
        now: float | None,
    ) -> dict[str, Any]:
        """Change the strip; runs in the worker. While it is played, ``now`` is the time."""
        strip = self._strip
        strip.crossfade_ms, strip.white_apart = fade_ms, white_apart
        if now is not None and strip.native:
            # It was asked last when a light needed something. That can be a while ago, and what
            # has passed since belongs to the old look.
            strip.let_pass(self._elapsed_ms(now))
        change(strip)
        return strip.snapshot()

    def _planned(
        self, engine: Engine[Message], now: float, level: _Fade, lamps: Sequence[Lamp | None]
    ) -> tuple[Round[Message], dict[str, Any]] | None:
        """Have the engine work out what the lights need now; runs in the worker.

        Return None if the strip shows something that has frames.
        """
        strip = engine.strip
        if strip.native:
            strip.let_pass(self._elapsed_ms(now))
        if not strip.native:
            return None
        if level is not self._known_level:
            self._known_level = level
            strip.aim_again(level.left(now))
        return engine.plan(lamps, lambda ahead: level.at(now + ahead)), strip.snapshot()

    def _draw(
        self,
        strip: Strip,
        now: float,
        fade: _Fade,
        orders: list[Order | None],
        whites: tuple[int, int] | None,
    ) -> tuple[list[Outcome], dict[str, Any]] | None:
        """Draw a frame and decide what each fixture has to be told; runs in the worker.

        Return None if the strip shows something that has ticks.
        """
        if strip.native:
            return None
        for entity_id, order in zip(strip.fixtures, orders, strict=True):
            if order is not None and (order.join or order.again or order.anew):
                strip.resend(entity_id)
                order.adapter.doubt(Part.ALL if order.join else order.anew)
        frame = strip.advance(self._elapsed_ms(now))
        if strip.native:
            return None  # a playlist has gone on to it
        level = fade.at(now)
        new_level = level != self._drawn_level
        self._drawn_level, self._known_level = level, fade
        white = frame.white
        if white is not None and whites is not None:
            # The strip shows no white that none of its lights has, and says so in its state.
            white = ColorTemperature(min(max(white.kelvin, whites[0]), whites[1]))

        def outcome(target: Target, order: Order | None) -> Outcome:
            if order is None:
                return None
            adapter, seconds = order.adapter, order.transition
            settles = order.mixed and not strip.fading
            if not (target.changed or new_level or settles):
                return "skipped"
            if order.busy:
                return "dropped"
            told = adapter.message(target.color, level, seconds, white)
            if told is None and settles:
                told = adapter.color_again(seconds)
            return told or "skipped"

        return list(map(outcome, frame.targets, orders)), strip.snapshot()

    # --- saved state ------------------------------------------------------------------------------

    @property
    def saved(self) -> dict[str, Any]:
        """Everything that has to survive a restart, as plain JSON values (S9, H5)."""
        return {"on": self.on, "brightness": self.brightness, "strip": self.look}

    async def async_restore(self, saved: Mapping[str, Any]) -> None:
        """Go on from a saved state; a damaged one is reported and ignored.

        The strip shows Solid where it had an effect that FauxLed does not have now (ADR 0024).
        """
        try:
            on, brightness = saved["on"], saved["brightness"]
            if not isinstance(on, bool) or brightness not in range(1, 256):
                raise ValueError("impossible values")
            self.look = await self._change(lambda s: s.restore(saved["strip"]), 0)
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            _LOGGER.warning("The strip %s starts afresh: %s", self._entry.title, err)
            return
        if gone := _gone(saved["strip"]):
            _LOGGER.warning(
                "The strip %s shows Solid where it had an effect that FauxLed has no more: %s",
                self._entry.title,
                ", ".join(gone),
            )
        self.on, self.brightness = on, brightness

        # While Home Assistant starts, it waits until no command is under way any more. A running
        # animation always has some, so it has to wait until Home Assistant is ready.
        @callback
        def begin(_hass: HomeAssistant) -> None:
            if self.on and self._work is None:
                self.async_turn_on()

        self._entry.async_on_unload(async_at_started(self._hass, begin))


def _gone(look: Mapping[str, Any]) -> list[str]:
    """Return which effects of a saved strip, or of its playlist, there are no more."""
    entries = (look.get("playlist") or {}).get("entries", ())
    effects: set[str] = {look.get("effect", SOLID), *(entry["effect"] for entry in entries)}
    return sorted(effect for effect in effects if is_gone(effect))


def _pace(plan: Plan | None) -> tuple[NativeSpec, Motion, float] | None:
    """Return what decides on how many commands a native effect needs, and how long they take."""
    if plan is None:
        return None
    return plan.course.spec, plan.course.motion, plan.course.tick


def _entry_on(look: Mapping[str, Any]) -> int | None:
    """Return the number of the entry that is on, if a playlist is being played."""
    playlist: Mapping[str, Any] | None = look["playlist"]
    return None if playlist is None else playlist["entry"]
