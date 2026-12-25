"""Candle: the whole strip flickers together, like the light of one flame.

The intensity is how much. At 0 the flame burns calmly, and at 255 it goes more than half of the way
to the second colour, now and then.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the previews
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect

CHANGE_MS = 145  # the time in which the flame gets brighter or darker
DEPTH = 0.56


def flame(ctx: Context, candle: int) -> RGB:
    """Return the colour of the pixel in the light of one of many candles."""
    moment = ctx.t / CHANGE_MS + ctx.random(candle)  # they do not flicker in step
    dip = ctx.random.noise(candle, 0, moment) * ctx.intensity / 255
    return crossfade(ctx.palette(ctx.along), ctx.color2, DEPTH * dip)


@effect("FX_MODE_CANDLE")
def candle(ctx: Context) -> RGB:
    """Light all pixels with the same candle."""
    return flame(ctx, 0)
