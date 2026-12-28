# ADR 0019: northern lights, made of fades

Date: 26 December 2026 · Status: accepted · Scope: `src/fauxled/natives/aurora.py` and `aurora_2.py`

*Amended on 28 December 2026:* WLED's effect Aurora is removed
([ADR 0024](0024-the-legacy-family-is-removed.md)). The two native ones keep their names, so that
nobody has to change an automation for that. [ADR 0025](0025-the-tick-model.md) has rebuilt them.
They still are a slow sky with two swells that drift against each other, in the widths given below,
and still leave nothing to chance. But a light looks at the sky once in every tick, together with
all others. The sky repeats itself after 240 ticks, in which its swells come by 5 and 7 times, or 7
and 11 times in Aurora 2. The colours no longer have a swell of their own: they pass from light to
light like those of Runner Wave, and go to and fro through the palette 4 times, or 6 times. The
numbers in the tables are about versions up to 0.6.0, and nothing checks them any more.

## Decision

1. **An aurora is a slow sky, and a light only looks at it now and then.** It fades evenly to what
   it will see next. The sky is so slow that this comes very close to a picture with sixty frames a
   second.
2. **The sky has three swells**: two of light, which run against each other, and a slower one that
   leads the colours to and fro through the palette.
3. **It repeats itself after 64 looks.** Nothing about it is left to chance.
4. **There are two of them, which differ in how lively they are and in their palette.** Aurora 2 is
   the livelier one.
5. **They are called "Aurora (native)" and "Aurora 2 (native)"**, because WLED has an effect called
   Aurora. That one is shown as L-Aurora, but the plain name still leads to it, and always will
   ([ADR 0020](0020-the-legacy-prefix.md#the-names-of-native-effects)).

Knots and spots are explained in [ADR 0014](0014-knots-and-seconds-per-spot.md).

## Why

Can an effect that everybody knows as a flowing picture be made of a few fades? That was the
question. If it can, no light has to keep up with frames for it: it needs a command every four
seconds, and does the rest by itself.

Nothing about the two is taken from WLED but the palettes. The sky is what this record describes,
and nobody has looked at how WLED does it.

## The sky

Every swell is a sine wave that drifts along the strip. A look is a knot, so between two of them
lies the time of one fade.

| | Aurora: comes by in 64 looks | Aurora 2 | Its width, in spots |
|---|---|---|---|
| The first swell of light | 5 times | 7 times | 5 |
| The second one, which runs the other way | 7 times | 11 times | 8 |
| The one of the colours | 3 times | 5 times | 13 |

- **What drifts also fades away.** The brightness is the sum of two swells that run through each
  other. Where they meet, there is light. It moves on with them, and goes out as they part. With
  both of them running the same way, one saw a chain of lights that ran along the strip.
- **The numbers have no common divisor**, so nothing repeats itself any earlier. At the usual pace,
  one round takes four and a quarter minutes on five lights.
- **At least six looks for every swell.** On the crest of a swell, an even fade cuts off the most.
  With six looks, that is 14 % of its height, and with nine 6 %. The quickest swell of Aurora comes
  by once in nine looks, and that of Aurora 2 once in six.
- **A swell is never narrower than five spots**, unless somebody asks for it. With fewer lights for
  each of them, one cannot see where it goes.
- **How fast it drifts.** On five lights at the usual pace, the swells cover between 0.1 and 0.35
  spots a second. We had thought of 0.1 to 0.3 hertz for them at first. But then a swell would come
  by every three to ten seconds, and nobody can follow that with fades of four.

**Every light looks at its own moment**, spread evenly over a fade
([ADR 0018](0018-the-native-catalogue.md#the-new-effects)). So the commands come one by one.

| Control | What it does here |
|---|---|
| Seconds per spot | How long a fade lasts. On more than twenty lights, it lasts two or three times as long, so that the network can carry it, and the sky is slower by as much. |
| Softness | With less of it, the light has steeper edges, and is dark or bright for longer. It stops at 50 %, because fades could not follow anything steeper. |
| Depth | How dark it gets between two swells |
| Width | How many spots the first swell covers. The others grow with it. |
| Direction | Where the first swell drifts. Back and forth would mean nothing, as there always is one that runs the other way. |

## How close it comes

Simulated bulbs have played one round of each at four seconds per spot. Sixty times a second, what
they showed was compared with the sky itself. The distances are in Oklab, in which black and white
are 1 apart, and 0.1 is
[what we call visible](0008-frame-rate-and-load.md#what-a-lower-rate-does-to-the-picture):

| | Lights | Commands a second | On average | For 95 % of the time, at most | At worst |
|---|---|---|---|---|---|
| Aurora (native) | 5 | 1.25 | 0.01 | 0.03 | 0.09 |
| Aurora (native) | 50 | 4.17 | 0.01 | 0.03 | 0.08 |
| Aurora 2 (native) | 5 | 1.25 | 0.02 | 0.05 | 0.10 |
| Aurora 2 (native) | 50 | 4.17 | 0.02 | 0.05 | 0.10 |

**What we ask for is 0.06 for 95 % of the time, and never more than 0.12.** The tests hold the
effects to that.

## How many commands that saves

That depends on what one compares it with. This is how close five lights come that get frames
instead, and jump from one to the next:

| | Frames a second | Commands a second | On average | For 95 % of the time, at most | At worst |
|---|---|---|---|---|---|
| Aurora | 0.25 | 1.25 | 0.05 | 0.16 | 0.33 |
| Aurora | 1 | 5 | 0.01 | 0.04 | 0.09 |
| Aurora | 10 | 50 | 0.00 | 0.01 | 0.01 |
| Aurora 2 | 0.25 | 1.25 | 0.07 | 0.18 | 0.35 |
| Aurora 2 | 1 | 5 | 0.02 | 0.05 | 0.10 |
| Aurora 2 | 10 | 50 | 0.00 | 0.01 | 0.01 |

- **Four times fewer than frames that are equally close.** That is the fair comparison. So slow a
  sky does not need more than one frame a second, but then every light jumps once a second.
- **Forty times fewer** than the ten frames a second with which a strip starts.
- **240 times fewer** than sixty frames a second, which no bulb can take anyway.
- **Six times fewer** than the 7.5 a second that [five real bulbs](../../Benchmarks.md) have
  carried.

With as few commands as the fades need, frames are visibly wrong for much of the time.

## Left open

- **What it looks like on real bulbs.** A light changes its speed at every knot. The previews show
  no jerk there. A bulb that begins and ends its fades gently would show one, as it would stand
  still for a moment.
- **On long strips, it is slow.** With fifty lights, one round takes nearly 13 minutes. A budget of
  more commands would change that, as soon as somebody knows what a network can carry.
