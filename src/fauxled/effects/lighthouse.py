"""Lighthouse: a dot runs to the end of the strip again and again, and its trail fades slowly.

At a "Fade rate" of 128, half of the light is left when the dot comes round again. For every 64
steps more, the trail fades twice as fast.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its previews
"""

from fauxled.color import RGB, cover, crossfade
from fauxled.effect import Context, effect, scale

LAP_MS = 1970
TRAIL_MS = 3900


def trail(ctx: Context, since: float, step_ms: float, before: float) -> RGB:
    """Return the colour of a pixel that a dot reached so long ago.

    The dot takes ``step_ms`` to cover the pixel. ``before`` is how long it came after the last one.
    """
    color = ctx.palette(ctx.along)
    life = TRAIL_MS / scale(ctx.intensity)
    if since < step_ms:  # it is still arriving and covers what the dot before it has left
        return cover(
            crossfade(color, ctx.color2, (before - step_ms) / life), color, since / step_ms
        )
    return crossfade(color, ctx.color2, (since - step_ms) / life)


@effect("FX_MODE_COMET")
def lighthouse(ctx: Context) -> RGB:
    """Work out when the dot came by last."""
    step_ms = LAP_MS / max(ctx.length, 2)  # so that a single pixel gets darker between two laps
    return trail(ctx, (ctx.t - ctx.x * step_ms) % LAP_MS, step_ms, LAP_MS)
