"""Wipe Random: like Wipe, but every pass brings a new random colour from the palette.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect
from fauxled.effects.wipe import PASS_MS, reached


def random_color(ctx: Context, number: int) -> RGB:
    """Return the random colour with this number, for colours that follow each other.

    Steps of the golden ratio visit the whole palette evenly. The random part is small enough to
    keep two colours that follow each other at least 0.18 of the palette apart.
    """
    position = ctx.random(0) + 0.618 * number + 0.2 * ctx.random(1, number)
    return ctx.palette(position, moving=True)


@effect("FX_MODE_COLOR_WIPE_RANDOM", default_palette="Rainbow")
def wipe_random(ctx: Context) -> RGB:
    """Wipe the colour of this pass over the colour of the one before."""
    number, progress = divmod(ctx.t / PASS_MS, 1)
    changed = reached(ctx.x, ctx.length, progress, 1)
    return crossfade(random_color(ctx, int(number) - 1), random_color(ctx, int(number)), changed)
