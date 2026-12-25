"""Aurora: soft waves of light swell, drift along the strip and fade away, like northern lights.

Each wave has its own colour, width, speed and direction, and where waves meet, their light adds up.
The intensity is how many there are at a time: one at 0, nine at 128 and 16 at 255. With the
palette "Default", they take their colours from the palette Aurora, as WLED presets it.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the "List of effects and
palettes" in WLED's old wiki, and the timing of the preview
"""

from math import copysign, pi, sin

from fauxled.color import RGB, linear_to_rgb, rgb_to_linear
from fauxled.effect import Context, effect

LIFE_MS = 4000  # the shortest life of a wave; the longest is twice as long
GOLDEN = 0.618034  # its multiples, without their whole part, are spread evenly from 0 to 1
DIGITS = 1, 1e3, 1e6, 1e9, 1e12
GAMMA = 2.2  # half of a level is about a fifth of the light


@effect("FX_MODE_AURORA", default_palette="Aurora", idle=("color1", "color2", "color3"))
def aurora(ctx: Context) -> RGB:
    """Add up the light of all waves that reach the pixel."""
    red = green = blue = 0.0
    for wave in range(1 + ctx.intensity // 16):
        spread = wave * GOLDEN % 1  # so that they neither come nor go together
        life, age = divmod(ctx.t / LIFE_MS / (1 + spread) + spread, 1)
        # Every three digits of a random number are one too. Five of them would take far longer.
        number = ctx.random(wave, int(life))
        speed, place, size, strength, color = (number * digits % 1 for digits in DIGITS)

        way = 2 * speed - 1 + copysign(0.5, speed - 0.5)  # in strips, for its whole life
        middle = (0.1 + 0.8 * place + way * (age - 0.25)) * ctx.length
        reach = 1 + (0.08 + 0.16 * size) * ctx.length
        near = 1 - abs(ctx.x + 0.5 - middle) / reach
        if near > 0:
            level = ((0.3 + 0.6 * strength) * sin(pi * age) * near) ** GAMMA
            light = rgb_to_linear(ctx.palette(color))
            red += level * light[0]
            green += level * light[1]
            blue += level * light[2]
    return linear_to_rgb(red, green, blue).color
