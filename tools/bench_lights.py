"""Try the code of this checkout on your own lights, and measure the frame rate that they reach.

    export HASS_URL=http://homeassistant.local:8123 HASS_TOKEN=…
    uv run python tools/bench_lights.py --ssh root@homeassistant.local

It installs FauxLed as it is in the working tree in your Home Assistant, and RESTARTS that. Then it
plays every effect on your strip, measures the frame rate while the strip shows L-Rainbow, and
writes the result into Benchmarks.md, which says what the numbers mean. Afterwards the lights are as
they were. docs/guide.md has the details.
"""

import argparse
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
import textwrap
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from datetime import date, datetime
from hashlib import sha256
from http.client import HTTPException
from itertools import batched
from math import ceil
from pathlib import Path
from statistics import mean, median
from time import monotonic, sleep, time
from typing import Any, NamedTuple
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

import build_bundle

import fauxled
from fauxled.catalogue import NAMES, find, named

DOCUMENT = Path(__file__).parents[1] / "Benchmarks.md"
START = "<!-- tools/bench_lights.py writes the table from here -->"
END = "<!-- to here -->"
# The first four say what a row is about. There is one row for each combination of them.
COLUMNS = (
    *("Bulb type", "Connected by", "Bulbs", "Delivery mode"),
    *("Framerate", "Slowest bulb", "Latency", "Tick rate", "Effect", "Duration"),
    *("FauxLed", "Home Assistant", "Date"),
)

# The benchmark is the same for everybody, or the rows could not be compared. Rainbow gives every
# bulb another colour in every frame, so none of them ever has a rest.
EFFECT = find("FX_MODE_RAINBOW_CYCLE").name
SECONDS = 60

# How long to wait, in seconds.
RESTART = 600  # a large home on a small computer takes minutes
LIGHTS = 120  # until all lights can be reached

# The states of a light that cannot be reached, and of one that has not said yet what it shows.
GONE, UNKNOWN = "unavailable", "unknown"

# The attributes of a light that say what it shows, and not what it can do.
SHOWN = {"brightness", "color_mode", "color_temp_kelvin", "effect"}
SHOWN |= {f"{space}_color" for space in ("hs", "rgb", "rgbw", "rgbww", "xy")}

INSTALL = """
set -e
cd "$1"
if [ ! -e configuration.yaml ] && [ ! -d .storage ]; then
  echo "$1 has no configuration.yaml, so it is not the configuration of Home Assistant" >&2
  exit 1
fi
rm -rf .fauxled-new .fauxled-old
mkdir -p custom_components .fauxled-new
tar -xzf - -C .fauxled-new
if [ -e custom_components/fauxled ] || [ -L custom_components/fauxled ]; then
  mv custom_components/fauxled .fauxled-old
fi
mv .fauxled-new custom_components/fauxled
rm -rf .fauxled-old
"""

BULBS = """[{% for light in lights %}{{ [
  device_attr(light, 'manufacturer'),
  device_attr(light, 'model'),
  config_entry_attr(config_entry_id(light) or '-', 'domain'),
] | to_json }}{{ '' if loop.last else ',' }}{% endfor %}]"""


class Mode(NamedTuple):
    """A delivery mode of the strip: what it is called, and which commands its framerate counts."""

    name: str
    counted: str  # as a self-test calls them


# In Send only, nobody waits for the lights. So only Home Assistant says that it took a command.
READBACK, SEND_ONLY = "readback", "send_only"
MODES = {READBACK: Mode("Readback", "answered"), SEND_ONLY: Mode("Send only", "accepted")}


class BenchError(Exception):
    """A reason to stop, in words for whoever runs this."""


class NoAnswerError(BenchError):
    """Home Assistant does not answer."""


# --- Home Assistant -------------------------------------------------------------------------------


