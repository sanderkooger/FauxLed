"""Measure what a strip costs in a real Home Assistant (K5).

    uv run python tools/bench_load.py

Every run starts a Home Assistant of its own with the zip of a release and fake lamps of six kinds,
which take 40 to 60 ms to answer, lets a strip fade from one plain colour to the next all the time,
and prints the processor time of the whole process as a share of one core. The table takes about
five minutes. Other work on the computer makes the numbers worse; on Linux, the last line says so if
there was any. docs/adr/0008 has the results and what follows from them.
"""

import argparse
import asyncio
import json
import logging
import os
import platform
import resource
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from statistics import median
from typing import Any
from zipfile import ZipFile

from ulid_transform import ulid_now

# A light gets frames of Solid only in a fade that is too long for it to do by itself. So this is
# the most that a strip can ask of Home Assistant. The first colour is over before anything is
# measured, and the strip itself changes only now and then.
FADE = 20  # seconds
FADES = [
    {"effect": "Solid", "duration": 1, "color1": [255, 0, 255]},
    {"effect": "Solid", "duration": FADE, "color1": [255, 255, 0]},
    {"effect": "Solid", "duration": FADE, "color1": [0, 255, 255]},
]
RATES = (10, 5, 2, 1)
LAMPS = "light.lamp_"
STAT = Path("/proc/stat")  # where Linux says how much all processors have worked

# What `configuration.yaml` says about the recorder. The lamps are light.lamp_0, light.lamp_1 …
_WITHOUT_LAMPS = f"recorder:\n  exclude:\n    entity_globs: {LAMPS}*\n"
CASES = {
    "off": ("The strip is off, no recorder", ""),
    "bare": ("The same commands without FauxLed", ""),
    "none": ("No recorder", ""),
    "advice": (
        "Recorder without the lights and their commands",
        _WITHOUT_LAMPS + "    event_types: call_service\n",
    ),
    "lights": ("Recorder without the lights", _WITHOUT_LAMPS),
    "all": ("Recorder with everything", "recorder:\n"),
}
TABLE = [("off", 10), ("bare", 10), ("lights", 10)]
TABLE += [(case, rate) for case in ("none", "advice", "all") for rate in RATES]

LAMP = """
import asyncio, random
from homeassistant.components.light import LightEntity
from homeassistant.components.light.const import ColorMode, LightEntityFeature

MODES = ["xy", "xy", "rgb", "rgbw", "hs", "xy", "color_temp", "brightness"]


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    async_add_entities(Lamp(i) for i in range(config["count"]))


class Lamp(LightEntity):
    _attr_should_poll = False
    _attr_supported_features = LightEntityFeature.TRANSITION
    _attr_is_on = False
    _attr_brightness = 255
    _attr_min_color_temp_kelvin = 2200
    _attr_max_color_temp_kelvin = 6500

    def __init__(self, i):
        self._attr_name = f"Lamp {i}"
        self._attr_color_mode = ColorMode(MODES[i % len(MODES)])
        self._attr_supported_color_modes = {self._attr_color_mode}

    async def async_turn_on(self, **data):
        await self._tell(True, data)

    async def async_turn_off(self, **data):
        await self._tell(False, data)

    async def _tell(self, on, data):
        await asyncio.sleep(random.uniform(0.04, 0.06))
        self._attr_is_on = on
        for name, value in data.items():
            if name != "transition":
                setattr(self, f"_attr_{name}", value)
        self.async_write_ha_state()
"""


