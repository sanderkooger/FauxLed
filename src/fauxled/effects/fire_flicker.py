"""Fire Flicker: every pixel flickers a little on its own, like embers.

The intensity is how dark a pixel can get: a tenth at 128, and a fifth at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the preview
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect

STEP_MS = 170


@effect("FX_MODE_FIRE_FLICKER")
def fire_flicker(ctx: Context) -> RGB:
    """Dim the pixel by another random part in every step."""
    darkness = ctx.intensity / 1280 * ctx.random(int(ctx.t // STEP_MS), ctx.x)
    return mix(BLACK, ctx.palette(ctx.along), 1 - darkness)
