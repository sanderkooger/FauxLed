"""Random Colors: the whole strip fades to a new random colour of the palette now and then.

"Fade time" is the part of the time that it takes: a fifth at 128, and twice as much for every 64
steps.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect, scale
from fauxled.effects.wipe_random import random_color

COLOR_MS = 6700
FADE = 0.2  # of that time


@effect("FX_MODE_RANDOM_COLOR", default_palette="Rainbow")
def random_colors(ctx: Context) -> RGB:
    """Fade to the next colour first and then stay there."""
    number, progress = divmod(ctx.t / COLOR_MS, 1)
    faded = progress / (FADE * scale(ctx.intensity))
    return crossfade(random_color(ctx, int(number) - 1), random_color(ctx, int(number)), faded)
