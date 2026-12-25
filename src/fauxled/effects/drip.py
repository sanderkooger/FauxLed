"""Drip: drops swell at the end of the strip, fall to its start faster and faster, and splash.

A faint drop always hangs at the end. Where one lands, the first pixel stays lit for a moment, and a
dim spark hops up and falls back.

- "Gravity": how fast they fall, and how fast everything else goes with it.
- "# of drips": how many drops take turns: one at 0, three at 128 and four at 255. A palette gives
  each of them a colour of its own. WLED offers the palette too, but does not use it yet. Its
  issue 4334 calls that a bug.

"Overlay" leaves out the second colour behind them. WLED then shows the segment below, and as a
strip here has none, it stays dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's issues 1957 about the
sliders and 4334 about the palette, and the timing of the previews
"""

from fauxled.color import BLACK, RGB, cover, mix
from fauxled.effect import Context, effect
from fauxled.effects.scan import between

MOST = 4
DROP_MS = 3600  # the time that a drop has for all of this
SHORTEST_MS, LONGEST_MS = 900, 1600  # in which it swells, by chance
FALL_MS, SPLASH_MS = 1100, 700
FAINT = 0.35  # how light the drop is that always hangs there
TAIL, TAIL_LIGHT = 4, 0.6  # behind a falling drop, in pixels, and how light it is at most
HOP = 2  # how high the spark hops, in pixels
SPARK = 0.09  # the part of a pixel that it covers: too little for a flash, also on a light strip


def _falling(ctx: Context, fallen: float) -> tuple[float, float]:
    """Return which part of the pixel a drop covers, and how light it makes the pixel besides.

    ``fallen`` is 0 when the drop lets go and 1 when it lands.
    """
    place = (ctx.length - 1) * (1 - fallen**2)  # its tail runs on when the drop has landed
    tail = TAIL_LIGHT * (1 - (ctx.x - place) / TAIL) if ctx.x > place else 0.0
    if fallen < 1:
        return between(ctx.x, place, place + 1), tail
    gone = min((fallen - 1) * FALL_MS / SPLASH_MS, 1.0)
    left = min(2 - 2 * gone, 1)  # of the light of the splash
    hop = 4 * HOP * gone * (1 - gone)
    return SPARK * left * between(ctx.x, hop, hop + 1), left * (1 if ctx.x == 0 else tail)


@effect("FX_MODE_DRIP")
def drip(ctx: Context) -> RGB:
    """Lay the drops over each other."""
    hangs = ctx.x == ctx.length - 1
    color = BLACK if ctx.check2 else ctx.color2
    color = mix(color, ctx.palette(0), FAINT * hangs)
    drops = 1 + round((MOST - 1) * ctx.intensity / 255)
    for drop in range(drops):
        turn, way = divmod(ctx.t / DROP_MS + drop / drops, 1)
        swell_ms = SHORTEST_MS + (LONGEST_MS - SHORTEST_MS) * ctx.random(drop, int(turn))
        time = way * DROP_MS
        if time < swell_ms:
            part, light = 0.0, hangs * time / swell_ms
        else:
            part, light = _falling(ctx, (time - swell_ms) / FALL_MS)
        own = ctx.palette(drop / drops)
        color = cover(mix(color, own, light), own, part, mix)
    return color