class HomeAssistant:
    """The REST API of a Home Assistant."""

    def __init__(self, url: str, token: str) -> None:
        """Remember where it is; the token has to be one of an administrator."""
        self._url = url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def ask(self, path: str, data: Mapping[str, Any] | None = None, patience: float = 30) -> Any:
        """Return the answer to a GET request, or to a POST request if there is data."""
        body = None if data is None else json.dumps(data).encode()
        request = Request(f"{self._url}/api/{path}", body, self._headers)
        try:
            with urlopen(request, timeout=patience) as response:
                return json.loads(response.read())
        except HTTPError as err:
            if err.code == 401:
                raise BenchError("Home Assistant does not accept the token in HASS_TOKEN") from err
            raise BenchError(f"Home Assistant refuses {path}: {_reason(err)}") from err
        except (OSError, HTTPException) as err:
            raise NoAnswerError(f"no answer from {self._url}: {err}") from err
        except ValueError as err:
            raise BenchError(f"what answers at {self._url} is not Home Assistant") from err

    def call(self, action: str, **data: Any) -> None:
        """Perform an action, such as light.turn_on, and wait until it is done."""
        self.ask(f"services/{action.replace('.', '/')}", data)

    def render(self, template: str, **variables: Any) -> Any:
        """Return the value of a template that gives JSON."""
        return self.ask("template", {"template": template, "variables": variables})

    def states(self) -> dict[str, dict[str, Any]]:
        """Return all states by their entity ID."""
        return {state["entity_id"]: state for state in self.ask("states")}

    def runs(self) -> str | None:
        """Return the version of FauxLed that is running, or None if it has no working strip."""
        entries = self.ask("config/config_entries/entry?domain=fauxled")
        for entry in entries:
            if entry["state"] == "loaded":
                report = self.ask(f"diagnostics/config_entry/{entry['entry_id']}")
                version: str = report["integration_manifest"]["version"]
                return version
        return None


def _reason(err: HTTPError) -> str:
    """Return what Home Assistant says about a refusal, or else its number."""
    try:
        return str(json.loads(err.read())["message"])
    except (ValueError, KeyError, TypeError):
        return f"{err.code} {err.reason}"


# --- installing the working tree ------------------------------------------------------------------


class Place(NamedTuple):
    """The configuration directory of Home Assistant, on this computer or on another one."""

    config: str
    ssh: tuple[str, ...] = ()  # the command that runs others there

    def run(self, *command: str, stdin: bytes = b"") -> None:
        """Run a command on the computer where Home Assistant is."""
        line = [*self.ssh, shlex.join(command)] if self.ssh else command
        done = subprocess.run(line, input=stdin, capture_output=True, check=False)
        if done.returncode:
            said = (done.stderr or done.stdout).decode(errors="replace").strip()
            raise BenchError(said or f"{shlex.join(line)} ended with {done.returncode}")

    def install(self, archive: bytes) -> None:
        """Put FauxLed in the place of the one that is there; if that fails, the old one stays."""
        self.run("sh", "-c", INSTALL, "sh", self.config, stdin=archive)


def version_of(bundle: Path) -> str:
    """Return the version with a fingerprint of the code, such as 0.0.1+3f2a1b7.

    The same files give the same one, whether they are committed or not.
    """
    code = sha256()
    with ZipFile(bundle) as files:
        for name in files.namelist():
            code.update(repr((name, files.read(name))).encode())
    return f"{fauxled.__version__}+{code.hexdigest()[:7]}"


def packed(bundle: Path, version: str) -> bytes:
    """Return the files of the zip as a tar, which can be unpacked everywhere.

    Its manifest has the version with the fingerprint, so Home Assistant can say what it runs.
    """
    archive = io.BytesIO()
    with ZipFile(bundle) as files, tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for name in files.namelist():
            content = files.read(name)
            if name == "manifest.json":
                content = json.dumps({**json.loads(content), "version": version}, indent=2).encode()
            entry = tarfile.TarInfo(name)
            entry.size, entry.mtime = len(content), int(time())
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()


