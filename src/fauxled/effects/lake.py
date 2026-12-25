"""Lake: calm waves of light swing to and fro, and the whole lake slowly rises and falls.

Two waves lie over each other, 11 and 17 pixels long. The higher the water is at a pixel, the more
light it gives and the further along the palette its colour lies. The deepest places are dark.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its previews
"""

from math import cbrt, sin, tau

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect

LEVEL = 0.35  # the height of the water, from 0 to 1, when all is calm
TIDE, TIDE_MS = 0.14, 4000  # how much it rises and falls, and how long it takes for both
WAVE = 0.23  # how high a wave is
WAVES = (11, 4300), (17, 3750)  # how long each is, and the time in which it swings there and back
SWING = 0.25  # how far to each side, in waves


@effect("FX_MODE_LAKE", default_palette="Party", idle=("color1",))
def lake(ctx: Context) -> RGB:
    """Work out how high the water is, and give the pixel as much light."""
    height = LEVEL + TIDE * sin(tau * ctx.t / TIDE_MS)
    for length, swing_ms in WAVES:
        place = ctx.x / length + SWING * sin(tau * ctx.t / swing_ms)
        height += WAVE * sin(tau * place)
    height = max(height, 0.0)
    return mix(BLACK, ctx.palette(height), min(cbrt(height), 3 * height))
