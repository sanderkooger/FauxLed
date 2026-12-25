"""Sine: smooth waves of light run to the start of the strip, over pixels of different colours.

"Scale" is how many waves there are: one for every 8 pixels at 128, and twice as many for every 64
steps. Neighbours are nearly half of the palette apart, so that twelve of them show all of it. In
WLED's preview, a pale yellow lies between the waves that none of its controls explains. Here it is
dark there.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import cos, tau

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect, scale

WAVE_MS = 855  # the time from one wave to the next
WIDTH = 8
APART = 5 / 12


@effect("FX_MODE_SINEWAVE", default_palette="Party")
def sine(ctx: Context) -> RGB:
    """Follow a sine wave."""
    phase = ctx.x * scale(ctx.intensity) / WIDTH + ctx.t / WAVE_MS
    color = ctx.palette(ctx.x * APART, moving=True)
    return mix(BLACK, color, 0.5 + 0.5 * cos(tau * phase))
