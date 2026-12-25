"""Bpm: pulses swing to and fro over a palette that moves to the start of the strip.

There are 64 beats per minute at WLED's default speed of 64, and 128 at 128. In each beat the pulses
go there and back once. They are like the teeth of a saw: each gets lighter for up to 25 pixels and
then ends quickly. Two bulbs pass the light to each other.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the previews
"""

from math import sin, tau

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect

BEAT_MS = 60_000 / 128
TOOTH = 25.6  # pixels, on a strip that is longer
SWING = 0.2  # how far they go to each side, in teeth; less than in WLED, so that less flashes
EDGE = 0.15  # the part of a tooth in which it ends, or a pixel if that is more
DIM = 0.2  # how light it is where it begins
ROUND_MS = 5100  # the time in which the whole palette passes


@effect("FX_MODE_BPM", default_palette="Party", idle=("color1",))
def bpm(ctx: Context) -> RGB:
    """Dim the palette by the place of the pixel in its tooth."""
    tooth = min(TOOTH, max(ctx.length, 2))  # a single bulb is the first of two
    place = ((ctx.x + 0.5) / tooth - SWING * sin(tau * ctx.t / BEAT_MS)) % 1
    edge = max(EDGE, 1 / tooth)
    level = min(place / (1 - edge), (1 - place) / edge)
    color = ctx.palette(ctx.x / ctx.length + ctx.t / ROUND_MS, moving=True)
    return mix(BLACK, color, DIM + (1 - DIM) * level)
