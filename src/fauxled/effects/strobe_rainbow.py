"""Strobe Rainbow: like Strobe, but every flash has the next colour of the rainbow.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.strobe import CYCLE_MS, FLASH_MS, since

COLORS_MS = 17_000  # the time in which the flashes go through the whole palette


@effect("FX_MODE_STROBE_RAINBOW", default_palette="Rainbow")
def strobe_rainbow(ctx: Context) -> RGB:
    """Begin each cycle with a flash in one colour for the whole strip."""
    if since(ctx, CYCLE_MS) >= FLASH_MS:
        return ctx.color2
    return ctx.palette(ctx.t / COLORS_MS, moving=True)
