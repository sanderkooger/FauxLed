"""Chase: a block of the first colour, with one of the third behind it, runs in circles.

The second colour or a palette lies behind them. "Width" is the length of each block: one pixel at
0, and one more than a quarter of the strip at 255. On a short strip the blocks are shorter, because
they leave one pixel to the background.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, Blend, cover, crossfade
from fauxled.effect import Context, effect
from fauxled.effects.rainbow_runner import block

LAP_MS = 2000


def chase(ctx: Context, background: RGB, colors: tuple[RGB, RGB], fade: Blend) -> RGB:
    """Return the colour of a pixel with two blocks, the first of which leads, on a background."""
    # With less room between the blocks, three colours could meet on a pixel. If these go round the
    # whole colour circle, every blend of them jumps somewhere or turns grey.
    free = 1 if ctx.length > 2 else 0
    width = min(1 + ctx.length * ctx.intensity / 1024, (ctx.length - free) / 2)
    front = ctx.t / LAP_MS * ctx.length
    leading, following = block(ctx, front, width), block(ctx, front - width, width)
    first, second = colors
    if leading < 1:
        background = cover(background, second, following / (1 - leading), fade)
    return cover(background, first, leading, fade)


@effect("FX_MODE_CHASE_COLOR")
def chase_color(ctx: Context) -> RGB:
    """Let the blocks run over a background that stays as it is."""
    return chase(ctx, ctx.palette_or(ctx.color2), (ctx.color1, ctx.color3), crossfade)
