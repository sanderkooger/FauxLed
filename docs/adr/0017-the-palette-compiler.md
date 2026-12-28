# ADR 0017: the palette compiler

Date: 26 December 2026 · Status: accepted · Scope: `src/fauxled/compiler.py`, and the native effects
that take their colours from a palette

*Amended on 28 December 2026:* **[ADR 0025](0025-the-tick-model.md) has removed the compiler.**
Runner, which is called Runner Wave now, has a ring of six colours that are equally far apart, at
any pace. The auroras go through their palette as it is. What this record says about black still
holds for them. Everything below is about versions up to 0.6.0.

## Decision

1. **A palette is compiled into knots**: the fewest colours with which fades still show it. Each of
   them is where the palette has it.
2. **Black becomes the faintest light** in the hue of the nearest colour.
3. **What nobody would miss goes first.** A colour is left out if the fades between the others pass
   by it so closely that one cannot see the difference, whichever way a bulb takes.
4. **After that, time decides.** The shortest edge loses one of its two ends, the one that is missed
   less. That goes on until every fade is long enough for the lights, and until the network can
   carry all of them.
5. **The last three knots of a wave stay**, and are moved apart instead.
6. **The order depends on nothing but the palette.** A faster pace has fewer of its colours and
   never other ones. It costs detail, and never makes a fade too short.

[ADR 0014](0014-knots-and-seconds-per-spot.md) explains knots and spots. There, Runner had looked up
as many colours as there was time for, at even distances. This takes the place of that.

## Why even distances were not enough

The 67 palettes that WLED stores have between 2 and 18 stops, and most of them are at uneven
distances. Runner had at most one knot for each light. So it spent commands where a palette is
straight, missed a band that is narrower than a spot, and met the others by chance.

A stop is not always a bend either. Rainbow has sixteen of them, but goes nearly straight from one
to the next. Six are enough to show all of it, and with three it still is a rainbow.

**A wave goes round.** So for Runner, a palette is closed to a ring, as in WLED: its last sixteenth
leads back to the first colour. Horizon goes from the first colour to the last one, and both of them
stay.

## Black

WLED's palettes have black between their colours. But a light that is told to go dark switches off.
So black becomes the faintest light that a light can give, in the hue of the nearest colour, and
only the brightness changes on the way there and back. In white, or in the hue of a colour further
away, the light would change its colour too.

## What nobody would miss

Nobody knows which way a bulb takes from one colour to the next
([ADR 0016](0016-which-way-a-colour-takes.md)). So the compiler looks at two of them: the straight
way in Oklab, which FauxLed reckons with, and the straight one in the CIE diagram, in which most
lights are told a colour. A stop may only go if both pass by within 0.1 in Oklab, which is
[what we call visible](0008-frame-rate-and-load.md#what-a-lower-rate-does-to-the-picture). That
holds for all stops that were left out, and not only for the last one. So no fade cuts a corner into
grey as long as there is time to go round it.

## When there is no time for all of them

Two limits come from [ADR 0014](0014-knots-and-seconds-per-spot.md#how-far-apart-the-knots-are): the
shortest fade, and five commands a second for the whole strip. A fade between two equal colours
counts as no command, and one of more than a minute as several.

- **The shortest edge loses an end**, because only that makes room where it is missing. Of its two
  ends, the one goes that is closer to the fade which takes its place.
- **Gaps go before colours.** Black is far from every colour, so it would be missed the most.
  Rainbow Bands has eight colours with black in between, and would end as a dark strip.
- **Fewer, and never other ones.** How much time there is only decides where to stop. So whoever
  turns up the pace sees colours go, and nothing else about the wave changes.
- **Three knots stay**, because with two one cannot see which way a wave runs. If they are too close
  together, the longer edges give up some of their room. Their colours are still those of the
  palette, but their places are not.

## How close it comes

This is how far a wave of fades is from the whole palette in Oklab, on average over the wave. It
runs along five lights that need one second for a fade, so it takes five times the seconds per spot:

| A wave takes | Knots, on average | Palettes that lose nothing that one would miss | The palette in the middle | The one that suffers most |
|---|---|---|---|---|
| 40 s | 5.5 | 59 of 67 | 0.01 | 0.09, C9 2 |
| 20 s | 5.4 | 57 of 67 | 0.02 | 0.09, C9 2 |
| 10 s | 3.8 | 12 of 67 | 0.06 | 0.33, Rainbow Bands |
| 5 s | 3.0 | 10 of 67 | 0.09 | 0.32, Rainbow Bands |

A wave takes 20 seconds at the usual pace. At one second per spot, half of the palettes are nearly
as far away as one can see, and those with many narrow bands can no longer be recognised.

**What it costs.** The order of a palette is worked out once, and takes 13 ms for the longest of
them on the machine of [ADR 0008](0008-frame-rate-and-load.md). Another pace only looks up where to
stop.

## Who uses it

| Effects | What they take from the palette |
|---|---|
| Runner, Horizon | Their path is the palette, with all its knots and their places. |
| Trail, Curtain, Embers, Duet | One colour after another. There is no use for one that nobody would miss, for the same one twice in a row, or for a gap. |
| Weather and both auroras | A lamp wanders to and fro on it. What is narrower than an eighth of the palette would fall between two fades, so it is left out. |
| Spread, Swell, Handover | They look it up at even distances, and only need it without black. |

**`* Random Cycle`** has other colours for every wave. If it were compiled with those of one wave,
two that happen to be alike would cost the next waves a knot. So it is compiled with four colours
that have nothing in common.

## How to see it

The sensor "Fades on time" has the attribute `palette_knots`, and the diagnostics have it too. It is
the number of knots that are left, and empty if the effect takes nothing from the compiler.

## Left open

- **Which way real bulbs take.** If they go round the colour circle, that has to become a third way
  to look at.
- **Colours that are moved.** Only the last three knots give up their places. With four or more, a
  small shift could sometimes save a colour. Nobody has seen yet whether that would be better.
