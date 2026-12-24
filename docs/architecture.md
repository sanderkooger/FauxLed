# Architecture

> **Target design.** This describes what Phases 1–3 will build. Only the parts marked "built" below
> exist today. [requirements.md](requirements.md) is the specification; codes such as R2 refer to it.

## Two packages, one direction

```text
Home Assistant
  custom_components/fauxled     config flow, light entity, services, diagnostics
        │  imports
        ▼
  fauxled                       effects, palettes, colour, frame loop; no Home Assistant imports
```

The core never imports `homeassistant`. That keeps effects testable without Home Assistant, lets the
CLI render them, and leaves room for a native hot path (K6).

| Part | Location | Status |
|---|---|---|
| Effect and palette manifests | `src/fauxled/data/` | built |
| Manifest loaders | `src/fauxled/manifest.py` | built |
| Manifest generator | `tools/build_manifest.py` | built |
| Effect registry, one file per effect | `src/fauxled/effects/` | Phase 1 |
| Palette sampling and colour pipeline | `src/fauxled/color.py` | Phase 1 |
| Frame loop | `src/fauxled/engine.py` | Phase 1 |
| Preview CLI: contact sheets as PNG or GIF (D5) | `src/fauxled/cli.py` | Phase 1 |
| Home Assistant integration | `custom_components/fauxled/` | Phase 2 |

Phase 2 also adds hassfest and HACS validation to CI. File names and phase numbers are proposals
until each phase is planned; what belongs in Phase 3 is not specified yet.

## The strip

Strip length equals fixture count (R2). Effect pixel `i` is fixture `i`, one colour each, in the
order the user chose. A five-bulb strip behaves like a five-pixel WLED strip. There is no virtual
resolution and no reduction step; R2 replaces the older wording in §0 and P4 of the requirements.

## Frame loop

1. Read the monotonic clock. Never use wall time (R5, S2).
2. Advance effect time by the elapsed time multiplied by the master speed. Because time is
   accumulated, changing the speed never causes a jump (P2a).
3. Render the effect: a pure function of state, position and time, with a seeded random generator
   (R1, R4).
4. Run the colour pipeline.
5. Hand each fixture its target, with a transition of about one tick (S2).

Fixtures are scheduled one by one, not as a group (K2). A fixture never gets a second command while
one is in flight: frames are dropped, never queued (S6). Unchanged targets are skipped (S7), and a
lost fixture does not hold up the others (S8). Rendering stays off Home Assistant's event loop (K7).

## Colour pipeline

```text
effect value ─► palette lookup ─► strip colour ─► crossfade ─► fixture mapping ─► light service call
```

- Interpolation and crossfades happen in a perceptual space, Oklab or CIELAB (S3), and never pass
  through white (S4).
- Fixture mapping turns the strip colour into the best target each light supports, from full colour
  to brightness only. Gamut clipping is reported, never silent (C1–C4).
- Animation frames carry colour only. Brightness stays with the user's slider (S5).

## Effect registry

An effect is one file: a pure function plus its registration under a manifest code. Its name,
controls and defaults come from `effects.json` and are not repeated by hand (D6). A parity check
compares the registry with the manifest, so every effect is implemented, partial or explicitly out
of scope (P6). [AGENTS.md](../AGENTS.md) has the steps for adding one.

## Open questions

- **Shipping the core.** HACS installs only `custom_components/fauxled`, so the core package must be
  published as a dependency or bundled into the release. To be decided in Phase 2.
- **Palette gamma.** WLED tunes its stored palette colours for an output gamma of 2.2. The colour
  pipeline must decide how to match that on bulbs that apply their own curve. To be decided in
  Phase 1.
