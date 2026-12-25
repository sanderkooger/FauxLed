"""Wipe: the palette replaces the second colour pixel by pixel, then the other way round.

Both passes run from the start to the end. The intensity is how soft the moving edge is: sharp at 0,
one pixel wide at 128 and two at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect

PASS_MS = 9000


def reached(x: int, length: int, progress: float, softness: float) -> float:
    """Return how far a pixel has changed when a pass has made this much progress, all 0-1.

    ``softness`` is the width of the edge in pixels. The time between two pixels is always the same,
    and so is the time from the last pixel to the first one of the next pass.
    """
    front = progress * (length + max(softness - 1, 0))
    return min(max((front - x) / softness, 0.0), 1.0)


def edge(intensity: int) -> float:
    """Return the width of the moving edge in pixels."""
    return max(intensity, 1) / 128


@effect("FX_MODE_COLOR_WIPE")
def wipe(ctx: Context) -> RGB:
    """Wipe the palette on in even passes and off in odd ones."""
    number, progress = divmod(ctx.t / PASS_MS, 1)
    changed = reached(ctx.x, ctx.length, progress, edge(ctx.intensity))
    return crossfade(ctx.color2, ctx.palette(ctx.along), 1 - changed if number % 2 else changed)
