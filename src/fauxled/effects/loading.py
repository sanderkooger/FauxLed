"""Loading: like Gradient, but the first colour has a sharp front and fades away behind it.

"Fade" is the length of the tail: 0.4 of the strip at WLED's default of 16, 1.25 at 128, and twice
as long for every 64 steps. A tail that is longer than the strip ends where the front comes round.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from fauxled.color import RGB, cover, crossfade
from fauxled.effect import Context, effect, scale
from fauxled.effects.gradient import LAP_MS

TAIL = 1.25  # of the strip


@effect("FX_MODE_LOADING")
def loading(ctx: Context) -> RGB:
    """Let the front take as long to cross a pixel as it needs for the way to the next one."""
    length = TAIL * scale(ctx.intensity) * ctx.length
    behind = (ctx.t / LAP_MS * ctx.length - ctx.x) % ctx.length  # from the pixel to the front
    arriving = behind < 1  # the front is on this pixel, where the tail of the last round ends
    since = ctx.length - 1 if arriving else behind - 1
    tail = crossfade(ctx.color1, ctx.palette_or(ctx.color2), since / length)
    return cover(tail, ctx.color1, behind) if arriving else tail
