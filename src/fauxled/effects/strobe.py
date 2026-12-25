"""Strobe: the palette flashes up for a moment, on the whole strip in the second colour.

The speed is how often it flashes. A flash takes a little longer than a frame of 100 ms, so that
none falls between two frames, unless the master speed is turned up. In WLED it is much shorter.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect, scale

CYCLE_MS = 1840
FIRST_MS = 800  # when the first flash comes: after the strip has faded over to the effect
FLASH_MS = 120  # of strip time


def since(ctx: Context, cycle_ms: float) -> float:
    """Return the strip time since a cycle began, for what lasts as long at any speed."""
    return (ctx.t - FIRST_MS) % cycle_ms / scale(ctx.speed)


@effect("FX_MODE_STROBE")
def strobe(ctx: Context) -> RGB:
    """Begin each cycle with a flash."""
    return ctx.palette(ctx.along) if since(ctx, CYCLE_MS) < FLASH_MS else ctx.color2
