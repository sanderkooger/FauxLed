"""The strip as a white light: which lights bring a temperature, and what one does (ADR 0010)."""

from typing import Any

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.setup import async_setup_component

from fakes import FakeLight, FakeTime, add_strip, call
from fauxled.color import RGB, ColorTemperature, rgb_to_xy, temperature_to_rgb
from harness import async_capture_events, mock_restore_cache_with_extra_data

# The kinds of lights. The first is that of IKEA's KAJPLATS bulbs with colour.
FULL = ("xy", "color_temp")
KINDS = [FULL, ("hs", "color_temp"), ("rgb", "color_temp"), ("rgbw", "color_temp"), ("rgbww",)]


def attributes(hass: HomeAssistant, *names: str) -> tuple[Any, ...]:
    """Return some attributes of the strip."""
    state = hass.states.get("light.shelf")
    assert state is not None
    return tuple(state.attributes.get(name) for name in names)


def look(hass: HomeAssistant) -> tuple[Any, ...]:
    """Return what the strip says that it shows."""
    return attributes(hass, "effect", "color_mode", "color_temp_kelvin")


def told(light: FakeLight, since: int = 0) -> set[str]:
    """Return everything that a light was told about its colour."""
    return {key for each in light.calls[since:] for key in each.data} - {"brightness", "transition"}


# --- what each kind of light brings ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("kinds", "offered"),
    [
        # Colour and white in one bulb: both, like the bulb itself.
        *(([kind], ["color_temp", "rgb"]) for kind in KINDS),
        # A mixture has what any of its lights has.
        ([("rgb",), ("color_temp",)], ["color_temp", "rgb"]),
        ([FULL, ("rgb",), ("brightness",)], ["color_temp", "rgb"]),
        ([FULL, ("onoff",)], ["color_temp", "rgb"]),
        # Only colour. A white LED of an unknown temperature does not count.
        ([("rgb",)], ["rgb"]),
        ([("rgbw",)], ["rgb"]),
        ([("hs",), ("brightness",)], ["rgb"]),
        # Only white, and only light.
        ([("color_temp",)], ["color_temp"]),
        ([("color_temp",), ("brightness",)], ["color_temp"]),
        ([("brightness",)], ["brightness"]),
    ],
)
async def test_the_strip_offers_what_its_lights_can_do(
    hass: HomeAssistant, kinds: list[tuple[str, ...]], offered: list[str]
) -> None:
    await add_strip(hass, *(FakeLight(f"l{i}", modes=kind) for i, kind in enumerate(kinds)))

    assert attributes(hass, "supported_color_modes") == (offered,)


async def test_the_range_is_that_of_the_lights(hass: HomeAssistant) -> None:
    bulb, spot, lamp = (
        FakeLight(name, modes=modes)
        for name, modes in (("bulb", FULL), ("spot", FULL), ("lamp", ("color_temp",)))
    )
    bulb._attr_min_color_temp_kelvin, bulb._attr_max_color_temp_kelvin = 2500, 5000
    spot._attr_min_color_temp_kelvin, spot._attr_max_color_temp_kelvin = 2202, 4000
    lamp._attr_min_color_temp_kelvin, lamp._attr_max_color_temp_kelvin = 2700, 6535

    await add_strip(hass, bulb, spot, lamp, FakeLight("plain"))

    assert attributes(hass, "min_color_temp_kelvin", "max_color_temp_kelvin") == (2202, 6535)


