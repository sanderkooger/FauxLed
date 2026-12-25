"""Solid Glitter: like Glitter, but on a strip in the first colour.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.glitter import sparkling


@effect("FX_MODE_SOLID_GLITTER")
def solid_glitter(ctx: Context) -> RGB:
    """Lay the sparkles over the first colour."""
    return sparkling(ctx, ctx.color1)
