"""Heartbeat: two beats, a pause and again, in the palette over the second colour.

WLED does not document what the intensity does. Here it is how long a beat glows: twice as long for
every 64 steps. In WLED's preview both beats are equally strong, and so they are here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import exp

from fauxled.color import RGB, mix
from fauxled.effect import Context, effect, scale
from fauxled.effects.strobe import FIRST_MS

CYCLE_MS = 1070
SECOND_MS = 395  # from the first beat to the second
GLOW_MS = 500


@effect("FX_MODE_HEARTBEAT")
def heartbeat(ctx: Context) -> RGB:
    """Light up at once with each beat and die away until the next one."""
    since = (ctx.t - FIRST_MS) % CYCLE_MS
    if since >= SECOND_MS:
        since -= SECOND_MS
    glow = exp(-since / (GLOW_MS * scale(ctx.intensity)))
    return mix(ctx.color2, ctx.palette(ctx.along), glow)
