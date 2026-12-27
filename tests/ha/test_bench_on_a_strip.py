"""The benchmark on real lights, run as it is against the Home Assistant of the test package.

The script talks to the real REST API, from a thread of its own. Only the lights, their time and the
restart are fake.
"""

import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import bench_lights
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration
from homeassistant.setup import async_setup_component

from custom_components.fauxled.const import EFFECT_NAMES
from fakes import FakeLight, FakeTime, add_strip, call, control
from harness import MockConfigEntry

RATE, MODE = "number.shelf_frame_rate", "select.shelf_delivery_mode"
READBACK, SEND_ONLY = "readback", "send_only"

type Run = Callable[..., Awaitable[int]]


@pytest.fixture
async def run(
    hass: HomeAssistant,
    clock: FakeTime,
    hass_client: Any,
    hass_access_token: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Run:
    """Return what runs the script, for a checkout whose code Home Assistant already runs."""
    for integration in ("api", "config", "diagnostics", "homeassistant", "scene"):
        assert await async_setup_component(hass, integration, {})
    monkeypatch.setenv("HASS_URL", str((await hass_client()).make_url("/")))
    monkeypatch.setenv("HASS_TOKEN", hass_access_token)
    document = tmp_path / "Benchmarks.md"
    document.write_text(f"{bench_lights.START}\n{bench_lights.END}\n", encoding="utf-8")
    monkeypatch.setattr(bench_lights, "DOCUMENT", document)
    monkeypatch.setattr(bench_lights, "sleep", lambda _seconds: None)
    installed = (await async_get_integration(hass, "fauxled")).manifest["version"]
    monkeypatch.setattr(bench_lights, "version_of", lambda _bundle: installed)

    async def run(*arguments: str) -> int:
        running = hass.async_add_executor_job(bench_lights.main, arguments)
        while not running.done():
            await clock.passes(0.5)
            await asyncio.sleep(0.001)  # the script and the web server need real time
        return await running

    return run


async def add_bulbs(hass: HomeAssistant, *lights: FakeLight, **options: Any) -> MockConfigEntry:
    """Set up a strip of lights that Home Assistant knows the make of, and switch these on."""
    strip = await add_strip(hass, *lights, **options)
    bridge = MockConfigEntry(domain="hue")
    bridge.add_to_hass(hass)
    for light in lights:
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=bridge.entry_id,
            identifiers={("hue", light.name_)},
            manufacturer="Signify",
            model="LCA001",
        )
        er.async_get(hass).async_update_entity(
            light.entity_id, config_entry_id=bridge.entry_id, device_id=device.id
        )
    return strip


async def switch_on(hass: HomeAssistant, clock: FakeTime, light: FakeLight, **look: Any) -> None:
    data = {"entity_id": light.entity_id, **look}
    switching = hass.async_create_task(
        hass.services.async_call("light", "turn_on", data, blocking=True)
    )
    await clock.passes(1)
    await switching


def looks(hass: HomeAssistant, *lights: FakeLight) -> list[tuple[Any, ...]]:
    """Return what the lights show, as Home Assistant sees it."""
    states = [hass.states.get(light.entity_id) for light in lights]
    names = ("brightness", "color_mode", "rgb_color", "color_temp_kelvin")
    return [(state.state, *map(state.attributes.get, names)) for state in states]


def table() -> list[dict[str, str]]:
    """Return the rows of the table that the script has written."""
    lines = bench_lights.DOCUMENT.read_text(encoding="utf-8").splitlines()
    cells = [line.strip("| ").split(" | ") for line in lines if line.startswith("| ")]
    return [dict(zip(cells[0], row, strict=True)) for row in cells[1:]]


