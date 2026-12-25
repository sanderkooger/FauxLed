"""Stream: bands of random colours flow along the strip, to its end.

"Zone size" makes the bands narrower, as WLED's old wiki says: they are 32 pixels wide at 0, 8 at
128 and 2 at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the preview
"""

from fauxled.color import RGB, cover
from fauxled.effect import Context, effect, scale
from fauxled.effects.wipe_random import random_color

STEP_MS = 400  # the time in which a band flows on by a pixel
WIDTH = 8


@effect("FX_MODE_RUNNING_RANDOM", default_palette="Rainbow")
def stream(ctx: Context) -> RGB:
    """Look up which band is at the pixel, and how much of the pixel the next one covers."""
    width = WIDTH / scale(ctx.intensity)
    number, into = divmod((ctx.x - ctx.t / STEP_MS) / width, 1)
    band, next_ = random_color(ctx, int(number)), random_color(ctx, int(number) + 1)
    return cover(next_, band, (1 - into) * width)
