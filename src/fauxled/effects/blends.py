"""Blends: every pixel runs through the palette, and neighbours are apart in waves.

"Shift speed" is how fast they run. "Blend speed" is how soon a pixel takes on a new colour: the
lower it is, the more a pixel blends what it has shown before, for half a second at 128 and twice as
long for every 64 steps less.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import cos, tau

from fauxled.color import RGB, Oklab, oklab_to_rgb, rgb_to_oklab
from fauxled.effect import Context, effect, scale

ROUND_MS = 4000  # the time in which a pixel goes through the palette
WAVE = 16  # in pixels
SWING = 0.45  # how far the pixels of a wave are apart, to each side, in palettes
SPREAD = 85  # the pixels in which the palette has moved on once, apart from the waves
BLEND_MS = 500
SAMPLES = 6


@effect("FX_MODE_BLENDS", default_palette="Party")
def blends(ctx: Context) -> RGB:
    """Average the colours of the last moments."""
    place = ctx.x / SPREAD + SWING * cos(tau * ctx.x / WAVE)
    step = BLEND_MS / scale(ctx.intensity) * scale(ctx.speed) / SAMPLES  # in effect time
    colors = [
        rgb_to_oklab(ctx.palette(place + (ctx.t - number * step) / ROUND_MS, moving=True))
        for number in range(SAMPLES)
    ]
    return oklab_to_rgb(Oklab(*(sum(part) / SAMPLES for part in zip(*colors, strict=True)))).color
