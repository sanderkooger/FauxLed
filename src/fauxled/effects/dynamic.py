"""Dynamic: every pixel has a random colour of the palette, and at each step some get another one.

The intensity is how many pixels change at a step: one at 0, half of them at 128, as in WLED's
preview, and all at 255. WLED's old wiki has only two cases: one pixel below 128, and all of them
from there on. With "Smooth" they fade over instead of changing at once.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the previews
"""

from math import floor

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect

STEP_MS = 1900
FADE = 0.55  # of a step


@effect("FX_MODE_DYNAMIC", default_palette="Rainbow")
def dynamic(ctx: Context) -> RGB:
    """Fade only if the user wants it."""
    return changing(ctx, smooth=ctx.check1)


def changing(ctx: Context, *, smooth: bool) -> RGB:
    """Look up the colour of this step, and for a fade that of the step before."""
    step, progress = divmod(ctx.t / STEP_MS, 1)
    color = _color(ctx, step)
    return crossfade(_color(ctx, step - 1), color, progress / FADE) if smooth else color


def _color(ctx: Context, step: float) -> RGB:
    """Return the colour of the pixel at a step.

    In a round every pixel changes once, each at a moment of its own.
    """
    rounds = step * max(ctx.intensity / 255, 1 / ctx.length)
    number = floor(rounds)
    if number + ctx.random(number, ctx.x, 0) > rounds:
        number -= 1  # its moment is still to come
    return ctx.palette(ctx.random(number, ctx.x, 1))
