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
from old_names import NAMES
from PIL import Image, ImageDraw, ImageSequence

from fauxled.cli import main
from fauxled.effects import EFFECTS
from fauxled.engine import Strip
from fauxled.manifest import load_effects
from fauxled.native import Motion
from fauxled.natives import NATIVES

type Pixels = list[tuple[int, int, int]]


def film(strip: Strip, count: int, step_ms: float) -> list[Pixels]:
    return [[*strip.advance(step_ms if i else 0).colors] for i in range(count)]


def rainbow(length: int = 5) -> Strip:
    strip = Strip([str(i) for i in range(length)])
    strip.select("FX_MODE_RAINBOW_CYCLE")
    return strip


def flat(frames: list[Pixels]) -> Pixels:
    return [color for frame in frames for color in frame]


def preview(out: Path, *options: str, effect: str = "L-Rainbow") -> Path:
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


def test_list_shows_the_strip_effects_and_marks_the_ones_that_work(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["list"]) == 0
    lines = capsys.readouterr().out.splitlines()

    assert f"{len(EFFECTS)} of WLED's 165" in lines[0]
    assert f"{len(EFFECTS)} implemented, {136 - len(EFFECTS)} planned, 0 partial" in lines[1]
    assert "83 out of scope" in lines[1]
    assert sum(line.startswith("* ") for line in lines) == len(EFFECTS)
    assert sum(line.startswith("- ") for line in lines) == 28 + 1  # sound and a copy
    assert any(line.startswith("* L-Blink ") and "Duty cycle" in line for line in lines)
    assert any(line.startswith("  L-Image ") for line in lines)
    assert any(line.startswith("* L-Flow Stripe ") for line in lines)
    assert any(line.startswith("- L-Gravimeter ") for line in lines)
    assert any(line.split() == ["11", "Rainbow"] for line in lines)


def test_the_list_has_solid_then_the_native_effects_and_then_wleds(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["list"]) == 0
    _, solid, natives, wleds, _, _ = capsys.readouterr().out.split("\n\n")

    assert solid.split() == ["*", "Solid", "Fx"]
    title, *lines = natives.splitlines()
    assert title == "Native effects, made of fades instead of frames"
    names = [spec.name for spec in NATIVES.values()]
    assert [line[2:26].strip() for line in lines] == names
    assert "seconds_per_spot, direction, softness" in lines[names.index("Curtain")]
    title, *lines = wleds.splitlines()
    assert title == "WLED's effects, made of frames. Their names without L- work too"
    names = [line[2:26].rstrip() for line in lines]
    assert names == sorted(names)
    assert len(names) == 164
    assert all(name.startswith("L-") for name in names)


def test_list_as_json_has_the_whole_manifest(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)

    assert (len(listed["effects"]), len(listed["palettes"])) == (219, 73)
    assert {e["code"] for e in listed["effects"] if e["implemented"]} == set(EFFECTS)
    # Programs get WLED's own order, as in the manifest.
    assert [e["code"] for e in listed["effects"]] == [entry.code for entry in load_effects()]
    assert listed["palettes"][11] == {"id": 11, "name": "Rainbow"}
    volcano = next(e for e in listed["effects"] if e["name"] == "PS Volcano")
    assert (volcano["status"], volcano["reason"]) == ("out_of_scope", "2d")
    assert next(e for e in listed["effects"] if e["name"] == "Fireworks") == {
        "code": "FX_MODE_FIREWORKS",
        "name": "Fireworks",  # what WLED calls it
        "shown": "L-Fireworks",
        "dimension": 1,
        "implemented": True,
        "status": "implemented",
        "reason": None,
        "controls": {
            "intensity": "Frequency",
            "color1": "Fx",
            "color2": "Bg",
            "palette": "Color palette",
        },
        "defaults": {"intensity": 192, "palette": 11},
    }


def test_as_json_the_native_effects_have_a_list_of_their_own(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)["native"]

    assert [effect["code"] for effect in listed] == [*NATIVES]
    names = [effect["name"] for effect in listed]
    spread, duet = (listed[names.index(name)] for name in ("Spread", "Duet"))
    assert spread == {
        "code": "FAUXLED_SPREAD",
        "name": "Spread",
        "shown": "Spread",
        "controls": {"palette": "What lies along the strip"},
        "directions": [],
        "channels": ["brightness", "color"],
        "least_lamps": 1,
        "most_lamps": None,
    }
    assert (duet["least_lamps"], duet["most_lamps"]) == (2, 8)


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
        assert pixels(image) == flat(film(rainbow(), 30, 100))


def test_a_png_can_be_enlarged(tmp_path: Path) -> None:
    with Image.open(preview(tmp_path / "a.png", "--seconds", "1", "--scale", "8")) as image:
        assert image.size == (5 * 8, 10 * 2)
        small = image.resize((5, 10), Image.Resampling.NEAREST)
        assert pixels(small) == flat(film(rainbow(), 10, 100))


def test_a_gif_plays_the_frames_in_real_time(tmp_path: Path) -> None:
    out = preview(tmp_path / "a.gif", "--seconds", "2", "--fps", "30", "--scale", "1")

    with Image.open(out) as image:
        assert image.size == (5, 1)
        assert image.info["loop"] == 0  # for ever
        shown = [(pixels(f), f.info["duration"]) for f in ImageSequence.Iterator(image)]
    assert [colors for colors, _ in shown] == film(rainbow(), 60, 1000 / 30)
    assert sum(duration for _, duration in shown) == 2000
    assert {duration for _, duration in shown} == {30, 40}  # GIF counts in steps of 10 ms


