"""Shimmer: now and then a soft light crosses the strip and shows the palette on its way.

- Speed: how fast it is. At 0 it stands still in the middle.
- "Interval": how long the strip rests before the next one, up to a minute. With "Sporadic" that is
  the longest rest, and each has a random length.
- "Size": how wide the light is, from one pixel up to twice the strip.
- "Reverse": it goes to the start. The palette stays as it is.
- "Granular": the light has grains, the finer the higher the value, and none at 0. "Zebra" makes
  regular stripes of them, and "Flow" is how fast they move.

WLED also offers a third colour, but does not say what for, so here it does nothing.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, what the author of the effect
wrote about it in WLED's pull request 4923, and the timing of the preview
"""

from math import cos, tau

from fauxled.color import RGB, cover
from fauxled.effect import Context, effect, scale

CROSS_MS = 3800  # the time in which the light moves on by the length of the strip
LONGEST_MS = 60_000  # rest, of strip time
CHANCE_MS = 1000  # by which "Sporadic" makes the longest rest longer, so that there always is one
STRIPES = 0.5  # on a pixel, at most
FLOW_MS = 700  # the time in which the grains move on by their own width, at least


@effect("FX_MODE_SHIMMER", default_palette="Breeze", idle=("color1", "color3"))
def shimmer(ctx: Context) -> RGB:
    """Light the pixel by its distance from the middle of the light."""
    width = 1 + (2 * ctx.length - 1) * ctx.custom1 / 255
    near = 1 - abs(ctx.x - _middle(ctx, width)) / ((width + 1) / 2)
    if near <= 0:
        return ctx.color2
    return cover(ctx.color2, ctx.palette(ctx.along), near * _grain(ctx))


def _middle(ctx: Context, width: float) -> float:
    """Return where the middle of the light is, in pixels."""
    last = ctx.length - 1
    if not ctx.speed:
        return last / 2
    way = last + width + 1  # from where nothing of the light is on the strip yet or any more
    cross = CROSS_MS * way / ctx.length
    rest = LONGEST_MS * ctx.intensity / 255 * scale(ctx.speed)  # in effect time
    if ctx.check3:
        rest = (rest + CHANCE_MS * scale(ctx.speed)) / 2  # on average; two parts make a whole one
    number, into = divmod(ctx.t, cross + rest)
    if ctx.check3:
        into -= rest * ctx.random(0, int(number))
    place = min(max(into / cross, 0.0), 1.0) * way - (width + 1) / 2
    return last - place if ctx.check2 else place


def _grain(ctx: Context) -> float:
    """Return how much of the light the grain on the pixel lets through."""
    if not ctx.custom2:
        return 1.0
    place = ctx.x * STRIPES * ctx.custom2 / 255 - ctx.strip_t / FLOW_MS * ctx.custom3 / 31
    if ctx.check1:
        return 0.5 + 0.5 * cos(tau * place)
    return min(max(2 * ctx.random.noise(1, 2 * place, 0) - 0.5, 0.0), 1.0)
