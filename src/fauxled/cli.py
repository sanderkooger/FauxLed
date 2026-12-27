"""The ``fauxled`` command: lists effects and palettes, and draws previews of the effects.

A ``.gif`` preview is an animation. A ``.png`` one is a contact sheet that shows the whole run at
once: a column for each fixture and a row for each frame, so time runs down.

Only the pictures need Pillow, so it is imported when one is drawn.
"""

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import fields, replace
from difflib import get_close_matches
from math import ceil, inf
from pathlib import Path
from typing import TYPE_CHECKING

from fauxled.catalogue import CATALOGUE, NAMES, named
from fauxled.color import RGB
from fauxled.effect import PREFIX, controls, defaults, listed, shown
from fauxled.effects import EFFECTS
from fauxled.engine import MAX_SPEED, MIN_SPEED, Strip
from fauxled.manifest import Effect, load_effects, load_palettes, load_parity
from fauxled.native import DIRECTIONS, LIMITS, Motion, UnfitError
from fauxled.natives import NATIVES

if TYPE_CHECKING:
    from PIL import Image

type Film = list[tuple[RGB, ...]]


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code."""
    parser = argparse.ArgumentParser(prog="fauxled", description="WLED effects on ordinary bulbs.")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    listing = commands.add_parser("list", help="list the effects and palettes")
    listing.add_argument("--json", action="store_true", help="as JSON, with all details")
    listing.set_defaults(run=_list)

    preview = commands.add_parser("preview", help="draw one effect as .png or .gif")
    preview.add_argument("--effect", type=_code, required=True, metavar="NAME", help="its name")
    palette = _number(int, 0, len(load_palettes()) - 1)
    preview.add_argument("--palette", type=palette, metavar="ID", help="its number in the list")
    speed = _number(float, MIN_SPEED, MAX_SPEED)
    preview.add_argument("--speed", type=speed, default=1, metavar="M", help="master speed, 0.1-5")
    usual = Motion()
    for control, help_ in (
        ("seconds_per_spot", "the pace of a native effect"),
        ("softness", "how gently a native one changes, in percent"),
        ("depth", "how dark it gets between two crests, in percent"),
        ("width", "how many fixtures a crest covers, or 0 to leave that to the effect"),
    ):
        preview.add_argument(
            f"--{control.replace('_', '-')}",
            type=_number(float, *LIMITS[control]),
            default=getattr(usual, control),
            metavar="N",
            help=f"{help_} (default: {getattr(usual, control):g})",
        )
    preview.add_argument(
        "--direction", choices=DIRECTIONS, default=usual.direction, help="where a native one runs"
    )
    _add_drawing_options(preview, (".png", ".gif"), fixtures=5, seconds=5, scale=24)
    preview.set_defaults(run=_preview)

    gallery = commands.add_parser("gallery", help="draw every effect of WLED on one sheet, a .png")
    _add_drawing_options(gallery, (".png",), fixtures=8, seconds=20, scale=12)
    gallery.set_defaults(run=_gallery)

    options = parser.parse_args(arguments)
    try:
        options.run(options)
        sys.stdout.flush()
    except ModuleNotFoundError:
        parser.error('pictures need Pillow, which the "cli" extra installs: uv sync --extra cli')
    except BrokenPipeError:  # the reader, for example head, has seen enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (OSError, UnfitError) as error:
        parser.error(str(error))  # it names the file, or the effect
    return 0


# --- options --------------------------------------------------------------------------------------


def _add_drawing_options(
    parser: argparse.ArgumentParser,
    suffixes: tuple[str, ...],
    *,
    fixtures: int,
    seconds: float,
    scale: int,
) -> None:
    def picture(text: str) -> Path:
        if not text.lower().endswith(suffixes):
            raise argparse.ArgumentTypeError(f"the name must end in {' or '.join(suffixes)}")
        return Path(text)

    parser.add_argument("--out", type=picture, required=True, metavar="FILE")
    for name, kind, usual, help_ in (
        ("--fixtures", _number(int, 1, 256), fixtures, "the length of the strip"),
        ("--seconds", _number(float, 0.1, 600), seconds, "how long to run"),
        ("--fps", _number(int, 1, 50), 10, "frames per second"),
        ("--seed", int, 0, "for the effects that use chance"),
        ("--scale", _number(int, 1, 100), scale, "the width of a fixture in the picture"),
    ):
        parser.add_argument(
            name, type=kind, default=usual, metavar="N", help=f"{help_} (default: {usual})"
        )


def _number[NumberT: (int, float)](
    kind: type[NumberT], low: float, high: float
) -> Callable[[str], NumberT]:
    def number(text: str) -> NumberT:
        value = kind(text)
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"{text} is not from {low:g} to {high:g}")
        return value

    return number


def _code(name: str) -> str:
    """Find an effect by its name or an alias, in any case."""
    with suppress(ValueError):
        return named(name).code
    wanted = name.casefold()
    if any(wanted in (e.name.casefold(), shown(e).casefold()) for e in load_effects()):
        raise argparse.ArgumentTypeError(f"{name} is not implemented yet")
    close = get_close_matches(wanted, NAMES, n=1)
    hint = f'; did you mean "{CATALOGUE[NAMES[close[0]]].name}"?' if close else ""
    raise argparse.ArgumentTypeError(f"there is no effect {name!r}{hint}")


# --- commands -------------------------------------------------------------------------------------


def _list(options: argparse.Namespace) -> None:
    effects, palettes = load_effects(), load_palettes()
    parity = {entry.code: entry for entry in load_parity()}
    if options.json:
        details = {
            "effects": [
                {
                    "code": entry.code,
                    "name": entry.name,
                    "shown": shown(entry),
                    "dimension": entry.dimension,
                    "implemented": entry.code in EFFECTS,
                    "status": parity[entry.code].status,
                    "reason": parity[entry.code].reason,
                    "controls": controls(entry),
                    "defaults": defaults(entry),
                }
                for entry in effects
            ],
            "native": [
                {
                    "code": spec.code,
                    "name": spec.name,
                    "shown": spec.name,
                    "controls": spec.controls,
                    "directions": spec.directions,
                    "channels": sorted(spec.channels),
                    "least_lamps": spec.least,
                    "most_lamps": None if spec.most == inf else spec.most,
                }
                for spec in NATIVES.values()
            ],
            "palettes": [{"id": palette.index, "name": palette.name} for palette in palettes],
        }
        print(json.dumps(details, indent=2, ensure_ascii=False))
        return

    # WLED's metadata leaves the dimension of Flow Stripe open. Its documentation says "strip".
    solid, *others = strip = listed(entry for entry in effects if entry.dimension != 2)
    counts = Counter(parity[entry.code].status for entry in effects)
    print(f"Effects: {len(EFFECTS)} of WLED's {len(strip)} strip effects work, marked *")
    print(
        f"All {len(effects)}: {counts['implemented']} implemented, {counts['planned']} planned, "
        f"{counts['partial']} partial, {counts['out_of_scope']} out of scope"
    )
    print("Those marked - are not planned for now; docs/parity.md says why\n")
    marks = {"implemented": "*", "planned": " "}

    def show(entry: Effect) -> None:
        mark = marks.get(parity[entry.code].status, "-")
        print(f"{mark} {shown(entry):24} {', '.join(controls(entry).values())}")

    show(solid)
    print("\nNative effects, made of fades instead of frames")
    for spec in NATIVES.values():
        print(f"  {spec.name:24} {', '.join(spec.controls)}")
    print(f"\nWLED's effects, made of frames. Their names without {PREFIX} work too")
    for entry in others:
        show(entry)
    print("\nPalettes\n")
    for palette in palettes:
        print(f"{palette.index:4} {palette.name}")


def _preview(options: argparse.Namespace) -> None:
    motion = Motion(**{control.name: getattr(options, control.name) for control in fields(Motion)})
    film = _film(options.effect, options, options.palette, options.speed, motion)
    if options.out.suffix.lower() == ".gif":
        _save_animation(film, options)
    else:
        _sheet(film, options.scale).save(options.out)


def _gallery(options: argparse.Namespace) -> None:
    from PIL import Image, ImageDraw, ImageFont

    sheets = [
        (shown(entry), _sheet(_film(entry.code, options), options.scale))
        for entry in listed(spec.meta for spec in EFFECTS.values())
    ]
    columns, gap, label = min(len(sheets), 10), 14, 20
    width, height = sheets[0][1].size
    font = ImageFont.load_default(12)
    widest = max(font.getlength(name) for name, _ in sheets)
    across, down = max(width, ceil(widest)) + gap, height + gap + label
    rows = ceil(len(sheets) / columns)
    gallery = Image.new("RGB", (gap + columns * across, gap + rows * down), (32, 32, 32))
    draw = ImageDraw.Draw(gallery)
    for i, (name, sheet) in enumerate(sheets):
        x, y = gap + i % columns * across, gap + i // columns * down
        draw.text((x, y), name, (220, 220, 220), font)
        gallery.paste(sheet, (x, y + label))
    gallery.save(options.out)


# --- drawing --------------------------------------------------------------------------------------


def _film(
    code: str,
    options: argparse.Namespace,
    palette: int | None = None,
    speed: float = 1,
    motion: Motion | None = None,
) -> Film:
    strip = Strip([str(i) for i in range(options.fixtures)], seed=options.seed)
    strip.select(code)
    strip.master_speed = speed
    if motion is not None:
        strip.motion = motion
    if palette is not None:
        strip.settings = replace(strip.settings, palette=palette)
    count = max(round(options.seconds * options.fps), 1)
    return [strip.advance(1000 / options.fps if i else 0).colors for i in range(count)]


def _sheet(film: Film, scale: int) -> "Image.Image":
    """Draw every frame as a row, a quarter as high as a fixture is wide."""
    from PIL import Image

    sheet = Image.new("RGB", (len(film[0]), len(film)))
    sheet.putdata([color for frame in film for color in frame])
    size = sheet.width * scale, sheet.height * max(scale // 4, 1)
    return sheet.resize(size, Image.Resampling.NEAREST)


def _save_animation(film: Film, options: argparse.Namespace) -> None:
    """Write a GIF in which each fixture is a square."""
    from PIL import Image

    images = []
    for frame in film:
        # Pillow would reduce the colours; a palette of the frame's own keeps them exact.
        image = Image.new("P", (len(frame), 1))
        image.putpalette([channel for color in frame for channel in color])
        image.putdata(range(len(frame)))
        images.append(image.resize((len(frame) * options.scale, options.scale)))
    # GIF counts in hundredths of a second, so frames can differ by one to keep the pace right.
    ends = [round((i + 1) * 100 / options.fps) * 10 for i in range(len(film))]
    durations = [end - start for start, end in zip([0, *ends], ends, strict=False)]
    images[0].save(options.out, save_all=True, append_images=images[1:], duration=durations, loop=0)
