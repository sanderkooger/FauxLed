"""Multi Comet: comets run to the end of the strip one after another, with trails that fade slowly.

They are all equally fast, but follow each other at random times: after half a second at least, and
after 2.7 seconds at most. The higher "Fade" is, the faster their trails fade, as in Lighthouse. In
WLED a comet needs two thirds of the time for a pixel, which bulbs would hardly show.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its previews
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.lighthouse import trail

STEP_MS = 200  # the time in which a comet moves on by a pixel
SLOT_MS = 1600  # one comet sets out in each
LATEST = 0.7  # in a slot, as a part of it


@effect("FX_MODE_MULTI_COMET")
def multi_comet(ctx: Context) -> RGB:
    """Find the comet that has reached the pixel last, and the one before it."""

    def start(number: int) -> float:
        return (number + LATEST * ctx.random(number)) * SLOT_MS

    now = ctx.t - ctx.x * STEP_MS  # a comet that gets here now set out at this time
    number = int(now // SLOT_MS)
    if start(number) > now:
        number -= 1
    return trail(ctx, now - start(number), STEP_MS, start(number) - start(number - 1))
