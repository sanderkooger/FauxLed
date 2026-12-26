# ADR 0014: knots, and seconds per spot

Date: 26 December 2026 · Status: accepted · Scope: `src/fauxled/native.py` and
`src/fauxled/natives/`

## Decision

1. **A native effect is a path of colours that slides past the lights.** It is made of straight
   edges, which are joined at knots. A light gets one command for every knot that reaches it: fade
   to the colour of the next one, and arrive together with it. It keeps a colour without any.
2. **Its pace is a number of seconds**: how long a colour takes from one light to the next. The
   control is called Seconds per spot. It goes from 0.1 to 60, and starts at 4.
3. **The direction is a control too**, and not an effect: forward, backward, from the centre
   outward, from the ends inward, or back and forth.
4. **The knots are as close together as the lights and the network allow**, and always a whole
   number of spots apart.
5. **If a pace is too fast, Runner shows fewer colours, and Handover gets slower.** The sensor
   "Fades on time" says how fast an effect really is.
6. **An effect is a pure function**, from a light and a place on the path to the edge there.

This amends the [requirements](../requirements.md#10-non-goals-v1), which had ruled out controls
that WLED does not have. [ADR 0013](0013-fades-next-to-frames.md) says what the native effects are
for, and [ADR 0015](0015-when-a-light-gets-its-next-fade.md) when a light gets a command.

## The path

A spot is the step from one light to the next. Places and times are both counted in spots, and the
phase is how many of them the path has moved so far. An effect answers one question:

```text
edge(course, lamp, phase)  →  start, end, origin, target
```

The lamp had the colour `origin` at the phase `start`, and has to have `target` at the phase `end`.
The course is all that stays the same until somebody changes something: the settings, the length of
the strip, the pace, and how far apart the knots are. An effect knows nothing else. So a preview, a
restart and a light that was away get the same answer as a strip that never stopped.

**Another pace makes nothing jump.** The phase stays, and only a spot takes more or less time from
then on. If the knots have to move apart for it, the path gets longer. Then Runner keeps its place
in the palette, and in Handover the lit light stays the same one.

### Why not the speed slider

WLED's goes from 0 to 255, and every effect decides by itself what 128 means. Here, the pace says
how long a fade lasts, how many commands there are and whether the lights keep up. So it has to be a
number that one can reckon with. One control means one thing: WLED's slider does nothing in a native
effect, and Seconds per spot does nothing in WLED's. The master speed counts for all of them (P2a).

**Why four seconds.** A colour then takes 20 seconds along five lights, and every light has four
seconds for each fade. An answer that takes 3.9 of them changes nothing at all. After one that takes
six, a light has stood still for two seconds, and has two left to get where it should be. Only fades
that last longer than the stall hide it altogether, such as those of a slower pace.

## How far apart the knots are

A fade lasts as long as the path needs from one knot to the next: the spots in between, times the
seconds per spot. Three limits decide how many spots that are:

| Limit | Because | How much |
|---|---|---|
| A fade is one and a half times as long as a light takes to answer | it should be free again when its next command is due | What counts are the last 50 answers of each light, without the slowest tenth of them all. It is one second until ten are known, and never less than half a second. |
| A strip sends five commands a second at most | a mesh network has to carry them | The five bulbs in [Benchmarks.md](../../Benchmarks.md) have carried 7.5 together. Nobody knows yet how many are too much. |
| A wave has at least three knots, and is at least four spots long | two colours make no rainbow, and on fewer spots nobody can see which way it runs | |

With one second for the shortest fade, that gives:

| Effect | Lights | Seconds per spot | Spots between knots | A fade lasts | Commands a second |
|---|---|---|---|---|---|
| Runner | 5 | 4 | 1 | 4 s | 1.25 |
| Runner | 5 | 1 | 1 | 1 s | 5 |
| Runner | 5 | 0.3 | 4 | 1.2 s | 4.2 |
| Runner | 50 | 4 | 3 | 12 s | 4.2 |
| Runner | 50 | 1 | 10 | 10 s | 5 |
| Handover | 5 or 50 | 4 | 1 | 4 s | 0.5 |
| Handover | 50 | 1 | 1 | 1 s | 2 |
| Handover | 50 | 0.4 | 3 | 1.2 s | 4.9 |

- **Whole spots, although three knots make a rainbow.** On five lights, they would be 1.67 spots
  apart, and save two commands in five. But then the lights would not reach a colour of the palette
  at the moment when the one before them goes on to the next, and that is what a runner is.
- **The knots do not go to and fro.** They move apart as soon as the lights are too slow, and closer
  together again only once there is a quarter to spare.

## The three effects

| | Spread | Runner | Handover |
|---|---|---|---|
| What one sees | The palette lies along the strip, and stands still. | A wave of colours runs along the strip. When a colour reaches a light, the one before goes on to the next colour. | One lit place runs along a quiet ground. |
| Lights in motion | none | all of them | two, at the usual pace |
| Commands a second | one for each light, and then none | lights ÷ the seconds of a fade | at most 2 ÷ seconds per spot, however long the strip is |
| The palette | from the first light to the last | A wave shows all of it. It is as long as the strip, or longer. | Every pass has the next one of eight colours. |

- **In Handover, a light goes down to the lowest brightness, and not to nothing.** Brightness 0
  switches a light off. If the ground is black, only the brightness changes on the way down, because
  the light keeps the hue that it had. With another ground, its colour changes too.
- **From the centre and from the ends, twice as many lights are in motion**, because two are as far
  from the middle as each other. So Handover cannot go faster than 0.8 seconds per spot there, and
  0.4 elsewhere.
- **Back and forth, Runner turns round once all its colours were there**, and they come back in the
  opposite order. Handover turns at the last light.
- **`* Random Cycle`** has other colours for every wave of Runner and every pass of Handover. Spread
  keeps one set of them, because nothing passes there.

## Left open

- **Palettes with narrow bands.** Runner looks up as many colours as there are knots, at even
  distances, and leaves out what lies between them. It could put its knots where the palette bends.
- **How much a network carries.** The budget of five commands is a constant. It takes more than ten
  bulbs to find out where the limit really is.
- **Lights at uneven distances.** Every step from one light to the next counts as one spot, however
  far apart they hang.
