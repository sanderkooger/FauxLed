"""Flow Stripe: the palette lies on the strip like a rubber band, and its colours go round.

"Hue speed" is how fast the colours go round. "Effect speed" is how often the band is stretched out
of the middle, until the strip shows only one colour, and let go again, when it shows the whole
palette. WLED's preview is of no help with this: it was recorded while a bug gave all pixels the
same colour.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and what WLED's pull request 4723
says about the bug and how the effect was meant to look
"""

from math import cos, tau

from fauxled.color import RGB
from fauxled.effect import Context, effect, scale

ROUND_MS = 8000  # the time in which the colours go round
STRETCH_MS = 5200


@effect("FX_MODE_FLOWSTRIPE", default_palette="Rainbow")
def flow_stripe(ctx: Context) -> RGB:
    """Count the colours from the middle of the strip."""
    swing = 0.5 - 0.5 * cos(tau * ctx.strip_t * scale(ctx.intensity) / STRETCH_MS)
    middle = (ctx.length - 1) / 2
    return ctx.palette(ctx.t / ROUND_MS + swing * (ctx.x - middle) / ctx.length, moving=True)