def install(
    hass: HomeAssistant, place: Place, bundle: Path, restart: str, *, ask: bool
) -> dict[str, dict[str, Any]]:
    """Install the bundle, have Home Assistant load it, and return all states from before that."""
    version = version_of(bundle)
    print(f"This puts FauxLed {version} in the place of the one that is installed in")
    print(f"  {place.config}{f' on {place.ssh[-1]}' if place.ssh else ''}")
    print("and RESTARTS HOME ASSISTANT. Nothing in your home that needs it works until it is back,")
    print("which takes a minute or more.")
    if ask and not _agrees():
        raise BenchError("nothing was changed; use --yes to go on without being asked")

    before = hass.states()
    place.install(packed(bundle, version))
    print("It is installed. Home Assistant restarts now.")
    begin = monotonic()
    if restart:
        place.run("sh", "-c", restart)
    else:
        with suppress(NoAnswerError):  # it can be gone before it has answered
            hass.call("homeassistant.restart")
    wait_for_restart(hass, max(state["last_updated"] for state in before.values()))
    print(f"Home Assistant is back after {monotonic() - begin:.0f} seconds.")

    if (runs := hass.runs()) == version:
        return before
    if runs is not None:
        raise BenchError(f"Home Assistant runs FauxLed {runs}; does it read {place.config}?")
    if not hass.ask("config/config_entries/entry?domain=fauxled"):
        raise BenchError(
            "FauxLed is installed, but has no strip yet. Add one in Settings → Devices & services, "
            "and run this again; Home Assistant will not have to restart then."
        )
    raise BenchError(
        "FauxLed does not start with this code. The log of Home Assistant says why. Mend it and "
        "run this again, or install a release."
    )


def _agrees() -> bool:
    try:
        return input("Go on? [y/N] ").strip().casefold() in ("y", "yes")
    except EOFError:
        return False


def wait_for_restart(hass: HomeAssistant, before: str) -> None:
    """Wait until every state is newer than the given time, so Home Assistant started after it."""
    end = monotonic() + RESTART
    problem: object = "it still has the states from before"
    while monotonic() < end:
        sleep(2)
        try:
            states = hass.states()
            if not states:  # it answers before its states are back
                problem = "it has no states yet"
                continue
            oldest = min(state["last_updated"] for state in states.values())
            started = datetime.fromisoformat(oldest) > datetime.fromisoformat(before)
            if hass.ask("config")["state"] == "RUNNING" and started:
                return
        except BenchError as err:
            problem = err
    raise BenchError(f"Home Assistant did not restart within {RESTART // 60} minutes: {problem}")


# --- the strip ------------------------------------------------------------------------------------


class Strip(NamedTuple):
    """The entities that belong to a strip."""

    light: str
    fixtures: list[str]
    frame_rate: str
    delivery_mode: str


def find_strip(hass: HomeAssistant, wanted: str | None) -> Strip:
    """Return the strip that the user means, once all its lights can be reached."""
    entities = hass.render("{{ integration_entities('fauxled') | list | to_json }}")
    strips = sorted(entity for entity in entities if entity.startswith("light."))
    if wanted not in strips and (wanted or len(strips) != 1):
        there = ", ".join(strips) or "none"
        raise BenchError(f"choose a strip of FauxLed with --strip; there is: {there}")
    light = wanted or strips[0]

    own = hass.render("{{ device_entities(device_id(light)) | list | to_json }}", light=light)
    end = monotonic() + LIGHTS
    while True:
        states = hass.states()
        known = {entity: states[entity]["attributes"] for entity in own if entity in states}
        fixtures = [name for has in known.values() for name in has.get("lights", ())]
        rates = [name for name, has in known.items() if has.get("unit_of_measurement") == "fps"]
        modes = [name for name, has in known.items() if has.get("options") == [*MODES]]
        shown = {name: states[name]["state"] if name in states else GONE for name in fixtures}
        ready = fixtures and rates and modes and not {GONE, UNKNOWN} & {*shown.values()}
        if ready or monotonic() > end:
            break
        sleep(2)
    needed = {"Highest latency": fixtures, "Frame rate": rates, "Delivery mode": modes}
    if missing := [f"'{name}'" for name, found in needed.items() if not found]:
        raise BenchError(f"{light} has no {' and no '.join(missing)}; is that entity disabled?")
    # Some lights say nothing until they get a command. They can be measured all the same.
    if lost := [name for name, state in shown.items() if state == GONE]:
        raise BenchError(f"{', '.join(lost)} cannot be reached")
    return Strip(light, fixtures, rates[0], modes[0])


