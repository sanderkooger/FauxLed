"""The length of a crossfade can change while the strip runs, as Home Assistant's transitions do."""

from dataclasses import replace

from fauxled.color import RGB
from fauxled.engine import Strip

RED, BLUE = RGB(255, 0, 0), RGB(0, 0, 255)


def recolored(strip: Strip, color: RGB) -> None:
    strip.settings = replace(strip.settings, color1=color)


def test_the_next_change_takes_the_new_time() -> None:
    strip = Strip(["light.a"], crossfade_ms=0)
    recolored(strip, RED)
    strip.advance(0)

    strip.crossfade_ms = 5000
    recolored(strip, BLUE)

    assert strip.advance(4900).colors != (BLUE,)
    assert strip.advance(100).colors == (BLUE,)


def test_a_fade_that_has_begun_keeps_its_length() -> None:
    strip = Strip(["light.a"], crossfade_ms=0)
    recolored(strip, RED)
    strip.advance(0)
    strip.crossfade_ms = 5000
    recolored(strip, BLUE)
    strip.advance(100)

    strip.crossfade_ms = 0

    assert strip.advance(100).colors not in ((RED,), (BLUE,))
