"""The benchmark on real lights: what it installs, how it waits and what it writes down.

Nothing here touches a Home Assistant or another computer. tests/ha/test_bench_on_a_strip.py runs
the whole script against the Home Assistant of the test package.
"""

import io
import json
import re
import stat
import tarfile
from collections.abc import Callable
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request

import bench_lights
import build_bundle
import pytest
from bench_lights import (
    COLUMNS,
    EFFECT,
    END,
    SECONDS,
    START,
    BenchError,
    HomeAssistant,
    NoAnswerError,
    Place,
    bulb_type,
    packed,
    row,
    updated,
    version_of,
)
from old_names import NAMES

import fauxled
from fauxled.effects import EFFECTS
from fauxled.engine import Strip

DOCUMENT = f"# Benchmarks\n\nWhat they mean.\n\n{START}\n\n{END}\n\nAfter.\n"


# --- the table ------------------------------------------------------------------------------------


def cells(
    type_: str = "Bulb A",
    bulbs: int = 5,
    by: str = "hue",
    fps: str = "1.5 fps",
    mode: str = "Readback",
) -> list[str]:
    rest = ["x"] * (len(COLUMNS) - 5)
    return [type_, by, str(bulbs), mode, fps, *rest]


def rows(document: str) -> list[str]:
    """Return the lines of the table below its two header lines."""
    return [line for line in document.splitlines() if line.startswith("|")][2:]


def test_the_table_has_the_columns_that_were_asked_for() -> None:
    document = updated(DOCUMENT, cells())

    header, line = [line for line in document.splitlines() if line.startswith("|")][:2]
    assert header.startswith("| Bulb type | Connected by | Bulbs | Delivery mode | Framerate |")
    assert {"Latency", "Effect", "Duration", "FauxLed", "Date"} <= set(COLUMNS)
    assert line == "|" + "---|" * len(COLUMNS)
    assert document.startswith(f"# Benchmarks\n\nWhat they mean.\n\n{START}\n\n| Bulb type")
    assert document.endswith(f" |\n\n{END}\n\nAfter.\n")


def test_a_second_run_replaces_the_row_of_the_same_lights() -> None:
    once = updated(DOCUMENT, cells(fps="1.5 fps"))
    twice = updated(once, cells(fps="1.7 fps"))

    assert len(rows(once)) == len(rows(twice)) == 1
    assert "1.7 fps" in twice
    assert "1.5 fps" not in twice
    assert updated(twice, cells(fps="1.7 fps")) == twice


def test_other_lights_get_rows_of_their_own_in_a_fixed_order() -> None:
    lots = [cells("bulb b"), cells("Bulb A", 10), cells("Bulb A", 9), cells("Bulb A", 9, "zha")]
    document = backwards = DOCUMENT
    for lot in lots:
        document = updated(document, lot)
    for lot in reversed(lots):
        backwards = updated(backwards, lot)

    assert document == backwards
    keys = [tuple(re.split(r" ?\| ?", line)[1:4]) for line in rows(document)]
    assert keys == [
        ("Bulb A", "hue", "9"),
        ("Bulb A", "hue", "10"),
        ("Bulb A", "zha", "9"),
        ("bulb b", "hue", "5"),
    ]


def test_the_same_lights_have_a_row_for_each_mode() -> None:
    document = updated(DOCUMENT, cells(fps="10.0 fps", mode="Send only"))
    document = updated(document, cells(bulbs=6))
    document = updated(document, cells(fps="1.5 fps"))

    again = updated(document, cells(fps="1.7 fps"))

    assert [tuple(re.split(r" ?\| ?", line)[3:6]) for line in rows(again)] == [
        ("5", "Readback", "1.7 fps"),
        ("5", "Send only", "10.0 fps"),
        ("6", "Readback", "1.5 fps"),
    ]


def test_a_new_row_leaves_the_others_as_they_are() -> None:
    document = updated(updated(DOCUMENT, cells("Bulb A")), cells("Bulb C"))

    changed = updated(document, cells("Bulb B | with a line"))

    first, second, third = rows(changed)
    assert [first, third] == rows(document)
    assert second.startswith(r"| Bulb B \| with a line | hue |")
    assert updated(changed, cells("Bulb B | with a line")) == changed