def main(arguments: Sequence[str] | None = None) -> None:
    """Print the table, or one row of it."""
    import build_bundle  # not above, because it imports the core of this checkout

    parser = argparse.ArgumentParser(description="Measure what a strip costs in Home Assistant.")
    parser.add_argument("--case", choices=CASES, help="only this one (default: the whole table)")
    parser.add_argument("--fps", type=int, default=10, help="for one case (default: 10)")
    parser.add_argument("--lights", type=int, default=8, help="on the strip (default: 8)")
    parser.add_argument("--seconds", type=float, default=20, help="for each run (default: 20)")
    parser.add_argument("--runs", type=int, default=3, help="of each case (default: 3)")
    parser.add_argument("--jobs", type=int, default=4, help="at the same time (default: 4)")
    options = parser.parse_args(arguments)
    table = [(options.case, options.fps)] if options.case else TABLE

    print(f"Python {platform.python_version()}, fades of Solid on {options.lights} lights")
    if ulid_now.__module__.endswith("_py_ulid_impl"):
        # Home Assistant makes an ID for every command with it.
        print("ulid_transform lacks its compiled part here, unlike in a usual installation")
    print(f"{options.runs} x {options.seconds:g} seconds for each case; the median and the range\n")
    print(f"{'':48}{'fps':>4}{'share of a core':>24}{'commands':>10}{'rows stored':>13}{'GB':>7}")
    print(f"{'':48}{'':4}{'':24}{'a second':>10}{'a second':>13}{'a day':>7}")
    with tempfile.TemporaryDirectory(prefix="fauxled-") as directory:
        bundle = Path(directory) / "fauxled.zip"
        build_bundle.build(bundle)

        def run(case: str, fps: int) -> dict[str, float]:
            job = [case, str(fps), str(options.lights), str(options.seconds), str(bundle)]
            command = [sys.executable, __file__, "--child", *job]
            done = subprocess.run(command, check=False, capture_output=True, text=True)
            if done.returncode:
                raise RuntimeError(done.stderr[-2000:])
            result: dict[str, float] = json.loads(done.stdout.splitlines()[-1])
            return result

        others, begin = _work_of_others(), time.monotonic()
        with ThreadPoolExecutor(options.jobs) as pool:
            # The runs of a case are spread over the whole time, so that they do not all suffer from
            # the same thing.
            runs = [(row, pool.submit(run, *row)) for _ in range(options.runs) for row in table]
            for case, fps in table:
                print(_row(case, fps, [job.result() for row, job in runs if row == (case, fps)]))
        busy = (_work_of_others() - others) / (time.monotonic() - begin)
        if busy > 0.5:
            print(f"\nOther programs kept {busy:.1f} cores busy, so these numbers are too high.")


def _work_of_others() -> float:
    """Return for how many seconds the processors have worked for other programs."""
    if not STAT.exists():
        return 0
    user, nice, system, _idle, _waiting, *more = map(int, STAT.read_text().split()[1:9])
    own = sum(os.times()[:4])  # with the runs that have ended
    return (user + nice + system + sum(more)) / os.sysconf("SC_CLK_TCK") - own


def _row(case: str, fps: int, results: list[dict[str, float]]) -> str:
    shares = [result["share"] for result in results]
    usual = {name: median(result[name] for result in results) for name in results[0]}
    share = f"{usual['share']:.2f} % ({min(shares):.2f}-{max(shares):.2f})"
    commands = f"{usual['commands']:.1f}" if usual["commands"] else "-"
    recorded = case in ("advice", "lights", "all")
    rows = f"{usual['rows']:.1f}" if recorded else "-"
    size = f"{usual['gigabytes']:.1f}" if recorded else "-"
    return f"{CASES[case][0]:48}{fps:4}{share:>24}{commands:>10}{rows:>13}{size:>7}"


# --- one run, in a process of its own -------------------------------------------------------------


async def child(case: str, fps: int, lights: int, seconds: float, config: Path) -> dict[str, float]:
    """Start Home Assistant, let the strip run for a while and return what it took."""
    from homeassistant import bootstrap
    from homeassistant.runner import RuntimeConfig

    # What Home Assistant always starts is for its user interface, and not installed here.
    bootstrap.DEFAULT_INTEGRATIONS = bootstrap.CRITICAL_INTEGRATIONS = set()
    hass = await bootstrap.async_setup_hass(
        RuntimeConfig(config_dir=str(config), skip_pip=True, log_no_color=True)
    )
    assert hass is not None
    await hass.async_start()
    lamps = [f"{LAMPS}{i}" for i in range(lights)]
    flow = await hass.config_entries.flow.async_init("fauxled", context={"source": "user"})
    strip = {"name": "Shelf", "fixtures": lamps}
    await hass.config_entries.flow.async_configure(flow["flow_id"], strip)
    runtime = hass.config_entries.async_entries("fauxled")[0].runtime_data

    def sent() -> int:
        return sum(fixture.sent for fixture in runtime.fixtures)

    async def call(domain: str, service: str, **data: Any) -> None:
        await hass.services.async_call(domain, service, data, blocking=True)

    sending: asyncio.Task[None] | None = None
    if case == "bare":
        sending = asyncio.create_task(_bare(hass, lamps, fps))
    elif case != "off":
        entity = "number.shelf_frame_rate"
        await call("number", "set_value", entity_id=entity, value=fps)
        await call("light", "turn_on", entity_id="light.shelf")
        playlist = {"entity_id": "light.shelf", "entries": FADES, "transition": FADE}
        await call("fauxled", "start_playlist", **playlist)
    await asyncio.sleep(2)  # until all lights have joined in

    rows, size = await _stored(hass)
    counted = time.monotonic()
    before, processor, begin = sent(), _processor_time(), time.monotonic()
    await asyncio.sleep(seconds)
    wall = time.monotonic() - begin
    share = 100 * (_processor_time() - processor) / wall
    commands = (sent() - before) / wall
    more_rows, larger = await _stored(hass)
    span = time.monotonic() - counted
    if sending is not None:
        sending.cancel()
    await hass.async_stop()
    return {
        "share": share,
        "commands": commands,
        "rows": (more_rows - rows) / span,
        "gigabytes": (larger - size) / span * 86400 / 1e9,
    }


