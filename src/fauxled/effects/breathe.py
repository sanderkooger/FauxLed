"""Breathe: the palette swells out of the second colour, sinks back into it and rests.

The palette never disappears completely, so the strip does not go dark between two breaths.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from math import pi, sin

from fauxled.color import RGB, mix
from fauxled.effect import Context, effect

CYCLE_MS = 2400
BREATH = 0.8  # the part of a cycle that is not rest
LEAST = 0.15  # how much of the palette is left at rest


@effect("FX_MODE_BREATH")
def breathe(ctx: Context) -> RGB:
    """Follow half a sine wave and then stay at the lowest level."""
    phase = ctx.t / CYCLE_MS % 1
    swell = sin(pi * phase / BREATH) if phase < BREATH else 0.0
    return mix(ctx.color2, ctx.palette(ctx.along), LEAST + (1 - LEAST) * swell)
