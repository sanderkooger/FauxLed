"""Tri Wipe: like Wipe, but with three colours, each of which is wiped over the one before.

A palette takes the place of the third colour, which is black until somebody chooses one.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect
from fauxled.effects.wipe import PASS_MS, reached


@effect("FX_MODE_TRICOLOR_WIPE")
def tri_wipe(ctx: Context) -> RGB:
    """Wipe the colour of this pass on, from the start to the end."""
    number, progress = divmod(ctx.t / PASS_MS, 1)
    colors = ctx.color1, ctx.color2, ctx.palette_or(ctx.color3)
    now = int(number % 3)
    return crossfade(colors[now - 1], colors[now], reached(ctx.x, ctx.length, progress, 1))
