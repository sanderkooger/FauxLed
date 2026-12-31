"""What the native effects need of the integration besides their ticks (ADR 0018 and 0025).

That is the controls that only some of them have, how a light comes from a white to a colour, and
what they cost.
"""

from itertools import pairwise
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from fakes import Call, FakeLight, FakeTime, add_strip, call, control
from fauxled.native import DIRECTIONS
from fauxled.natives import NATIVES
from harness import get_diagnostics_for_config_entry
from test_native_on_a_strip import (
    DIRECTION,
    PACE,
    RAINBOW,
    attribute,
    lights_of,
    sensors_update,
    start,
    state,
    stop,
    told,
)

INTENSITY = "number.shelf_intensity"
SOFTNESS, DEPTH, WIDTH = (f"number.shelf_{name}" for name in ("softness", "depth", "width"))
ON_TIME = "sensor.shelf_fades_on_time"
WHITE = ("color_temp", "xy")


# --- colours and whites ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "effect", ["Aurora (native)", "Candle", "Runner Dark", "Runner Random", "Runner Wave"]
)
async def test_between_a_colour_and_a_white_a_light_jumps(
    hass: HomeAssistant, clock: FakeTime, effect: str
) -> None:
    lights = [FakeLight(f"l{i}", clock, modes=WHITE, latency=0.2) for i in range(2)]
    await start(hass, lights, effect)
    await clock.passes(9.5)

    await call(hass, "light.turn_on", color_temp_kelvin=2700)
    await clock.passes(3)
    # There is nothing between them, so its first command has the white that was asked for.
    assert told(lights[0], 9.5)[0].data["color_temp_kelvin"] == 2700

    await call(hass, "light.turn_on", effect=effect)
    await clock.passes(3)
    first, second = told(lights[0], 12.5)[:2]
    assert ("xy_color" in first.data, first.data["transition"]) == (True, 0)
    assert second.data["transition"] == 1  # and it goes on from there
    await stop(hass, clock)


# --- lights that are off in a strip that is on (ADR 0027) -----------------------------------------


def shown(hass: HomeAssistant, lights: list[FakeLight]) -> list[int]:
    """Return how bright each light says it is; 0 is one that is off."""
    found = [hass.states.get(light.entity_id) for light in lights]
    return [one.attributes["brightness"] if one and one.state == "on" else 0 for one in found]


async def test_one_spot_runs_and_all_other_lights_are_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, latency=0.2, on=False)
    await start(hass, lights, "Runner Dark")
    strip = []
    hass.bus.async_listen(
        "state_changed",
        lambda event: (
            strip.append(event.data["new_state"].state)
            if event.data["entity_id"] == "light.shelf"
            else None
        ),
    )

    for tick in range(20):
        await clock.passes(0.9)
        # The light that the spot has left has faded to its faintest, and is off after that.
        levels = {tick % 5: 255, **({(tick - 1) % 5: 1} if tick else {})}
        assert shown(hass, lights) == [levels.get(number, 0) for number in range(5)]
        await clock.passes(0.1)

    for number, light in enumerate(lights):
        wanted = []
        for run, at in enumerate(range(number, 21, 5)):
            # One that is off comes on first, and hears of its colour and its brightness after that.
            # All of it is over when the spot goes on.
            wanted += [
                (at, "turn_on", {}),
                (at + 0.2, "turn_on", {"rgb_color": RAINBOW[run], "transition": 0}),
                (at + 0.4, "turn_on", {"brightness": 255, "transition": 0.6}),
                (at + 1, "turn_on", {"brightness": 1, "transition": 1.0}),
                (at + 2.2, "turn_off", {"transition": 0.0}),
            ]
        told_ = [(round(one.at - clock.begin, 3), one.service, one.data) for one in light.calls]
        assert told_ == [one for one in wanted if one[0] <= 20]
    # The strip itself is on all the time, whatever becomes of its lights.
    assert (state(hass, "light.shelf"), {*strip} <= {"on"}) == ("on", True)
    await stop(hass, clock)
    assert shown(hass, lights) == [0] * 5


