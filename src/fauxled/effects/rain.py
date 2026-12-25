"""Rain: drops in random colours light up here and there, fall to the start of the strip and fade.

"Spawning rate" is how often a pixel gets a new drop: every 16 seconds at 128, and twice as often
for every 64 steps, as in Fireworks. In WLED's old preview the drops go to the end. WLED turned them
round later, because on a strip that hangs from its end they fell upwards.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's issue 1147 about the
direction, and the look of the previews
"""

from fauxled.color import RGB, mix
from fauxled.effect import Context, effect, scale
from fauxled.effects.fireworks import SLOT_MS

STEP_MS = 300  # the time in which a drop falls by a pixel
LIFE_MS = 2400
REACH = 2  # how far from its middle a drop still glows, in pixels


@effect("FX_MODE_RAIN")
def rain(ctx: Context) -> RGB:
    """Lay the drops that are near this pixel over the second colour, one after the other."""
    color = ctx.color2
    slot = int(ctx.t // SLOT_MS)
    chance = scale(ctx.intensity) * SLOT_MS / 16_000
    highest = ctx.x + REACH + LIFE_MS // STEP_MS  # a drop from higher up does not get here
    for x in range(max(ctx.x - REACH + 1, 0), min(highest, ctx.length)):
        for number in (slot - 1, slot):  # a drop of the slot before can still be falling
            if ctx.random(number, x, 0) < chance:
                age = ctx.t - (number + ctx.random(number, x, 1)) * SLOT_MS
                near = 1 - abs(x - age / STEP_MS - ctx.x) / REACH
                if 0 <= age < LIFE_MS and near > 0:
                    drop = ctx.palette(ctx.random(number, x, 2))
                    color = mix(color, drop, near * (1 - age / LIFE_MS))
    return color
