"""Running: smooth waves of the palette run over the second colour, to the end of the strip.

"Wave width" is the distance from one wave to the next: 2 pixels at 0, 8 at 128 and 32 at 255. WLED
does not document whether narrow waves also follow each other faster. Here they do not.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import cos, tau

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect, scale

WAVE_MS = 1000  # the time from one wave to the next
WIDTH = 8


@effect("FX_MODE_RUNNING_LIGHTS")
def running(ctx: Context) -> RGB:
    """Follow a sine wave."""
    phase = ctx.x / (WIDTH * scale(ctx.intensity)) - ctx.t / WAVE_MS
    return crossfade(ctx.color2, ctx.palette(ctx.along), 0.5 + 0.5 * cos(tau * phase))
