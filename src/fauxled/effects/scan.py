"""Scan: a block of light wanders from the start of the strip to its end and back.

"# of dots" is the length of the block: one pixel at 0, a quarter of the strip more at 128 and half
of it more at 255. The second colour lies around the block. "Overlay" leaves it out: WLED then shows
the segment below, and as a strip here has none, it stays dark. WLED also offers a third colour, but
nothing shows what for, so here it does nothing.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import BLACK, RGB, cover
from fauxled.effect import Context, effect

PASS_MS = 9600  # from one end to the other


def block_ends(ctx: Context) -> tuple[float, float]:
    """Return where the block begins and where it ends, in pixels from the start of the strip."""
    length = min(1 + ctx.length * ctx.intensity / 512, ctx.length)
    way = 1 - abs(ctx.t / PASS_MS % 2 - 1)  # to 1 and back to 0
    start = way * (ctx.length - length)
    return start, start + length


def between(x: int, start: float, end: float) -> float:
    """Return which part of a pixel lies between two places on the strip."""
    return max(min(x + 1, end) - max(x, start), 0.0)


@effect("FX_MODE_SCAN", idle=("color3",))
def scan(ctx: Context) -> RGB:
    """Let the block show the palette where it is."""
    background = BLACK if ctx.check2 else ctx.color2
    return cover(background, ctx.palette(ctx.along), between(ctx.x, *block_ends(ctx)))
