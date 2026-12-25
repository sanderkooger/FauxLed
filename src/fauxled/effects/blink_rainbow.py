"""Blink Rainbow: like Blink, but the colour goes round the rainbow, one for the whole strip.

"Frequency" is how fast it does both, and "Blink duration" the part of the time in which it is on.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.blink import CYCLE_MS

COLORS_MS = 6000  # the time in which it goes through the whole palette, also while it is off


@effect("FX_MODE_BLINK_RAINBOW", default_palette="Rainbow", idle=("color1",))
def blink_rainbow(ctx: Context) -> RGB:
    """Show one place of the palette after the other in the first part of each cycle."""
    on = ctx.t / CYCLE_MS % 1 < ctx.intensity / 256
    return ctx.palette(ctx.t / COLORS_MS, moving=True) if on else ctx.color2
