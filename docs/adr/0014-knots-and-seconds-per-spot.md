# ADR 0014: knots, and seconds per spot

Date: 26 December 2026 · Status: accepted · Scope: `src/fauxled/native.py` and
`src/fauxled/natives/`

*Amended on 28 December 2026:* **[ADR 0025](0025-the-tick-model.md) has taken the place of this
record.** There are no knots and no load budget any more: a light gets one command in every tick,
and a tick lasts as long as a spot did. The seconds per spot and the directions are still the
controls, but the pace starts at 1 instead of 4. Everything below is about versions up to 0.6.0.
Runner is called Runner Wave since then
([ADR 0024](0024-the-legacy-family-is-removed.md#effects-with-another-name)).

## Decision

1. **A native effect is a path of colours that slides past the lights.** It is made of straight
   edges, which are joined at knots. A light gets one command for every knot that reaches it: fade
   to the colour of the next one, and arrive together with it. It keeps a colour without any.
2. **Its pace is a number of seconds**: how long a colour takes from one light to the next. The
   control is called Seconds per spot. It goes from 0.1 to 60, and starts at 4.
3. **The direction is a control too**, and not an effect: forward, backward, from the centre
   outward, from the ends inward, or back and forth.
4. **The knots are as close together as the lights and the network allow.** Runner has those of its
   palette ([ADR 0017](0017-the-palette-compiler.md)), and those of Handover are whole spots apart.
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
in the palette, and in Handover the lit light stays the same one. If Runner has to leave out a
colour, or can have it back, the lights that are on their way to it get another aim.

### Why not the speed slider

WLED's goes from 0 to 255, and every effect decides by itself what 128 means. Here, the pace says
how long a fade lasts, how many commands there are and whether the lights keep up. So it has to be a
number that one can reckon with. One control means one thing: WLED's slider does nothing in a native
effect, and Seconds per spot does nothing in WLED's. The master speed counts for all of them (P2a).

**Why four seconds.** A colour then takes 20 seconds along five lights. In Handover, a light has
four of them for each fade, and in Runner between 1.2 and 5, as Rainbow has its knots at uneven
distances. With four seconds, an answer that takes 3.9 of them changes nothing at all. After one
that takes six, a light has stood still for two seconds, and has two left to get where it should be.
Only fades that last longer than the stall hide it altogether, such as those of a slower pace.

## How far apart the knots are

A fade lasts as long as the path needs from one knot to the next: the spots in between, times the
seconds per spot. Three limits decide how many spots that are:

| Limit | Because | How much |
|---|---|---|
| A fade is one and a half times as long as a light takes to answer | it should be free again when its next command is due | What counts are the last 50 answers of each light, without the slowest tenth of them all. It is one second until ten are known, and never less than half a second. |
| A strip sends five commands a second at most | a mesh network has to carry them | The five bulbs in [Benchmarks.md](../../Benchmarks.md) have carried 7.5 together. Nobody knows yet how many are too much. |
| A wave has at least three knots, and is at least four spots long | two colours make no rainbow, and on fewer spots nobody can see which way it runs | |

With one second for the shortest fade, that gives:

| Effect | Lights | Seconds per spot | Spots in a wave | Fades in it | The shortest one lasts | Commands a second |
|---|---|---|---|---|---|---|
| Runner | 5 | 4 | the strip | 6 | 1.2 s | 1.5 |
| Runner | 5 | 1 | the strip | 3 | 1.2 s | 3 |
| Runner | 5 | 0.3 | 12 | 3 | 1 s | 4.2 |
| Runner | 50 | 4 | the strip | 6 | 12.5 s | 1.5 |
| Runner | 50 | 1 | the strip | 5 | 6.2 s | 5 |
| Handover | 5 or 50 | 4 | the strip | 2 | 4 s | 0.5 |
| Handover | 50 | 1 | the strip | 2 | 1 s | 2 |
| Handover | 50 | 0.4 | the strip | 2 | 1.2 s | 5 |

- **Runner has its knots where the palette has them.** At first, they were whole spots apart, as
  many as there was time for. So a light reached a colour just when the one before it went on to the
  next. That looked tidy in a table, but it spent commands where the palette goes straight, and
  missed what is narrower than a spot. What makes a runner is that every light does what the one
  before it did, exactly one spot later, and that is still so.
- **The knots do not go to and fro.** They move apart as soon as the lights are too slow, and closer
  together again only once there is a quarter to spare. The same goes for the colours of a palette
  that there is no time for.

## The first three effects

[ADR 0018](0018-the-native-catalogue.md) has the others.

| | Spread | Runner | Handover |
|---|---|---|---|
| What one sees | The palette lies along the strip, and stands still. | A wave of colours runs along the strip. When a colour reaches a light, the one before goes on to the next colour. | One lit place runs along a quiet ground. |
| Lights in motion | none | all of them | two, at the usual pace |
| Commands a second | one for each light, and then none | the knots of the palette ÷ seconds per spot, while a wave is as long as the strip | at most 2 ÷ seconds per spot, however long the strip is |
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

- **How much a network carries.** The budget of five commands is a constant. It takes more than ten
  bulbs to find out where the limit really is.
- **Lights at uneven distances.** Every step from one light to the next counts as one spot, however
  far apart they hang.