def test_a_gif_of_a_still_effect_lasts_as_long(tmp_path: Path) -> None:
    with Image.open(preview(tmp_path / "a.gif", "--seconds", "2", effect="Solid")) as image:
        assert sum(f.info["duration"] for f in ImageSequence.Iterator(image)) == 2000


def test_the_options_reach_the_engine(tmp_path: Path) -> None:
    strip = Strip(["a", "b", "c"], seed=7)
    strip.select("FX_MODE_COLORCLOUDS")
    strip.settings = replace(strip.settings, palette=9)
    strip.master_speed = 2.5

    options = "--fixtures 3 --seconds 1 --fps 20 --seed 7 --palette 9 --speed 2.5 --scale 1"
    out = preview(tmp_path / "a.png", *options.split(), effect="l-color clouds")
    with Image.open(out) as image:
        assert pixels(image) == flat(film(strip, 20, 50))


def test_a_native_effect_can_be_drawn_too(tmp_path: Path) -> None:
    strip = Strip([str(i) for i in range(5)])
    strip.select("FAUXLED_RUNNER")
    strip.motion = Motion(0.5, "backward")

    options = "--seconds 3 --scale 1 --seconds-per-spot 0.5 --direction backward"
    out = preview(tmp_path / "a.png", *options.split(), effect="runner")
    with Image.open(out) as image:
        assert pixels(image) == flat(film(strip, 30, 100))


def test_a_preview_has_all_controls_of_the_native_effects(tmp_path: Path) -> None:
    strip = Strip([str(i) for i in range(5)])
    strip.select("FAUXLED_SWELL")
    strip.motion = Motion(0.5, softness=40, depth=95, width=3)

    options = "--seconds 3 --scale 1 --seconds-per-spot 0.5 --softness 40 --depth 95 --width 3"
    out = preview(tmp_path / "a.png", *options.split(), effect="swell")
    with Image.open(out) as image:
        assert pixels(image) == flat(film(strip, 30, 100))


def test_a_preview_is_refused_if_the_effect_does_not_suit_the_strip(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        preview(tmp_path / "a.png", "--fixtures", "9", effect="duet")
    assert "Duet is for 8 lamps at most" in capsys.readouterr().err


@pytest.mark.parametrize("suffix", [".png", ".gif"])
def test_only_the_seed_changes_a_picture(tmp_path: Path, suffix: str) -> None:
    one, same, other = (
        preview(tmp_path / f"{i}{suffix}", "--seed", seed, effect="L-Fireworks").read_bytes()
        for i, seed in enumerate("112")
    )

    assert one == same != other


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ("--effect Rainbwo --out a.png", 'did you mean "L-Rainbow"'),
        ("--effect l-rainbwo --out a.png", 'did you mean "L-Rainbow"'),
        ("--effect Runer --out a.png", 'did you mean "Runner"'),
        ("--effect Image --out a.png", "Image is not implemented yet"),
        ("--effect L-Image --out a.png", "L-Image is not implemented yet"),
        ("--effect L-Rainbow --out a.jpg", ".png or .gif"),
        ("--effect L-Rainbow --out nowhere/a.png", "nowhere"),
        ("--effect L-Rainbow --out a.png --fixtures 0", "from 1 to 256"),
        ("--effect L-Rainbow --out a.png --fps 51", "from 1 to 50"),
        ("--effect L-Rainbow --out a.png --palette 73", "from 0 to 72"),
        ("--effect L-Rainbow --out a.png --speed 9", "from 0.1 to 5"),
        ("--effect Runner --out a.png --seconds-per-spot 0", "from 0.1 to 60"),
        ("--effect Runner --out a.png --direction up", "back_and_forth"),
        ("--effect L-Rainbow --out a.png --seconds nan", "from 0.1 to 600"),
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
    for code in EFFECTS:
        strip = Strip([str(i) for i in range(8)])
        strip.select(code)
        assert set(flat(film(strip, 200, 100))) <= shown, code


def test_the_gallery_has_the_order_of_the_list(tmp_path: Path) -> None:
    out, gap, title, scale, rows = tmp_path / "gallery.png", 14, 20, 12, 20
    assert main(["gallery", "--seconds", "2", "--out", str(out)]) == 0
    codes = {spec.meta.name: code for code, spec in EFFECTS.items()}

    with Image.open(out) as image:
        across, down = (image.width - gap) // 10, gap + title + rows * scale // 4
        for place, name in enumerate(["Solid", *sorted(codes.keys() - {"Solid"})]):
            strip = Strip([str(i) for i in range(8)])
            strip.select(codes[name])
            left, top = gap + place % 10 * across, gap + title + place // 10 * down
            shown = [
                [image.getpixel((left + x * scale, top + y * scale // 4)) for x in range(8)]
                for y in range(rows)
            ]
            assert shown == film(strip, rows, 100), name


def test_the_titles_in_the_gallery_are_the_names_that_people_see(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    titles = []
    monkeypatch.setattr(
        ImageDraw.ImageDraw, "text", lambda _, _at, title, *_font: titles.append(title)
    )

    assert main(["gallery", "--seconds", "0.1", "--out", str(tmp_path / "gallery.png")]) == 0

    assert titles == [new for _, _, new in NAMES]


def test_no_title_in_the_gallery_runs_into_the_next_one(tmp_path: Path) -> None:
    out, gap = tmp_path / "gallery.png", 14
    assert main(["gallery", "--seconds", "0.1", "--out", str(out)]) == 0

    with Image.open(out) as image:
        across = (image.width - gap) // 10
        between = [
            image.getpixel((gap + column * across - x, y))
            for column in range(11)
            for x in range(1, gap)
            for y in range(image.height)
        ]
    assert set(between) == {(32, 32, 32)}


def test_the_gallery_is_a_png(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["gallery", "--out", "gallery.gif"])
    assert ".png" in capsys.readouterr().err