def test_a_document_without_its_markers_is_refused() -> None:
    with pytest.raises(BenchError, match="marker"):
        updated("# Benchmarks\n", cells())


def test_the_document_says_what_the_script_does() -> None:
    document = bench_lights.DOCUMENT.read_text(encoding="utf-8")

    assert document.count(START) == document.count(END) == 1
    assert f"| {' | '.join(COLUMNS)} |" in document
    assert f"The strip shows {EFFECT} for {SECONDS} seconds" in document
    for mode in bench_lights.MODES.values():
        assert f"**{mode.name}**" in document
    _, _, meanings = document.partition("## The columns")
    explained = re.findall(r"^\| ([^|]+) \|", meanings, re.MULTILINE)
    assert [name for cell in explained for name in cell.split(", ")] == ["Column", *COLUMNS]


@pytest.mark.parametrize(
    ("lights", "expected"),
    [
        ([("IKEA", "GU10")] * 3, "IKEA GU10"),
        (
            [("IKEA", "GU10 345lm"), *[("IKEA", "GU10 575lm")] * 4],
            "IKEA GU10 575lm (4), IKEA GU10 345lm (1)",
        ),
        ([("Philips", "Philips Hue Go")], "Philips Hue Go"),
        ([(None, "GU10")], "GU10"),
        ([("IKEA", None)], None),
        ([("IKEA", "GU10"), (None, None)], None),
    ],
)
def test_the_type_is_what_home_assistant_calls_the_bulbs(
    lights: list[tuple[str | None, str | None]], expected: str | None
) -> None:
    assert bulb_type(lights) == expected


@pytest.mark.parametrize(
    ("mode", "name", "counted"),
    [("readback", "Readback", "answered"), ("send_only", "Send only", "accepted")],
)
def test_the_framerate_is_what_the_bulbs_answered_or_home_assistant_accepted_in_a_second(
    mode: str, name: str, counted: str
) -> None:
    counts = [(90, 10, 0, 500, 550), (60, 0, 0, 540, 700)]
    report = {
        "seconds": 60.0,
        "delivery_mode": mode,
        "lights": [
            {
                # Without an answer, there is no number of answers. With one, it is what counts.
                "accepted": 999,
                "answered": None,
                counted: commands,
                "sent": commands,
                "skipped": skipped + failed,
                "dropped": dropped,
                "latency_ms": ms,
            }
            for commands, skipped, failed, dropped, ms in counts
        ],
    }

    cells = dict(zip(COLUMNS, row("Bulb", "hue", report, "0.0.1+abc", "2026.12.3"), strict=True))

    assert (cells["Bulbs"], cells["Delivery mode"]) == ("2", name)
    assert cells["Framerate"] == "1.2 fps"  # (90 + 60) / 60 s / 2 bulbs = 1.25, rounded to even
    assert cells["Slowest bulb"] == "1.0 fps"
    assert cells["Latency"] == "625 ms"
    assert cells["Tick rate"] == "10.0 fps"
    assert (cells["Effect"], cells["Duration"]) == (EFFECT, f"{SECONDS} s")
    assert (cells["FauxLed"], cells["Home Assistant"]) == ("0.0.1+abc", "2026.12.3")
    assert re.fullmatch(r"\d{4}-\d\d-\d\d", cells["Date"])


def test_every_effect_can_be_asked_for_by_its_old_name(monkeypatch: pytest.MonkeyPatch) -> None:
    old, new = [name for _, name, _ in NAMES], [name for _, _, name in NAMES]
    hass = HomeAssistant("http://nowhere", "")
    attributes = {"effect_list": new, "unsuitable_effects": []}
    monkeypatch.setattr(hass, "states", lambda: {"light.shelf": {"attributes": attributes}})
    strip = bench_lights.Strip("light.shelf", ["light.a"], "number.rate", "select.mode")

    for wanted in (old, new, [name.lower() for name in old], None):
        assert bench_lights._effects(hass, strip, wanted) == new
    with pytest.raises(BenchError, match=r"there is no effect Disco, L-Solid$"):
        bench_lights._effects(hass, strip, ["Disco", "Rainbow", "L-Solid"])


