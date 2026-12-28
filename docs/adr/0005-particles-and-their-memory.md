# ADR 0005: particles and their memory

Date: 25 December 2026 · Status: accepted · Scope: Phase 3, the core package

*Amended on 28 December 2026:* **This is superseded by
[ADR 0024](0024-the-legacy-family-is-removed.md).** WLED's effects are removed, and with them the
particles and their memory.

## Decision

1. **An effect with particles has a second pure function, its step.** It is given the particles and
   returns them as they are 25 ms later.
2. **Whoever draws the effect keeps the particles in between.** For a strip that is the engine,
   which also saves them with the rest of its state.
3. **All steps are equally long, in effect time.** So the tick rate does not matter, and a change of
   speed only decides how soon the next step comes.
4. **It stays plain Python.** The most expensive of the 11 effects takes 0.46 ms per frame for 8
   fixtures, which is less than Juggle takes.

This settles what [ADR 0004](0004-what-an-effect-knows-of-the-past.md#left-open) left open. Codes
such as R4 refer to [requirements.md](../requirements.md).

## Why

The first 124 effects work out their past from the seed and the time. The 11 particle systems for
strips cannot, for three reasons:

- **Things push each other.** Where a ball is depends on every collision before. Rolling Balls does
  without a memory because its balls look the same if they pass through each other and swap their
  colours. That is over once balls lose speed when they bounce, or come to rest in a pile.
- **Settings change on the way.** A drop has fallen for a second at the gravity of that second. If
  its place followed from the time alone, it would jump as soon as the gravity changed.
- **What comes next depends on what is there.** The next rocket waits until the sky is dark, and a
  grain of sand until the one before it has fallen.

## The seam

The least that the engine has to learn is to keep the particles of an effect. It need not know what
the effect does with them. This is all that is new:

| Part | What it is |
|---|---|
| `@effect(…, step=…)` | names the second function |
| `Step` | what that function may look at: the number of the step, the length of the strip, the settings and random numbers, but no clock |
| `Memory` | the number of the last step, and the particles after it |
| `recall` | takes a memory on to a time, step by step |
| `render` | is given a memory, and shows the effect its particles |
| `Strip` | calls `recall` for every frame, and saves the memory |

Nothing changes for the 124 effects without particles: neither their code nor their golden frames.

## The details

- **A particle** is a tuple of six numbers: its place and its speed in pixels, the end of its tail,
  its age, its place in the palette, and a whole number by which an effect tells its kinds of
  particles apart.
- **25 ms** is about the time of a frame in WLED, which draws 42 a second. FauxLed draws ten, so a
  frame usually takes four steps.
- **Between two steps** every particle goes straight on, and that is what a frame shows. Whatever
  changes a speed does so at a step. So nothing that can be seen ever jumps.
- **Chance** (R4). A random number is looked up by the number of the step. The same seed and the
  same settings give the same frames, at any tick rate (R5). WLED's particles never repeat.
- **Speed** (P2a). The master speed and the speed slider of an effect decide how fast effect time
  runs, and nothing else. A change of either moves no particle.
- **The beginning.** An effect that is chosen or begun again has no particles yet. A change of its
  settings keeps those that there are.
- **A frame on its own**, without a memory, shows the effect as if it had begun 400 steps earlier,
  which is 10 seconds of effect time. For a seed and a time, it is always the same frame. But it is
  not the one that a strip shows on which the effect has been running for longer. Only the memory
  knows that one.
- **Gaps.** If time jumps ahead, `recall` makes up for up to 4,000 steps, or 100 seconds of effect
  time. After a longer gap it starts as for a frame on its own.
- **Saved state** (S9). A snapshot has one more value, `memory`: the number of the step, and the six
  numbers of each particle. JSON keeps them exactly, so nothing is lost, and a restored strip goes
  on with the very next frame. A state from an older version has no memory, and gets the 10 seconds.
  A damaged one is refused as a whole. If the strip has got shorter, what is beyond its end is lost
  or rolls back on.
- **A native core** would replace `recall` as well as `render`. Both are given plain values, return
  plain values and keep nothing.

## How particles move and shine

`particles.py` was written from what WLED's documentation says about particles and from how its
previews look, not from its code. [provenance.md](../provenance.md#what-was-read-in-phase-3) lists
what was read.

- **Walls and collisions.** A particle that would get past a wall in the next step turns round. Two
  balls that would overlap bounce, and keep as much of their speed as the effect says. If they would
  still overlap, they go on together at their average speed. That is how a pile lies still.
- **Light adds up.** Red and green make yellow, as in WLED. If it is more than a bulb can show, its
  hue stays. On its way from one bulb to the next, a particle shares its light out between them, so
  that the light of the strip hardly changes.
- **Tails and sparks** get darker evenly for the eye.
- **Most speeds are parts of the strip per second**, so that an effect looks alike on five and on
  fifty bulbs.

## What it costs

In ms per frame, at ten frames a second and with WLED's settings.
[ADR 0001](0001-engine-design-and-language.md#what-the-engine-costs) says how this was measured, and
has all 11 effects and more lengths.

| | 8 fixtures | 32 fixtures |
|---|---|---|
| PS Hourglass, the most expensive of the 11 | 0.46 | 1.74 |
| PS Fire 1D | 0.36 | 0.90 |
| PS Dancing Shadows, the cheapest | 0.18 | 0.53 |
| Juggle, the most expensive of all effects, in the same runs | 0.70 | 2.63 |

At 10 frames a second, 1 ms per frame is 1 % of a core. So the particle systems fit the budget of
5 % (K5) as well as the other effects do. Three things are new:

- **Speed costs time.** At the usual speed a frame takes four steps, and 79 if both the effect and
  the strip are at their highest speeds. With the highest intensity as well, PS 1D Balance and PS
  Fire 1D then take 2.2 ms per frame for 8 fixtures, and 6.0 and 4.0 ms for 32. The others stay
  below 1.2 ms for 8.
- **A frame without a memory** takes 2 to 8 ms for 8 fixtures, and up to 21 ms for 32. That happens
  once, if the saved state comes from an older version.
- **A long gap** takes up to 0.11 seconds for 8 fixtures and 0.22 seconds for 32, once. The worker
  thread of the strip does that, so Home Assistant does not wait for it (K7).

## Flashing

The policy is that of [ADR 0003](0003-driving-real-lights.md#flashing): measure, and warn. At its
default speed, with up to ten lights and its default palette or a plain colour, none of the 11
passes three flashes a second, except PS Pinball about once an hour. Two things in `effect.py` and
`color.py` help with that:

- `Step.due` lets something happen once in every so many milliseconds, at a random moment of the
  first half. From 400 ms on, it never happens four times within a second.
- `faint` keeps droplets and small flames below a tenth of the light of white, from which on it
  would be a flash.

[The guide](../guide.md#flashing) says what can still make them flash too often.

## Alternatives

- **Working everything out from the time**, as before. We know how to do that for things that do
  not touch each other, and not for a pile.
- **Simulating from the start for every frame.** After an hour, that would be 144,000 steps.
- **Handing over the last frame.** Colours do not tell how fast something is, or in which direction
  it goes.
- **An object for each strip that keeps its own state.** Then every effect would need its own way to
  save and check it, and nobody could draw a frame on its own any more. With one format for all, the
  engine checks a saved state in one place.
- **A step for every frame**, as in WLED, whose particles look best at 40 to 80 frames a second. A
  strip here gets ten, and fewer if it is slow, so the look would depend on the tick rate (R5).
- **Other ways to store a particle.** In ns for each particle and step, which moves it and makes it
  bounce:

  | Stored as | Time |
  |---|---|
  | **A tuple of floats** | **239** |
  | A tuple of whole numbers | 235 |
  | A list for each of its six numbers | 240 |
  | An object that is changed in place | 205 |
  | A named tuple | 673 |

  An object is a little faster, but a frame could then change what the next one sees, and it would
  have to be turned into something else to be saved. A tuple of numbers is JSON as it is.

## Left open

- **Long strips.** Every pixel looks at every particle, so the cost grows with the square of the
  length where the number of particles grows with it. For 75 fixtures, PS Hourglass takes 5.3 ms per
  frame, almost as long as Juggle. Sorting the particles by pixel once per frame would help.
- **Real bulbs.** How the particles look on them is as open as for all other effects (Q4, T4).
- **WLED's scales.** What the numbers of most sliders mean is not documented.
  [provenance.md](../provenance.md#undetermined) has the list.
