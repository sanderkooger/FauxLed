"""Fake lights, and time that only passes when a test says so."""

import asyncio
import heapq
from collections.abc import Callable
from concurrent.futures import Executor, Future
from dataclasses import dataclass, field
from itertools import count
from typing import Any

from homeassistant.components.light import LightEntity
from homeassistant.components.light.const import ColorMode, LightEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component

from custom_components.fauxled.adapters import COLOR_MODES
from fauxled.catalogue import CATALOGUE
from fauxled.color import ColorTemperature, rgb_to_xy, temperature_to_rgb
from harness import MockConfigEntry

# What a light is told, and the colour mode that it is in from then on.
MODES = {f"{mode}_color": mode for mode in COLOR_MODES}
MODES["color_temp_kelvin"] = ColorMode.COLOR_TEMP

# Seconds in which a self-test ends: it plays each effect for two, and then waits for slow lights.
SELF_TEST = 3 * len(CATALOGUE)

FADING = 18  # for so many seconds, `keep_fading` lets the strip fade


class FakeTime:
    """A clock that stands still between two calls of ``passes``."""

    def __init__(self) -> None:
        self.now = 1000.0
        self._sleepers: list[tuple[float, int, asyncio.Future[None]]] = []
        self._numbers = count()

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        waking = asyncio.get_running_loop().create_future()
        due = self.now + max(seconds, 0)
        heapq.heappush(self._sleepers, (due, next(self._numbers), waking))
        await waking

    async def passes(self, seconds: float) -> None:
        """Let time pass; whatever is due on the way happens at its own moment."""
        end = self.now + seconds
        await settle()
        while self._sleepers and self._sleepers[0][0] <= end + 1e-6:
            due, _, waking = heapq.heappop(self._sleepers)
            self.now = max(self.now, due)
            if not waking.done():
                waking.set_result(None)
            await settle()
        self.now = max(self.now, end)  # what was due a rounding error later has happened too


async def settle() -> None:
    """Run everything that can run without time passing."""
    ready = asyncio.get_running_loop()._ready  # type: ignore[attr-defined]
    for _ in range(1000):
        await asyncio.sleep(0)
        if not ready:
            return
    raise AssertionError("something never comes to rest")


