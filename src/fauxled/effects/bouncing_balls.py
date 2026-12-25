"""Bouncing Balls: balls jump up from the start of the strip and bounce, lower and lower.

The first jump goes to the other end. Each bounce is two thirds as high as the one before. After the
fourth, a ball lies still for a moment and jumps up again.

- "Gravity": how fast they fall, and so how fast everything goes.
- "# of balls": from one to three, but at most one for every two pixels. A palette gives each ball a
  colour of its own. WLED has more balls, which would flash too often here.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a
strip here has none, it stays dark. WLED also offers a third colour, but nothing shows what for, so
here it does nothing.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its previews
"""

from fauxled.color import BLACK, RGB, cover, mix
from fauxled.effect import Context, effect
from fauxled.effects.scan import between

FLIGHT_MS = 3600  # the first one, up and down again
MOST = 3
FLIGHTS = tuple(0.82**bounce for bounce in range(4))  # how long each is; the first one is 1
CYCLE = sum(FLIGHTS) + 0.45  # with a rest at the end


def height(time: float) -> float:
    """Return how high a ball is, from 0 to 1, at a time that is counted in first flights."""
    time %= CYCLE
    for flight in FLIGHTS:
        if time < flight:
            return 4 * time * (flight - time)
        time -= flight
    return 0.0


@effect("FX_MODE_BOUNCINGBALLS", idle=("color3",))
def bouncing_balls(ctx: Context) -> RGB:
    """Lay the balls over the second colour."""
    balls = 1 + round((MOST - 1) * ctx.intensity / 255)
    balls = min(balls, max(ctx.length // 2, 1))
    color = BLACK if ctx.check2 else ctx.color2
    for ball in range(balls):
        # They start at even distances, so that not all of them hit the ground in one second.
        place = height(ctx.t / FLIGHT_MS - ball * CYCLE / MOST) * max(ctx.length - 1, 1)
        color = cover(color, ctx.palette(ball / balls), between(ctx.x, place, place + 1), mix)
    return color
