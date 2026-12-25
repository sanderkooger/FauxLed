"""Gradient: a soft spot of the first colour goes round over the second colour or a palette.

"Spread" is how far the spot reaches on each side, until nothing is left of it: 0.18 of the strip at
WLED's default of 16, 0.6 at 128, and twice as far for every 64 steps. A slider that is almost at
its lowest by default suggests that WLED uses another scale, but it does not document one.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect, scale

LAP_MS = 2000
REACH = 0.6  # of the strip


@effect("FX_MODE_GRADIENT")
def gradient(ctx: Context) -> RGB:
    """Fade evenly with the distance from the middle, which is a little wider than a point."""
    half = ctx.length / 2
    distance = abs((ctx.x - ctx.t / LAP_MS * ctx.length + half) % ctx.length - half)
    fade = max(distance - 0.3, 0.0) / (REACH * scale(ctx.intensity) * ctx.length)
    return crossfade(ctx.color1, ctx.palette_or(ctx.color2), fade)
