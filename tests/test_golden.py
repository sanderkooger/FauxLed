"""Golden hashes: every effect still draws exactly what it drew when somebody last looked at it.

If a change is meant to alter an effect, look at a preview first and then store the new hashes with
``uv run python tests/test_golden.py``.
"""

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from PIL import Image, ImageSequence

from fauxled.cli import main
from fauxled.color import RGB
from fauxled.effects import EFFECTS
from fauxled.engine import Strip

GOLDEN = Path(__file__).with_name("golden_frames.json")
PICTURES = ("preview.png", "preview.gif")


def frames(code: str) -> str:
    """Return the hash of the first 20 seconds of an effect: 8 fixtures at 10 frames a second."""
    strip = Strip([str(i) for i in range(8)], seed=1)
    strip.select(code)
    strip.settings = replace(strip.settings, color1=RGB(255, 80, 0), color2=RGB(0, 40, 120))
    film = [strip.advance(100).colors for _ in range(200)]
    return sha256(bytes(channel for f in film for rgb in f for channel in rgb)).hexdigest()


def picture(name: str) -> str:
    """Return the hash of the pixels in a preview. The file itself also depends on the encoder."""
    with TemporaryDirectory() as folder:
        out = Path(folder, name)
        main(["preview", "--effect", "Fireworks", "--seed", "1", "--out", str(out)])
        with Image.open(out) as image:
            film = [frame.convert("RGB").tobytes() for frame in ImageSequence.Iterator(image)]
    return sha256(b"".join(film)).hexdigest()


def golden() -> dict[str, str]:
    hashes: dict[str, str] = json.loads(GOLDEN.read_text(encoding="utf-8"))
    return hashes


def test_there_is_a_golden_hash_for_every_effect_and_picture() -> None:
    assert list(golden()) == [*EFFECTS, *PICTURES]


@pytest.mark.parametrize("code", EFFECTS)
def test_an_effect_still_draws_its_golden_frames(code: str) -> None:
    assert frames(code) == golden().get(code)


@pytest.mark.parametrize("name", PICTURES)
def test_a_preview_still_has_its_golden_pixels(name: str) -> None:
    assert picture(name) == golden().get(name)


if __name__ == "__main__":
    new = {code: frames(code) for code in EFFECTS} | {name: picture(name) for name in PICTURES}
    GOLDEN.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8")
