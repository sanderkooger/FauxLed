"""Tri Fade: the whole strip fades from the first colour to the second, to the third and back.

A palette takes the place of the third colour, which is black until somebody chooses one.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect

FADE_MS = 1330  # from one colour to the next


@effect("FX_MODE_TRICOLOR_FADE")
def tri_fade(ctx: Context) -> RGB:
    """Fade at an even pace, without a rest."""
    number, progress = divmod(ctx.t / FADE_MS, 1)
    colors = ctx.color1, ctx.color2, ctx.palette_or(ctx.color3)
    now = int(number % 3)
    return crossfade(colors[now], colors[(now + 1) % 3], progress)
