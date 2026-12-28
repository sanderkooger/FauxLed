"""The ``fauxled`` command: the lists, and pictures that show exactly what the engine renders."""

import errno
import json
import os
import subprocess
import sys
from dataclasses import replace
from importlib.metadata import entry_points
from io import StringIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageSequence

from fauxled.catalogue import CATALOGUE
from fauxled.cli import main
from fauxled.engine import Strip
from fauxled.native import Motion

type Pixels = list[tuple[int, int, int]]

NAMES = [spec.name for spec in CATALOGUE.values()]


def film(strip: Strip, count: int, step_ms: float) -> list[Pixels]:
    return [[*strip.advance(step_ms if i else 0).colors] for i in range(count)]


def runner(length: int = 5, **options: int) -> Strip:
    strip = Strip([str(i) for i in range(length)], **options)
    strip.select("FAUXLED_RUNNER_WAVE")
    return strip


def flat(frames: list[Pixels]) -> Pixels:
    return [color for frame in frames for color in frame]


def preview(out: Path, *options: str, effect: str = "Runner Wave") -> Path:
    assert main(["preview", "--effect", effect, "--out", str(out), *options]) == 0
    return out


def pixels(image: Image.Image) -> Pixels:
    rgb = image.convert("RGB")
    return [
        (color[0], color[1], color[2])
        for y in range(rgb.height)
        for x in range(rgb.width)
        if isinstance(color := rgb.getpixel((x, y)), tuple)
    ]


# --- list -----------------------------------------------------------------------------------------


def test_the_command_is_installed() -> None:
    (command,) = entry_points(group="console_scripts", name="fauxled")

    assert command.load() is main


def test_the_list_has_every_effect_with_its_controls_and_every_palette(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["list"]) == 0
    _, effects, title, palettes = capsys.readouterr().out.split("\n\n")

    lines = effects.splitlines()
    assert [line[2:22].strip() for line in lines] == NAMES
    assert lines[0].split() == ["Solid", "color1"]
    wave = ["Runner", "Wave", "palette,", "seconds_per_spot,", "direction,", "intensity"]
    assert lines[-1].split() == wave
    assert title == "Palettes"
    assert len(palettes.splitlines()) == 74
    assert any(line.split() == ["11", "Rainbow"] for line in palettes.splitlines())


def test_list_as_json_has_all_details(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)

    assert listed.keys() == {"effects", "palettes"}
    assert [effect["code"] for effect in listed["effects"]] == [*CATALOGUE]
    assert [effect["name"] for effect in listed["effects"]] == NAMES
    solid, *_, last = listed["effects"]
    assert solid == {
        "code": "FX_MODE_STATIC",
        "name": "Solid",
        "controls": {"color1": "Fx"},
        "directions": [],
    }
    assert last["controls"] == {
        "palette": "The colors of the wave",
        "seconds_per_spot": "How long a color takes to the next lamp",
        "direction": "Where the wave runs",
        "intensity": "How sharply the colors change",
    }
    assert last["directions"][0] == "forward"
    assert len(last["directions"]) == 5
    assert len(listed["palettes"]) == 74
    assert listed["palettes"][11] == {"id": 11, "name": "Rainbow"}


def test_the_reader_of_a_list_may_stop_early() -> None:
    reader, writer = os.pipe()
    os.close(reader)
    code = "from fauxled.cli import main; main(['list'])"
    done = subprocess.run(
        [sys.executable, "-c", code], stdout=writer, stderr=subprocess.PIPE, check=True
    )
    os.close(writer)

    assert done.stderr == b""


def test_a_list_that_cannot_be_written_is_an_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Full(StringIO):
        def flush(self) -> None:
            raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(sys, "stdout", Full())

    with pytest.raises(SystemExit) as stopped:
        main(["list"])
    assert stopped.value.code == 2
    assert "No space left" in capsys.readouterr().err


# --- preview --------------------------------------------------------------------------------------


def test_a_png_has_a_column_for_each_fixture_and_a_row_for_each_frame(tmp_path: Path) -> None:
    out = preview(tmp_path / "a.png", "--fixtures", "5", "--seconds", "3", "--scale", "1")

    with Image.open(out) as image:
        assert image.size == (5, 30)
        assert pixels(image) == flat(film(runner(), 30, 100))


def test_a_png_can_be_enlarged(tmp_path: Path) -> None:
    with Image.open(preview(tmp_path / "a.png", "--seconds", "1", "--scale", "8")) as image:
        assert image.size == (5 * 8, 10 * 2)
        small = image.resize((5, 10), Image.Resampling.NEAREST)
        assert pixels(small) == flat(film(runner(), 10, 100))


def test_a_gif_plays_the_frames_in_real_time(tmp_path: Path) -> None:
    out = preview(tmp_path / "a.gif", "--seconds", "2", "--fps", "15", "--scale", "1")

    with Image.open(out) as image:
        assert image.size == (5, 1)
        assert image.info["loop"] == 0  # for ever
        shown = [(pixels(f), f.info["duration"]) for f in ImageSequence.Iterator(image)]
    assert [colors for colors, _ in shown] == film(runner(), 30, 1000 / 15)
    assert sum(duration for _, duration in shown) == 2000
    assert {duration for _, duration in shown} == {60, 70}  # GIF counts in steps of 10 ms


def test_a_gif_of_a_still_effect_lasts_as_long(tmp_path: Path) -> None:
    with Image.open(preview(tmp_path / "a.gif", "--seconds", "2", effect="Solid")) as image:
        assert sum(f.info["duration"] for f in ImageSequence.Iterator(image)) == 2000