@contextmanager
def left_as_found(
    hass: HomeAssistant, strip: Strip, found: Mapping[str, dict[str, Any]], mode: str
) -> Iterator[None]:
    """Give the strip its highest frame rate and this mode, and afterwards bring everything back.

    If there was a restart, `found` has the states from before it: a light may show something else
    since, or Home Assistant may not know what it shows.
    """
    known = {name: state for name, state in found.items() if state["state"] not in (GONE, UNKNOWN)}
    now = hass.states()
    before = {**now, **known}
    on: bool = before[strip.light]["state"] == "on"
    native = now[strip.frame_rate]["state"] == GONE
    if native:
        # A native effect has no use for the rate and the mode. Nobody can change them, or see what
        # they are, while it is on.
        hass.call("light.turn_off", entity_id=strip.light)
        now = hass.states()
    rate, usual = now[strip.frame_rate], now[strip.delivery_mode]["state"]
    try:
        hass.call("number.set_value", entity_id=strip.frame_rate, value=rate["attributes"]["max"])
        hass.call("select.select_option", entity_id=strip.delivery_mode, option=mode)
        yield
    finally:
        looks = {name: _look(before[name]) for name in strip.fixtures}
        try:
            hass.call("number.set_value", entity_id=strip.frame_rate, value=float(rate["state"]))
            # A self-test that is still running keeps its mode. Switching the strip ends it.
            turn = "on" if on and not native else "off"
            hass.call(f"light.turn_{turn}", entity_id=strip.light)
            hass.call("select.select_option", entity_id=strip.delivery_mode, option=usual)
            if native:
                hass.call("light.turn_on", entity_id=strip.light)
            wrong = []
            if not on:
                hass.call("scene.apply", entities=looks)
                wrong = _changed(hass, looks)
        except BenchError as err:
            print(f"\nThe lights could not be brought back: {err}", file=sys.stderr)
            wrong = [*looks]
        for name in wrong:
            look = ", ".join(f"{what} {value}" for what, value in looks[name].items() if value)
            print(f"{name} is not as it was: {look}", file=sys.stderr)
        if not wrong:
            print("\nThe lights are as they were.")


def _look(state: Mapping[str, Any]) -> dict[str, Any]:
    """Return a state as a scene has it, without what a light never shows."""
    shown = {name: value for name, value in state["attributes"].items() if name in SHOWN}
    return {"state": state["state"], **shown}


def _changed(hass: HomeAssistant, looks: Mapping[str, dict[str, Any]]) -> list[str]:
    """Return the lights that do not show what they should; they get a moment to report it."""
    for _ in range(5):
        sleep(2)
        states = hass.states()
        wrong = [name for name, look in looks.items() if not _alike(_look(states[name]), look)]
        if not wrong:
            break
    return wrong