async def colours(
    hass: HomeAssistant, clock: FakeTime, lights: list[FakeLight], ticks: int, first: int = 0
) -> list[tuple[int, int, int]]:
    """Return the colour of the spot in so many ticks, each of which lights one of the five."""
    drawn = []
    for tick in range(first, first + ticks):
        await clock.passes(0.9)
        levels = {tick % 5: 255, **({(tick - 1) % 5: 1} if tick else {})}
        assert shown(hass, lights) == [levels.get(number, 0) for number in range(5)]
        drawn.append(lights[tick % 5].colors[-1])
        await clock.passes(0.1)
    return drawn


async def test_every_lamp_that_lights_up_draws_a_colour_of_the_palette(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, latency=0.2, on=False)
    await start(hass, lights, "Runner Random", palette="Rainbow")

    drawn = await colours(hass, clock, lights, 30)

    assert {*drawn} == {*RAINBOW}
    # It is chance that decides, and not the order of the palette.
    steps = [(RAINBOW.index(b) - RAINBOW.index(a)) % 6 for a, b in pairwise(drawn)]
    assert len({*steps}) >= 4
    await stop(hass, clock)


async def test_another_palette_counts_from_the_next_light_on(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, latency=0.2, on=False)
    await start(hass, lights, "Runner Random", palette="Rainbow")
    red, green = {(255, 0, 0)}, {(0, 255, 0)}

    def lit() -> set[tuple[int, int, int]]:
        """Return the colours of all lights that are as bright as the strip."""
        levels = zip(lights, shown(hass, lights), strict=True)
        ids = [light.entity_id for light, level in levels if level == 255]
        return {attribute(hass, "rgb_color", entity_id) for entity_id in ids}

    await clock.passes(5.7)
    rainbow = lit()
    assert len(rainbow) == 1
    assert rainbow not in (red, green)

    # The light that has the spot already keeps its colour.
    await call(hass, "fauxled.set_palette", palette="Christmas")
    await clock.passes(0.2)
    assert lit() == rainbow
    # From the next one on, red and green take turns, also when the spot is sent somewhere else.
    turns = []
    for tick in range(20):
        await clock.passes(0.5)
        if tick % 4 == 0:  # in the middle of a tick
            await control(hass, DIRECTION, DIRECTIONS[::-1][tick // 4])
        await clock.passes(0.5)
        turns.append(lit())
    assert turns in ([red, green] * 10, [green, red] * 10)
    await stop(hass, clock)


async def test_with_the_palette_default_the_spots_have_the_colours_of_the_strip(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock, latency=0.2, on=False)
    await start(hass, lights, "Runner Random")

    # Nobody has chosen any on a new strip, so it begins with a rainbow.
    assert attribute(hass, "palette") == "Default"
    assert len({*await colours(hass, clock, lights, 10)}) > 3

    red, blue = (255, 0, 0), (0, 0, 255)
    await call(hass, "light.turn_on", rgb_color=red)  # with the colour picker of the strip
    await clock.passes(5)
    assert await colours(hass, clock, lights, 4, first=15) == [red] * 4
    await call(hass, "fauxled.set_colors", color2=[*blue])
    await clock.passes(5)
    drawn = await colours(hass, clock, lights, 16, first=24)
    assert {*drawn} == {red, blue}
    assert drawn not in ([red, blue] * 8, [blue, red] * 8)

    # A palette that is chosen takes the place of these colours, and the picker goes away.
    assert attribute(hass, "color_mode") == "rgb"
    await call(hass, "fauxled.set_palette", palette="Rainbow")
    assert attribute(hass, "color_mode") == "brightness"
    await clock.passes(5)
    assert len({*await colours(hass, clock, lights, 10, first=45)}) > 3
    await stop(hass, clock)


async def test_a_spot_is_as_bright_as_the_strip_and_follows_its_direction(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Runner Dark")
    await call(hass, "light.turn_on", brightness=100)
    await control(hass, "select.shelf_direction", "backward")
    await clock.passes(20)

    for tick in range(20, 30):
        await clock.passes(0.9)
        assert shown(hass, lights)[4 - tick % 5] == 100
        assert sorted(shown(hass, lights)) == [0, 0, 0, 1, 100]
        await clock.passes(0.1)
    await stop(hass, clock)


async def test_the_lights_ahead_of_the_first_spot_stay_as_they_are(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Solid")
    await clock.passes(5)
    assert shown(hass, lights) == [255] * 5

    await call(hass, "light.turn_on", effect="Runner Dark")

    # This is how every native effect begins. The spot leaves the dark behind it.
    for tick, levels in enumerate(([255] * 5, [1, 255, 255, 255, 255], [0, 1, 255, 255, 255])):
        await clock.passes(0.9)
        assert shown(hass, lights) == levels, tick
        await clock.passes(0.1)
    await clock.passes(5)
    assert sorted(shown(hass, lights))[:3] == [0, 0, 0]
    await stop(hass, clock)


async def test_a_light_that_is_back_is_dark_until_the_spot_comes(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Runner Dark")
    await clock.passes(10.5)  # the spot is on the first light again
    lights[3].goes(available=False)
    await clock.passes(0.2)
    before = len(lights[3].calls)

    lights[3].goes(available=True)
    await clock.passes(0.1)

    # Somebody may have switched it off and on at the wall, and then it is as bright as it can be.
    assert [one.service for one in lights[3].calls[before:]] == ["turn_off"]
    await clock.passes(2.9)
    assert [one.data for one in lights[3].calls[before + 1 :]] == [
        {},
        {"rgb_color": RAINBOW[2], "transition": 0},
        {"brightness": 255, "transition": 0.4},
    ]
    await stop(hass, clock)


async def spots_seen(
    hass: HomeAssistant, clock: FakeTime, lights: list[FakeLight], seconds: float
) -> list[int]:
    """Count how often each light lights up in so many seconds."""
    seen, before = [0] * len(lights), [0] * len(lights)
    for _ in range(round(seconds * 10)):
        await clock.passes(0.1)
        now = shown(hass, lights)
        seen = [n + (one == 255 != two) for n, one, two in zip(seen, now, before, strict=True)]
        before = now
    return seen


@pytest.mark.parametrize(
    ("pace", "latency"), [(0.5, 0.05), (0.5, 0.4), (0.5, 0.6), (1, 0.6), (1, 0.9), (1, 1.2)]
)
async def test_a_spot_is_seen_on_every_light_however_long_that_takes_to_come_on(
    hass: HomeAssistant, clock: FakeTime, pace: float, latency: float
) -> None:
    lights = lights_of(clock, latency=latency, on=False)
    await start(hass, lights, "Runner Dark")
    await control(hass, PACE, pace)
    await clock.passes(0.05)

    # A light has to answer twice before it is told how bright it is. The spot can be gone by then,
    # and the light should be off already. Yet every one of them shows it in every round.
    assert await spots_seen(hass, clock, lights, 20) == pytest.approx([20 / pace / 5] * 5, abs=1)
    await stop(hass, clock)


@pytest.mark.parametrize(("pace", "latency"), [(0.5, 0.8), (0.5, 1.2), (1, 1.6), (1, 2)])
async def test_a_light_that_is_too_slow_for_every_spot_shows_some_of_them(
    hass: HomeAssistant, clock: FakeTime, pace: float, latency: float
) -> None:
    lights = lights_of(clock, latency=latency, on=False)
    await start(hass, lights, "Runner Dark")
    await control(hass, PACE, pace)
    await clock.passes(0.05)

    # On, its colour, its brightness and off take longer than until the spot comes round again. So
    # it can be on by then, and only gets another colour.
    assert min(await spots_seen(hass, clock, lights, 60)) >= 60 / pace / 5 * 0.4
    await stop(hass, clock)


@pytest.mark.parametrize("latency", [0.1, 0.6, 0.8, 1.2])
@pytest.mark.parametrize("effect", [spec.name for spec in NATIVES.values()])
async def test_a_slow_light_that_was_off_hears_how_bright_it_has_to_be(
    hass: HomeAssistant, clock: FakeTime, effect: str, latency: float
) -> None:
    lights = lights_of(clock, latency=latency, on=False)
    await start(hass, lights, effect)
    await control(hass, PACE, 0.5)
    begin = clock.now

    await clock.passes(10)

    # Every tick can have another colour for it, and is over before it has answered. That must not
    # keep it waiting for its brightness.
    for number, light in enumerate(lights):
        bright = next(one.at for one in light.calls if "brightness" in one.data)
        assert bright - begin <= number / 2 + 2 * latency + 0.05
    await stop(hass, clock)


class Stepwise(FakeLight):
    """A light that is switched on in two steps, as Home Assistant does it for those of Matter.

    It gets its colour first. Once it has answered that, it gets its brightness, and is on.
    """

    async def async_turn_on(self, **data: Any) -> None:
        assert self.time is not None
        self.calls.append(Call(self.time.now, "turn_on", data))
        if "rgb_color" in data:
            await self.time.sleep(self.latency)
        self._report("turn_on", data)
        await self.time.sleep(self.latency)

    async def async_turn_off(self, **data: Any) -> None:
        assert self.time is not None
        self.calls.append(Call(self.time.now, "turn_off", data))
        self._report("turn_off", data)
        await self.time.sleep(self.latency)


@pytest.mark.parametrize("latency", [0.1, 0.3, 0.7, 1.1])
async def test_switching_off_never_overtakes_what_switches_a_light_on(
    hass: HomeAssistant, clock: FakeTime, latency: float
) -> None:
    lights: list[FakeLight] = [Stepwise(f"l{i}", clock, latency=latency) for i in range(10)]
    await start(hass, lights, "Runner Dark")
    await control(hass, PACE, 0.5)
    await clock.passes(12)

    # At the slowest, the last step to switch a light on comes after more than two ticks. If it had
    # been switched off by then, it would be on for a whole round, which takes five seconds. It is
    # lit for a tick, and until it has heard of what comes after that.
    longest = [0] * 10
    for _ in range(100):
        await clock.passes(0.1)
        for number, level in enumerate(shown(hass, lights)):
            longest[number] = longest[number] + 1 if level == 255 else 0
            assert longest[number] / 10 <= 0.5 + 2 * latency + 0.1
    assert all(light.calls[-1].at > clock.now - 6 for light in lights)  # and nobody is given up on
    await stop(hass, clock)


class Noted(Stepwise):
    """A light that also writes down in which order it has got to its brightnesses."""

    levels: list[int]

    def _report(self, service: str, data: dict[str, Any]) -> None:
        super()._report(service, data)
        self.levels += [data["brightness"]] if "brightness" in data else []


@pytest.mark.parametrize("latency", [0.2, 0.6, 0.9])
async def test_a_brightness_never_overtakes_the_one_that_comes_with_a_colour(
    hass: HomeAssistant, clock: FakeTime, latency: float
) -> None:
    light = Noted("l0", clock, latency=latency, on=True)
    light.levels = []
    await start(hass, [light], "Candle")
    await control(hass, PACE, 0.5)

    await clock.passes(10)

    # A candle has one colour. So that comes with the first brightness, and the next one follows
    # half a second later, before a slow light has got to the first.
    told = [one.data["brightness"] for one in light.calls if "brightness" in one.data]
    assert [*light.calls[0].data] == ["rgb_color", "brightness", "transition"]
    assert light.levels == told[: len(light.levels)]
    assert len(light.levels) >= 15
    await stop(hass, clock)


async def test_a_light_that_loses_the_answer_to_a_colour_with_a_brightness_goes_on_soon(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("l0", clock, latency=60, on=True)
    await start(hass, [light], "Candle")
    light.latency = 0.1
    await control(hass, PACE, 0.5)

    await clock.passes(5.2)

    # For two seconds, its next brightness could still come before the first one. From then on, it
    # gets one whenever that changes.
    at = [round(one.at - light.calls[0].at, 2) for one in light.calls]
    assert at[:3] == [0, 2, 2.5]
    assert max(later - before for before, later in pairwise(at[1:])) <= 1
    light.latency = 0
    await stop(hass, clock)


class SlowToGoOff(FakeLight):
    """A light that goes on quickly, but takes its time to go off."""

    async def async_turn_on(self, **data: Any) -> None:
        self.latency = 0.1
        await super().async_turn_on(**data)

    async def async_turn_off(self, **data: Any) -> None:
        self.latency = 0.5
        await super().async_turn_off(**data)


async def test_switching_on_never_overtakes_what_switches_a_light_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights: list[FakeLight] = [SlowToGoOff(f"l{i}", clock) for i in range(3)]
    await start(hass, lights, "Runner Dark")
    await control(hass, PACE, 0.5)
    await clock.passes(0.45)

    # The spot is back half a second after a light was told to go off, and that is not over by then.
    for tick in range(20):
        assert shown(hass, lights)[tick % 3] == 255
        await clock.passes(0.5)
    await stop(hass, clock)


# --- intensity, softness, depth and width ---------------------------------------------------------


async def test_these_controls_are_numbers(hass: HomeAssistant, clock: FakeTime) -> None:
    await start(hass, lights_of(clock, 2), "Aurora (native)")

    names = ("min", "max", "step", "mode", "unit_of_measurement")
    shown = [hass.states.get(entity_id) for entity_id in (SOFTNESS, DEPTH, WIDTH)]
    assert [(one.state, *(one.attributes.get(name) for name in names)) for one in shown if one] == [
        ("100", 0, 100, 1, "slider", "%"),
        ("80", 0, 100, 1, "slider", "%"),
        ("0", 0, 100, 1, "box", "spots"),
    ]
    for entity_id, value in ((SOFTNESS, 60), (DEPTH, 100), (WIDTH, 3)):
        await control(hass, entity_id, value)
        name = entity_id.removeprefix("number.shelf_")
        assert (float(state(hass, entity_id)), attribute(hass, name)) == (value, value)
    await stop(hass, clock)


async def test_a_control_that_the_effect_ignores_is_not_available(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, *lights_of(clock, 2))

    # That does not depend on whether the strip is on.
    entities = (INTENSITY, SOFTNESS, DEPTH, WIDTH)
    for effect, wanted in (
        ("Solid", []),
        ("Aurora (native)", [*entities]),
        ("Runner Wave", [INTENSITY]),
        ("Candle", [INTENSITY, WIDTH]),
        ("Runner Dark", [INTENSITY]),
        ("Runner Random", [INTENSITY]),
        ("Aurora 2 (native)", [*entities]),
    ):
        await call(hass, "fauxled.set_effect", effect=effect)
        assert [name for name in entities if state(hass, name) != "unavailable"] == wanted
        described = {f"number.shelf_{name}" for name in attribute(hass, "controls")}
        assert described & {*entities} == {*wanted}
    # They keep their values, and so do the attributes of the strip.
    await control(hass, DEPTH, 35)
    await call(hass, "fauxled.set_effect", effect="Runner Wave")
    assert attribute(hass, "depth") == 35


async def test_an_entry_of_a_playlist_can_have_these_controls(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await start(hass, lights_of(clock, 2), "Solid")
    controls = {"intensity": 200, "softness": 50, "depth": 30, "width": 2.5}
    entries = [
        {"effect": "Aurora (native)", "duration": 6, **controls},
        {"effect": "Runner Wave", "duration": 6},
    ]

    await call(hass, "fauxled.start_playlist", entries=entries)
    assert attribute(hass, "playlist") == entries
    assert {name: attribute(hass, name) for name in controls} == controls
    await clock.passes(7)
    assert [attribute(hass, name) for name in controls] == [0, 100, 80, 0]

    for wrong in ({"intensity": 256}, {"softness": 101}, {"depth": -1}, {"width": 101}):
        entry = {"effect": "Aurora (native)", **wrong}
        with pytest.raises(Exception, match="value must be at"):
            await call(hass, "fauxled.start_playlist", entries=[entry])
    await stop(hass, clock)


async def test_depth_shows_on_the_lights(hass: HomeAssistant, clock: FakeTime) -> None:
    lights = lights_of(clock, 4)
    await start(hass, lights, "Aurora (native)", palette="* Color 1")
    await call(hass, "fauxled.set_colors", color1=[255, 0, 0])

    darkest = {}
    for number, depth in enumerate((0, 40, 100)):
        await control(hass, DEPTH, depth)
        await clock.passes(300)
        shown = [call_.data for light in lights for call_ in told(light, 300 * number + 20)]
        # Only the brightness changes, down to what is left of it.
        assert not any("rgb_color" in data for data in shown)
        darkest[depth] = min((data["brightness"] for data in shown), default=255)
    assert darkest[0] == 255
    assert 255 * 0.6 <= darkest[40] < 200
    assert 1 <= darkest[100] < 100
    await stop(hass, clock)


async def test_every_light_can_have_a_flame_of_its_own(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    await start(hass, lights, "Candle")

    def levels() -> list[int]:
        return [light.last["brightness"] for light in lights]

    # At first the strip is a single flame.
    await clock.passes(10.5)
    assert len({*levels()}) == 1
    await control(hass, WIDTH, 1)
    await clock.passes(10)
    assert len({*levels()}) == 5
    # It has the colour of the strip, and the light goes up and down.
    assert {light.last.get("rgb_color") for light in lights} == {None}
    assert {light.colors[-1] for light in lights} == {(255, 139, 22)}
    await stop(hass, clock)


# --- what they cost -------------------------------------------------------------------------------


async def test_a_sensor_says_how_many_commands_an_effect_needs(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = lights_of(clock)
    runtime = await start(hass, lights)
    await clock.passes(100.5)
    await sensors_update(hass)

    facts = ("transition", "commands_per_second", "commands_per_second_measured")
    assert [attribute(hass, name, ON_TIME) for name in facts] == [1, 5, 5]
    await control(hass, "number.shelf_seconds_per_spot", 2.5)
    await clock.passes(100)
    await sensors_update(hass)
    assert [attribute(hass, name, ON_TIME) for name in facts] == [2.5, 2, 2]
    sent = sum(len(told(light, 140)) for light in lights)
    assert sent / 60 == pytest.approx(2, abs=0.1)

    # Solid has no ticks, and so none of these numbers.
    await call(hass, "fauxled.set_effect", effect="Solid")
    await clock.passes(100)
    await sensors_update(hass)
    assert [attribute(hass, name, ON_TIME) for name in facts] == [None, None, None]
    assert runtime.commands_per_second is None
    await stop(hass, clock)


async def test_the_diagnostics_have_the_tick_and_the_load(
    hass: HomeAssistant, hass_client: Any, clock: FakeTime
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    lights = lights_of(clock)
    await start(hass, lights)
    await control(hass, INTENSITY, 255)
    await clock.passes(100.5)  # no light is about to answer, which would hold up the report

    (entry,) = hass.config_entries.async_entries("fauxled")
    report = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert report["native"] == {
        "seconds_per_spot": 1,
        "transition": 0.3,
        "commands_per_second": 5,
        "commands_per_second_measured": 5,
        "fades_on_time": 1,
    }
    assert {"intensity", "softness", "depth", "width"} < report["strip"].keys()
    await stop(hass, clock)


async def test_a_scene_brings_back_these_controls(hass: HomeAssistant, clock: FakeTime) -> None:
    assert await async_setup_component(hass, "scene", {})
    await hass.async_block_till_done()
    await start(hass, lights_of(clock, 2), "Aurora (native)")
    await control(hass, DEPTH, 30)
    snapshot = {"scene_id": "calm", "snapshot_entities": ["light.shelf", DEPTH]}
    await hass.services.async_call("scene", "create", snapshot, blocking=True)
    await control(hass, DEPTH, 90)
    await call(hass, "fauxled.set_effect", effect="Solid")

    # Home Assistant sets everything of a scene at once, and leaves out what is unavailable. So the
    # first time, the depth can come too early.
    calm = {"entity_id": "scene.calm"}
    for _ in range(2):
        await hass.services.async_call("scene", "turn_on", calm, blocking=True)

    assert (attribute(hass, "effect"), attribute(hass, "depth")) == ("Aurora (native)", 30)
    await stop(hass, clock)
