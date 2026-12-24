"""Solid: the whole strip in the first colour.

Source: WLED's effect list, https://kno.wled.ge/features/effects/
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect


@effect("FX_MODE_STATIC")
def solid(ctx: Context) -> RGB:
    """Return the first colour."""
    return ctx.color1