async def test_a_run_measures_the_lights_and_leaves_them_as_they_were(
    hass: HomeAssistant, clock: FakeTime, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    fast = FakeLight("fast", clock, latency=0.05, modes=("color_temp", "rgb"))
    slow = FakeLight("slow", clock, latency=0.45)
    dark = FakeLight("dark", clock, latency=0.45)
    lights = (fast, slow, dark)
    await add_bulbs(hass, *lights)
    await switch_on(hass, clock, fast, brightness=192, color_temp_kelvin=2202)
    await switch_on(hass, clock, slow, brightness=90, rgb_color=[1, 2, 3])
    await control(hass, RATE, 4)
    before = looks(hass, *lights)

    assert await run("--seconds", "1") == 0

    (row,) = table()
    assert (row["Bulb type"], row["Connected by"], row["Bulbs"]) == ("Signify LCA001", "hue", "3")
    # Sixty frames a second are asked for; each light answers as fast as it can: one in 50 ms,
    # the others in 450 ms.
    framerate = float(row["Framerate"].removesuffix(" fps"))
    assert framerate == pytest.approx((20 + 20 / 9 + 20 / 9) / 3, abs=0.2)
    assert float(row["Slowest bulb"].removesuffix(" fps")) == pytest.approx(20 / 9, abs=0.15)
    assert (row["Latency"], row["Effect"], row["Duration"]) == ("450 ms", "L-Rainbow", "60 s")
    assert float(row["Tick rate"].removesuffix(" fps")) == pytest.approx(60, abs=0.5)
    assert row["Delivery mode"] == "Readback"
    assert row["Home Assistant"] == hass.config.as_dict()["version"]

    assert looks(hass, *lights) == before
    assert hass.states.get("light.shelf").state == "off"
    assert hass.states.get(RATE).state == "4"
    printed = capsys.readouterr().out
    listed = re.sub(r"\s+", " ", " ".join(re.findall(r"passed: (.*(?:\n {10}.*)*)", printed)))
    # Two of the lights have no adjustable white, so the effect that needs it is left out.
    assert "Without Tide, which light.shelf does not have lights for." in printed
    suited = [name for name in EFFECT_NAMES if name != "Tide"]
    assert re.sub(r", | ", "", listed) == re.sub(r", | ", "", "".join(suited))
    assert "The lights are as they were" in printed


async def test_a_strip_that_is_on_goes_on(
    hass: HomeAssistant, clock: FakeTime, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    light = FakeLight("a", clock, latency=0.05)
    await add_bulbs(hass, light)
    await call(hass, "light.turn_on", effect="L-Colorloop", brightness=77)

    # A name in any case, and one from before the prefix.
    assert await run("--effects", "l-blink", "Fire 2012", "--seconds", "5") == 0

    assert "passed: L-Blink, L-Fire 2012\n" in capsys.readouterr().out
    strip = hass.states.get("light.shelf")
    assert (strip.state, strip.attributes["effect"]) == ("on", "L-Colorloop")
    assert strip.attributes["brightness"] == 77
    await clock.passes(1)
    light.calls.clear()
    await clock.passes(1)
    assert len(light.calls) == 10


async def test_a_strip_with_a_native_effect_is_measured_and_goes_on_too(
    hass: HomeAssistant, clock: FakeTime, run: Run
) -> None:
    entry = await add_bulbs(hass, FakeLight("a", clock, latency=0.05))
    await control(hass, RATE, 4)
    await control(hass, MODE, SEND_ONLY)
    await call(hass, "light.turn_on", effect="Runner", brightness=77)
    await clock.passes(2)
    # Nobody can change these two now, and an action for them would do nothing and not say so.
    assert [hass.states.get(name).state for name in (RATE, MODE)] == ["unavailable"] * 2

    assert await run("--effects", "L-Blink") == 0

    (row,) = table()
    assert float(row["Tick rate"].removesuffix(" fps")) == pytest.approx(60, abs=0.5)
    assert (row["Delivery mode"], row["Latency"]) == ("Readback", "50 ms")
    strip = hass.states.get("light.shelf")
    assert (strip.state, strip.attributes["effect"]) == ("on", "Runner")
    assert strip.attributes["brightness"] == 77
    runtime = entry.runtime_data
    assert (runtime.frame_rate, runtime.delivery_mode) == (4, SEND_ONLY)


async def test_both_delivery_modes_can_be_compared(
    hass: HomeAssistant, clock: FakeTime, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    # Home Assistant hands its commands over, and hears from it almost half a second later.
    light = FakeLight("a", clock, reports_after=0.45)
    await add_bulbs(hass, light)
    await control(hass, MODE, SEND_ONLY)
    printed = {}
    for mode in (SEND_ONLY, READBACK):
        assert await run("--effects", "L-Blink", "--delivery-mode", mode) == 0
        printed[mode] = capsys.readouterr().out
        assert hass.states.get(MODE).state == SEND_ONLY  # as it was

    readback, send_only = table()
    assert (readback["Delivery mode"], send_only["Delivery mode"]) == ("Readback", "Send only")
    assert float(readback["Framerate"].removesuffix(" fps")) == pytest.approx(2.1, abs=0.15)
    assert float(send_only["Framerate"].removesuffix(" fps")) == pytest.approx(60, abs=0.5)
    assert (readback["Latency"], send_only["Latency"]) == ("450 ms", "0 ms")
    # Nobody waited for the light, so nothing says that it has answered.
    assert re.search(r"\d+ sent, \d+ answered,", printed[READBACK])
    assert re.search(r"\d+ sent, \d+ accepted,", printed[SEND_ONLY])
    assert "answer" not in printed[SEND_ONLY]
    assert "Nobody checks what the lights do" in printed[SEND_ONLY]
    assert "Nobody checks" not in printed[READBACK]


async def test_readback_is_measured_unless_something_else_is_asked_for(
    hass: HomeAssistant, clock: FakeTime, run: Run
) -> None:
    await add_bulbs(hass, FakeLight("a", clock, reports_after=0.45), delivery_mode=SEND_ONLY)

    assert await run("--effects", "L-Blink") == 0

    (row,) = table()
    assert (row["Delivery mode"], row["Latency"]) == ("Readback", "450 ms")
    assert hass.states.get(MODE).state == SEND_ONLY


@pytest.mark.parametrize("effect", ["L-Colorloop", "Runner", None])
async def test_the_mode_is_as_it_was_after_an_error_too(
    hass: HomeAssistant,
    clock: FakeTime,
    run: Run,
    monkeypatch: pytest.MonkeyPatch,
    effect: str | None,
) -> None:
    entry = await add_bulbs(hass, FakeLight("a", clock))
    if effect is not None:
        await call(hass, "light.turn_on", effect=effect)
    modes, tests = [], []

    def interrupted(*_arguments: Any) -> None:
        # The connection breaks off, and the self-test goes on in Home Assistant.
        modes.append(hass.states.get(MODE).state)
        test = call(hass, "fauxled.self_test", effects=["L-Blink"])
        tests.append(asyncio.run_coroutine_threadsafe(test, hass.loop))
        raise bench_lights.NoAnswerError("no answer")

    monkeypatch.setattr(bench_lights, "play", interrupted)

    assert await run("--effects", "L-Blink", "--delivery-mode", SEND_ONLY) == 1

    (test,) = tests
    assert "stopped before it was finished" in str(test.exception(timeout=0))
    assert modes == [SEND_ONLY]
    assert entry.runtime_data.delivery_mode == READBACK
    strip = hass.states.get("light.shelf")
    assert (strip.state, strip.attributes["effect"]) == ("on" if effect else "off", effect)
    assert table() == []


async def test_an_effect_that_fails_ends_the_run(
    hass: HomeAssistant, clock: FakeTime, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    good, bad = lights = [FakeLight("good", clock), FakeLight("bad", clock)]
    await add_bulbs(hass, *lights)
    await switch_on(hass, clock, good, brightness=192, rgb_color=[9, 8, 7])
    before = looks(hass, good)
    bad.error = HomeAssistantError("no route")

    assert await run("--effects", "L-Blink", "L-Rainbow") == 1

    printed = capsys.readouterr()
    assert "FAILED: L-Blink on light.bad (HomeAssistantError: no route)" in printed.out
    assert "light.good passed every effect" in printed.out
    assert "light.bad FAILED 2 effects" in printed.out
    assert "error: 2 of 2 effects FAILED: L-Blink, L-Rainbow" in printed.err
    assert "Benchmark" not in printed.out
    assert table() == []
    assert looks(hass, good) == before


async def test_the_reason_is_the_one_of_this_failure(
    hass: HomeAssistant, clock: FakeTime, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    light = FakeLight("a", clock)
    entry = await add_bulbs(hass, light)
    (fixture,) = entry.runtime_data.fixtures
    fixture.last_error = "HomeAssistantError: long ago"
    light.reports_after = 100  # it takes a command at once, and then nothing is heard of it

    assert await run("--effects", "L-Blink") == 1

    printed = capsys.readouterr().out
    assert "FAILED: L-Blink on light.a (no command was answered)" in printed
    assert "long ago" not in printed


async def test_lights_that_cannot_be_brought_back_are_described(
    hass: HomeAssistant,
    clock: FakeTime,
    run: Run,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    light = FakeLight("a", clock)
    await add_bulbs(hass, light)
    await switch_on(hass, clock, light, brightness=192, rgb_color=[9, 8, 7])
    ask = bench_lights.HomeAssistant.ask

    def breaks_down(self: Any, path: str, *args: Any, **kwargs: Any) -> Any:
        if "scene" in path:
            raise bench_lights.NoAnswerError("no answer")
        return ask(self, path, *args, **kwargs)

    monkeypatch.setattr(bench_lights.HomeAssistant, "ask", breaks_down)
    light.error = HomeAssistantError("no route")

    assert await run("--effects", "L-Blink") == 1

    printed = capsys.readouterr().err
    assert "1 of 1 effects FAILED: L-Blink" in printed  # what went wrong first is still told
    assert "light.a is not as it was: state on" in printed
    assert "brightness 192" in printed


async def test_nothing_is_written_down_that_nobody_could_measure(
    hass: HomeAssistant, clock: FakeTime, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    light = FakeLight("a", clock)
    light._attr_assumed_state = True
    await add_bulbs(hass, light)

    assert await run("--effects", "L-Blink") == 1

    printed = capsys.readouterr()
    assert "never hears back from light.a" in printed.err
    assert "Benchmark" not in printed.out  # it would be a wasted minute
    assert table() == []

    # What Home Assistant accepts can be counted all the same.
    assert await run("--effects", "L-Blink", "--delivery-mode", SEND_ONLY) == 0
    assert [row["Delivery mode"] for row in table()] == ["Send only"]


async def test_bulbs_without_a_model_need_a_name(
    hass: HomeAssistant, clock: FakeTime, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)

    assert await run("--effects", "L-Blink") == 1
    assert "--bulb-type" in capsys.readouterr().err
    assert not light.calls

    assert await run("--effects", "L-Blink", "--bulb-type", "Lamps from the attic") == 0
    (row,) = table()
    assert (row["Bulb type"], row["Connected by"]) == ("Lamps from the attic", "unknown")


async def test_a_mistake_is_found_before_the_lights_are_told_anything(
    hass: HomeAssistant, clock: FakeTime, run: Run, capsys: pytest.CaptureFixture[str]
) -> None:
    light = FakeLight("a", clock)
    await add_bulbs(hass, light)

    assert await run("--effects", "L-Blink", "Nonsense") == 1
    assert "there is no effect Nonsense" in capsys.readouterr().err
    assert await run("--strip", "light.a") == 1
    assert "there is: light.shelf" in capsys.readouterr().err
    assert not light.calls


async def test_a_light_that_cannot_be_reached_is_named(
    hass: HomeAssistant,
    clock: FakeTime,
    run: Run,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lost = FakeLight("lost", clock)
    await add_bulbs(hass, FakeLight("a", clock), lost)
    lost.goes(available=False)
    monkeypatch.setattr(bench_lights, "LIGHTS", 0)

    assert await run() == 1

    assert "light.lost cannot be reached" in capsys.readouterr().err


@pytest.mark.parametrize("entity_id", ["sensor.shelf_highest_latency", RATE, MODE])
async def test_an_entity_that_it_needs_and_does_not_find_is_named(
    hass: HomeAssistant,
    clock: FakeTime,
    run: Run,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    entity_id: str,
) -> None:
    strip = await add_bulbs(hass, FakeLight("a", clock))
    name = hass.states.get(entity_id).attributes["friendly_name"].removeprefix("Shelf ")
    er.async_get(hass).async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.USER)
    assert await hass.config_entries.async_reload(strip.entry_id)
    monkeypatch.setattr(bench_lights, "LIGHTS", 0)

    assert await run() == 1

    printed = capsys.readouterr().err
    assert f"'{name}'" in printed
    assert "disabled" in printed


@pytest.mark.parametrize("loads_it", [True, False])
async def test_other_code_is_installed_first(
    hass: HomeAssistant,
    clock: FakeTime,
    run: Run,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    loads_it: bool,
) -> None:
    await add_bulbs(hass, FakeLight("a", clock))
    config = tmp_path / "config"
    config.mkdir()
    (config / "configuration.yaml").touch()
    installed = config / "custom_components" / "fauxled" / "manifest.json"
    loaded = (await async_get_integration(hass, "fauxled")).manifest
    monkeypatch.setitem(loaded, "version", loaded["version"])  # and put it back afterwards
    monkeypatch.setattr(bench_lights, "version_of", lambda _bundle: "0.0.1+1234567")

    def restarted(_hass: Any, before: str) -> None:
        assert before.startswith("20")
        assert (config / "restarting").exists()
        if loads_it:
            loaded["version"] = json.loads(installed.read_text(encoding="utf-8"))["version"]

    monkeypatch.setattr(bench_lights, "wait_for_restart", restarted)
    monkeypatch.setattr("builtins.input", lambda _question: "")
    arguments = ("--config", str(config), "--restart", f"touch '{config}/restarting'")

    assert await run(*arguments) == 1
    assert "RESTARTS HOME ASSISTANT" in capsys.readouterr().out
    assert not installed.exists()

    assert await run(*arguments, "--yes", "--effects", "L-Blink") == (0 if loads_it else 1)
    if loads_it:
        assert [row["FauxLed"] for row in table()] == ["0.0.1+1234567"]
        assert await run("--effects", "L-Blink") == 0  # now it is there, so nothing has to restart
        assert "already runs this code" in capsys.readouterr().out
    else:
        assert "does it read" in capsys.readouterr().err


async def test_the_lights_are_as_they_were_before_the_restart(
    hass: HomeAssistant, clock: FakeTime, run: Run, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    light = FakeLight("a", clock, modes=("color_temp", "rgb"))
    await add_bulbs(hass, light)
    await switch_on(hass, clock, light, brightness=192, color_temp_kelvin=2202)
    before = looks(hass, light)
    (tmp_path / "configuration.yaml").touch()
    loaded = (await async_get_integration(hass, "fauxled")).manifest
    monkeypatch.setitem(loaded, "version", loaded["version"])  # and put it back afterwards
    monkeypatch.setattr(bench_lights, "version_of", lambda _bundle: "0.0.1+1234567")

    def restarted(home: bench_lights.HomeAssistant, _before: str) -> None:
        loaded["version"] = "0.0.1+1234567"
        home.call("light.turn_on", entity_id="light.a", brightness=20, color_temp_kelvin=5000)

    monkeypatch.setattr(bench_lights, "wait_for_restart", restarted)

    assert (
        await run("--config", str(tmp_path), "--restart", "true", "--yes", "--effects", "L-Blink")
        == 0
    )

    assert looks(hass, light) == before


async def test_a_light_of_unknown_state_can_be_measured(
    hass: HomeAssistant, clock: FakeTime, run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    light = FakeLight("a", clock)
    light._attr_is_on = None  # nothing was heard of it since the restart
    await add_bulbs(hass, light)
    assert hass.states.get("light.a").state == "unknown"
    monkeypatch.setattr(bench_lights, "LIGHTS", 0)

    assert await run("--effects", "L-Blink") == 0

    assert len(table()) == 1


async def test_home_assistant_accepts_the_version(hass: HomeAssistant) -> None:
    integration = await async_get_integration(hass, "fauxled")
    integration.manifest["version"], before = "0.0.1+0f882e2", integration.manifest["version"]
    integration.__dict__.pop("version", None)  # it is worked out once

    assert integration.version is not None
    assert integration.version == "0.0.1+0f882e2"

    integration.manifest["version"] = before
    integration.__dict__.pop("version", None)
