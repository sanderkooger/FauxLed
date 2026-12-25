"""TV Simulator: the light that a television throws into a dark room, in one colour everywhere.

A picture stays for a quarter of a second up to two and a half. One in three comes with a hard cut,
and the others fade in. WLED takes its colours from films. Here they are random ones, about as pale
and as dark as in its preview. WLED also offers an intensity, but does not say what for, and a
palette, but its preview does not show it, so both do nothing here.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, what the author of the effect
wrote about it in WLED's pull request 1548, and the look of the preview
"""

from fauxled.color import HSV, RGB, hsv_to_rgb, mix
from fauxled.effect import Context, effect

SCENE_MS = 1350  # each has one cut
LATE = 0.8  # of a scene, at most, until its cut comes
HARD = 1 / 3


@effect("FX_MODE_TV_SIMULATOR", idle=("intensity", "palette"))
def tv_simulator(ctx: Context) -> RGB:
    """Show the picture of the last cut, or fade over to it."""
    scene = int(ctx.t // SCENE_MS)
    if ctx.t < _cut(ctx, scene):
        scene -= 1
    picture = _picture(ctx, scene)
    if ctx.random(1, scene) < HARD:
        return picture
    begin, end = _cut(ctx, scene), _cut(ctx, scene + 1)
    seen = (ctx.t - begin) / (end - begin)
    return mix(_picture(ctx, scene - 1), picture, seen / max(ctx.random(2, scene), seen, 0.01))


def _cut(ctx: Context, scene: int) -> float:
    return (scene + LATE * ctx.random(0, scene)) * SCENE_MS


def _picture(ctx: Context, scene: int) -> RGB:
    hue, saturation, light = (ctx.random(channel, scene) for channel in (3, 4, 5))
    return hsv_to_rgb(HSV(360 * hue, 20 + 50 * saturation, 20 + 65 * light))
