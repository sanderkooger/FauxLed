# ADR 0004: what an effect knows of the past

Date: 25 December 2026 · Status: accepted · Scope: Phase 3, the core package

*Amended on 28 December 2026:* **This is superseded by
[ADR 0024](0024-the-legacy-family-is-removed.md).** WLED's effects are removed, and nothing asks for
the past any more.

## Decision

1. **An effect stays a pure function that keeps nothing** between two calls
   ([ADR 0001](0001-engine-design-and-language.md)).
2. **It may ask for one frame of the past:** the one that the strip showed when its look was last
   changed. `ctx.before` is the colour of the effect's own pixel in that frame, and `ctx.since` is
   the time that has passed since then.
3. **The engine keeps that frame and saves it** with the rest of its state.

Codes such as S9 refer to [requirements.md](../requirements.md).

## Why

Slow Transition turns whatever the strip shows into a new colour or palette, in up to 255 minutes.
The seed and the time cannot tell what that was. It can be a frame of any other effect, or the
middle of a transition that the user has interrupted.

*Added later in Phase 3:* Percent needs it too. When it is told a new value, its bar goes on from
where it stands, as it does in WLED.

The other 122 of the first 124 effects work out their past. PacMan knows from the number of his
steps what he has eaten and what "Smear" has left behind. Blends averages the palette at six earlier
moments, a dot of Perlin Move looks up where it was a moment ago, and a pixel of Sinelon when the
dot went by.

## The details

- **A change** is another effect, or a setting with another value. Setting the same value again does
  not count, and neither does the master speed.
- **What was shown** is the last frame that was drawn, also in the middle of a crossfade. Before its
  first frame, a strip was dark.
- **The time since** is strip time. So the master speed applies to a slow transition as well, and a
  change of it never makes one jump (P2a).
- **Saved state** (S9). A snapshot has two more values, `before` and `changed_ms`. A state from an
  older version does without them. If the strip has got more lights since, the new ones were dark.
  The frame is a list of colours without the names of the lights, because diagnostics show it.
- **The seam** for a native core is still `render`. It is given the frame and the time as plain
  values, so every frame can still be drawn on its own, and the tick rate does not matter (R5).

## Alternatives

- **A longer crossfade of the engine.** It fades to a look, but does not belong to one. It would
  need a control of its own, would not survive a restart, and could not go from light to light.
- **The frame before this one, for every effect.** That would make fading trails simple. But then a
  frame depends on all frames before it, so the look would change with the tick rate and with every
  restart.

## Left open

The particle systems need more than this: a state that goes on step by step. *Settled later in Phase
3:* the engine keeps their particles as well ([ADR 0005](0005-particles-and-their-memory.md)). Fire
2012 does without: its flames
[follow from the time](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/parity.md#the-fifth-batch).
