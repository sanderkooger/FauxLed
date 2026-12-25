"""Lightning: now and then a random stretch of the strip flickers in the palette and is dark again.

WLED does not document its sliders. Here the speed is how often lightning strikes, and the intensity
how many flashes a strike has: one at 0, up to three at 128 and up to five at 255. In between, the
second colour shows. "Overlay" leaves it out: WLED then shows the segment below, and as a strip here
has none, it stays dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect, scale
from fauxled.effects.strobe import FLASH_MS

TURN_MS = 3000  # each has one strike
WAIT_MS = 1000  # the longest time before it
# Both in strip time, because a flash is as long at any speed.
NEXT_MS = 360  # from one flash to the next, so that a second never has more than three of a strike
LATE_MS = 60  # the most by which a flash comes too late


@effect("FX_MODE_LIGHTNING")
def lightning(ctx: Context) -> RGB:
    """Look whether a flash is on, and whether it reaches the pixel."""
    background = BLACK if ctx.check2 else ctx.color2
    turn, into = divmod(ctx.t, TURN_MS)
    strike = int(turn)
    since = (into - WAIT_MS * ctx.random(strike, 0)) / scale(ctx.speed)
    flash = int(since // NEXT_MS)
    if not 0 <= flash <= ctx.random(strike, 1) * (1 + ctx.intensity / 64):
        return background
    late = LATE_MS * ctx.random(strike, 2, flash)
    if not late <= since % NEXT_MS < late + FLASH_MS:
        return background
    ends = [int(ctx.random(strike, end) * ctx.length) for end in (3, 4)]
    if not min(ends) <= ctx.x <= max(ends):
        return background
    return mix(background, ctx.palette(ctx.along), 0.4 + 0.6 * ctx.random(strike, 5, flash))
