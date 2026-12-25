"""Phased: every light swells at a pace of its own, and every three seconds they are in step again.

Of five neighbours, the first swells once in that time, the next one twice, and so on. So soft waves
of 16 pixels break up into single lights and come together again, while the colours of the palette
drift to the start of the strip. The intensity is how long each light is on: a fifth of the time at
0, half of it at 128 and four fifths at 255. Below 128, the waves are less bright as well.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the preview
"""

from math import cos, tau

from fauxled.color import RGB, mix
from fauxled.effect import Context, effect

ROUND_MS = 3050  # the time after which the lights are in step again
WAVE = 16  # the width of the waves that they form then, in pixels
PACES = 5
SPREAD = 0.73  # of the palette is on the strip
DRIFT_MS = 21_000  # the time in which the whole palette passes


def swelling(ctx: Context, times: int) -> RGB:
    """Return the colour of a pixel that swells so many times in a round."""
    more = (ctx.intensity - 128) / 160
    swell = (cos(tau * (ctx.x / WAVE + times * ctx.t / ROUND_MS)) + more) / (1 + more)
    color = ctx.palette(ctx.x / ctx.length * SPREAD + ctx.t / DRIFT_MS, moving=True)
    return mix(ctx.color2, color, swell * min(1 + more / 2, 1))


@effect("FX_MODE_PHASED")
def phased(ctx: Context) -> RGB:
    """Count the pixel in its group of five."""
    return swelling(ctx, 1 + ctx.x % PACES)
