"""Strobe Mega: several flashes in a row in the first colour, then a pause.

The second colour or a palette lies behind them. WLED does not document the sliders, and its flashes
are too short for its preview to show them all. Here the intensity is the number of flashes in a
row: 1 at 0, 5 at 128 and 8 at 255. The speed shortens the pause and not the time between two
flashes, so that more speed does not make it flash faster.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.strobe import FLASH_MS, since

CYCLE_MS = 5000
NEXT_MS = 400  # from one flash to the next, in strip time


@effect("FX_MODE_MULTI_STROBE")
def strobe_mega(ctx: Context) -> RGB:
    """Begin each cycle with the flashes."""
    number, into = divmod(since(ctx, CYCLE_MS), NEXT_MS)
    if number < 1 + ctx.intensity // 32 and into < FLASH_MS:
        return ctx.color1
    return ctx.palette_or(ctx.color2)