async def test_a_strip_without_whites_has_no_range(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    assert attributes(hass, "min_color_temp_kelvin", "max_color_temp_kelvin") == (None, None)


# --- what a new strip shows -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("modes", "white"),
    [
        *((kind, {"color_temp_kelvin": 2000}) for kind in (*KINDS[:-1], ("color_temp",))),
        (("rgbww",), {"rgbww_color": (0, 0, 0, 0, 255)}),  # the warm ones of its LEDs, at full
        # These have to mix it, and look a little different from the others.
        (("rgb",), {"rgb_color": (255, 139, 22)}),
        (("hs",), {"hs_color": (30.13, 91.37)}),
        (("brightness",), {}),
    ],
)
async def test_a_new_strip_is_warm_white(
    hass: HomeAssistant, clock: FakeTime, modes: tuple[str, ...], white: dict[str, Any]
) -> None:
    light = FakeLight("a", clock, modes=modes)
    light._attr_min_color_temp_kelvin = 1801
    await add_strip(hass, light)

    await call(hass, "light.turn_on")
    await clock.passes(1)

    shown = {key: value for each in light.calls for key, value in each.data.items()}
    assert shown == {**white, "brightness": 255, "transition": 0.75}
    assert attributes(hass, "effect", "rgb_color")[0] == "Solid"
    kelvin = 2000 if {"color_temp", "rgbww"} & {*modes} else None
    assert attributes(hass, "color_temp_kelvin") == (kelvin,)


async def test_a_new_strip_is_as_warm_as_its_lights_can_be(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    lights = [FakeLight(name, clock, modes=FULL) for name in "ab"]  # from 2200 K
    entry = await add_strip(hass, *lights)

    await call(hass, "light.turn_on")
    await clock.passes(1)

    assert look(hass) == ("Solid", "color_temp", 2200)
    assert [light.color_temp_kelvin for light in lights] == [2200, 2200]
    # They show what the strip says, so there is nothing to report.
    assert "cannot show" not in caplog.text
    assert not any(fixture.clipped for fixture in entry.runtime_data.fixtures)


async def test_a_light_that_is_not_as_warm_as_the_others_says_so(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    warm, other = (FakeLight(name, clock, modes=FULL) for name in ("warm", "other"))
    warm._attr_min_color_temp_kelvin = 1801
    await add_strip(hass, warm, other)

    await call(hass, "light.turn_on")
    await clock.passes(1)

    assert look(hass) == ("Solid", "color_temp", 2000)
    assert (warm.color_temp_kelvin, other.color_temp_kelvin) == (2000, 2200)
    assert "light.other cannot show all colours" in caplog.text  # never silent (C3)
    assert "light.warm cannot show" not in caplog.text


async def test_a_strip_from_before_keeps_its_orange(hass: HomeAssistant, clock: FakeTime) -> None:
    entry = await add_strip(hass, FakeLight("a", clock, modes=FULL))
    saved = entry.runtime_data.saved
    await hass.config_entries.async_remove(entry.entry_id)
    # That is what a strip had up to 0.10.0, if nobody had chosen anything else.
    strip = saved["strip"] | {"color1": [255, 160, 0]}
    before = (State("light.shelf", "on"), {**saved, "on": True, "strip": strip})
    mock_restore_cache_with_extra_data(hass, [before])
    light = FakeLight("b", clock, modes=FULL)

    await add_strip(hass, light)
    await clock.passes(1)

    assert attributes(hass, "effect", "color_mode", "rgb_color") == ("Solid", "rgb", (255, 160, 0))
    assert told(light) == {"xy_color"}


# --- a temperature is plain white light -----------------------------------------------------------


@pytest.mark.parametrize("effect", ["Solid", "Aurora (native)", "Runner Wave"])
@pytest.mark.parametrize("kind", KINDS)
async def test_a_temperature_turns_the_strip_into_plain_white_light(
    hass: HomeAssistant, clock: FakeTime, kind: tuple[str, ...], effect: str
) -> None:
    lights = [FakeLight(name, clock, modes=kind) for name in "ab"]
    await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect=effect, brightness=80)
    await clock.passes(3)

    await call(hass, "light.turn_on", color_temp_kelvin=2700)
    await clock.passes(1)
    so_far = len(lights[0].calls)

    assert look(hass) == ("Solid", "color_temp", 2700)
    assert attributes(hass, "brightness") == (80,)
    for light in lights:
        if kind == ("rgbww",):
            assert light.rgbww_color == (0, 0, 0, 154, 255)
        else:
            assert (light.color_mode, light.color_temp_kelvin) == ("color_temp", 2700)
        assert (light.is_on, light.brightness) == (True, 80)
    # Plain light stands still, so there is nothing more to tell.
    await clock.passes(5)
    assert len(lights[0].calls) == so_far


@pytest.mark.parametrize("kelvin", [2200, 2201, 2689, 3000, 4545, 6499, 6500])
async def test_the_strip_says_the_very_temperature_that_was_set(
    hass: HomeAssistant, clock: FakeTime, kelvin: int
) -> None:
    light = FakeLight("a", clock, modes=FULL)
    await add_strip(hass, light)

    await call(hass, "light.turn_on", color_temp_kelvin=kelvin)
    await clock.passes(1)

    assert look(hass) == ("Solid", "color_temp", kelvin)
    assert light.color_temp_kelvin == kelvin


@pytest.mark.parametrize(("asked", "shown"), [(1, 2200), (2000, 2200), (9000, 6500)])
async def test_a_temperature_out_of_range_is_the_nearest_one(
    hass: HomeAssistant,
    clock: FakeTime,
    caplog: pytest.LogCaptureFixture,
    asked: int,
    shown: int,
) -> None:
    light = FakeLight("a", clock, modes=FULL)
    await add_strip(hass, light)

    await call(hass, "light.turn_on", color_temp_kelvin=asked)
    await clock.passes(1)

    assert look(hass) == ("Solid", "color_temp", shown)
    assert light.color_temp_kelvin == shown
    assert "cannot show all colours" not in caplog.text  # it shows what the strip says


@pytest.mark.parametrize(("color", "nearest"), [([255, 0, 0], 2200), ([0, 0, 255], 6500)])
async def test_white_lights_say_no_temperature_that_they_do_not_have(
    hass: HomeAssistant, clock: FakeTime, color: list[int], nearest: int
) -> None:
    await add_strip(hass, FakeLight("a", clock, modes=("color_temp",)))
    await call(hass, "light.turn_on", effect="Solid")

    await call(hass, "fauxled.set_colors", color1=color)

    assert look(hass) == ("Solid", "color_temp", nearest)


async def test_the_other_controls_leave_white_as_it_is(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, modes=FULL)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", color_temp_kelvin=3000, brightness=200)
    await clock.passes(1)
    before = len(light.calls)

    await call(hass, "light.turn_on", brightness=100)
    await call(hass, "light.turn_on", effect="Solid")  # it is on already
    await call(hass, "fauxled.set_speed", master_speed=2)
    await call(hass, "fauxled.set_palette", palette="Ocean")
    await call(hass, "fauxled.set_colors", color2=[0, 0, 255])
    await clock.passes(2)

    assert look(hass) == ("Solid", "color_temp", 3000)
    assert attributes(hass, "brightness") == (100,)
    assert light.brightness == 100
    assert told(light, before) == set()  # only the brightness changed (S5)


async def test_a_temperature_leaves_the_brightness_as_it_is(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, modes=FULL)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="Runner Wave", brightness=33)
    await clock.passes(2)
    before = len(light.calls)

    await call(hass, "light.turn_on", color_temp_kelvin=5000)
    await clock.passes(2)

    assert attributes(hass, "brightness") == (33,)
    levels = {each.data.get("brightness", 33) for each in light.calls[before:]}
    assert max(levels) == light.brightness == 33


