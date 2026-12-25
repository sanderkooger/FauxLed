"""Running Dual: waves run in both directions and pass through each other.

WLED calls the first colour "L" and the third one "R". Here these are the waves that run to the
left, which is the start of the strip, and to the right. A palette colours both. "Wave width" is the
distance between two waves that run the same way: 4 pixels at 0, 16 at 128 and 63 at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import sin, tau

from fauxled.color import RGB, crossfade, mix
from fauxled.effect import Context, effect, scale

WAVE_MS = 2000
WIDTH = 16


@effect("FX_MODE_RUNNING_DUAL")
def running_dual(ctx: Context) -> RGB:
    """Light up in the upper half of each wave, and share the light where two of them meet."""
    time, place = ctx.t / WAVE_MS, ctx.x / (WIDTH * scale(ctx.intensity))
    left = max(sin(tau * (time + place)), 0.0)
    right = max(sin(tau * (time - place)), 0.0)
    if left + right == 0:
        return ctx.color2
    share = right / (left + right)
    wave = crossfade(ctx.palette_or(ctx.color1), ctx.palette_or(ctx.color3), share)
    return mix(ctx.color2, wave, left + right)
