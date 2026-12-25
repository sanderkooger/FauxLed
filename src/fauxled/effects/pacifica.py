"""Pacifica: gentle ocean waves in blue and green, which run through each other both ways.

The light of all of them swells and sinks a little, every five seconds. Where the waves meet, they
have white crests. WLED calls the second slider "Angle", and its old wiki "Intensity of waves". Here
it is how high they are: at 0 the sea is calm, and only its colours move.

WLED presets the palette Atlantica, and so does the palette "Default" here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, WLED's issue 790 about its colours, and the timing of the previews
"""

from math import sin, tau

from fauxled.color import BLACK, RGB, WHITE, mix
from fauxled.effect import Context, effect

# How long each wave is, in pixels, and the time in which it runs on by its length. Those with a
# length below 0 run to the start.
WAVES = (13, 6100), (-9, 4900), (6, 3700)
COLORS = (23, 13_000), (-15, 17_000)  # the same for the colours
SWELL, SWELL_MS = 0.04, 5200
CALM, WAVE = 0.72, 0.2  # how light the sea is without waves, and how much more they give
FOAM = 0.86  # the light from which on it gets white
LEAST = 0.4


def _waves(ctx: Context, waves: tuple[tuple[int, int], ...]) -> float:
    """Return how high the water stands at the pixel, from -1 to 1."""
    heights = (sin(tau * (ctx.x / length - ctx.t / ms)) for length, ms in waves)
    return sum(heights) / len(waves)


@effect("FX_MODE_PACIFICA", default_palette="Atlantica")
def pacifica(ctx: Context) -> RGB:
    """Give the crests more light and the troughs less."""
    light = CALM + SWELL * sin(tau * ctx.t / SWELL_MS)
    light += WAVE * _waves(ctx, WAVES) * ctx.intensity / 128
    water = ctx.palette(0.5 + 0.5 * _waves(ctx, COLORS))
    return mix(mix(BLACK, water, max(light, LEAST)), WHITE, min(4 * (light - FOAM), 0.7))
