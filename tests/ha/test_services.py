"""The services of FauxLed, and its self-test."""

import asyncio
from typing import Any

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from fakes import SELF_TEST, FakeLight, FakeTime, add_strip, call, control, settle
from fauxled.catalogue import CATALOGUE
from fauxled.effect import controls
from fauxled.effects import EFFECTS

# In the order of the list that the light offers.
NAMES = [spec.name for spec in CATALOGUE.values()]
# Those that suit a single light without an adjustable white.
SUITED = [name for name in NAMES if name not in ("Duet", "Tide")]


def attribute(hass: HomeAssistant, name: str) -> Any:
    return hass.states.get("light.shelf").attributes.get(name)


# --- changing what the strip shows (H3) -----------------------------------------------------------


async def test_every_service_is_offered(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    assert set(hass.services.async_services()["fauxled"]) == {
        "set_effect",
        "next_effect",
        "previous_effect",
        "set_speed",
        "set_intensity",
        "set_palette",
        "set_colors",
        "set_custom_sliders",
        "set_checkboxes",
        "start_playlist",
        "stop_playlist",
        "self_test",
    }


async def test_the_controls_can_be_set(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on")

    await call(hass, "fauxled.set_effect", effect="L-Breathe")
    await call(hass, "fauxled.set_speed", speed=200)
    await call(hass, "fauxled.set_speed", master_speed=0.5)
    await call(hass, "fauxled.set_intensity", intensity=3)
    await call(hass, "fauxled.set_palette", palette="Lava")

    names = ("effect", "speed", "master_speed", "intensity", "palette")
    assert [attribute(hass, name) for name in names] == ["L-Breathe", 200, 0.5, 3, "Lava"]


async def test_both_speeds_can_be_set_at_once(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))

    await call(hass, "fauxled.set_speed", speed=0, master_speed=5)

    assert (attribute(hass, "speed"), attribute(hass, "master_speed")) == (0, 5)


async def test_the_other_colours_the_custom_sliders_and_the_checkboxes_can_be_set(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    names = [f"{kind}{number}" for kind in ("custom", "check") for number in (1, 2, 3)]
    assert [attribute(hass, name) for name in names] == [128, 128, 16, False, False, False]

    await call(hass, "fauxled.set_colors", color1=[1, 2, 3], color3=[7, 8, 9])
    await call(hass, "fauxled.set_colors", color2=[4, 5, 6])
    await call(hass, "fauxled.set_custom_sliders", custom1=255, custom2=0)
    await call(hass, "fauxled.set_custom_sliders", custom3=31)
    await call(hass, "fauxled.set_checkboxes", check1=True, check2=True)
    await call(hass, "fauxled.set_checkboxes", check1=False, check3=True)

    assert attribute(hass, "colors") == [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
    assert [attribute(hass, name) for name in names] == [255, 0, 31, False, True, True]


async def test_the_second_colour_reaches_the_lights(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="L-Blink", rgb_color=(255, 0, 0))

    await call(hass, "fauxled.set_colors", color2=[0, 0, 255])
    await clock.passes(10)

    assert {(255, 0, 0), (0, 0, 255)} <= set(light.colors)


async def test_the_strip_says_which_controls_the_effect_has(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    assert attribute(hass, "controls") == {"color1": "Fx"}  # Solid has nothing else

    for spec in EFFECTS.values():
        await call(hass, "fauxled.set_effect", effect=spec.name)
        shown = attribute(hass, "controls")
        assert shown.keys() == controls(spec.meta).keys() - spec.idle
        # The names are those of the services, and the labels are WLED's.
        assert shown.items() <= controls(spec.meta).items()


@pytest.mark.parametrize(
    ("palette", "name"), [("ocean", "Ocean"), ("* color 1", "* Color 1"), ("0", "Default")]
)
async def test_a_palette_can_be_named_in_any_case_or_by_its_number(
    hass: HomeAssistant, palette: str, name: str
) -> None:
    await add_strip(hass, FakeLight("a"))

    await call(hass, "fauxled.set_palette", palette=palette)

    assert attribute(hass, "palette") == name


async def test_the_next_effect_is_the_one_that_follows_in_the_list(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on", effect=SUITED[0])

    seen = []
    for _ in SUITED:
        seen.append(attribute(hass, "effect"))
        await call(hass, "fauxled.next_effect")

    assert seen == SUITED
    assert attribute(hass, "effect") == SUITED[0]


async def test_the_previous_effect_is_the_one_before_it_in_the_list(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on", effect=SUITED[1])

    seen = []
    for _ in range(3):
        await call(hass, "fauxled.previous_effect")
        seen.append(attribute(hass, "effect"))

    assert seen == [SUITED[0], SUITED[-1], SUITED[-2]]


async def test_quick_steps_through_the_list_all_count(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on", effect=SUITED[0])

    await asyncio.gather(*(call(hass, "fauxled.next_effect") for _ in range(5)))

    assert attribute(hass, "effect") == SUITED[5]


async def test_a_strip_that_is_off_stays_off(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)

    await call(hass, "fauxled.set_effect", effect="l-rainbow")
    await clock.passes(1)

    assert hass.states.get("light.shelf").state == "off"
    assert light.calls == []
    await call(hass, "light.turn_on")
    assert attribute(hass, "effect") == "L-Rainbow"


@pytest.mark.parametrize(
    ("service", "data", "says"),
    [
        ("set_effect", {"effect": "Image"}, "no effect called Image"),
        ("set_palette", {"palette": "Beige"}, "no palette called Beige"),
        ("set_palette", {"palette": "73"}, "no palette called 73"),
        ("set_speed", {}, "Give at least one of these: speed, master_speed"),
        ("set_colors", {}, "Give at least one of these: color1, color2, color3"),
        ("set_custom_sliders", {}, "Give at least one of these: custom1, custom2, custom3"),
        ("set_checkboxes", {}, "Give at least one of these: check1, check2, check3"),
    ],
)
async def test_a_value_that_does_not_exist_is_refused_in_words(
    hass: HomeAssistant, service: str, data: dict[str, Any], says: str
) -> None:
    await add_strip(hass, FakeLight("a"))

    with pytest.raises(ServiceValidationError, match=says):
        await call(hass, f"fauxled.{service}", **data)


@pytest.mark.parametrize(
    ("service", "data"),
    [
        ("set_effect", {}),
        ("set_speed", {"speed": 256}),
        ("set_speed", {"speed": -1}),
        ("set_speed", {"master_speed": 0.05}),
        ("set_speed", {"master_speed": 5.1}),
        ("set_intensity", {"intensity": 256}),
        ("set_intensity", {"intensity": "much"}),
        ("set_intensity", {}),
        ("set_palette", {}),
        ("next_effect", {"by": 2}),
        ("set_colors", {"color2": [1, 2]}),
        ("set_colors", {"color2": [1, 2, 256]}),
        ("set_colors", {"color2": "red"}),
        ("set_colors", {"color4": [1, 2, 3]}),
        ("set_custom_sliders", {"custom1": 256}),
        ("set_custom_sliders", {"custom3": 32}),  # its scale ends at 31, as in WLED
        ("set_checkboxes", {"check1": "perhaps"}),
    ],
)
async def test_a_value_out_of_range_is_refused(
    hass: HomeAssistant, service: str, data: dict[str, Any]
) -> None:
    await add_strip(hass, FakeLight("a"))

    with pytest.raises(vol.Invalid):
        await call(hass, f"fauxled.{service}", **data)


# --- the self-test (H8) ---------------------------------------------------------------------------


def begin_self_test(hass: HomeAssistant, **fields: Any) -> asyncio.Task[Any]:
    """Begin the self-test, which goes on while time passes."""
    data = {"entity_id": "light.shelf", **fields}
    return hass.async_create_task(
        hass.services.async_call("fauxled", "self_test", data, blocking=True, return_response=True)
    )


async def self_test(
    hass: HomeAssistant, clock: FakeTime, seconds: float = SELF_TEST, **fields: Any
) -> dict[str, Any]:
    """Run the self-test and return its report."""
    testing = begin_self_test(hass, **fields)
    await clock.passes(seconds)
    assert testing.done()
    report: dict[str, Any] = (await testing)["light.shelf"]
    return report


async def test_the_self_test_plays_every_effect_and_measures_every_light(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    fast = FakeLight("fast", clock, latency=0.02)
    slow = FakeLight("slow", clock, latency=0.35, modes=("color_temp",))
    entry = await add_strip(hass, fast, slow)

    report = await self_test(hass, clock)

    assert report["passed"] is True
    # One of the lights has no adjustable white, so there is no Tide.
    assert report["effects"] == dict.fromkeys((n for n in NAMES if n != "Tide"), True)
    first, second = report["lights"]
    assert (first["entity_id"], second["entity_id"]) == ("light.fast", "light.slow")
    assert (first["latency_ms"], second["latency_ms"]) == (20, 350)
    assert first["dropped"] < second["dropped"]
    assert first["sent"] > second["sent"] >= len(NAMES)
    assert (first["all_colors_shown"], second["all_colors_shown"]) == (True, False)
    assert entry.runtime_data.report == report


async def test_the_self_test_can_play_some_effects_for_longer(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, latency=0.25)
    await add_strip(hass, light)

    report = await self_test(
        hass, clock, 25, effects=["L-Rainbow", "l-blink", "l-rainbow"], duration={"seconds": 10}
    )

    assert report["effects"] == {"L-Rainbow": True, "L-Blink": True}  # each of them once
    assert report["seconds"] == pytest.approx(20, abs=1)


async def test_the_self_test_accounts_for_every_frame(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("fast", clock), FakeLight("slow", clock, latency=0.45))

    busy = await self_test(hass, clock, 70, effects=["L-Rainbow"], duration=60)
    calm = await self_test(hass, clock, 70, effects=["Solid"], duration=60)

    # What benchmarks are made of: ten frames a second, and how many of them a light has shown.
    for report in (busy, calm):
        assert report["seconds"] == pytest.approx(60, abs=1)
        for light in report["lights"]:
            frames = light["sent"] + light["skipped"] + light["dropped"]
            assert frames / report["seconds"] == pytest.approx(10, abs=0.2)
            assert light["answered"] == light["sent"]
    fast, slow = (light["answered"] / busy["seconds"] for light in busy["lights"])
    assert (fast, slow) == (pytest.approx(10, abs=0.2), pytest.approx(2, abs=0.1))
    assert [light["skipped"] for light in busy["lights"]] == [0, 0]
    assert [light["sent"] for light in calm["lights"]] == [1, 1]


async def test_what_the_strip_did_before_is_not_a_part_of_the_self_test(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock, latency=0.45)
    await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="L-Rainbow")
    await clock.passes(5.1)
    assert light.busy  # with a command of the strip itself

    report = await self_test(hass, clock, 15, effects=["L-Rainbow"], duration=10)

    (counted,) = report["lights"]
    assert counted["answered"] == counted["sent"]


@pytest.mark.parametrize("on", [True, False])
async def test_a_late_report_from_before_is_not_an_answer_in_the_self_test(
    hass: HomeAssistant, clock: FakeTime, on: bool
) -> None:
    light = FakeLight("a", clock, reports_after=0.35)
    await add_strip(hass, light)
    if on:
        await call(hass, "light.turn_on", effect="L-Rainbow")
        await clock.passes(2)

    # When the second one begins, the light has yet to report how the first one ended.
    for _ in range(2):
        testing = begin_self_test(hass, effects=["L-Rainbow"], duration=10)
        while not testing.done():
            await clock.passes(0.1)

        (counted,) = (await testing)["light.shelf"]["lights"]
        assert (counted["latency_ms"], counted["max_latency_ms"]) == (350, 350)
        assert counted["sent"] == pytest.approx(25, abs=1)


async def test_the_self_test_names_the_effects_that_a_light_failed(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    bad = FakeLight("bad", clock)
    await add_strip(hass, FakeLight("good", clock), bad)

    testing = begin_self_test(hass, effects=["L-Rainbow", "L-Breathe", "L-Colorloop"])
    await clock.passes(3)
    bad.error = HomeAssistantError("no route")
    await clock.passes(0.3)
    bad.error = None
    await clock.passes(10)
    report = (await testing)["light.shelf"]

    assert report["effects"] == {"L-Rainbow": True, "L-Breathe": False, "L-Colorloop": True}
    assert [light["failed_effects"] for light in report["lights"]] == [[], ["L-Breathe"]]
    assert [light["passed"] for light in report["lights"]] == [True, False]


@pytest.mark.parametrize(
    "fields", [{"effects": ["Nonsense"]}, {"effects": []}, {"duration": 0.5}, {"duration": "x"}]
)
async def test_the_self_test_refuses_what_makes_no_sense(
    hass: HomeAssistant, clock: FakeTime, fields: dict[str, Any]
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)

    with pytest.raises((ServiceValidationError, vol.Invalid)):
        await call(hass, "fauxled.self_test", **fields)

    await clock.passes(1)
    assert not light.calls


async def test_a_strip_that_was_off_is_off_after_the_self_test(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)

    await self_test(hass, clock)

    assert light.calls[-1].service == "turn_off"
    assert hass.states.get("light.shelf").state == "off"
    assert attribute(hass, "speed") == 128


async def test_the_strip_goes_on_after_the_self_test(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    entry = await add_strip(hass, light)
    await call(hass, "light.turn_on", effect="L-Rainbow", brightness=40)
    await clock.passes(1)
    before = entry.runtime_data.look

    await self_test(hass, clock)

    assert max(call.data.get("brightness", 0) for call in light.calls) <= 40
    assert (attribute(hass, "effect"), attribute(hass, "brightness")) == ("L-Rainbow", 40)
    assert hass.states.get("light.shelf").state == "on"
    after = entry.runtime_data.look
    changed = {name for name in before if before[name] != after[name]}
    assert changed == {"effect_ms", "strip_ms"}
    light.calls.clear()
    await clock.passes(1)
    assert len(light.calls) == 10


async def test_the_self_test_works_at_the_lowest_frame_rate(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await add_strip(hass, FakeLight("fast", clock), FakeLight("slow", clock, latency=0.9))
    await control(hass, "number.shelf_frame_rate", 1)

    report = await self_test(hass, clock, seconds=2 * SELF_TEST)

    assert report["passed"] is True


@pytest.mark.parametrize("trouble", ["fails", "lost"])
async def test_a_light_in_trouble_fails_the_self_test(
    hass: HomeAssistant, clock: FakeTime, trouble: str
) -> None:
    good, bad = lights = [FakeLight("good", clock), FakeLight("bad", clock)]
    await add_strip(hass, *lights)
    if trouble == "fails":
        bad.error = HomeAssistantError("no route")
    else:
        bad.goes(available=False)

    report = await self_test(hass, clock)

    assert report["passed"] is False
    assert not any(report["effects"].values())
    assert [light["passed"] for light in report["lights"]] == [True, False]
    failed = report["lights"][1]
    assert failed["latency_ms"] is None
    if trouble == "fails":
        assert failed["failed"] > 0
        assert failed["last_error"] == "HomeAssistantError: no route"
    else:
        assert failed["reachable"] is False
    assert good.calls


@pytest.mark.parametrize("service", ["turn_on", "turn_off"])
@pytest.mark.parametrize("was_on", [True, False])
async def test_switching_the_strip_ends_the_self_test(
    hass: HomeAssistant, clock: FakeTime, service: str, was_on: bool
) -> None:
    light = FakeLight("a", clock)
    entry = await add_strip(hass, light)
    if was_on:
        await call(hass, "light.turn_on", effect="L-Rainbow")
    testing = hass.async_create_task(call(hass, "fauxled.self_test"))
    await clock.passes(5)

    await call(hass, f"light.{service}")
    await settle()

    with pytest.raises(HomeAssistantError, match="stopped"):
        await testing
    assert entry.runtime_data.report is None
    light.calls.clear()
    await clock.passes(3)
    assert hass.states.get("light.shelf").state == service.removeprefix("turn_")
    assert light.is_on == (service == "turn_on")
    assert (len(light.calls) > 20) == (was_on and service == "turn_on")


async def test_only_one_self_test_runs_at_a_time(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))
    testing = hass.async_create_task(call(hass, "fauxled.self_test"))
    await clock.passes(5)

    with pytest.raises(HomeAssistantError, match="already running"):
        await call(hass, "fauxled.self_test")

    await clock.passes(SELF_TEST)
    assert testing.done()
    await testing


async def test_unloading_ends_the_self_test(hass: HomeAssistant, clock: FakeTime) -> None:
    entry = await add_strip(hass, FakeLight("a", clock))
    testing = asyncio.ensure_future(entry.runtime_data.async_self_test(EFFECTS, 2))
    await clock.passes(5)

    assert await hass.config_entries.async_unload(entry.entry_id)

    with pytest.raises(HomeAssistantError, match="stopped"):
        await testing