class InlineExecutor(Executor):
    """Does its work at once, so that a test with fake time has no second thread to wait for."""

    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    def submit(self, fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> Future[Any]:
        future: Future[Any] = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except Exception as err:
            future.set_exception(err)
        return future


@dataclass
class Call:
    """What a light was told, and when."""

    at: float
    service: str
    data: dict[str, Any]


@dataclass(eq=False)
class FakeLight(LightEntity):
    """A light that takes its time, fails or goes away as a test wants it to (T5)."""

    name_: str
    time: FakeTime | None = None
    modes: tuple[str, ...] = ("rgb",)
    fades: bool = True
    latency: float = 0  # how long a command takes
    reports_after: float = 0  # how long after the command the new state arrives
    error: Exception | None = None  # what every command ends in
    on: bool = False  # whether it is on when the test begins
    # What it answers next as usual, and does not do: turn_on, turn_off, color or brightness.
    misses: list[str] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    busy: int = 0  # the commands that are being carried out right now
    most_busy: int = 0

    _attr_should_poll = False

    def __post_init__(self) -> None:
        self.entity_id = f"light.{self.name_}"
        self._attr_unique_id = self.name_
        self._attr_name = self.name_
        self._attr_supported_color_modes = {ColorMode(mode) for mode in self.modes}
        self._attr_color_mode = ColorMode(self.modes[0])
        self._attr_is_on = self.on
        self._attr_min_color_temp_kelvin = 2200
        self._attr_max_color_temp_kelvin = 6500
        if self.fades:
            self._attr_supported_features = LightEntityFeature.TRANSITION

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._carry_out("turn_on", kwargs)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._carry_out("turn_off", kwargs)

    async def _carry_out(self, service: str, data: dict[str, Any]) -> None:
        data.pop("color_temp", None)  # Home Assistant 2026.2 adds the same in mireds
        self.calls.append(Call(self._now(), service, data))
        self.busy += 1
        self.most_busy = max(self.most_busy, self.busy)
        try:
            if self.latency:
                assert self.time is not None
                await self.time.sleep(self.latency)
            if self.error is not None:
                raise self.error
        finally:
            self.busy -= 1
        if self.reports_after:
            self.hass.async_create_background_task(self._report_later(service, data), "report")
        else:
            self._report(service, data)

    async def _report_later(self, service: str, data: dict[str, Any]) -> None:
        assert self.time is not None
        await self.time.sleep(self.reports_after)
        self._report(service, data)

    def _report(self, service: str, data: dict[str, Any]) -> None:
        if not self._has_missed(service):
            self._attr_is_on = service == "turn_on"
        for key, value in data.items():
            if self._has_missed("color" if key in MODES else key):
                continue
            setattr(self, f"_attr_{key}", value)
            if (mode := MODES.get(key)) is not None:
                self._attr_color_mode = mode
        self.async_write_ha_state()

    def _has_missed(self, what: str) -> bool:
        if what not in self.misses:
            return False
        self.misses.remove(what)
        return True

    def _now(self) -> float:
        return self.time.now if self.time else 0

    def goes(self, *, available: bool) -> None:
        """Lose the connection, or get it back."""
        self._attr_available = available
        self.async_write_ha_state()

    def changes_by_itself(self, **attributes: Any) -> None:
        """Report something that nobody has asked Home Assistant for, such as ``is_on=True``."""
        for name, value in attributes.items():
            setattr(self, f"_attr_{name}", value)
        self._context = None  # it is not an answer to the last action any more
        self.async_write_ha_state()

    @property
    def last(self) -> dict[str, Any]:
        """The data of the latest command."""
        return self.calls[-1].data

    @property
    def colors(self) -> list[tuple[int, ...]]:
        """The colours it was told, in order."""
        return [call.data["rgb_color"] for call in self.calls if "rgb_color" in call.data]


def point(kelvin: int) -> tuple[float, float]:
    """Return a white as a point in xy."""
    x, y = rgb_to_xy(temperature_to_rgb(ColorTemperature(kelvin)).color)
    return round(x, 4), round(y, 4)


@dataclass(frozen=True)
class Fade:
    """Something on its way from one value to another, which can have several numbers."""

    start: tuple[float, ...]
    end: tuple[float, ...]
    begins: float = 0
    seconds: float = 0

    def at(self, now: float) -> tuple[float, ...]:
        """Return the value at a moment."""
        part = min((now - self.begins) / self.seconds, 1) if self.seconds else 1
        between = zip(self.start, self.end, strict=True)
        return tuple(round(start + (end - start) * part, 4) for start, end in between)


@dataclass(eq=False)
class MatterBulb(FakeLight):
    """A bulb behind Home Assistant's Matter integration, and what somebody in the room sees of it.

    A ``light.turn_on`` is two commands there: the colour and, once that is answered, the
    brightness. Each of them starts a fade, and the bulb reports at once where it leads to.

    With ``one_fade``, it does what the documents of Zigbee2MQTT say of IKEA's lights: it fades only
    one thing at a time. The fade of the brightness ends that of the colour wherever it is, and the
    bulb still reports the colour that it was asked for.
    """

    modes: tuple[str, ...] = ("color_temp", "hs", "xy")
    latency: float = 0.08  # of each of the two commands
    one_fade: bool = False
    steps: int = 1  # of the temperature that it reports, in mireds

    def __post_init__(self) -> None:
        super().__post_init__()
        self._attr_min_color_temp_kelvin, self._attr_max_color_temp_kelvin = 1801, 6535
        self.gets_power()
        self._attr_is_on = self.on

    def gets_power(self) -> None:
        """Come on in the look that the bulb has for that."""
        self._attr_is_on, self._attr_brightness = True, 254
        self._attr_color_mode, self._attr_color_temp_kelvin = ColorMode.COLOR_TEMP, 2702
        self._color = Fade(point(2702), point(2702))

    @property
    def seen(self) -> tuple[float, ...] | None:
        """The colour that one sees now, as a point in xy; None while the bulb is off."""
        return self._color.at(self._now()) if self.is_on else None

    async def _carry_out(self, service: str, data: dict[str, Any]) -> None:
        data.pop("color_temp", None)
        self.calls.append(Call(self._now(), service, data))
        self.busy += 1
        self.most_busy = max(self.most_busy, self.busy)
        fade = data.get("transition", 0)
        try:
            for name in data.keys() & MODES.keys():
                await self._answer()
                self._move_to_color(name, data[name], fade)
                self.async_write_ha_state()
            await self._answer()
            if "brightness" in data:
                self._move_to_level(data["brightness"], fade)
            if not self._has_missed(service):
                self._switch(on=service == "turn_on")
            self.async_write_ha_state()
        finally:
            self.busy -= 1

    def _move_to_color(self, name: str, value: Any, fade: float) -> None:
        if self._has_missed("color"):
            return
        self._begin(value if name == "xy_color" else point(value), fade)
        self._attr_color_mode = MODES[name]
        if name == "color_temp_kelvin":
            mired = round(1e6 / value) // self.steps * self.steps
            self._attr_color_temp_kelvin = int(1e6 / mired)
        else:
            self._attr_xy_color = value

    def _move_to_level(self, level: int, fade: float) -> None:
        if self._has_missed("brightness"):
            return
        self._attr_brightness = level
        if self.one_fade and fade:
            self._begin(self._color.at(self._now()), 0)

    def _switch(self, *, on: bool) -> None:
        self._attr_is_on = on

    async def _answer(self) -> None:
        assert self.time is not None
        await self.time.sleep(self.latency)
        if self.error is not None:
            raise self.error

    def _begin(self, color: tuple[float, ...], seconds: float) -> None:
        self._color = Fade(self._color.at(self._now()), color, self._now(), seconds)


@dataclass(eq=False)
class Kajplats(MatterBulb):
    """A KAJPLATS bulb of IKEA with firmware 1.2.0, and what people report of that (ADR 0003).

    It answers every command that arrives, and Home Assistant believes it. And yet

    - it loses a colour that it gets while it is off,
    - it loses the connection if it gets a brightness while it is off, and has to fade to that,
    - its LEDs stay on, and it reports that it is off, if it is switched off during a fade.

    ``mistakes`` has all the commands that did one of these. There must never be any.
    """

    one_fade: bool = True
    mistakes: list[Call] = field(default_factory=list)
    _still: float = 0  # when its last fade is over
    _stuck: bool = False  # whether its LEDs have stayed on

    @property
    def seen(self) -> tuple[float, ...] | None:
        """The colour that one sees now, whatever the bulb says; None if it is really dark."""
        return self._color.at(self._now()) if self.is_on or self._stuck else None

    def _move_to_color(self, name: str, value: Any, fade: float) -> None:
        if not self.is_on:
            self.mistakes.append(self.calls[-1])
            return
        super()._move_to_color(name, value, fade)
        self._still = self._now() + fade

    def _move_to_level(self, level: int, fade: float) -> None:
        if not self.is_on:
            self.mistakes.append(self.calls[-1])
            if fade:
                self.goes(available=False)
                raise HomeAssistantError("Failed to send command")
        super()._move_to_level(level, fade)
        self._still = self._now() + fade

    def _switch(self, *, on: bool) -> None:
        super()._switch(on=on)
        self._stuck = not on and self._still - self._now() > 1e-6
        if self._stuck:
            self.mistakes.append(self.calls[-1])


async def add_lights(hass: HomeAssistant, *lights: FakeLight) -> None:
    """Add fake lights to Home Assistant's own light integration."""
    assert await async_setup_component(hass, "light", {})
    await hass.data["light"].async_add_entities(lights)
    await hass.async_block_till_done()


async def add_strip(hass: HomeAssistant, *lights: FakeLight, **options: Any) -> MockConfigEntry:
    """Set up a strip called Shelf over the given lights."""
    if lights and lights[0].hass is None:
        await add_lights(hass, *lights)
    entry = MockConfigEntry(
        domain="fauxled",
        title="Shelf",
        entry_id="shelf",
        options={"fixtures": [light.entity_id for light in lights], **options},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def call(hass: HomeAssistant, service: str, **data: Any) -> Any:
    """Call a service of the strip, as in ``call(hass, "light.turn_on", brightness=10)``."""
    domain, _, name = service.partition(".")
    return await hass.services.async_call(
        domain, name, {"entity_id": "light.shelf", **data}, blocking=True
    )


async def keep_fading(hass: HomeAssistant) -> None:
    """Switch the strip on, and let it fade from magenta to yellow.

    That is made of 180 frames. Each has a colour that is worth sending, and is at full value.
    """
    await call(hass, "light.turn_on", effect="Solid", rgb_color=(255, 0, 255), transition=0)
    await call(hass, "light.turn_on", rgb_color=(255, 255, 0), transition=FADING)


async def control(hass: HomeAssistant, entity_id: str, value: float | str) -> None:
    """Move a slider of the strip, or choose from a list of it."""
    domain = entity_id.partition(".")[0]
    service, field = {"number": ("set_value", "value"), "select": ("select_option", "option")}[
        domain
    ]
    data = {"entity_id": entity_id, field: value}
    await hass.services.async_call(domain, service, data, blocking=True)
