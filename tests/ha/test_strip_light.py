"""The strip as a light entity: what it advertises, what it can be told, and what it remembers."""

from typing import Any

import pytest
from courses import course, looks
from homeassistant.components.light import LightEntityFeature
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from fakes import FakeLight, FakeTime, add_lights, add_strip, call, control
from fauxled.catalogue import CATALOGUE, Spec
from fauxled.color import RGB
from fauxled.effect import EffectSpec, Settings
from fauxled.manifest import load_palettes
from harness import async_capture_events, mock_restore_cache_with_extra_data

NAMES = ["Solid", "Aurora (native)", "Aurora 2 (native)", "Candle"]
NAMES += ["Runner Dark", "Runner Random", "Runner Wave"]
SECONDS = "number.shelf_seconds_per_spot"


def shelf(hass: HomeAssistant) -> State:
    state = hass.states.get("light.shelf")
    assert state is not None
    return state


def attribute(hass: HomeAssistant, name: str) -> Any:
    return shelf(hass).attributes.get(name)


# --- what it advertises ---------------------------------------------------------------------------


async def test_a_strip_is_one_light_and_one_device(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"), FakeLight("b"))

    entity = er.async_get(hass).async_get("light.shelf")
    assert entity is not None
    assert (entity.platform, entity.unique_id) == ("fauxled", "shelf")
    device = dr.async_get(hass).async_get(entity.device_id or "")
    assert device is not None
    assert (device.name, device.entry_type) == ("Shelf", dr.DeviceEntryType.SERVICE)
    assert shelf(hass).state == "off"


async def test_the_effects_are_those_that_are_built(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    assert attribute(hass, "effect_list") == NAMES
    assert attribute(hass, "supported_features") == (
        LightEntityFeature.EFFECT | LightEntityFeature.TRANSITION
    )


@pytest.mark.parametrize(
    ("modes", "advertised"),
    [
        (["rgb"], "rgb"),
        (["xy", "brightness"], "rgb"),
        (["hs"], "rgb"),
        (["color_temp", "brightness"], "color_temp"),
        (["brightness"], "brightness"),
        (["onoff"], "brightness"),
    ],
)
async def test_the_strip_offers_colour_if_one_light_can_show_it(
    hass: HomeAssistant, clock: FakeTime, modes: list[str], advertised: str
) -> None:
    lights = [FakeLight(f"l{i}", clock, modes=(mode,)) for i, mode in enumerate(modes)]
    await add_strip(hass, *lights, FakeLight("dimmable", clock, modes=("brightness",)))

    assert attribute(hass, "supported_color_modes") == [advertised]

    await call(hass, "light.turn_on", effect="Solid")

    assert attribute(hass, "color_mode") == advertised


async def test_the_strip_offers_the_widest_range_of_whites(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight(name, clock, modes=("color_temp",)) for name in "ab"]
    lights[1]._attr_min_color_temp_kelvin = 2700
    lights[1]._attr_max_color_temp_kelvin = 8000
    await add_strip(hass, *lights)

    assert attribute(hass, "min_color_temp_kelvin") == 2200
    assert attribute(hass, "max_color_temp_kelvin") == 8000

    await call(hass, "light.turn_on", color_temp_kelvin=3000)
    await clock.passes(1)

    assert attribute(hass, "color_temp_kelvin") == 3000
    assert [light.color_temp_kelvin for light in lights] == [3000, 3000]


async def test_the_colour_picker_goes_away_when_colour_does_not_matter(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))

    await call(hass, "light.turn_on", effect="Runner Wave")
    assert (attribute(hass, "color_mode"), attribute(hass, "rgb_color")) == ("brightness", None)

    await call(hass, "fauxled.set_palette", palette="* Color 1")
    assert attribute(hass, "color_mode") == "rgb"

    await call(hass, "fauxled.set_palette", palette="Party")
    await call(hass, "light.turn_on", effect="Solid")
    assert attribute(hass, "color_mode") == "rgb"


async def test_the_colour_picker_is_there_if_the_colour_changes_what_the_lights_show(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    offered, matters = {}, {}

    for spec in CATALOGUE.values():
        for number, palette in enumerate(load_palettes()[:7]):
            await call(hass, "light.turn_on", effect=spec.name)
            await call(hass, "fauxled.set_palette", palette=palette.name)
            look = (spec.name, palette.name)
            offered[look] = attribute(hass, "color_mode") == "rgb"
            red, blue = (shown(spec, number, RGB(*color)) for color in ((255, 0, 0), (0, 0, 255)))
            matters[look] = red != blue

    assert offered == matters
    assert {*matters.values()} == {True, False}


def shown(spec: Spec, palette: int, color: RGB) -> Any:
    """Return what three lamps show with a palette, if this is the first colour."""
    if isinstance(spec, EffectSpec):
        return spec.draw(Settings(palette, color), 3)
    on = course(spec, 3, palette=palette, color1=color)
    return [looks(on, lamp, 30) for lamp in range(3)]


# --- on, off, effect, brightness and colour -------------------------------------------------------


async def test_switching_on_without_more_shows_the_defaults(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight(name, clock) for name in "ab"]
    await add_strip(hass, *lights)

    await call(hass, "light.turn_on")
    await clock.passes(1)

    state = shelf(hass)
    assert (state.state, state.attributes["effect"]) == ("on", "Solid")
    assert (state.attributes["brightness"], state.attributes["rgb_color"]) == (255, (255, 139, 22))
    for light in lights:
        assert [command.data for command in light.calls] == [
            {},
            {"rgb_color": (255, 139, 22), "transition": 0},
            {"brightness": 255, "transition": 0.75},
        ]


async def test_everything_at_once(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)

    await call(hass, "fauxled.set_palette", palette="* Color 1")
    await call(hass, "light.turn_on", effect="Runner Wave", brightness=128, rgb_color=(0, 0, 255))
    await clock.passes(0.5)

    assert attribute(hass, "effect") == "Runner Wave"
    assert attribute(hass, "brightness") == 128
    assert attribute(hass, "rgb_color") == (0, 0, 255)
    assert light.colors == [(0, 0, 255)]
    assert light.last["brightness"] == 128


async def test_switching_off_and_on_again_keeps_the_look(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="Runner Wave", brightness=99)
    await clock.passes(1)

    await call(hass, "light.turn_off")

    assert shelf(hass).state == "off"
    assert not light.is_on

    await call(hass, "light.turn_on")

    assert (attribute(hass, "effect"), attribute(hass, "brightness")) == ("Runner Wave", 99)


@pytest.mark.parametrize("effect", NAMES)
async def test_no_effect_changes_the_brightness_the_user_set(
    hass: HomeAssistant, clock: FakeTime, effect: str
) -> None:
    lights = [FakeLight(f"l{i}", clock) for i in range(5)]
    await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect=effect, brightness=80)
    states = async_capture_events(hass, "state_changed")

    await clock.passes(20)

    assert attribute(hass, "brightness") == 80
    # Neither frames nor fades write the state of the strip, so they cannot fill the history.
    assert not [event for event in states if event.data["entity_id"] == "light.shelf"]
    # The lights never get brighter than the user wants.
    assert max(call.data.get("brightness", 0) for light in lights for call in light.calls) <= 80


async def test_the_brightness_fades_to_a_new_value(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", brightness=200)
    await clock.passes(1)
    light.calls.clear()

    await call(hass, "light.turn_on", brightness=100, transition=2)
    await clock.passes(3)

    # The light does that by itself.
    assert attribute(hass, "brightness") == 100
    assert [one.data for one in light.calls] == [{"brightness": 100, "transition": 2}]


async def test_a_fade_that_is_too_long_for_a_light_is_made_of_frames(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    # The first one cannot fade at all. All others can, for up to ten seconds.
    lights = [FakeLight("a", clock, fades=False), FakeLight("b", clock), FakeLight("c", clock)]
    await add_strip(hass, *lights)
    for seconds, told in ((2, [20, 1, 1]), (10, [100, 1, 1]), (11, [100, 100, 100])):
        await call(hass, "light.turn_on", brightness=200, transition=0)
        await clock.passes(1)
        for light in lights:
            light.calls.clear()

        await call(hass, "light.turn_on", brightness=100, transition=seconds)
        await clock.passes(seconds + 1)

        assert [len(light.calls) for light in lights] == pytest.approx(told, abs=1), seconds
        for light in lights:
            levels = [one.data["brightness"] for one in light.calls]
            assert levels == sorted(levels, reverse=True)
            assert levels[-1] == 100


async def test_a_transition_from_off_comes_up_from_dark(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)

    await call(hass, "light.turn_on", transition=4)
    await clock.passes(5)

    # Before it can be told anything about its look, it has to be on.
    first, color, *levels = [one.data for one in light.calls]
    assert (first, color.keys()) == ({}, {"rgb_color", "transition"})
    assert levels == [
        {"brightness": 1, "transition": 0},
        {"brightness": 255, "transition": pytest.approx(4, abs=0.1)},
    ]


async def test_an_effect_that_is_chosen_while_off_starts_without_a_trace_of_the_old_one(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", rgb_color=(0, 0, 255))
    await call(hass, "light.turn_off")
    light.calls.clear()

    await call(hass, "light.turn_on", rgb_color=(255, 0, 0))
    await clock.passes(2)

    assert light.colors == [(255, 0, 0)]


async def test_the_colours_fade_over_in_the_time_that_was_asked_for(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", rgb_color=(255, 0, 0))
    await clock.passes(1)
    light.calls.clear()

    await call(hass, "light.turn_on", rgb_color=(0, 0, 255), transition=3)
    await clock.passes(4)
    assert [one.data for one in light.calls] == [{"rgb_color": (0, 0, 255), "transition": 3}]

    # Nobody knows whether a light can do this by itself, so it is told where to be ten times a
    # second.
    light.calls.clear()
    await call(hass, "light.turn_on", rgb_color=(255, 0, 0), transition=30)
    await clock.passes(31)
    assert len(light.calls) > 200
    assert light.colors[-1] == (255, 0, 0)
    assert light.calls[-1].at - light.calls[0].at == pytest.approx(29.9, abs=0.21)


async def test_choosing_the_running_effect_again_changes_nothing(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    entry = await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="Runner Wave")
    await control(hass, SECONDS, 2)
    await clock.passes(5)
    told = len(light.calls)

    await call(hass, "light.turn_on", effect="Runner Wave")

    # It just goes on: five seconds are two and a half ticks.
    assert entry.runtime_data.look["native"]["phase"] == pytest.approx(5 / 2)
    assert len(light.calls) == told
    assert attribute(hass, "seconds_per_spot") == 2


async def test_an_effect_begins_again_when_the_strip_is_switched_on_with_it(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    entry = await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="Runner Wave")
    await control(hass, SECONDS, 2)
    await clock.passes(1)
    (first,) = light.colors
    await clock.passes(20)
    assert light.colors[-1] != first

    await call(hass, "light.turn_off")
    await clock.passes(1)
    await call(hass, "light.turn_on", effect="Runner Wave")  # the next evening

    assert entry.runtime_data.look["native"]["phase"] == 0
    assert attribute(hass, "seconds_per_spot") == 2
    await clock.passes(1)
    assert light.colors[-1] == first


async def test_a_scene_brings_back_the_effect_the_brightness_and_the_colour(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    assert await async_setup_component(hass, "scene", {})
    await hass.async_block_till_done()
    await call(hass, "light.turn_on", effect="Solid", brightness=77, rgb_color=(0, 255, 0))
    snapshot = {"scene_id": "calm", "snapshot_entities": ["light.shelf"]}
    await hass.services.async_call("scene", "create", snapshot, blocking=True)
    await call(hass, "light.turn_on", effect="Runner Wave", brightness=200)

    calm = {"entity_id": "scene.calm"}
    await hass.services.async_call("scene", "turn_on", calm, blocking=True)

    look = [attribute(hass, name) for name in ("effect", "brightness", "rgb_color")]
    assert look == ["Solid", 77, (0, 255, 0)]


async def test_an_unknown_effect_is_refused(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))

    with pytest.raises(ServiceValidationError, match="FauxLed has no effect called Sunbeam"):
        await call(hass, "light.turn_on", effect="Sunbeam")

    assert shelf(hass).state == "off"


async def test_the_controls_are_attributes(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on")

    attributes = shelf(hass).attributes
    wanted = {
        "palette": "Default",
        "master_speed": 1,
        "seconds_per_spot": 1,
        "direction": "forward",
        "intensity": 0,
    }
    wanted |= {"softness": 100, "depth": 80, "width": 0}
    assert {name: attributes[name] for name in wanted} == wanted
    assert attributes["colors"] == [[255, 139, 22], [0, 0, 0], [0, 0, 0]]
    assert len(attributes["palette_list"]) == 74


# --- lights that come and go ----------------------------------------------------------------------


async def test_the_strip_is_available_as_long_as_one_light_is(hass: HomeAssistant) -> None:
    one, other = lights = [FakeLight("a"), FakeLight("b")]
    await add_strip(hass, *lights)

    one.goes(available=False)
    await hass.async_block_till_done()
    assert shelf(hass).state == "off"

    other.goes(available=False)
    await hass.async_block_till_done()
    assert shelf(hass).state == "unavailable"

    one.goes(available=True)
    await hass.async_block_till_done()
    assert shelf(hass).state == "off"


# --- what it remembers (S9, H5) -------------------------------------------------------------------


RUNNING = {"on": True, "brightness": 77, "strip": {"effect": "FAUXLED_RUNNER_WAVE"}}


def remembered(hass: HomeAssistant, saved: Any) -> None:
    mock_restore_cache_with_extra_data(hass, [(State("light.shelf", "on"), saved)])


async def saved_look(hass: HomeAssistant, clock: FakeTime) -> dict[str, Any]:
    """Return what a strip saves after it was used for a while, and remove it."""
    entry = await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on", effect="Runner Wave", brightness=77)
    await call(hass, "fauxled.set_palette", palette="Ocean")
    await call(hass, "fauxled.set_speed", master_speed=2.5)
    await control(hass, SECONDS, 7)
    await clock.passes(10)
    saved: dict[str, Any] = entry.runtime_data.saved
    await hass.config_entries.async_remove(entry.entry_id)
    return saved


async def test_the_strip_goes_on_after_a_restart(hass: HomeAssistant, clock: FakeTime) -> None:
    saved = await saved_look(hass, clock)
    remembered(hass, saved)
    light = FakeLight("b", clock)

    entry = await add_strip(hass, light)

    state = shelf(hass)
    assert state.state == "on"
    assert {
        name: state.attributes[name]
        for name in ("effect", "brightness", "palette", "master_speed", "seconds_per_spot")
    } == {
        "effect": "Runner Wave",
        "brightness": 77,
        "palette": "Ocean",
        "master_speed": 2.5,
        "seconds_per_spot": 7,
    }
    # It goes on from there, and not from the beginning.
    assert entry.runtime_data.look["native"] == saved["strip"]["native"]
    assert saved["strip"]["native"]["phase"] > 1
    await clock.passes(1)
    assert light.calls


async def test_a_strip_that_was_off_stays_off(hass: HomeAssistant, clock: FakeTime) -> None:
    saved = await saved_look(hass, clock)
    remembered(hass, {**saved, "on": False})
    light = FakeLight("b", clock)

    await add_strip(hass, light)
    await clock.passes(5)

    assert shelf(hass).state == "off"
    assert light.calls == []
    await call(hass, "light.turn_on")
    assert (attribute(hass, "effect"), attribute(hass, "brightness")) == ("Runner Wave", 77)


async def test_lights_that_are_late_after_a_restart_join_in(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    remembered(hass, await saved_look(hass, clock))
    late = FakeLight("late", clock)
    await add_strip(hass, FakeLight("b", clock), fixtures=["light.b", "light.late"])
    await clock.passes(5)

    await add_lights(hass, late)
    await clock.passes(1)

    assert [{*one.data} for one in late.calls[:3]] == [
        set(),
        {"rgb_color", "transition"},
        {"brightness", "transition"},
    ]


async def test_the_animation_waits_until_home_assistant_has_started(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    remembered(hass, RUNNING)
    hass.set_state(CoreState.starting)
    light = FakeLight("b", clock)

    await add_strip(hass, light)
    await clock.passes(3)

    # Home Assistant waits for all commands that are under way before it calls itself started. A
    # running animation always has some.
    assert shelf(hass).state == "on"
    assert light.calls == []

    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await clock.passes(1)

    assert light.calls


@pytest.mark.parametrize("service", ["turn_on", "turn_off"])
async def test_the_user_can_switch_before_home_assistant_has_started(
    hass: HomeAssistant, clock: FakeTime, service: str
) -> None:
    remembered(hass, RUNNING)
    hass.set_state(CoreState.starting)
    light = FakeLight("b", clock)
    await add_strip(hass, light)

    await call(hass, f"light.{service}")
    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await clock.passes(1)

    assert shelf(hass).state == service.removeprefix("turn_")
    assert light.is_on == (service == "turn_on")
    assert {call.service for call in light.calls} == {service}


@pytest.mark.parametrize(
    "damage",
    [
        {"on": True},
        {"on": "yes", "brightness": 1, "strip": {}},
        {"on": True, "brightness": 0, "strip": {}},
        {"on": True, "brightness": 1, "strip": None},
        {"on": True, "brightness": 1, "strip": {"effect": "Sunbeam"}},
        {"on": True, "brightness": 1, "strip": {"palette": 74}},
    ],
)
async def test_damaged_memory_is_reported_and_ignored(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture, damage: dict[str, Any]
) -> None:
    remembered(hass, damage)

    await add_strip(hass, FakeLight("a"))

    assert shelf(hass).state == "off"
    assert "Shelf starts afresh" in caplog.text


async def test_a_reload_does_not_interrupt_the_show(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    entry = await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="Runner Wave", brightness=50)
    await clock.passes(30)
    before = entry.runtime_data.look["native"]["phase"]
    light.calls.clear()

    assert await hass.config_entries.async_reload(entry.entry_id)
    await clock.passes(1)

    assert (shelf(hass).state, attribute(hass, "brightness")) == ("on", 50)
    # It went on for a second, which is one tick.
    assert before < entry.runtime_data.look["native"]["phase"] <= before + 1
    assert {call.service for call in light.calls} == {"turn_on"}