async def test_a_temperature_switches_the_strip_on(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock, modes=FULL)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="Runner Wave", brightness=50)
    await call(hass, "light.turn_off")
    light.calls.clear()

    await call(hass, "light.turn_on", color_temp_kelvin=2700)
    await clock.passes(2)

    # There is no colour on the way to it: the light comes on in that white, as faint as it can,
    # and then fades to its brightness.
    assert [command.data for command in light.calls] == [
        {"color_temp_kelvin": 2700, "brightness": 1, "transition": 0},
        {"brightness": 50, "transition": 0.75},
    ]


async def test_a_temperature_ends_a_playlist(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock, modes=FULL))
    entries = [{"effect": "Solid", "duration": 5}, {"effect": "Runner Wave", "duration": 5}]
    await call(hass, "light.turn_on")
    await call(hass, "fauxled.start_playlist", entries=entries)
    await clock.passes(1)

    await call(hass, "light.turn_on", color_temp_kelvin=2700)
    await clock.passes(20)

    assert look(hass) == ("Solid", "color_temp", 2700)
    assert attributes(hass, "playlist") == (None,)


# --- and back to colour ---------------------------------------------------------------------------


@pytest.mark.parametrize(("palette", "mode"), [("* Color 1", "rgb"), ("Default", "brightness")])
async def test_an_effect_ends_plain_white_light(
    hass: HomeAssistant, clock: FakeTime, palette: str, mode: str
) -> None:
    light = FakeLight("a", clock, modes=FULL)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", color_temp_kelvin=2700)
    await call(hass, "fauxled.set_palette", palette=palette)
    await clock.passes(1)
    before = len(light.calls)

    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(8)

    assert look(hass) == ("Runner Wave", mode, None)
    # An effect never drives a colour light by temperature, whatever it shows (S4).
    assert told(light, before) == {"xy_color"}


