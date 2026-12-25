"""Pride 2015: a rainbow moves to the start of the strip, and fine waves of brightness with it.

It slowly gets wider and narrower: at first, the strip shows all of it, or several on a long strip,
and a minute later only one colour at a time. The waves change their width and depth, too. In WLED
they pass a pixel about five times a second. Here they are slower, so that nothing flashes.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import cos, tau

from fauxled.color import BLACK, HS, RGB, hs_to_rgb, mix
from fauxled.effect import Context, effect

ROUND_MS = 2200  # the time in which the rainbow passes a pixel
SPREAD_MS = 127_000  # the time in which it gets wide and narrow again
MOST = 0.046  # of the rainbow on one pixel, on a strip that is longer than one
WAVE_MS = 550  # the time from one wave to the next


def swing(ctx: Context, period_ms: float) -> float:
    """Return a number that slowly goes from 1 to 0 and back."""
    return 0.5 + 0.5 * cos(tau * ctx.t / period_ms)


def waves(ctx: Context) -> float:
    """Return how light the waves leave the pixel, up to 1."""
    phase = ctx.x * (0.1 + 0.05 * swing(ctx, 83_000)) + ctx.t / WAVE_MS
    depth = 0.15 + 0.35 * swing(ctx, 57_000)
    return 1 - depth * (0.5 - 0.5 * cos(tau * phase))


@effect("FX_MODE_PRIDE_2015")
def pride_2015(ctx: Context) -> RGB:
    """Dim the colour of the rainbow that is at the pixel."""
    spread = max(MOST, 1 / ctx.length) * swing(ctx, SPREAD_MS)
    hue = ctx.t / ROUND_MS + ctx.x * spread
    return mix(BLACK, hs_to_rgb(HS(hue % 1 * 360, 100)), waves(ctx))
