"""Railway: every other pixel has one colour and those between them another, and they swap them.

The two colours are the ends of the palette. WLED presets "* Colors 1&2", so these are the first and
the second one. On its way from one to the other, a pixel goes through the whole palette, so
half-way all pixels look alike. "Smoothness" is how much of the time they are on their way: they
swap at once at 0, take half of the time at 128 and never rest at 255.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, WLED's issue 3070 about the palette, and the timing of the previews
"""

from fauxled.color import RGB
from fauxled.effect import Context, effect

SWAP_MS = 5500  # from one swap to the next


@effect("FX_MODE_RAILWAY", default_palette="* Colors 1&2")
def railway(ctx: Context) -> RGB:
    """Rest at one end of the palette, and then go to the other one."""
    swaps, phase = divmod(ctx.t / SWAP_MS, 1)
    share = ctx.intensity / 255
    way = max(phase - (1 - share), 0) / share if share else 0.0
    from_the_end = (int(swaps) + ctx.x) % 2
    return ctx.palette(1 - way if from_the_end else way)