def test_the_options_reach_the_engine(tmp_path: Path) -> None:
    strip = runner(3, seed=7)
    strip.settings = replace(strip.settings, palette=1)  # "* Random Cycle"
    strip.master_speed = 2.5

    options = "--fixtures 3 --seconds 1 --fps 20 --seed 7 --palette 1 --speed 2.5 --scale 1"
    with Image.open(preview(tmp_path / "a.png", *options.split())) as image:
        assert pixels(image) == flat(film(strip, 20, 50))


def test_a_preview_has_all_controls_of_the_native_effects(tmp_path: Path) -> None:
    strip = Strip([str(i) for i in range(5)])
    strip.select("FAUXLED_AURORA_2")
    strip.motion = Motion(0.5, "backward", softness=60, depth=95, width=3)

    options = "--seconds 3 --scale 1 --seconds-per-spot 0.5 --direction backward"
    options += " --softness 60 --depth 95 --width 3"
    out = preview(tmp_path / "a.png", *options.split(), effect="aurora 2 (native)")
    with Image.open(out) as image:
        assert pixels(image) == flat(film(strip, 30, 100))


@pytest.mark.parametrize("suffix", [".png", ".gif"])
def test_only_the_seed_changes_a_picture(tmp_path: Path, suffix: str) -> None:
    one, same, other = (
        preview(tmp_path / f"{i}{suffix}", "--seed", seed, "--palette", "1").read_bytes()
        for i, seed in enumerate("112")
    )

    assert one == same != other


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ("--effect Runer --out a.png", "there is no effect 'Runer'; did you mean \"Runner Wave\"?"),
        ("--effect aurora --out a.png", 'did you mean "Aurora (native)"'),
        ("--effect L-Rainbow --out a.png", "there is no effect 'L-Rainbow'\n"),  # not any more
        ("--effect Candle --out a.jpg", ".png or .gif"),
        ("--effect Candle --out nowhere/a.png", "nowhere"),
        ("--effect Candle --out a.png --fixtures 0", "from 1 to 256"),
        ("--effect Candle --out a.png --fps 51", "from 1 to 50"),
        ("--effect Candle --out a.png --palette 74", "from 0 to 73"),
        ("--effect Candle --out a.png --speed 9", "from 0.1 to 5"),
        ("--effect Candle --out a.png --seconds-per-spot 0", "from 0.1 to 60"),
        ("--effect Candle --out a.png --direction up", "back_and_forth"),
        ("--effect Candle --out a.png --seconds nan", "from 0.1 to 600"),
    ],
)
def test_a_mistake_is_explained(
    options: str,
    message: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit) as stopped:
        main(["preview", *options.split()])
    assert stopped.value.code == 2
    assert message in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_only_the_pictures_need_pillow(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(sys.modules, "PIL", None)

    assert main(["list"]) == 0
    with pytest.raises(SystemExit) as stopped:
        main(["gallery", "--out", "a.png"])
    assert stopped.value.code == 2
    assert "Pillow" in capsys.readouterr().err


# --- gallery --------------------------------------------------------------------------------------


def test_the_gallery_shows_every_effect(tmp_path: Path) -> None:
    out = tmp_path / "gallery.png"
    assert main(["gallery", "--out", str(out)]) == 0

    with Image.open(out) as image:  # it is too large to look at every pixel of it in Python
        shown = {color for _, color in image.getcolors(image.width * image.height) or ()}
    for code in CATALOGUE:
        strip = Strip([str(i) for i in range(8)])
        strip.select(code)
        assert set(flat(film(strip, 200, 100))) <= shown, code


def test_the_gallery_has_the_order_of_the_list(tmp_path: Path) -> None:
    out, gap, title, scale, rows = tmp_path / "gallery.png", 14, 20, 12, 20
    assert main(["gallery", "--seconds", "2", "--out", str(out)]) == 0

    with Image.open(out) as image:
        across = (image.width - gap) // len(CATALOGUE)
        for place, code in enumerate(CATALOGUE):
            strip = Strip([str(i) for i in range(8)])
            strip.select(code)
            left, top = gap + place * across, gap + title
            shown = [
                [image.getpixel((left + x * scale, top + y * scale // 4)) for x in range(8)]
                for y in range(rows)
            ]
            assert shown == film(strip, rows, 100), code


def test_the_titles_in_the_gallery_are_the_names_that_people_see(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    titles = []
    monkeypatch.setattr(
        ImageDraw.ImageDraw, "text", lambda _, _at, title, *_font: titles.append(title)
    )

    assert main(["gallery", "--seconds", "0.1", "--out", str(tmp_path / "gallery.png")]) == 0

    assert titles == NAMES


def test_no_title_in_the_gallery_runs_into_the_next_one(tmp_path: Path) -> None:
    out, gap = tmp_path / "gallery.png", 14
    assert main(["gallery", "--seconds", "0.1", "--out", str(out)]) == 0

    with Image.open(out) as image:
        across = (image.width - gap) // len(CATALOGUE)
        between = [
            image.getpixel((gap + column * across - x, y))
            for column in range(len(CATALOGUE) + 1)
            for x in range(1, gap)
            for y in range(image.height)
        ]
    assert set(between) == {(32, 32, 32)}


def test_the_gallery_is_a_png(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["gallery", "--out", "gallery.gif"])
    assert ".png" in capsys.readouterr().err
