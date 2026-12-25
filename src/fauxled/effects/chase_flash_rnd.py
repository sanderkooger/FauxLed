"""Chase Flash Rnd: like Chase Flash, but the pair leaves a new random colour behind on every lap.

It flashes in the first colour, and the second one lies ahead of it. WLED's preview looks like that
on the first lap, and it shows no other. WLED's effect list says that the pair flashes in random
colours.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect
from fauxled.effects.chase_flash import flash_step, in_pair
from fauxled.effects.wipe_random import random_color


@effect("FX_MODE_CHASE_FLASH_RANDOM", default_palette="Rainbow")
def chase_flash_rnd(ctx: Context) -> RGB:
    """Colour the pixels that had their turn on this lap."""
    step, flashing = flash_step(ctx)
    if flashing and in_pair(ctx, step):
        return ctx.color1
    lap, place = divmod(step, ctx.length)
    return random_color(ctx, lap) if ctx.x <= place else ctx.color2
