"""Sinelon: a dot swings from end to end like a pendulum, and leaves a trail that fades away.

"Trail" is how long a pixel glows after the dot has gone by: 2.9 seconds at 128, as in WLED's
preview, and twice as long for every 64 steps. WLED also offers a third colour, but nothing shows
what for, so here it does nothing.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its previews
"""

from math import acos, cos, tau

from fauxled.color import RGB, cover, crossfade
from fauxled.effect import Context, effect, scale

SWING_MS = 4860  # to the end and back
TRAIL_MS = 2900


def dot(ctx: Context, x: int) -> tuple[float, float]:
    """Return which part of the pixel ``x`` the dot covers, and how many ms ago it went by."""
    last = max(ctx.length - 1, 1)
    way = ctx.t / SWING_MS
    place = (1 - cos(tau * way)) / 2 * last
    # It goes by twice: on its way there and on its way back.
    there = acos(1 - 2 * x / last) / tau
    since = min((way - there) % 1, (way + there) % 1) * SWING_MS
    return max(1 - abs(place - x), 0.0), since


def trail(ctx: Context, since: float) -> float:
    """Return what is left of the light that the dot has given a pixel, from 1 down to 0."""
    return max(1 - since / (TRAIL_MS * scale(ctx.intensity)), 0.0)


@effect("FX_MODE_SINELON", idle=("color3",))
def sinelon(ctx: Context) -> RGB:
    """Lay the dot over what is left of its trail."""
    color = ctx.palette(ctx.along)
    part, since = dot(ctx, ctx.x)
    return cover(crossfade(ctx.color2, color, trail(ctx, since)), color, part)
