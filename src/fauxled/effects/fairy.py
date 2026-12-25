"""Fairy: every pixel has a random colour of the palette, and some of them keep going out shortly.

"# of flashers" is how many go out: every eighth pixel at 0, every fifth at 128, as in WLED's
preview, and every second at 255. The second colour shows while they are out.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the timing of its preview
"""

from fauxled.color import RGB, crossfade
from fauxled.effect import Context, effect

TURN_MS = 1500  # in each, a flasher goes out once; longer than in WLED, so that less flashes
SHORTEST_MS, LONGEST_MS = 300, 600  # how long that takes, with the time to go out and come back
FADE_MS = 90


@effect("FX_MODE_FAIRY")
def fairy(ctx: Context) -> RGB:
    """Let a flasher go out at a random moment of each turn."""
    color = ctx.palette(ctx.random(0, ctx.x))
    if ctx.x % (2 + (255 - ctx.intensity) // 42):
        return color
    turn, progress = divmod(ctx.t / TURN_MS + ctx.random(1, ctx.x), 1)
    length = SHORTEST_MS + (LONGEST_MS - SHORTEST_MS) * ctx.random(2, ctx.x, int(turn))
    since = progress * TURN_MS - (TURN_MS - length) * ctx.random(3, ctx.x, int(turn))
    return crossfade(color, ctx.color2, min(since, length - since) / FADE_MS)
