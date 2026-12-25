"""Saw: like Running, but the waves rise fast and fall slowly, like the teeth of a saw.

"Width" is the distance from one wave to the next, as in Running.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect, scale
from fauxled.effects.running import WAVE_MS, WIDTH

RISE = 0.2  # the part of a wave in which it gets lighter


@effect("FX_MODE_SAW")
def saw(ctx: Context) -> RGB:
    """Lead each wave with its steep side."""
    phase = (ctx.t / WAVE_MS - ctx.x / (WIDTH * scale(ctx.intensity))) % 1
    level = phase / RISE if phase < RISE else (1 - phase) / (1 - RISE)
    return crossfade(ctx.color2, ctx.palette(ctx.along), level)
