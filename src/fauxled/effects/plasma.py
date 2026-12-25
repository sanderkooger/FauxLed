"""Plasma: soft bubbles of light sway to and fro, melt together and part again.

They come from two waves that lie over each other, 18 and 12 pixels long. The higher these are at a
pixel, the more light it gives and the further along the palette its colour lies. It is dark between
the bubbles.

- "Phase": how short the waves are, and so how many bubbles there are: twice as many for every 64
  steps.
- The intensity is how bright the bubbles are: twice as bright for every 64 steps, up to the full
  light of the lamps.

In WLED's previews, the waves are twice as long. That would be too much for a few bulbs.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's pull requests 600 about
the waves and 619 about the dark, the "List of effects and palettes" in WLED's old wiki, and the
timing of the previews
"""

from math import cbrt, sin, tau

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect, scale

WAVES = (18, 7900), (12, 6700)  # how long each is, and the time in which it sways there and back
SWAY = 0.3  # how far to each side, in waves
LEVEL, WAVE = 0.34, 0.36  # how high it is without waves, from 0 to 1, and how high each of them


@effect("FX_MODE_PLASMA")
def plasma(ctx: Context) -> RGB:
    """Work out how high the waves are, and give the pixel as much light."""
    height = LEVEL
    for length, sway_ms in WAVES:
        place = ctx.x / length * scale(ctx.speed) + SWAY * sin(tau * ctx.t / sway_ms)
        height += WAVE * sin(tau * place)
    light = max(height, 0.0) * scale(ctx.intensity)
    return mix(BLACK, ctx.palette(height), min(cbrt(light), 3 * light))
