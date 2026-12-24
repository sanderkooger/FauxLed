"""Color Clouds: soft clouds of light that slowly change shape and colour, with dark sky between.

- Speed: how fast the clouds change shape.
- Intensity: how fast they change colour.
- "Clouds": how many there are, from one that fills the strip to one for every pixel.
- "Colors": how much their colours differ, from not at all to the whole palette and more.
- "Distance": how much sky there is between them.
- "Cozy": the sky stays dimly lit.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and the look of its preview
"""

from fauxled.color import BLACK, RGB, mix
from fauxled.effect import Context, effect, scale

SHAPE_MS = 1600  # the time in which the clouds take on another shape
COLOR_MS = 2000  # the time in which the differences between their colours change
ROUND_MS = 20_000  # the time in which all of them together go through the palette


@effect("FX_MODE_COLORCLOUDS", default_palette="Party")
def color_clouds(ctx: Context) -> RGB:
    """Cut the clouds out of one field of noise and colour them with another."""
    x = ctx.x * ctx.custom1 / 145  # at WLED's default of 48, a cloud is a few pixels wide
    sky = ctx.custom3 / 38  # at WLED's default of 12, about a quarter of the strip is dark
    density = (ctx.random.noise(0, x, ctx.t / SHAPE_MS) - sky) / (0.5 - sky / 2)
    if ctx.check3:
        density = max(density, 0.3)
    if density <= 0:
        return BLACK
    change = ctx.strip_t * scale(ctx.intensity)
    variety = ctx.custom2 / 64 * ctx.random.noise(1, x / 6, change / COLOR_MS)
    return mix(BLACK, ctx.palette(change / ROUND_MS + variety, moving=True), density)