async def test_an_effect_begins_in_the_white_that_the_strip_had(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock, modes=FULL))
    await call(hass, "light.turn_on", color_temp_kelvin=2700)
    await call(hass, "fauxled.set_palette", palette="* Color 1")
    warm = list(temperature_to_rgb(ColorTemperature(2700)).color)
    assert attributes(hass, "colors") == ([warm, [0, 0, 0], [0, 0, 0]],)

    await call(hass, "fauxled.set_effect", effect="Runner Wave")

    assert attributes(hass, "rgb_color") == (tuple(warm),)
    assert attributes(hass, "colors") == ([warm, [0, 0, 0], [0, 0, 0]],)

    await call(hass, "fauxled.set_effect", effect="Solid")  # and still in that white

    assert look(hass) == ("Solid", "color_temp", 2700)


@pytest.mark.parametrize("service", ["light.turn_on", "fauxled.set_colors"])
@pytest.mark.parametrize("color", [(255, 0, 0), temperature_to_rgb(ColorTemperature(2700)).color])
async def test_a_colour_ends_plain_white_light(
    hass: HomeAssistant, clock: FakeTime, service: str, color: tuple[int, int, int]
) -> None:
    light = FakeLight("a", clock, modes=FULL)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", color_temp_kelvin=2700)
    await clock.passes(1)

    field = "rgb_color" if service == "light.turn_on" else "color1"
    await call(hass, service, **{field: list(color)})
    await clock.passes(1)

    # That also goes for a colour that looks like the white from before.
    assert look(hass) == ("Solid", "rgb", None)
    assert attributes(hass, "rgb_color") == (tuple(color),)
    assert light.color_mode == "xy"


async def test_the_next_effect_ends_plain_white_light(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock, modes=FULL))
    await call(hass, "light.turn_on", color_temp_kelvin=2700)

    await call(hass, "fauxled.next_effect")

    # Its colours come from the palette Aurora, so only its brightness can be adjusted.
    assert look(hass) == ("Aurora (native)", "brightness", None)


# --- an effect in a white -------------------------------------------------------------------------


async def test_a_temperature_next_to_an_effect_is_its_first_colour(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, modes=FULL)
    await add_strip(hass, light)

    await call(hass, "fauxled.set_palette", palette="* Color 1")
    await call(hass, "light.turn_on", effect="Runner Wave", color_temp_kelvin=2700)
    await clock.passes(5)

    assert look(hass) == ("Runner Wave", "rgb", None)
    warm = tuple(temperature_to_rgb(ColorTemperature(2700)).color)
    assert attributes(hass, "rgb_color") == (warm,)
    assert told(light) == {"xy_color"}


async def test_on_white_lights_the_effect_goes_on_in_the_new_white(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, modes=("color_temp",))
    await add_strip(hass, light)
    await call(hass, "fauxled.set_palette", palette="* Color 1")
    await call(hass, "light.turn_on", effect="Runner Wave")
    await clock.passes(1)

    await call(hass, "light.turn_on", color_temp_kelvin=4545)
    await clock.passes(5)

    # They have no other colour that an effect could be in.
    assert look(hass) == ("Runner Wave", "color_temp", 4545)
    assert 4545 in [each.data.get("color_temp_kelvin") for each in light.calls]