async def _bare(hass: Any, lamps: list[str], fps: int) -> None:
    """Send the lights as many commands of the same kinds as FauxLed does, without computing."""
    due, frame = time.monotonic(), 0
    while True:
        frame += 1
        for i, lamp in enumerate(lamps):
            data = {"entity_id": lamp, "transition": 1 / fps, "brightness": 100 + (frame + i) % 100}
            if i % 8 < 6:
                data["rgb_color"] = ((frame * 3 + i) % 256, 255 - (frame + i) % 256, 40)
            elif i % 8 == 6:
                data["color_temp_kelvin"] = 2500 + frame * 7 % 3000
            command = hass.services.async_call("light", "turn_on", data, blocking=True)
            hass.async_create_background_task(command, "a command")
        due += 1 / fps
        await asyncio.sleep(max(due - time.monotonic(), 0))


def _processor_time() -> float:
    used = resource.getrusage(resource.RUSAGE_SELF)
    return used.ru_utime + used.ru_stime


async def _stored(hass: Any) -> tuple[int, int]:
    """Return how many states and events are in the database, and how many bytes it takes."""
    if "recorder" not in hass.config.components:
        return 0, 0
    from homeassistant.helpers.recorder import get_instance

    def count() -> tuple[int, int]:
        file = hass.config.path("home-assistant_v2.db")
        with closing(sqlite3.connect(f"file:{file}?mode=ro", uri=True)) as database:

            def number(query: str) -> int:
                value: int = database.execute(query).fetchone()[0]
                return value

            rows = number("SELECT count(*) FROM states") + number("SELECT count(*) FROM events")
            return rows, number("PRAGMA page_count") * number("PRAGMA page_size")

    # Otherwise it writes every five seconds, and what happened before would count as well.
    await get_instance(hass).async_block_till_done()
    result: tuple[int, int] = await hass.async_add_executor_job(count)
    return result


def _prepare(case: str, lights: int, bundle: Path, config: Path) -> None:
    """Write a configuration with the lamps and the zip in it."""
    ZipFile(bundle).extractall(config / "custom_components" / "fauxled")
    lamps = config / "custom_components" / "lamps"
    lamps.mkdir()
    (lamps / "__init__.py").touch()
    (lamps / "light.py").write_text(LAMP)
    manifest = {"domain": "lamps", "name": "Lamps", "version": "1.0", "iot_class": "assumed_state"}
    (lamps / "manifest.json").write_text(json.dumps(manifest))
    platform_ = f"light:\n  - platform: lamps\n    count: {lights}\n"
    (config / "configuration.yaml").write_text(CASES[case][1] + platform_)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        case, fps, lights, seconds, bundle = sys.argv[2:]
        # The core has to come from the zip, and not from this checkout.
        source = str(Path(__file__).parents[1] / "src")
        sys.path[:] = [path for path in sys.path if not path.startswith(source)]
        logging.disable(logging.WARNING)
        with tempfile.TemporaryDirectory(prefix="fauxled-") as directory:
            config = Path(directory)
            _prepare(case, int(lights), Path(bundle), config)
            result = asyncio.run(child(case, int(fps), int(lights), float(seconds), config))
        print(json.dumps(result))
    else:
        main()
