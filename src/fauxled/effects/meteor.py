"""Meteor: a bright head runs to the end of the strip again and again, and its trail crumbles away.

- "Trail": how long it is: a third of the strip at 128, and twice as long for every 64 steps.
- "# of Meteors": one at 0, and one more for every 32 steps, at even distances. Each has a part of
  the strip for its head and its trail, of two pixels at least. From five on, they get slower, so
  that less flashes.
- "Gradient": the trail goes through the palette, from its end to its start, instead of going dark.
- "Slow": they run ten times as slow. WLED does not say how much slower they are.
- "Smooth": the trail fades evenly and lasts longer than a lap, which takes nearly twice as long.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, WLED's pull request 5758 about
"# of Meteors" and "Slow", with its pictures, and the timing of the previews
"""

from fauxled.color import BLACK, RGB, cover, mix
from fauxled.effect import Context, effect, scale
from fauxled.effects.rainbow_runner import covered

LAP_MS = 1670
LEAST_MS = 400  # from one meteor to the next on a pixel
SLOW, SMOOTH = 10, 1.8  # how much longer a lap takes with these options
# As parts of the way from one meteor to the next:
HEAD = 1 / 8
TRAIL, SMOOTH_TRAIL = 0.35, 1.5


@effect("FX_MODE_METEOR", default_palette="Party")
def meteor(ctx: Context) -> RGB:
    """Find out which meteor came by last, and lay its head over what is left of a trail."""
    many = min(1 + ctx.custom1 // 32, max(ctx.length // 2, 1))
    apart = max(ctx.length, 2) / many  # in pixels; a single bulb is the first of two
    lap_ms = max(LAP_MS / many, LEAST_MS)
    lap_ms *= (SLOW if ctx.check2 else 1) * (SMOOTH if ctx.check3 else 1)
    number, way = divmod(ctx.t / lap_ms - ctx.x / apart, 1)

    def trail(number: int, gone: float) -> RGB:
        """Return what a meteor has left on the pixel when its head is so many pixels further."""
        life = SMOOTH_TRAIL if ctx.check3 else TRAIL * (0.2 + 1.6 * ctx.random(number, ctx.x))
        left = max(1 - gone / (life * scale(ctx.intensity) * apart), 0)
        return ctx.palette(left) if ctx.check1 else mix(BLACK, ctx.palette(ctx.along), left)

    front = way * apart  # how far the meteor has got past the start of the pixel
    head = max(HEAD * apart, 1)
    if front > head:
        under = trail(int(number), front - head)
    else:  # its own trail has not begun yet
        under = trail(int(number) - 1, front - head + apart)
    return cover(under, trail(int(number), 0), covered(front, head), mix)