async def test_white_lights_fade_between_an_effect_and_plain_white(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, modes=("color_temp",))
    await add_strip(hass, light)
    await call(hass, "fauxled.set_palette", palette="* Color 1")
    await call(hass, "light.turn_on", effect="Runner Wave", color_temp_kelvin=2200)
    await call(hass, "fauxled.set_colors", color1=[255, 249, 255])  # as cold as it gets
    await clock.passes(1)
    light.calls.clear()

    # They know no other mode, so nothing keeps them from fading.
    await call(hass, "light.turn_on", effect="Solid", color_temp_kelvin=2200, transition=1)
    await clock.passes(2)

    # The first is what they show already, in case a fade was under way. A colour is darker than a
    # white, so the brightness fades as well, and the last white is told once more by itself.
    whites = [each.data["color_temp_kelvin"] for each in light.calls]
    assert len(whites) == 12
    assert whites == sorted(whites, reverse=True)
    assert whites[-2:] == [2200, 2200]
    assert light.last.keys() == {"color_temp_kelvin", "transition"}


# --- how the lights get there ---------------------------------------------------------------------


async def test_there_is_no_fade_between_a_colour_and_a_temperature(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, modes=FULL)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", rgb_color=(0, 0, 255), brightness=100)
    await clock.passes(1)
    light.calls.clear()

    # The light has a mode for each, and would show colours on the way that nobody asked for (S4).
    # The brightness is the same in both, so it takes the time that it was given.
    await call(hass, "light.turn_on", color_temp_kelvin=2700, brightness=200, transition=2)
    await clock.passes(3)
    first, *others = light.calls

    assert (first.data["color_temp_kelvin"], first.data["transition"]) == (2700, 0)
    assert [each.data.keys() for each in others] == [{"brightness", "transition"}] * len(others)
    assert light.brightness == 200
    assert others[-1].at - first.at == pytest.approx(1.9, abs=0.11)

    light.calls.clear()
    await call(hass, "light.turn_on", rgb_color=(0, 0, 255), transition=2)
    await clock.passes(3)

    (command,) = light.calls
    assert command.data == {"xy_color": rounded(rgb_to_xy(RGB(0, 0, 255))), "transition": 0}


