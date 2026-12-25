"""Juggle: eight dots in different colours swing from end to end, each at a pace of its own.

"Trail" is how long a pixel glows after a dot has left it: twice as long for every 64 steps. Where
dots meet, the fastest hides the others. In WLED's preview their colours add up, sometimes to white.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import asin, cbrt, exp, sin, tau

from fauxled.color import RGB, Oklab, oklab_to_rgb, rgb_to_oklab
from fauxled.effect import Context, effect, scale

DOTS = 8
ROUND_MS = 106_000  # the time after which all dots meet again
SLOWEST = 7  # how often the slowest dot swings in that time; each of the others does one more
TRAIL_MS = 150


@effect("FX_MODE_JUGGLE", default_palette="Rainbow")
def juggle(ctx: Context) -> RGB:
    """Add up what can be seen of each dot and its trail, from the top one to the lowest."""
    time = ctx.t / ROUND_MS + 1 / DOTS  # an eighth of a round after they met, they are well spread
    lightness = a = b = 0.0  # black
    hidden = 0.0
    for dot in reversed(range(DOTS)):
        seen = (1 - hidden) * _level(ctx, time, SLOWEST + dot)
        color = rgb_to_oklab(ctx.palette(dot / DOTS, moving=True))
        lightness += seen * color.lightness
        a += seen * color.a
        b += seen * color.b
        hidden += seen
    return oklab_to_rgb(Oklab(lightness, a, b)).color


def _level(ctx: Context, time: float, swings: int) -> float:
    """Return how light a dot makes the pixel, by covering it or by having left it lately.

    ``swings`` is how often the dot goes there and back in a round.
    """
    middle = max(ctx.length - 1, 1) / 2
    part = max(1 - abs(middle + middle * sin(tau * swings * time) - ctx.x), 0.0)
    # A dot comes by twice in a swing: on its way there and on its way back.
    there = asin(ctx.x / middle - 1) / tau
    since = min((swings * time - there) % 1, (swings * time + there - 0.5) % 1)
    trail = TRAIL_MS * scale(ctx.intensity) * swings / ROUND_MS  # in swings
    return max(min(cbrt(part), 3 * part), exp(-since / trail))
