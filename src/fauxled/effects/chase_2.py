"""Chase 2: blocks of the palette and blocks of the second colour, equally long, move to the end.

"Width" is the length of a block in pixels: 1 at 0, 9 at 128 and 16 at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, cover
from fauxled.effect import Context, effect
from fauxled.effects.rainbow_runner import covered
from fauxled.effects.theater import STEP_MS


@effect("FX_MODE_RUNNING_COLOR")
def chase_2(ctx: Context) -> RGB:
    """Repeat a block and a gap of the same length."""
    width = 1 + ctx.intensity // 16
    behind = (ctx.t / STEP_MS - ctx.x) % (2 * width)
    return cover(ctx.color2, ctx.palette(ctx.along), covered(behind, width))
