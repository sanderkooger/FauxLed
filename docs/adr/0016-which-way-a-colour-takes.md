# ADR 0016: which way a colour takes

Date: 26 December 2026 · Status: accepted · Scope: native effects

*Amended on 28 December 2026:* FauxLed reckons with the way round the colour circle now, and no
longer with the straight one in Oklab ([ADR 0025](0025-the-tick-model.md#the-ring)). The colours of
a wave are equally far apart there, and the previews show that way. For a rainbow, it makes hardly
any difference: its steps are 60 degrees, and between two of them no way is further than 0.10 from
another. The knots and the paces below are those of versions up to 0.6.0. Runner is called Runner
Wave since then ([ADR 0024](0024-the-legacy-family-is-removed.md#effects-with-another-name)).

## Decision

1. **FauxLed says where a colour has to be, and when.** Which way a light takes there is up to the
   light, because no command can say it.
2. **It reckons with the straight way in Oklab** (S3). Previews show that way. A light that has to
   come in between two knots is sent to a place on it. Only the
   [palette compiler](0017-the-palette-compiler.md#what-nobody-would-miss) looks at the straight way
   in `xy` too.
3. **Lights are told a colour in the same mode as for frames**, `xy` before `hs`
   ([ADR 0003](0003-driving-real-lights.md#colour-modes)).
4. **A light that takes another way is not corrected.** It is right again at the next knot.

Codes such as S3 refer to [requirements.md](../requirements.md), and
[ADR 0014](0014-knots-and-seconds-per-spot.md) explains knots.

## How far apart the ways are

With frames, a light goes only a small step at a time, and FauxLed decides about every one of them.
With fades, it is on its own for seconds. A light that was told a point in the CIE diagram may go
straight to it there. One that was told a hue may go round the colour circle. This is what they
would show halfway between two full colours, and how far that is in Oklab from what FauxLed reckons
with. Black and white are 1 apart, and 0.1 is what we call visible
([ADR 0008](0008-frame-rate-and-load.md#what-a-lower-rate-does-to-the-picture)):

| From | To | Straight in Oklab | Straight in xy | Round the colour circle |
|---|---|---|---|---|
| red | orange | 255, 87, 0 | 255, 88, 0: 0.00 | 255, 64, 0: 0.03 |
| red | green | 255, 206, 0 | 248, 255, 0: 0.12 | 255, 255, 0: 0.12 |
| green | blue | 0, 227, 255 | 0, 255, 224: 0.10 | 0, 255, 255: 0.08 |
| blue | red | 220, 131, 255 | 255, 0, 230: 0.15 | 255, 0, 255: 0.15 |
| red | cyan | 255, 205, 178 | 255, 180, 180: 0.06 | 128, 0, 255: 0.48 |

- **Between neighbours on the rainbow, the way hardly matters.** The closer the knots, the less it
  does. In Runner with Rainbow at four seconds per spot, a light that goes straight in `xy` is never
  more than 0.07 away, and one that goes round the colour circle 0.06. At one second per spot, five
  lights have time for red, green and blue only. Then it is 0.17 and 0.16.
- **Between opposites, everything is different.** One way leads past a pale pink, and the other
  through violet. A palette or a pair of colours with such a step looks different on different
  bulbs, and in the preview.

## What that means for S4

S4 says that a change never passes through white. With frames, FauxLed leads the colour round it.
A native effect cannot promise that: from red to cyan, a light that goes straight shows a pale pink
on the way. That also holds for the 0.75 seconds after somebody has chosen another colour. Leading
it round white would take a command more for every such step. We left that out, because nobody knows
yet which way real bulbs take.

Within a palette, it can promise more. The palette compiler only leaves out a colour if the fade
that takes its place passes close by it. So as long as there is time, no fade cuts a corner into
grey that the palette goes round.

## Left open

- **Which way real bulbs take.** Nobody has looked at one yet, or filmed it. If they go round the
  colour circle, more knots help, or a knot of its own on every long step.
- **Brightness.** A light may fade evenly in its own steps, which look uneven to the eye. The same
  film would show that.
