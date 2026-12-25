"""The services of FauxLed, and its self-test."""

import asyncio
from typing import Any

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from fakes import SELF_TEST, FakeLight, FakeTime, add_strip, call, settle
from fauxled.effects import EFFECTS

NAMES = sorted(spec.meta.name for spec in EFFECTS.values())


def attribute(hass: HomeAssistant, name: str) -> Any:
    return hass.states.get("light.shelf").attributes.get(name)


# --- changing what the strip shows (H3) -----------------------------------------------------------


async def test_every_service_is_offered(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    assert set(hass.services.async_services()["fauxled"]) == {
        "set_effect",
        "next_effect",
        "set_speed",
        "set_intensity",
        "set_palette",
        "self_test",
    }


async def test_the_controls_can_be_set(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on")

    await call(hass, "fauxled.set_effect", effect="Breathe")
    await call(hass, "fauxled.set_speed", speed=200)
    await call(hass, "fauxled.set_speed", master_speed=0.5)
    await call(hass, "fauxled.set_intensity", intensity=3)
    await call(hass, "fauxled.set_palette", palette="Lava")

    names = ("effect", "speed", "master_speed", "intensity", "palette")
    assert [attribute(hass, name) for name in names] == ["Breathe", 200, 0.5, 3, "Lava"]


async def test_both_speeds_can_be_set_at_once(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))

    await call(hass, "fauxled.set_speed", speed=0, master_speed=5)

    assert (attribute(hass, "speed"), attribute(hass, "master_speed")) == (0, 5)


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
    await call(hass, "light.turn_on", effect=NAMES[0])

    seen = []
    for _ in NAMES:
        seen.append(attribute(hass, "effect"))
        await call(hass, "fauxled.next_effect")

    assert seen == NAMES
    assert attribute(hass, "effect") == NAMES[0]


async def test_a_strip_that_is_off_stays_off(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)

    await call(hass, "fauxled.set_effect", effect="rainbow")
    await clock.passes(1)

    assert hass.states.get("light.shelf").state == "off"
    assert light.calls == []
    await call(hass, "light.turn_on")
    assert attribute(hass, "effect") == "Rainbow"


@pytest.mark.parametrize(
    ("service", "data", "says"),
    [
        ("set_effect", {"effect": "Fire 2012"}, "no effect called Fire 2012"),
        ("set_palette", {"palette": "Beige"}, "no palette called Beige"),
        ("set_palette", {"palette": "73"}, "no palette called 73"),
        ("set_speed", {}, "Give an effect speed, a master speed or both"),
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
    ],
)
async def test_a_value_out_of_range_is_refused(
    hass: HomeAssistant, service: str, data: dict[str, Any]
) -> None:
    await add_strip(hass, FakeLight("a"))

    with pytest.raises(vol.Invalid):
        await call(hass, f"fauxled.{service}", **data)


# --- the self-test (H8) ---------------------------------------------------------------------------


async def self_test(hass: HomeAssistant, clock: FakeTime) -> dict[str, Any]:
    """Run the self-test and return its report."""
    testing = hass.async_create_task(
        hass.services.async_call(
            "fauxled",
            "self_test",
            {"entity_id": "light.shelf"},
            blocking=True,
            return_response=True,
        )
    )
    await clock.passes(SELF_TEST)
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
    assert report["effects"] == dict.fromkeys(NAMES, True)
    first, second = report["lights"]
    assert (first["entity_id"], second["entity_id"]) == ("light.fast", "light.slow")
    assert (first["latency_ms"], second["latency_ms"]) == (20, 350)
    assert first["dropped"] < second["dropped"]
    assert first["sent"] > second["sent"] >= len(NAMES)
    assert (first["all_colors_shown"], second["all_colors_shown"]) == (True, False)
    assert entry.runtime_data.report == report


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
    await call(hass, "light.turn_on", effect="Rainbow", brightness=40)
    await clock.passes(1)
    before = entry.runtime_data.look

    await self_test(hass, clock)

    assert max(call.data.get("brightness", 0) for call in light.calls) <= 40
    assert (attribute(hass, "effect"), attribute(hass, "brightness")) == ("Rainbow", 40)
    assert hass.states.get("light.shelf").state == "on"
    after = entry.runtime_data.look
    changed = {name for name in before if before[name] != after[name]}
    assert changed == {"effect_ms", "strip_ms"}
    light.calls.clear()
    await clock.passes(1)
    assert len(light.calls) == 10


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
        await call(hass, "light.turn_on", effect="Rainbow")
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
    testing = asyncio.ensure_future(entry.runtime_data.async_self_test())
    await clock.passes(5)

    assert await hass.config_entries.async_unload(entry.entry_id)

    with pytest.raises(HomeAssistantError, match="stopped"):
        await testing
