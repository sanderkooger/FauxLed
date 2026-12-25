"""Dissolve Rnd: like Dissolve, but every pixel lights up in a random colour, a new one each time.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.dissolve import last_pass


@effect("FX_MODE_DISSOLVE_RANDOM", default_palette="Rainbow")
def dissolve_rnd(ctx: Context) -> RGB:
    """Pick a colour for this pixel and this pass."""
    number = last_pass(ctx, complete=False)
    return ctx.color2 if number % 2 else ctx.palette(ctx.random(number, ctx.x, 1))
