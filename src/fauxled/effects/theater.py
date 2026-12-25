"""Theater: single lights with dark pixels between them move along like those of a cinema sign.

"Gap size" is the number of pixels between two lights: 2 at 0, as WLED describes it, 10 at 128 as in
its preview, and 17 at 255. On a strip that is shorter than that, no pixel is lit now and then.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, cover
from fauxled.effect import Context, effect
from fauxled.effects.rainbow_runner import covered

STEP_MS = 175  # the time a light takes from one pixel to the next


def light(ctx: Context) -> float:
    """Return which part of the pixel a light covers."""
    gap = 2 + ctx.intensity // 16
    return covered((ctx.t / STEP_MS - ctx.x) % (1 + gap), 1)


@effect("FX_MODE_THEATER_CHASE")
def theater(ctx: Context) -> RGB:
    """Let the lights show the palette where they are."""
    return cover(ctx.color2, ctx.palette(ctx.along), light(ctx))
