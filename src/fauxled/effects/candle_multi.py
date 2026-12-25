"""Candle Multi: like Candle, but every pixel is a candle of its own.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's issue 541, which asked for
it, and the look of the previews
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.candle import flame


@effect("FX_MODE_CANDLE_MULTI")
def candle_multi(ctx: Context) -> RGB:
    """Light the pixel with its own candle."""
    return flame(ctx, ctx.x)
