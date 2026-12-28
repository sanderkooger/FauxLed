# Effects that FauxLed had once

Up to version 0.6.0, FauxLed had 144 more effects than it has now. This says what they did, for
whoever misses one or wants to build it again. [ADR 0024](adr/0024-the-legacy-family-is-removed.md)
says why they are gone, and [the guide](guide.md#effects-of-earlier-versions) what becomes of a
strip that was showing one.

- **WLED's 134 effects**, whose names began with `L-`, are in
  [wled-1d-effects.md](wled-1d-effects.md).
- **The ten native effects** are below. They were FauxLed's own, and made of fades. The words that
  they need, such as spot, crest and softness, are in [the guide](guide.md#seconds-per-spot).

In all of them, a light went no lower than its faintest light, because one that is told to go dark
switches off. The numbers for the load are for five lights at four seconds per spot.

## Curtain

**What it did:** a front ran along the strip, and every light kept the colour that it brought. The
next front had the next colour of the palette. Between two fronts, the whole strip had one colour. A
light got one command for each front, 0.25 a second for the whole strip.

| Control | What it was for |
|---|---|
| Palette | The colours, one for every front. `Default` was a rainbow. |
| Seconds per spot | How long a front took to the next light. It never took less than 0.2 seconds. |
| Direction | Where the fronts ran |
| Softness | How long before a front arrived a light began to change. With less of it, the front was sharper. |

## Duet

**What it did:** every other light had one of two colours, and then they swapped. All lights changed
at the same moment, so it was for two to eight lights that one sees together. On other strips, it
could not be chosen. It needed 1.25 commands a second.

| Control | What it was for |
|---|---|
| First and second colour | The two colours, with the palette `Default` |
| Palette | Where both came from: the two of its colours that differ the most |
| Seconds per spot | How long until they swapped |
| Softness | How gently they swapped |

## Embers

**What it did:** here and there, a light began to glow, and then slowly went out. Every light glowed
once in a round of eight spots, at a moment that was left to chance, in one of the colours of the
palette. It needed one spot to light up and two to go out. There was no wave and no direction. It
needed 0.31 commands a second.

| Control | What it was for |
|---|---|
| Palette | The colours in which they glowed. `Default` was Orangery. |
| Seconds per spot | How long an ember took to light up |
| Depth | How dark an ember got |

## Handover

**What it did:** one light was handed on along a quiet ground. While the next one came up, the one
before went down, so there was always about one light on the strip. It needed half a command a
second, whatever the length of the strip.

| Control | What it was for |
|---|---|
| First colour | The light that passed, with the palette `Default` |
| Second colour | The ground. While it was black, a light went down to its faintest light, in the hue that it had. |
| Palette | A colour for every pass. After eight of them, they came again. |
| Seconds per spot | How long the light took to the next one. It never took less than 0.4 seconds. |
| Direction | Where the light ran |

## Horizon

**What it did:** the sun came up once, slowly, from one end of the strip to the other. Every light
went through the palette from its first colour to its last, one spot after the light before it, and
then stayed there. It took 45 seconds for a light at one second per spot, and three minutes at four
or more. Whoever chose the effect again saw another sunrise. It needed 0.13 commands a second.

| Control | What it was for |
|---|---|
| Palette | The colours of the sky, from night to day. `Default` was Fire. |
| Seconds per spot | How much later the next light was |
| Direction | Where the sun came up. It did not go back and forth. |

## Spread

**What it did:** the palette lay along the strip and stood still. The first light had the beginning
of the palette, and the last one its end. Every light got one command and then kept its colour, so
nothing was quieter for a network.

| Control | What it was for |
|---|---|
| Palette | What lay along the strip. `Default` was a rainbow. |

## Swell

**What it did:** light ran through the strip, and no colour changed. The palette lay along the strip
as in Spread, and only the brightness went up and down, which the eye sees far better than a motion
in colour. It needed half a command a second.

| Control | What it was for |
|---|---|
| First colour | The light that swelled, with the palette `Default` |
| Palette | What lay along the strip |
| Seconds per spot | How long a swell took to the next light |
| Direction | Where the swells ran |
| Softness | How gently the light came and went |
| Depth | How dark it got between two swells |
| Width | How many lights a swell covered. 0 was as wide as the strip. |

## Tide

**What it did:** a wave of cooler white ran through warm white. It was made of whites and of nothing
else, so every light needed a white that can be adjusted. On other strips, it could not be chosen.
The brightness stayed as it was. It needed half a command a second.

| Control | What it was for |
|---|---|
| Seconds per spot | How long the tide took to the next light |
| Direction | Where the tide ran |
| Softness | How gently the white changed |
| Depth | How far the white went, from the coolest that all lights could show to the warmest |
| Width | How many lights a crest covered. 0 was as wide as the strip. |

## Trail

**What it did:** a light ran along the strip and left a tail that faded away, which showed where it
came from. A light came up in half a spot, and then took a long time to go down. It needed half a
command a second, whatever the length of the strip.

| Control | What it was for |
|---|---|
| First colour | The light that ran, with the palette `Default` |
| Second colour | The ground. While it was black, a light went down to its faintest light, in the hue that it had. |
| Palette | A colour for every pass |
| Seconds per spot | How long the light took to the next one. It never took less than 0.4 seconds. |
| Direction | Where the light ran |
| Width | The length of the tail. 0 was half the strip. |

## Weather

**What it did:** every light wandered slowly through the palette, back and forth as chance decided,
and mostly looked much like its neighbours. There was no wave and no direction. A step took two
spots, and longer on more than 40 lights at that pace. It needed 0.62 commands a second.

| Control | What it was for |
|---|---|
| Palette | The colours through which the lights wandered. `Default` was Cloud. |
| Seconds per spot | Half the time that a light took for a step |