def _alike(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
    """Compare two looks, but not exactly: a light rounds what it is told."""
    if any(one.get(key) != other.get(key) for key in ("state", "color_mode")):
        return False
    brightness = abs((one.get("brightness") or 0) - (other.get("brightness") or 0))
    # Home Assistant gives the xy of white light too, so this also compares colour temperatures.
    xy = zip(one.get("xy_color") or (), other.get("xy_color") or (), strict=False)
    return brightness <= 3 and all(abs(a - b) <= 0.01 for a, b in xy)


# --- the test and the benchmark -------------------------------------------------------------------


def play(
    hass: HomeAssistant, strip: Strip, effects: Sequence[str], seconds: float
) -> dict[str, Any]:
    """Have the strip play effects, and return what its self-test says about the lights."""
    path = "services/fauxled/self_test?return_response"
    data = {"entity_id": strip.light, "effects": effects, "duration": seconds}
    # A light may take ten seconds for the last command of an effect.
    answer = hass.ask(path, data, patience=len(effects) * (seconds + 10) + 30)
    report: dict[str, Any] = answer["service_response"][strip.light]
    return report


def self_test(hass: HomeAssistant, strip: Strip, effects: Sequence[str], seconds: float) -> None:
    """Say of each effect whether the lights coped with it, and stop if one did not."""
    minutes = ceil(len(effects) * (seconds + 0.5) / 60)
    print(f"\nSelf-test of {strip.light}: {len(effects)} x {seconds:g} s, about {minutes} min.")
    print("Some effects flash. Leave the lights alone until this is over.")
    failed: Counter[str] = Counter()
    bad: list[str] = []
    size = max(int(20 / seconds), 1)  # so that there is some news every 20 seconds
    for some in batched(effects, size, strict=False):
        report = play(hass, strip, some, seconds)
        nothing = f"no command was {MODES[report['delivery_mode']].counted}"
        passed = [name for name, good in report["effects"].items() if good]
        if passed:
            print(textwrap.fill(f"  passed: {', '.join(passed)}", 100, subsequent_indent=" " * 10))
        bad += [name for name, good in report["effects"].items() if not good]
        for light in report["lights"]:
            failed[light["entity_id"]] += len(light["failed_effects"])
            why = nothing if light["reachable"] else "it cannot be reached"
            for name in light["failed_effects"]:
                reason = light["last_error"] if light["failed"] else why
                print(f"  FAILED: {name} on {light['entity_id']} ({reason})")
    for name in strip.fixtures:
        verdict = f"FAILED {failed[name]} effects" if failed[name] else "passed every effect"
        print(f"  {name} {verdict}")
    if bad:
        raise BenchError(f"{len(bad)} of {len(effects)} effects FAILED: {', '.join(bad)}")


def benchmark(hass: HomeAssistant, strip: Strip) -> dict[str, Any]:
    """Measure how many frames the lights can show, and say what was counted.

    In Send only, that is how many Home Assistant accepts for them, whatever the lights then show.
    """
    states = hass.states()
    mode = states[strip.delivery_mode]["state"]
    deaf = [name for name in strip.fixtures if states[name]["attributes"].get("assumed_state")]
    if deaf and mode == READBACK:
        raise BenchError(
            f"Home Assistant never hears back from {', '.join(deaf)}, so nobody knows how many "
            "frames arrive, and there is nothing to measure"
        )
    print(f"\nBenchmark in the mode {MODES[mode].name}: {EFFECT} for {SECONDS} seconds.")
    if mode == SEND_ONLY:
        print("This counts the commands that Home Assistant accepts. The latency is how long that")
        print("takes. Nobody checks what the lights do with them.")
    report = play(hass, strip, [EFFECT], SECONDS)
    for light, rate in zip(report["lights"], framerates(report), strict=True):
        names = ("sent", MODES[mode].counted, "skipped", "dropped", "failed")
        counts = ", ".join(f"{light[name]} {name}" for name in names)
        print(f"  {light['entity_id']}: {rate:.2f} fps in {report['seconds']} s")
        print(f"    {counts}; latency {light['latency_ms']} ms, up to {light['max_latency_ms']} ms")
    if not report["passed"]:
        raise BenchError(f"a light did not cope with {EFFECT}, so there is nothing to write down")
    return report


def framerates(report: Mapping[str, Any]) -> list[float]:
    """Return the framerate of each light; Benchmarks.md says what that is in which mode."""
    counted = MODES[report["delivery_mode"]].counted
    return [light[counted] / report["seconds"] for light in report["lights"]]


# --- Benchmarks.md --------------------------------------------------------------------------------


def bulb_type(bulbs: Sequence[tuple[str | None, str | None]]) -> str | None:
    """Return a name for bulbs of which maker and model are given, or None if one has no model."""
    names: Counter[str] = Counter()
    for maker, model in bulbs:
        if not model:
            return None
        known = not maker or model.casefold().startswith(maker.casefold())
        names[model if known else f"{maker} {model}"] += 1
    if len(names) == 1:
        return next(iter(names))
    most_first = sorted(names.items(), key=lambda item: (-item[1], item[0]))
    return ", ".join(f"{name} ({count})" for name, count in most_first)


def row(type_: str, by: str, report: Mapping[str, Any], version: str, home: str) -> list[str]:
    """Return the cells for a benchmark; Benchmarks.md defines them."""
    lights, seconds, rates = report["lights"], report["seconds"], framerates(report)
    drawn = [light["sent"] + light["skipped"] + light["dropped"] for light in lights]
    return [
        type_,
        by,
        str(len(lights)),
        MODES[report["delivery_mode"]].name,
        f"{mean(rates):.1f} fps",
        f"{min(rates):.1f} fps",
        f"{median(light['latency_ms'] for light in lights):.0f} ms",
        f"{max(drawn) / seconds:.1f} fps",
        EFFECT,
        f"{SECONDS} s",
        version,
        home,
        date.today().isoformat(),
    ]


def updated(document: str, new: Sequence[str]) -> str:
    """Return the document with this row in its table, in the place of one about the same thing."""
    before, start, rest = document.partition(START)
    table, end, after = rest.partition(END)
    if not start or not end:
        raise BenchError(f"a marker is missing in Benchmarks.md: {START} or {END}")
    lines = [line for line in table.splitlines() if line.startswith("|")][2:]
    rows = [[cell.strip() for cell in re.split(r"(?<!\\)\|", line)[1:-1]] for line in lines]
    cells = [cell.replace("|", r"\|") for cell in new]
    rows = [cells, *(old for old in rows if old[:4] != cells[:4])]
    rows.sort(key=lambda row: (row[0].casefold(), row[1], int(row[2]), row[3]))
    lines = [f"| {' | '.join(cells)} |" for cells in (COLUMNS, *rows)]
    lines.insert(1, "|" + "---|" * len(COLUMNS))
    return f"{before}{START}\n\n{'\n'.join(lines)}\n\n{END}{after}"


# --- the command ----------------------------------------------------------------------------------


def main(arguments: Sequence[str] | None = None) -> int:
    """Do all of it for the command line, and return 1 if something went wrong."""
    options = _options(arguments)
    try:
        _run(options)
    except (BenchError, build_bundle.BundleError) as err:
        print(f"\nerror: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Nothing was written down.", file=sys.stderr)
        return 130
    return 0


def _options(arguments: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Try this checkout on your own lights, and measure their frame rate.",
        epilog="HASS_TOKEN has to hold a long-lived access token of an administrator.",
    )
    url = os.environ.get("HASS_URL") or "http://homeassistant.local:8123"
    add = parser.add_argument
    add("--url", default=url, help="of Home Assistant (default: HASS_URL, now %(default)s)")
    add("--strip", metavar="LIGHT", help="its entity ID, if there are several strips")
    add("--version", action="store_true", help="show the version, as in Benchmarks.md, and stop")

    add = parser.add_argument_group("where to install the working tree").add_argument
    add("--config", metavar="DIR", help="the configuration directory of Home Assistant")
    add(
        "--ssh", metavar="USER@HOST", help="where that is, if not here; then /config is the default"
    )
    add(
        "--key", metavar="FILE", help="the private key for --ssh, if ssh does not find it by itself"
    )
    restart = (
        "what restarts Home Assistant there, such as 'ha core restart' (default: its own action)"
    )
    add("--restart", metavar="COMMAND", default="", help=restart)
    add("--yes", action="store_true", help="do not ask before the restart")

    add = parser.add_argument_group("what to test").add_argument
    add("--effects", metavar="NAME", nargs="+", help="only these (default: all)")
    add("--seconds", type=float, default=2, help="for each effect, at least 1 (default: 2)")
    add("--bulb-type", metavar="NAME", help="for the table (default: what Home Assistant says)")
    counts = (
        "what the strip waits for, and the framerate counts: readback for commands that the lights "
        "answer, send_only for those that Home Assistant accepts (default: %(default)s)"
    )
    add("--delivery-mode", choices=[*MODES], default=READBACK, help=counts)
    return parser.parse_args(arguments)


def _run(options: argparse.Namespace) -> None:
    with tempfile.TemporaryDirectory(prefix="fauxled-") as directory:
        bundle = build_bundle.build(Path(directory) / "fauxled.zip")
        version = version_of(bundle)
        if options.version:
            print(f"FauxLed {version}")
            return
        if not (token := os.environ.get("HASS_TOKEN")):
            raise BenchError(
                "HASS_TOKEN is not set. Make a long-lived access token in Home Assistant, on the "
                "page of an administrator under Security, and put it there."
            )
        hass = HomeAssistant(options.url, token)
        found: dict[str, dict[str, Any]] = {}
        if hass.runs() == version:
            print(f"Home Assistant already runs this code, FauxLed {version}.")
        else:
            found = install(hass, _place(options), bundle, options.restart, ask=not options.yes)

    strip = find_strip(hass, options.strip)
    bulbs = hass.render(BULBS, lights=strip.fixtures)
    type_ = options.bulb_type or bulb_type([(maker, model) for maker, model, _ in bulbs])
    if type_ is None:
        raise BenchError("Home Assistant does not know the model of every light; use --bulb-type")
    by = ", ".join(sorted({integration or "unknown" for *_, integration in bulbs}))
    effects = _effects(hass, strip, options.effects)

    with left_as_found(hass, strip, found, options.delivery_mode):
        self_test(hass, strip, effects, options.seconds)
        report = benchmark(hass, strip)
    cells = row(type_, by, report, version, hass.ask("config")["version"])
    DOCUMENT.write_text(updated(DOCUMENT.read_text(encoding="utf-8"), cells), encoding="utf-8")
    print(f"\nWritten into {DOCUMENT.name}:")
    for name, cell in zip(COLUMNS, cells, strict=True):
        print(f"  {name}: {cell}")


def _place(options: argparse.Namespace) -> Place:
    if options.ssh:
        key = ("-i", options.key) if options.key else ()
        return Place(options.config or "/config", ("ssh", *key, options.ssh))
    if options.config:
        return Place(str(Path(options.config).expanduser()))
    raise BenchError("say where Home Assistant has its configuration, with --config or --ssh")


def _effects(hass: HomeAssistant, strip: Strip, wanted: Sequence[str] | None) -> list[str]:
    """Return the names of the effects to test, written the way the strip does."""
    attributes = hass.states()[strip.light]["attributes"]
    unsuitable: list[str] = attributes.get("unsuitable_effects", [])
    if wanted is None:
        if unsuitable:
            print(f"Without {', '.join(unsuitable)}, which {strip.light} does not have lights for.")
        return [name for name in attributes["effect_list"] if name not in unsuitable]
    if missing := [name for name in wanted if name.casefold() not in NAMES]:
        raise BenchError(f"there is no effect {', '.join(missing)}")
    return [named(name).name for name in wanted]


if __name__ == "__main__":
    sys.exit(main())
