# Architecture

How FauxLed is built, and why the core is the way it is in short;
[ADR 0001](adr/0001-engine-design-and-language.md) has the reasons and the measurements. Codes such
as R2 refer to [requirements.md](requirements.md), the specification.

## Two packages, one direction

```text
Home Assistant
  custom_components/fauxled     config flow, light entity, services, diagnostics
        │  imports
        ▼
  fauxled                       effects, palettes, colour, frame loop; no Home Assistant imports
```

The core never imports `homeassistant` and needs only the standard library. That keeps effects
testable without Home Assistant and lets the CLI draw them.

| Part | Location | Status |
|---|---|---|
| Effect and palette manifests, and their loaders | `src/fauxled/data/`, `manifest.py` | built |
| Colour types, conversions and blending | `src/fauxled/color.py` | built |
| Palettes | `src/fauxled/palette.py` | built |
| Seeded randomness | `src/fauxled/rng.py` | built |
| Effect API and registry | `src/fauxled/effect.py` | built |
| Effects, one file each | `src/fauxled/effects/` | 10 of WLED's 164 |
| Strip: time, crossfades, skipped targets, saved state | `src/fauxled/engine.py` | built |
| Lists and previews (D5) | `src/fauxled/cli.py` | built |
| Fixture mapping: strip colour to what each light supports (C1–C5) | not decided | Phase 2 |
| Home Assistant integration | `custom_components/fauxled/` | Phase 2 |

Phase 2 also adds hassfest and HACS validation to CI. What belongs in Phase 3 is not specified yet.

## The strip

Strip length equals fixture count (R2). Effect pixel `i` is fixture `i`, one colour each, in the
order the user chose. A five-bulb strip behaves like a five-pixel WLED strip. There is no virtual
resolution and no reduction step; R2 replaces the older wording in §0 and P4 of the requirements.

## One frame

`Strip.tick()` reads a monotonic clock and calls `Strip.advance(elapsed_ms)`, which does no I/O:

1. **Time.** Add the elapsed time, multiplied by the master speed, to the strip time. Multiply it by
   the effect's speed slider as well and add that to the effect time. Time is added up, so a change
   of speed never makes a jump (P2a), and the tick rate does not matter (R5).
2. **Effect.** Ask the effect for the colour of each pixel (R1). It looks up its colours in a
   palette and its random numbers by key (R4).
3. **Crossfade.** After a change that shows, move part of the way from the colours shown now to the
   new ones, without passing through white (S4).
4. **Targets.** Return a `Frame` with a target for each fixture, marked as changed if it differs
   enough from what was last sent (S7).

```text
effect ─► palette ─► strip colour ─► crossfade ─► target │ ─► fixture mapping ─► light service call
                    fauxled (built)                      │        Home Assistant (Phase 2)
```

Colours are blended in Oklab (S3). A conversion that cannot hold a colour says so (C3).

## What Phase 2 adds

- **Sending.** Each target is sent with a transition of about one tick, so the light moves smoothly
  between frames (S2). Fixtures are scheduled one by one, not as a group (K2). A fixture never gets
  a second command while one is in flight: frames are dropped, never queued (S6). `Strip.resend()`
  makes sure that a dropped target is made up for, and that a lost fixture is brought up to date
  when it returns (S8).
- **Threads.** Frames are drawn outside Home Assistant's event loop (K7). A `Strip` has no locks, so
  all calls to it belong in one worker thread.
- **State.** `Strip.snapshot()` and `restore()` carry the animation over a restart or a scene (S9,
  H5).
- **Brightness** stays with the user's slider (S5).

## Effects and the manifest

An effect is one file: a pure function, registered under WLED's `FX_MODE_*` code. Its name, controls
and defaults come from `effects.json` and are not repeated in code (D6). `fauxled list` shows which
effects are built. A published parity list that also covers partial and out-of-scope effects (P6)
does not exist yet. [AGENTS.md](../AGENTS.md) has the steps for adding an effect.

## Open questions

- **Shipping the core.** HACS installs only `custom_components/fauxled`, so the core package must be
  published as a dependency or bundled into the release. To be decided in Phase 2.
- **Effects with a memory.** Fire and the particle systems build on their previous frame, and the
  effect API has no place for that yet.
- [ADR 0001](adr/0001-engine-design-and-language.md#left-open) lists the questions about darkness,
  flashing and the load on Home Assistant.
