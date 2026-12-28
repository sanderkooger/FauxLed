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
from homeassistant.setup import async_setup_component

from custom_components.fauxled.adapters import COLOR_MODES
from fauxled.catalogue import CATALOGUE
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
        self.now = end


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
        self._attr_is_on = False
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
        self._attr_is_on = service == "turn_on"
        for key, value in data.items():
            setattr(self, f"_attr_{key}", value)
            if (mode := MODES.get(key)) is not None:
                self._attr_color_mode = mode
        self.async_write_ha_state()

    def _now(self) -> float:
        return self.time.now if self.time else 0

    def goes(self, *, available: bool) -> None:
        """Lose the connection, or get it back."""
        self._attr_available = available
        self.async_write_ha_state()

    @property
    def last(self) -> dict[str, Any]:
        """The data of the latest command."""
        return self.calls[-1].data

    @property
    def colors(self) -> list[tuple[int, ...]]:
        """The colours it was told, in order."""
        return [call.data["rgb_color"] for call in self.calls if "rgb_color" in call.data]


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
