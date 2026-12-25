"""Chase Flash: two pixels flash in the second colour, and with every flash they move on by one.

The rest of the strip shows the palette. In WLED's preview they move about four times a second. Here
the steps are longer, so that a strip does not flash more than three times a second at the default
speed.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect, scale
from fauxled.effects.strobe import FLASH_MS

STEP_MS = 360


def flash_step(ctx: Context) -> tuple[int, bool]:
    """Return how often the pixels have moved on, and whether they are flashing now."""
    step, into = divmod(ctx.t, STEP_MS)
    # A flash is as long at any speed, as long as there is time for the pause that makes it one.
    return int(step), into < min(FLASH_MS * scale(ctx.speed), STEP_MS * 2 / 3)


def in_pair(ctx: Context, step: int) -> bool:
    """Return whether this is one of the two pixels whose turn it is."""
    return (ctx.x - step) % ctx.length < 2


@effect("FX_MODE_CHASE_FLASH")
def chase_flash(ctx: Context) -> RGB:
    """Light the pair up at the start of each step."""
    step, flashing = flash_step(ctx)
    return ctx.color2 if flashing and in_pair(ctx, step) else ctx.palette(ctx.along)
