"""What Home Assistant tells about the health of a strip (H6, T3)."""

import json
from datetime import timedelta
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from fakes import SELF_TEST, FakeLight, FakeTime, add_strip, call, settle
from harness import async_fire_time_changed, get_diagnostics_for_config_entry

FRAMES = {"frames_sent", "frames_skipped", "frames_dropped", "tick_rate", "highest_latency"}
SENSORS = {*FRAMES, "fades_on_time"}


async def values(hass: HomeAssistant) -> dict[str, str]:
    """Return the sensors after their next update."""
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await settle()
    return {name: hass.states.get(f"sensor.shelf_{name}").state for name in FRAMES}


async def test_the_sensors_are_diagnostic_and_belong_to_the_strip(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"))

    registry = er.async_get(hass)
    strip = registry.async_get("light.shelf")
    assert strip is not None
    entities = er.async_entries_for_config_entry(registry, "shelf")
    sensors = {e.entity_id: e for e in entities if e.domain == "sensor"}
    assert set(sensors) == {f"sensor.shelf_{name}" for name in SENSORS}
    assert {sensor.entity_category for sensor in sensors.values()} == {"diagnostic"}
    assert {sensor.device_id for sensor in sensors.values()} == {strip.device_id}


async def test_the_sensors_count_frames_and_measure_the_pace(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight("a", clock), FakeLight("b", clock, latency=0.25)]
    await add_strip(hass, *lights)
    idle = await values(hass)
    assert idle == {
        "frames_sent": "0",
        "frames_skipped": "0",
        "frames_dropped": "0",
        "tick_rate": "0",
        "highest_latency": "unknown",
    }

    await call(hass, "light.turn_on", effect="L-Rainbow")
    await clock.passes(10)

    busy = await values(hass)
    assert int(busy["frames_sent"]) == sum(len(light.calls) for light in lights)
    assert int(busy["frames_dropped"]) > 50
    assert float(busy["tick_rate"]) == pytest.approx(10)
    assert int(busy["highest_latency"]) == 250
    latencies = hass.states.get("sensor.shelf_highest_latency").attributes["lights"]
    assert latencies == {"light.a": 0, "light.b": 250}

    switching_off = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(1)
    await switching_off
    assert float((await values(hass))["tick_rate"]) == 0


async def test_the_diagnostics_explain_what_the_strip_does(
    hass: HomeAssistant, hass_client: Any, clock: FakeTime
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    lights = [
        FakeLight("anna_s_bed", clock, latency=0.05),
        FakeLight("b", clock, modes=("color_temp",), error=HomeAssistantError("10.0.0.7 is down")),
    ]
    entry = await add_strip(hass, *lights, calibration={"light.b": {"brightness": 30}})
    await call(hass, "light.turn_on", effect="L-Rainbow", brightness=200)
    await clock.passes(5.09)  # when no command is under way, because Home Assistant waits for those

    report = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert (report["on"], report["brightness"]) == (True, 200)
    assert report["strip"]["effect"] == "FX_MODE_RAINBOW_CYCLE"
    assert (report["frame_rate"], report["tick_rate"]) == (10, pytest.approx(10))
    assert report["self_test"] is None
    first, second = report["lights"]
    assert first["capabilities"]["mode"] == "rgb"
    assert (first["latency_ms"], first["last_error"], first["reachable"]) == (50, None, True)
    assert first["sent"] == len(lights[0].calls)
    assert second["calibration"] == {"brightness": 30, "transition": True}
    assert (second["failed"], second["last_error"]) == (len(lights[1].calls), "HomeAssistantError")


async def test_the_diagnostics_can_be_shown_to_strangers(
    hass: HomeAssistant, hass_client: Any, clock: FakeTime
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    lights = [FakeLight("anna_s_bed", clock, error=HomeAssistantError("10.0.0.7 is down"))]
    entry = await add_strip(hass, *lights)
    testing = hass.async_create_task(call(hass, "fauxled.self_test"))
    await clock.passes(SELF_TEST)
    assert testing.done()
    await testing

    report = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert report["self_test"]["passed"] is False
    for private in ("anna", "Shelf", "10.0.0.7"):
        assert private not in json.dumps(report)
