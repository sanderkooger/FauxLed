"""Fireworks: sparks in random colours light up here and there, glow on their neighbours and fade.

"Frequency" is how often a pixel has a spark: every 8 seconds at WLED's default of 192, and twice or
half as often for every 64 steps up or down. WLED's preview has far fewer sparks per pixel; at that
rate a strip of a few bulbs would be dark most of the time. WLED shows no speed slider here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, and how its preview fades
"""

from fauxled.color import RGB, mix
from fauxled.effect import Context, effect, scale

SLOT_MS = 4000  # each pixel can have one spark in every slot
LIFE_MS = 3200
GLOW = 0.2  # how bright the pixels beside a spark get
GLOW_RISE_MS = 250
GLOW_LIFE_MS = 1700


@effect("FX_MODE_FIREWORKS", default_palette="Rainbow", idle=("color1",))
def fireworks(ctx: Context) -> RGB:
    """Lay the sparks on and beside this pixel over the second colour, the newest on top."""
    slot = int(ctx.t // SLOT_MS)
    chance = scale(ctx.intensity) * SLOT_MS / 16_000
    sparks = []
    for x in range(max(ctx.x - 1, 0), min(ctx.x + 2, ctx.length)):
        for number in (slot - 1, slot):  # a spark of the slot before can still be alive
            if ctx.random(number, x, 0) < chance:
                age = ctx.t - (number + ctx.random(number, x, 1)) * SLOT_MS
                brightness = _spark(age) if x == ctx.x else _glow(age)
                sparks.append((-age, brightness, ctx.random(number, x, 2)))
    color = ctx.color2
    for _, brightness, position in sorted(sparks):
        color = mix(color, ctx.palette(position), brightness)
    return color


def _spark(age: float) -> float:
    return (1 - age / LIFE_MS) ** 2 if 0 <= age < LIFE_MS else 0.0


def _glow(age: float) -> float:
    fade = (GLOW_LIFE_MS - age) / (GLOW_LIFE_MS - GLOW_RISE_MS)
    return GLOW * max(min(age / GLOW_RISE_MS, fade), 0.0)