async def test_lights_with_only_one_of_the_two_still_fade(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    colored = FakeLight("a", clock, modes=("rgb",))
    white = FakeLight("b", clock, modes=("color_temp",))
    await add_strip(hass, colored, white)
    await call(hass, "light.turn_on", rgb_color=(0, 0, 255))
    await clock.passes(1)
    colored.calls.clear()

    await call(hass, "light.turn_on", color_temp_kelvin=2700, transition=1)
    await clock.passes(2)

    assert look(hass) == ("Solid", "color_temp", 2700)
    assert len(colored.colors) == 10
    assert colored.colors[-1] == temperature_to_rgb(ColorTemperature(2700)).color
    assert white.color_temp_kelvin == 2700


def rounded(xy: tuple[float, float]) -> tuple[float, ...]:
    return tuple(round(part, 4) for part in xy)


@pytest.mark.parametrize("latency", [0.05, 0.53])
async def test_moving_the_slider_never_shows_a_colour(
    hass: HomeAssistant, clock: FakeTime, latency: float
) -> None:
    light = FakeLight("a", clock, modes=FULL, latency=latency)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", color_temp_kelvin=2200)
    await clock.passes(2)
    light.calls.clear()

    # Home Assistant's slider sends its value every half second while it is dragged.
    for kelvin in (2600, 3300, 4400, 6000):
        await call(hass, "light.turn_on", color_temp_kelvin=kelvin)
        await clock.passes(0.5)
    await clock.passes(3)

    assert told(light) == {"color_temp_kelvin"}
    whites = [each.data["color_temp_kelvin"] for each in light.calls]
    assert whites == sorted(whites)  # straight there, without a step back
    assert whites[-1] == 6000
    assert light.most_busy == 1


async def test_each_light_of_a_mixture_shows_white_in_its_own_way(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    kinds = {"full": FULL, "white": ("color_temp",), "rgb": ("rgb",), "dim": ("brightness",)}
    lights = {name: FakeLight(name, clock, modes=modes) for name, modes in kinds.items()}
    await add_strip(hass, *lights.values())

    await call(hass, "light.turn_on", color_temp_kelvin=3000, brightness=120)
    await clock.passes(1)

    assert look(hass) == ("Solid", "color_temp", 3000)
    for name in ("full", "white"):
        assert told(lights[name]) == {"color_temp_kelvin"}
        assert lights[name].color_temp_kelvin == 3000
    assert lights["rgb"].colors == [temperature_to_rgb(ColorTemperature(3000)).color]
    # A light without any colour has nothing to show before it fades to its brightness.
    (command,) = lights["dim"].calls
    assert command.data == {"brightness": 120, "transition": 0.75}
    assert {light.last["brightness"] for light in lights.values()} == {120}


async def test_a_light_with_a_smaller_range_shows_its_nearest_white(
    hass: HomeAssistant, clock: FakeTime, caplog: pytest.LogCaptureFixture
) -> None:
    wide, narrow = (FakeLight(name, clock, modes=FULL) for name in ("wide", "narrow"))
    narrow._attr_max_color_temp_kelvin = 4000
    await add_strip(hass, wide, narrow)

    await call(hass, "light.turn_on", color_temp_kelvin=6000)
    await clock.passes(1)

    assert look(hass) == ("Solid", "color_temp", 6000)
    assert (wide.color_temp_kelvin, narrow.color_temp_kelvin) == (6000, 4000)
    assert "light.narrow cannot show all colours" in caplog.text  # never silent (C3)
    assert "light.wide cannot show" not in caplog.text


# --- scenes and restarts --------------------------------------------------------------------------


async def test_a_scene_brings_back_plain_white_light(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock, modes=FULL))
    assert await async_setup_component(hass, "scene", {})
    await hass.async_block_till_done()
    await call(hass, "light.turn_on", color_temp_kelvin=2689, brightness=77)
    snapshot = {"scene_id": "calm", "snapshot_entities": ["light.shelf"]}
    await hass.services.async_call("scene", "create", snapshot, blocking=True)
    await call(hass, "light.turn_on", effect="Runner Wave", brightness=200)
    calm = {"entity_id": "scene.calm"}

    await hass.services.async_call("scene", "turn_on", calm, blocking=True)

    assert look(hass) == ("Solid", "color_temp", 2689)
    assert attributes(hass, "brightness") == (77,)
    # The scene is on as far as Home Assistant can tell, so choosing it again does nothing.
    calls = async_capture_events(hass, "call_service")
    await hass.services.async_call("scene", "turn_on", calm, blocking=True)
    assert [event.data["domain"] for event in calls] == ["scene"]


@pytest.mark.parametrize("lit", [True, False])
async def test_plain_white_light_goes_on_after_a_restart(
    hass: HomeAssistant, clock: FakeTime, lit: bool
) -> None:
    entry = await add_strip(hass, FakeLight("a", clock, modes=FULL))
    await call(hass, "light.turn_on", color_temp_kelvin=2689, brightness=77)
    saved = entry.runtime_data.saved
    await hass.config_entries.async_remove(entry.entry_id)
    mock_restore_cache_with_extra_data(hass, [(State("light.shelf", "on"), saved)])
    light = FakeLight("b", clock, modes=FULL)
    light._attr_is_on = lit

    await add_strip(hass, light)
    await clock.passes(1)

    assert look(hass) == ("Solid", "color_temp", 2689)
    # A light that is on is never dimmed for that. Most of them have stayed on in the meantime.
    faint = {} if lit else {"brightness": 1}
    assert [command.data for command in light.calls] == [
        {"color_temp_kelvin": 2689, "transition": 0, **faint},
        {"brightness": 77, "transition": 0.75},
    ]
