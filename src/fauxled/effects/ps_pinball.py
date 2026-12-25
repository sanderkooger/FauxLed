"""PS Pinball: balls are shot in from the start of the strip, roll back and bounce.

A ball that is fast enough leaves at the end. One that comes back bounces at the start until it has
hardly any speed left, and drops out there.

- "Bounce": how much speed a ball keeps when it bounces.
- "Size": from one pixel to an eighth of the strip more, and up to nine.
- "Blur": how long the tail of a ball is.
- "Gravity": how strongly the balls are pulled back. At 0 all of them get to the end.
- "Collide": the balls bounce off each other.
- "Rolling": nothing pulls at the balls. They roll to and fro between the ends and never stop.
- "Position Color": the colour depends on the place on the strip. Otherwise every ball has its own.

Source: WLED's effect list, https://kno.wled.ge/features/effects/, the look of its preview, and
WLED's pull request 4506 about the effects that it can replace, such as Rolling Balls
"""

from collections.abc import Iterable
from math import copysign, inf

from fauxled.color import RGB, added
from fauxled.effect import Context, Step, effect
from fauxled.particles import (
    STEP_MS,
    Particle,
    Particles,
    bounced,
    flare,
    lost,
    moved,
    pushed,
    size,
)

SHOT_MS = 1200  # from one ball to the next
APPEAR_MS = 200
SLOWEST, FASTEST = 0.5, 0.9  # when it is shot, in strips per second
ROLL = 0.4  # how fast a ball rolls compared with one that is shot
RECOVER_MS = 500  # in which a rolling ball gets its speed back
TIRED = 0.3  # strips per second; a ball that comes back more slowly than this drops out
SECONDS = STEP_MS / 1000


def step(now: Step, particles: Particles) -> Iterable[Particle]:
    """Let the balls roll and bounce, and shoot a new one if there is room for it."""
    settings, length = now.settings, now.length
    width, rolling = size(settings.custom1, length), settings.check2
    keeps = 0.35 + 0.45 * settings.intensity / 255
    slower = 0.0 if rolling else settings.custom3 / 31 * length * SECONDS
    slowest = ROLL * SLOWEST * length
    balls: list[Particle] = []
    for x, v, tail, age, hue, kind in moved(particles, settings.custom2):
        v -= slower
        if rolling:
            if abs(v) < slowest:  # because others were in its way
                v += copysign(slowest * STEP_MS / RECOVER_MS, v)
            v = bounced(x, v, 0, length - 1)
        elif x >= 0 and v < -TIRED * length:
            v = bounced(x, v, 0, inf, keeps)
        ball = x, v, tail, age, hue, kind
        if not lost(ball, length, width):
            balls.append(ball)

    if len(balls) < 2 + length // 20 and now.due(SHOT_MS):
        v = (SLOWEST + (FASTEST - SLOWEST) * now.random(0, now.number)) * length
        hue = now.random(1, now.number)
        if rolling:
            balls.append((0.0, v * ROLL, 0.0, 0.0, hue, 0))
        else:  # It comes in from outside, so it need not appear.
            balls.append((-(width + 1) / 2, v, -(width + 1) / 2, APPEAR_MS, hue, 0))
    if not settings.check1:
        return balls
    if rolling:
        return pushed(balls, width, 1.0, 0, length - 1)
    return pushed(balls, width, keeps)


@effect("FX_MODE_PSPINBALL", default_palette="Party", step=step)
def ps_pinball(ctx: Context) -> RGB:
    """Add up the light of the balls."""
    lights = []
    for (x, _, _, age, hue, _), part in ctx.near(size(ctx.custom1, ctx.length), ctx.custom2):
        color = ctx.palette(x / ctx.length) if ctx.check3 else ctx.palette(hue, moving=True)
        lights.append((color, part * flare(age + ctx.lag, APPEAR_MS)))
    return added(ctx.color2, lights)
