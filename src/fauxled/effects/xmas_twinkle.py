"""Xmas Twinkle: old bulbs for a Christmas tree go on and off, each in an irregular rhythm.

- Speed: how often they do, on average.
- "Density": how many pixels have a bulb, from a single one to all of them. The others stay dark.
- "Duty Cycle": how much of the time a bulb is on.
- "Pattern": how far neighbours are apart in the palette, so that their colours repeat: 128 gives
  two colours in turn, and 64 four of them. At 255, which is WLED's default, they are random.
- "Random": a bulb has another colour each time it goes on.
- "Glow": a bulb lights up and dies away softly, like a filament. It takes longer to die away.

Source: What the author of the effect and others wrote about it in WLED's pull requests 4843, 5901
and 5928. WLED's effect list does not have it yet.
"""

from math import gcd

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect, scale

SHORTEST_MS, LONGEST_MS = 3000, 6500  # the turns of the fastest and the slowest bulb
RISE_MS, FALL_MS = 10, 50  # for each step of "Glow"


@effect("FX_MODE_XMASTWINKLE", default_palette="C9")
def xmas_twinkle(ctx: Context) -> RGB:
    """Mix what is left of the last time a bulb was on with this time."""
    if _rank(ctx) >= max(round(ctx.length * ctx.intensity / 255), 1):
        return BLACK
    turn_ms = SHORTEST_MS + (LONGEST_MS - SHORTEST_MS) * ctx.random(1, ctx.x)
    turn, into = divmod(ctx.t / turn_ms, 1)
    color = BLACK
    for number, since in ((int(turn) - 1, into + 1), (int(turn), into)):
        light = _light(ctx, number, since, turn_ms / scale(ctx.speed))
        color = mix(color, _color(ctx, number), light)
    return color


def _rank(ctx: Context) -> int:
    """Return a number for the pixel that no other one has, far from those of its neighbours."""
    step = max(ctx.length * 5 // 8, 1)
    while gcd(step, ctx.length) > 1:
        step += 1
    return (ctx.x * step + int(ctx.length * ctx.random(0))) % ctx.length


def _light(ctx: Context, number: int, since: float, turn_ms: float) -> float:
    """Return how light the bulb is because of one turn, which began this many turns ago."""
    duty = (ctx.custom1 + 1) / 256
    share = duty + (ctx.random(2, ctx.x, number) - 0.5) * min(duty, 1 - duty)
    on_ms = (since - (1 - share) * ctx.random(3, ctx.x, number)) * turn_ms
    if on_ms < 0:
        return 0.0
    rise, fall = max(RISE_MS * ctx.custom3, 1e-9), max(FALL_MS * ctx.custom3, 1e-9)
    top = min(on_ms, share * turn_ms) / rise
    return min(top, 1.0) * max(1 - max(on_ms - share * turn_ms, 0.0) / fall, 0.0)


def _color(ctx: Context, number: int) -> RGB:
    if ctx.check1:
        return ctx.palette(ctx.random(4, ctx.x, number))
    if ctx.custom2 == 255:
        return ctx.palette(ctx.random(4, ctx.x))
    return ctx.palette(ctx.x * ctx.custom2 / 256, moving=True)
