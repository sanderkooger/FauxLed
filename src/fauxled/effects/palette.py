"""Palette: the palette lies along the strip, and can be shifted, stretched and turned round.

- "Shift": how far it is moved, up to once along the strip. With "Animate Shift", how fast it moves.
- "Size": how often it fits on the strip: once at WLED's default of 112, twice for 64 steps more.
- "Rotation": its angle to the strip, up to 180 degrees, where it runs backwards. Half-way the whole
  strip has one colour. With "Animate Rotation", how fast it turns.
- "Anamorphic" is about the shape of a matrix, so here it does nothing.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the descriptions of WLED's pull
requests 3683 and 4263, and the timing of the preview
"""

from math import cos, tau

from fauxled.color import RGB
from fauxled.effect import Context, effect, scale

ROUND_MS = 4400  # the time in which it moves once along the strip
TURN_MS = 10_000  # the time in which it turns round once


@effect("FX_MODE_PALETTE", default_palette="Party", idle=("check3",))
def palette(ctx: Context) -> RGB:
    """Look from the middle of the strip along the palette, which can lie at an angle to it."""
    turned = ctx.strip_t / TURN_MS * scale(ctx.custom1) if ctx.check2 else ctx.custom1 / 510
    shift = ctx.t / ROUND_MS if ctx.check1 else ctx.speed / 256
    along = ((ctx.x + 0.5) / ctx.length - 0.5) * cos(tau * turned)
    return ctx.palette(0.5 + along * scale(ctx.intensity + 16) - shift, moving=True)
