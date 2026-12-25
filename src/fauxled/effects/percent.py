"""Percent: lights a part of the strip, like a bar that shows how full something is.

- "% of fill": up to 100, this part of the strip is lit, from its start. After that the strip goes
  dark again from its start, so at 150 the second half is lit, and at 200 nothing is. WLED does not
  say what the values above do. Here nothing is lit there either.
- The speed is how fast the light gets to a new value: in one second from end to end at 128. It goes
  on from what the strip shows at that moment.
- "One color": lights it in the first colour instead of the palette.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's pull requests 604, 637 and
660 about the sliders and 4904 about "One color", and WLED's issue 4934 about new values
"""

from fauxled.color import RGB, cover, crossfade
from fauxled.effect import Context, effect, scale
from fauxled.effects.scan import between

FILL_MS = 1000


@effect("FX_MODE_PERCENT")
def percent(ctx: Context) -> RGB:
    """Let two fronts run from the ends of the strip to the edge of the light."""
    full = ctx.intensity <= 100  # or it is about to go dark again
    edge = min(ctx.intensity / 100 - (not full), 1) * ctx.length
    start, end = (0, edge) if full else (edge, ctx.length)
    color = ctx.color1 if ctx.check1 else ctx.palette(ctx.along)
    goal = cover(ctx.color2, color, between(ctx.x, start, end))

    # Behind the fronts the strip shows its goal, and before them what was there.
    way = ctx.since * scale(ctx.speed) / FILL_MS * ctx.length
    changed = between(ctx.x, 0, min(way, edge))
    changed += between(ctx.x, max(ctx.length - way, edge), ctx.length)
    return crossfade(ctx.before, goal, changed)
