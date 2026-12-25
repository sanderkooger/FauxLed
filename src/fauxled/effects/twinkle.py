"""Twinkle: random pixels light up one after another and stay lit, until it starts over.

The intensity is how many pixels light up: one at 0, half of the strip at 128 and all of them at
255. Then it starts over. WLED's preview ends too early to show when it does.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

STEP_MS = 650


@effect("FX_MODE_TWINKLE")
def twinkle(ctx: Context) -> RGB:
    """Light the pixels in the order of the random numbers that they have in this round."""
    most = 1 + (ctx.length - 1) * ctx.intensity // 255
    round_, step = divmod(int(ctx.t // STEP_MS), most)
    own = ctx.random(round_, ctx.x)
    earlier = sum(ctx.random(round_, x) < own for x in range(ctx.length))
    return ctx.palette(ctx.along) if earlier <= step else ctx.color2
