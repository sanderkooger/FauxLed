"""Chase 3: blocks of the three colours, equally long, move to the end of the strip.

A pixel sees the first colour, then the second and then the third. A palette takes the place of the
second one. "Size" is the length of a block in pixels: 1 at 0, 9 at 128 and 16 at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, cover
from fauxled.effect import Context, effect

STEP_MS = 295  # the time a block takes from one pixel to the next


@effect("FX_MODE_TRICOLOR_CHASE")
def chase_3(ctx: Context) -> RGB:
    """Let the block that arrives cover the one that leaves."""
    size = 1 + ctx.intensity // 16
    number, into = divmod((ctx.t / STEP_MS - ctx.x) / size, 1)
    colors = ctx.color1, ctx.palette_or(ctx.color2), ctx.color3
    block = int(number % 3)
    return cover(colors[block - 1], colors[block], into * size)
