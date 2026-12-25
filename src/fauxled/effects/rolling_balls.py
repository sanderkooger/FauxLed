"""Rolling Balls: balls roll from one end of the strip to the other and back, each at its own pace.

- "# of balls": one at 0, and up to eight at 255, but at most one for every two pixels.
- "Collide": balls that meet bounce off each other, so that none gets past another. Here all have
  the same weight, so they swap their speeds.
- "Trails": a pixel glows for a while after a ball has left it.

The balls take turns in the first and the third colour, or all have the first one while the third is
black, as it is until somebody chooses one. A palette gives each ball a colour of its own. "Overlay"
leaves out the second colour behind them. WLED then shows the segment below, and as a strip here has
none, it stays dark. WLED has no preview of this effect.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and WLED's pull request 1039
"""

from math import exp

from fauxled.color import BLACK, RGB, cover, mix
from fauxled.effect import Context, effect
from fauxled.effects.scan import between

MOST = 8
FASTEST_MS, SLOWEST_MS = 3000, 7000  # from one end to the other
TRAIL_MS = 900


@effect("FX_MODE_ROLLINGBALLS")
def rolling_balls(ctx: Context) -> RGB:
    """Lay the trails over the background and the balls over the trails."""
    most = min(MOST, max(ctx.length // 2, 1))
    balls = range(1 + round((most - 1) * ctx.intensity / 255))
    last = max(ctx.length - 1, 1)
    pass_ms = [FASTEST_MS + (SLOWEST_MS - FASTEST_MS) * ctx.random(ball, 0) for ball in balls]

    # Where each ball is: at 1 it turns round at the end of the strip, and at 2 it is back.
    ways = [(ctx.t / pass_ms[ball] + 2 * ctx.random(ball, 1)) % 2 for ball in balls]
    places = [1 - abs(way - 1) for way in ways]

    def color(number: int) -> RGB:
        if ctx.palette_is_default and ctx.color3 != BLACK and number % 2:
            return ctx.color3
        return ctx.palette(number / len(balls))

    here = ctx.x / last
    trails = []  # how long ago each ball has left the pixel, and the number of its colour
    for ball in balls if ctx.check3 else ():
        # It goes by twice: on its way there and on its way back.
        since = min((ways[ball] - here) % 2, (ways[ball] + here) % 2) * pass_ms[ball]
        number = ball
        if ctx.check1:
            # It had the colour of its place in the row. That is still the same: if another ball
            # had got past the pixel since then, the trail of that one would lie on top.
            number = sum(places[other] < here for other in balls if other != ball)
        trails.append((since, number))

    shown = BLACK if ctx.check2 else ctx.color2
    for since, number in sorted(trails, reverse=True):  # the newest comes on top
        shown = mix(shown, color(number), exp(-since / TRAIL_MS))
    if ctx.check1:
        places.sort()
    for number in reversed(balls):
        start = places[number] * last
        shown = cover(shown, color(number), between(ctx.x, start, start + 1), mix)
    return shown
