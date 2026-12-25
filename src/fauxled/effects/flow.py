"""Flow: the colours of the palette run out of some places on the strip and meet at others.

"Zones" is how many parts the strip has. Each shows the whole palette, and the colours of two
neighbours run in opposite directions. There is one zone at 0, one for every 12 pixels at 128 and
one for every 6 at 255. A short strip has up to four zones, but none of a single pixel.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's issue 5567 about the ends
of the strip, and the timing of the preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

ROUND_MS = 2000  # the time in which the whole palette passes


@effect("FX_MODE_FLOW", default_palette="Party")
def flow(ctx: Context) -> RGB:
    """Find the place in the zone, which is mirrored in every second one."""
    most = max(ctx.length // 6, min(ctx.length // 2, 4))
    zones = max(round(most * ctx.intensity / 256), 1)
    way = abs((ctx.x + 0.5) / ctx.length * zones % 2 - 1)
    return ctx.palette(way - ctx.t / ROUND_MS, moving=True)
