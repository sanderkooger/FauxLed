"""Noise Pal: small, soft shapes in the colours of a palette that slowly changes itself.

The shapes drift to the start of the strip while they change. "Scale" is how fine they are: about
three pixels wide at 128, and half as wide for every 64 steps. The palette "Default" is a part of
the colour circle that goes round once in a minute and gets wider and narrower on its way. WLED does
not say how fast its own changes. A palette that the user chooses stays as it is.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import cos, tau

from fauxled.color import HS, RGB, hs_to_rgb
from fauxled.effect import Context, effect, scale

SIZE = 2.5  # from one chance height of the noise to the next, in pixels
CHANGE_MS = 1700  # the same in time
DRIFT_MS = 1000  # for a pixel
ROUND_MS = 60_000
BREATH_MS = 47_000  # the time in which the palette gets wide and narrow again


@effect("FX_MODE_NOISEPAL")
def noise_pal(ctx: Context) -> RGB:
    """Look at a place of smooth noise."""
    x = (ctx.x + ctx.t / DRIFT_MS) * scale(ctx.intensity) / SIZE
    place = ctx.random.noise(0, x, ctx.t / CHANGE_MS)
    if not ctx.palette_is_default:
        return ctx.palette(place)
    width = 0.5 + 0.2 * cos(tau * ctx.t / BREATH_MS)  # of the colour circle
    return hs_to_rgb(HS((ctx.t / ROUND_MS + (place - 0.5) * width) % 1 * 360, 100))
