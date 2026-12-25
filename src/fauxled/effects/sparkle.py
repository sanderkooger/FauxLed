"""Sparkle: one random pixel after another lights up in the first colour for a moment.

The second colour or a palette lies behind them. "Overlay" leaves out the background. WLED then
shows the segment below, and as a strip here has none, the other pixels stay dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB
from fauxled.effect import Context, effect

TURN_MS = 270


@effect("FX_MODE_SPARKLE")
def sparkle(ctx: Context) -> RGB:
    """Pick a pixel for each turn."""
    if ctx.x == int(ctx.random(int(ctx.t // TURN_MS)) * ctx.length):
        return ctx.color1
    return BLACK if ctx.check2 else ctx.palette_or(ctx.color2)