@pytest.mark.parametrize("length", [1, 2, 5, 8, 20])
def test_the_effect_gives_no_bulb_a_rest(length: int) -> None:
    (code,) = [code for code, spec in EFFECTS.items() if spec.name == EFFECT]
    strip = Strip([str(i) for i in range(length)])
    strip.select(code)

    frames = [strip.advance(100) for _ in range(SECONDS * 10)]

    assert all(target.changed for frame in frames for target in frame.targets)


# --- what is installed ----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_bundle.build(tmp_path_factory.mktemp("dist") / "fauxled.zip")


def test_the_version_tells_one_code_from_another(
    bundle: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    again = build_bundle.build(tmp_path / "again.zip")
    changed = tmp_path / "core"
    changed.mkdir()
    (changed / "__init__.py").write_text("# an uncommitted change\n")
    monkeypatch.setattr(build_bundle, "CORE", changed)
    other = build_bundle.build(tmp_path / "other.zip")

    assert re.fullmatch(rf"{re.escape(fauxled.__version__)}\+[0-9a-f]{{7}}", version_of(bundle))
    assert version_of(bundle) == version_of(again)
    assert version_of(bundle) != version_of(other)


def a_config(directory: Path) -> Path:
    """Make a configuration directory with an older FauxLed and another integration in it."""
    old = directory / "custom_components" / "fauxled"
    old.mkdir(parents=True)
    (old / "gone.py").touch()
    (directory / "custom_components" / "other").mkdir()
    (directory / "configuration.yaml").touch()
    return directory


@pytest.fixture
def ssh(tmp_path: Path) -> tuple[str, ...]:
    """Return a command that takes the place of ssh, and runs what it is given here."""
    script = tmp_path / "ssh"
    script.write_text('#!/bin/sh\necho "$1" >> "$0.log"\nshift\nexec sh -c "$*"\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return (str(script), "root@example")


@pytest.mark.parametrize("remote", [False, True])
def test_the_working_tree_takes_the_place_of_what_was_installed(
    bundle: Path, tmp_path: Path, ssh: tuple[str, ...], remote: bool
) -> None:
    config = a_config(tmp_path / "it's a config")

    Place(str(config), ssh if remote else ()).install(packed(bundle, "0.0.1+abc"))

    installed = config / "custom_components" / "fauxled"
    assert not (installed / "gone.py").exists()
    manifest = json.loads((installed / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "0.0.1+abc"
    for name, origin in {
        "light.py": build_bundle.INTEGRATION / "light.py",
        "core/data/effects.json": build_bundle.CORE / "data" / "effects.json",
        "LICENSE": build_bundle.ROOT / "LICENSE",
    }.items():
        assert (installed / name).read_bytes() == origin.read_bytes()
    left = {path.name for path in config.iterdir()}
    assert left == {"custom_components", "configuration.yaml"}
    assert (config / "custom_components" / "other").is_dir()
    assert Path(f"{ssh[0]}.log").exists() == remote


def test_the_first_installation_needs_no_custom_components(bundle: Path, tmp_path: Path) -> None:
    (tmp_path / ".storage").mkdir()

    Place(str(tmp_path)).install(packed(bundle, "0.0.1+abc"))

    assert (tmp_path / "custom_components" / "fauxled" / "core" / "engine.py").exists()


def test_a_link_to_a_checkout_is_replaced_and_the_checkout_kept(
    bundle: Path, tmp_path: Path
) -> None:
    config, checkout = a_config(tmp_path / "config"), tmp_path / "checkout"
    (config / "custom_components" / "fauxled").rename(checkout)
    (config / "custom_components" / "fauxled").symlink_to(checkout)

    Place(str(config)).install(packed(bundle, "0.0.1+abc"))

    assert not (config / "custom_components" / "fauxled").is_symlink()
    assert (checkout / "gone.py").exists()


def test_a_directory_that_is_not_home_assistants_is_left_alone(
    bundle: Path, tmp_path: Path
) -> None:
    with pytest.raises(BenchError, match=r"configuration\.yaml"):
        Place(str(tmp_path)).install(packed(bundle, "0.0.1+abc"))

    assert not list(tmp_path.iterdir())


def test_a_broken_transfer_leaves_what_was_installed(bundle: Path, tmp_path: Path) -> None:
    config = a_config(tmp_path / "config")
    whole = packed(bundle, "0.0.1+abc")

    with pytest.raises(BenchError):
        Place(str(config)).install(whole[: len(whole) // 2])

    assert (config / "custom_components" / "fauxled" / "gone.py").exists()


def test_the_archive_has_ordinary_files_only(bundle: Path) -> None:
    with tarfile.open(fileobj=io.BytesIO(packed(bundle, "0.0.1+abc"))) as archive:
        assert {(entry.isfile(), entry.mode) for entry in archive} == {(True, 0o644)}


# --- the restart ----------------------------------------------------------------------------------


class Restarting(HomeAssistant):
    """A Home Assistant that goes through a list of moments: how old its states are, and its state.

    A moment without either is one in which it does not answer.
    """

    def __init__(self, *moments: tuple[str, str] | None) -> None:
        super().__init__("http://ha.example", "secret")
        self.moments = list(moments)

    def ask(self, path: str, data: Any = None, patience: float = 30) -> Any:
        assert data is None, patience  # waiting changes nothing
        if (moment := self.moments[0]) is None:
            self.moments.pop(0)
            raise NoAnswerError("no answer")
        if path == "states":
            state = {"attributes": {}, "last_updated": f"2026-12-25T{moment[0]}+00:00"}
            newer = {**state, "entity_id": "sun.sun", "last_updated": "2026-12-25T23:59:59+00:00"}
            return [{**state, "entity_id": "zone.home"}, newer]
        self.moments.pop(0)
        return {"state": moment[1]}


@pytest.fixture
def naps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Let time pass at once, and return how long the script has slept."""
    slept: list[float] = []
    monkeypatch.setattr(bench_lights, "sleep", slept.append)
    monkeypatch.setattr(bench_lights, "monotonic", lambda: sum(slept))
    return slept


def test_it_waits_until_home_assistant_has_started_again(naps: list[float]) -> None:
    old, new = "12:00:00", "12:05:00"
    hass = Restarting(
        (old, "RUNNING"),  # it has not stopped yet
        (old, "STOPPING"),
        None,
        None,
        (new, "STARTING"),
        (new, "RUNNING"),
    )

    bench_lights.wait_for_restart(hass, before="2026-12-25T12:04:00.5+00:00")

    assert not hass.moments
    assert len(naps) == 6


class EmptyAtFirst(HomeAssistant):
    """A Home Assistant that answers with no states yet, the way it does just after it started."""

    def __init__(self) -> None:
        super().__init__("http://ha.example", "secret")
        self.asked = 0

    def ask(self, path: str, data: Any = None, patience: float = 30) -> Any:
        assert data is None, patience
        if path != "states":
            return {"state": "RUNNING"}
        self.asked += 1
        if self.asked == 1:
            return []
        return [
            {
                "entity_id": "zone.home",
                "attributes": {},
                "last_updated": "2026-12-25T12:05:00+00:00",
            }
        ]


def test_it_waits_when_home_assistant_has_no_states_yet(naps: list[float]) -> None:
    hass = EmptyAtFirst()

    bench_lights.wait_for_restart(hass, before="2026-12-25T12:04:00+00:00")

    assert hass.asked == 2
    assert len(naps) == 2


def test_it_does_not_wait_forever(naps: list[float]) -> None:
    hass = Restarting(*[None] * 1000)

    with pytest.raises(BenchError, match="no answer"):
        bench_lights.wait_for_restart(hass, before="2026-12-25T12:04:00+00:00")

    assert 180 <= sum(naps) <= 900


# --- the lights afterwards ------------------------------------------------------------------------

# A warm white light, the way Home Assistant describes it.
WARM = {
    "state": "on",
    "brightness": 192,
    "color_mode": "color_temp",
    "color_temp_kelvin": 1801,
    "xy_color": [0.614, 0.373],
}


class OneLight(HomeAssistant):
    """A Home Assistant with a strip of one light, which shows `later` once it was told a scene."""

    def __init__(self, later: dict[str, Any]) -> None:
        super().__init__("http://ha.example", "secret")
        self.light, self.later = WARM, later

    def ask(self, path: str, data: Any = None, patience: float = 30) -> Any:
        assert patience == 30
        if path == "services/scene/apply":
            assert data["entities"]["light.a"] == WARM
            self.light = self.later
        lots = {
            "light.a": self.light,
            "light.shelf": {"state": "off"},
            "number.rate": {"state": "4.0", "max": 10},
            "select.mode": {"state": "readback"},
        }
        return [{"entity_id": name, "attributes": has, **has} for name, has in lots.items()]


@pytest.mark.usefixtures("naps")
@pytest.mark.parametrize(
    ("change", "same"),
    [
        ({}, True),
        # It rounds what it is told.
        ({"brightness": 191, "color_temp_kelvin": 1807, "xy_color": [0.612, 0.374]}, True),
        ({"color_temp_kelvin": 2202, "xy_color": [0.579, 0.388]}, False),
        ({"brightness": 120}, False),
        ({"color_mode": "xy"}, False),
        ({"state": "off", "brightness": None, "color_mode": None, "xy_color": None}, False),
    ],
)
def test_the_lights_are_only_as_they_were_if_they_look_the_same(
    capsys: pytest.CaptureFixture[str], change: dict[str, Any], same: bool
) -> None:
    strip = bench_lights.Strip("light.shelf", ["light.a"], "number.rate", "select.mode")

    with bench_lights.left_as_found(OneLight({**WARM, **change}), strip, {}, "send_only"):
        pass

    printed = capsys.readouterr()
    assert ("The lights are as they were" in printed.out) == same
    assert ("light.a is not as it was: state on, brightness 192" in printed.err) != same


# --- talking to Home Assistant --------------------------------------------------------------------


def answering(answer: bytes | Exception) -> Callable[..., io.BytesIO]:
    """Return a stand-in for `urlopen` that gives this answer to a request with the token in it."""

    def urlopen(request: Request, timeout: float) -> io.BytesIO:
        assert timeout > 0
        assert request.full_url == "http://ha.example/api/config"
        assert request.get_header("Authorization") == "Bearer secret"
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    return urlopen


def refusal(code: int, body: bytes = b"") -> HTTPError:
    return HTTPError("http://ha.example/api/config", code, "Reason", Message(), io.BytesIO(body))


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (refusal(401), "HASS_TOKEN"),
        (refusal(400, b'{"message": "There is no effect Foo."}'), "There is no effect Foo"),
        (refusal(404, b"<html>"), "404"),
        (refusal(502), "502"),
        (URLError(ConnectionRefusedError(111, "Connection refused")), "Connection refused"),
        (TimeoutError("timed out"), "timed out"),
        (b"<html>A router</html>", "not Home Assistant"),
    ],
)
def test_a_problem_is_explained(
    monkeypatch: pytest.MonkeyPatch, answer: bytes | Exception, problem: str
) -> None:
    monkeypatch.setattr(bench_lights, "urlopen", answering(answer))

    with pytest.raises(BenchError, match=problem) as raised:
        HomeAssistant("http://ha.example/", "secret").ask("config")

    assert "secret" not in str(raised.value)


def test_an_answer_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bench_lights, "urlopen", answering(b'{"version": "2026.12.3"}'))

    assert HomeAssistant("http://ha.example", "secret").ask("config") == {"version": "2026.12.3"}


# --- the command ----------------------------------------------------------------------------------


@pytest.fixture
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def urlopen(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("this must not ask Home Assistant anything")

    monkeypatch.setattr(bench_lights, "urlopen", urlopen)


@pytest.mark.usefixtures("_no_network")
def test_the_token_comes_from_the_environment_alone(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("HASS_TOKEN", raising=False)

    assert bench_lights.main(["--config", "/config"]) == 1

    assert "HASS_TOKEN" in capsys.readouterr().err
    with pytest.raises(SystemExit):  # it would end up in the history of the shell
        bench_lights.main(["--token", "secret"])


@pytest.mark.usefixtures("_no_network")
def test_a_reviewer_can_ask_for_the_version(
    capsys: pytest.CaptureFixture[str], bundle: Path
) -> None:
    assert bench_lights.main(["--version"]) == 0

    assert capsys.readouterr().out.strip() == f"FauxLed {version_of(bundle)}"


def test_the_script_names_no_host_of_ours() -> None:
    text = Path(bench_lights.__file__).read_text(encoding="utf-8")

    assert not re.search(r"\d+\.\d+\.\d+\.\d+|living|id_ed25519", text)
