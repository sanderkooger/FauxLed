# FauxLed — Requirements (v0.1, 2026-12-24)

**Product:** FauxLed — a Home Assistant custom integration (HACS, MITNC-1.1 source-available, no CLA) that makes a
group of ordinary smart bulbs behave as one WLED 1-D LED strip: the WLED 1-D effect catalogue
and the WLED palettes rendered across N separate fixtures in real time.

**Status:** approved 24-12-2026, all decisions closed. Phases 0 to 3 are built: manifest, engine,
Home Assistant integration and effects. Phase 4 (hardening and release) is under way.
[architecture.md](architecture.md#open-questions) says which requirements are still open.

**Amended 28-12-2026: WLED's effects are removed**
([ADR 0024](adr/0024-the-legacy-family-is-removed.md)). FauxLed has Solid, two auroras and Runner
Wave, and WLED's palettes. Candle, Runner Dark, Runner Random and a palette of FauxLed's own have
joined them since. So P1, P2, P4, P6 and P7 do not hold any more, nor do other parts of this
document as far as they are about WLED's effects. They stay as they were written, with a note at
each of them.

**Reference read (behaviour only, clean room):** `wled/WLED` commit `8122976c6c2acfe03bd150af198edee12ea3be12`
(24-12-2026). Measured on that tree by the Phase 0 manifest (counts cross-checked by compiling
WLED's own tables with gcc): **219 registered effects** — 164 one-dimensional, 54 two-dimensional,
1 undetermined (Flow Stripe) · 187 standard, 31 particle-system, 1 copy · **73 palettes** — 6 meta,
67 gradient with 565 colour stops · nominal 42 fps internal frame rate · 8-bit speed / intensity /
custom1–3 controls. (An earlier provisional count of 220 included a commented-out registration.)

---

## 0. Definitions
- **Strip** — the virtual WLED strip FauxLed simulates: an ordered list of HA light entities (the *fixtures*).
- **Fixture** — one physical bulb. **Frame** — one colour per fixture for one tick.
- **Palette** — a WLED palette, by WLED name and colour stops.

## 1. Parity with WLED 1-D (P)
- **P1** Every WLED 1-D effect is available, under its exact WLED name; the 31 particle-system
  effects included if they fit the performance budget (Sander, 24-12), else deferred and marked
  partial in the manifest. *(Amended 27-12-2026: people see that name with a prefix, P7. The
  manifests keep it byte for byte. Withdrawn 28-12-2026: none of WLED's effects is available.)*
- **P2** Each effect exposes the controls WLED exposes for it — speed, intensity, palette, colour
  1/2/3, custom 1–3, checkboxes — with the same meaning and the same 0–255 scale, and the WLED
  metadata defaults. *(Withdrawn 28-12-2026, except for the palette and the three colours.)*
- **P2a** Animation speed is controllable: a strip-level master speed control (live, persisted,
  e.g. 0–255 or 0.1×–5×) that scales effect time uniformly, in addition to each effect's own
  WLED speed parameter. Speed changes apply mid-animation — no jump, no restart, no state reset.
  *(Since 28-12-2026, the seconds per spot of N3 are the only other one.)*
- **P3** All WLED palettes (73) with their WLED names and colour stops; the meta-palettes
  (`Default`, `* Random Cycle`, `* Color 1`, `* Colors 1&2`, `* Color Gradient`, `* Colors Only`)
  are computed from the live colour selectors. *(Since 28-12-2026, FauxLed's own come after them:
  Christmas, in green and red. WLED's stay as they are and keep their numbers.)*
- **P4** An effect renders at the strip's own resolution — one virtual pixel per fixture (R2).
- **P5** Only effect names, descriptions, palette names and palette colour data may match
  WLED; no WLED source is copied (§7). *(This holds as before.)*
- **P6** A parity manifest lists every effect as implemented / partial / out-of-scope with reason;
  published in docs and enforced in CI (a missing entry fails the build). It has the native effects
  too, and the family and the shown name of every effect. *(Withdrawn 28-12-2026: there is nothing
  to compare.)*
- **P7** *(Added 27-12-2026.)* An effect has a code, which is what gets saved, and a name that
  people see. For WLED's effects, that is `L-` and the WLED name; Solid and the native effects have
  no prefix. The list is Solid, then the native effects, then WLED's by name. The plain WLED names,
  which people saw before that, stay valid for ever wherever an effect is named: in every service,
  in scenes, in saved state and playlists, in the CLI and the tools. They lead to the same effect,
  and are never listed ([ADR 0020](adr/0020-the-legacy-prefix.md)). *(Amended 28-12-2026: an effect
  still has a code and a name, and the list is Solid, then the native effects. No name of WLED's is
  valid. Where a strip has saved the code of an effect that is gone, it shows Solid. Whoever asks
  for one by name gets an error,
  [ADR 0024](adr/0024-the-legacy-family-is-removed.md#what-a-strip-had-saved).)*

## 2. Fixture compatibility (C)
- **C1** Works with every colour mode HA reports: `rgb`, `rgbw`, `rgbww`, `hs`, `xy`, `color_temp`
  and brightness-only.
- **C2** Capabilities probed at setup and re-probed on change: `supported_color_modes`,
  `supported_features` (TRANSITION, FLASH), mired range.
- **C3** Colour mapping layer: strip colour → nearest device target; RGBW white channel used when
  it is the better rendering; CCT-only fixtures render the effect as white (colour → CCT, or
  luminance-only when hue is out of range); gamut clipping is surfaced, never silent.
- **C4** Mixed fixtures in one strip (colour + CCT + dimmable) are supported.
- **C5** Per-fixture calibration overrides (brightness scalar, min/max level, colour correction,
  transition capability), stored in the config entry.
- **C6** No dependence on anything beyond the HA light API — no device-specific entities.

## 3. Rendering model (R)
- **R1** Effects are pure functions `(state, x, t) -> colour`; no I/O, no HA objects.
- **R2** The strip length **is** the fixture count, exactly as WLED renders a strip of N pixels:
  effect pixel `i` maps to fixture `i`, one colour each. No virtual resolution, no reduction
  step (Sander, 24-12: "same way as WLED does it"). A 5-fixture strip is a 5-pixel WLED strip;
  effect speed, widths and segment semantics therefore scale with the strip length as in WLED.
- **R3** WLED's own mapping helpers (`ledmap`/reversal/segment options) are honoured where the
  effect metadata uses them; the fixture order in the config entry is the pixel order.
- **R4** Deterministic: seeded PRNG per effect instance; same seed + same inputs = same frame.
  (Property test.)
- **R5** Effect state advances per tick from a monotonic clock; time-based effects are independent
  of the tick rate.

## 4. Smoothness (S) — the primary quality bar
- **S1** No visible steps, no flash at a mode change, no desync, no pop on (re)join. *(Since
  30-12-2026, a light that joins in with plain light gets its colour first, and then fades to its
  brightness. So all lights come on in the same colour, whatever they had before,
  [ADR 0003](adr/0003-driving-real-lights.md#a-colour-and-a-brightness-at-once). Since 31-12-2026,
  one that is off comes on before that, in what it showed last. It is seen for a moment, and that is
  the price for bulbs that lose a colour while they are off,
  [ADR 0003](adr/0003-driving-real-lights.md#on-first).)*
- **S2** Tick scheduler on a monotonic clock; each frame sent with a transition ≈ tick length,
  so the displayed change is continuous; per-fixture transition adapted to the fixture's measured
  latency and capabilities. *(Amended 31-12-2026: in plain light, a fixture that can fade is told
  where to get and in what time, and gets no frames, unless that takes longer than it can fade.)*
- **S3** Colour interpolation is done in a perceptual space (Oklab / CIELAB), never linear RGB;
  round-trip tested.
- **S4** Mode changes are either a cut or a short crossfade that never passes through white;
  no crossfade between a colour state and a colour-temperature state.
- **S5** Brightness independence: animation commands carry colour only; the HA brightness slider
  stays the master level and is never overwritten by an animation frame. *(Amended 28-12-2026: a
  native effect that is made of light puts a brightness into its commands, as a part of the master
  level, N2. All others leave it out.)*
- **S6** Latency adaptation: measured command latency sets the minimum tick; a fixture never gets a
  second command while one is in flight — frames are dropped, never queued. *(Amended 26-12-2026 for
  native effects: there, an answer is also a reason to decide anew what the light needs, N5. Since
  28-12-2026, no answer makes a tick of theirs longer, and a light can have several commands in
  flight, N4. Amended 31-12-2026: no fixture gets a colour or a brightness before it says that it is
  on, and nothing at all after it was switched off, until the strip is on again.)*
- **S7** Unchanged targets are skipped (with tolerance) to reduce traffic. *(Amended 30-12-2026:
  the colour, the white or the brightness that somebody chooses for a strip is told to all of its
  lights, even if the strip has it already,
  [ADR 0023](adr/0023-per-bulb-control.md#the-same-once-more).)*
- **S8** A lost fixture does not stall the strip; it rejoins when it returns. *(Amended 31-12-2026:
  a fixture that reports something else than plain light has told it is told again, and one that is
  on while the strip is off is switched off again,
  [ADR 0003](adr/0003-driving-real-lights.md#bulbs-that-go-their-own-way).)*
- **S9** Active effect, palette, speed and intensity survive an HA restart and resume. *(Since
  28-12-2026: effect, palette, colours, pace and the other controls of N3.)*

## 4b. Native effects (N) — added 26-12-2026
Effects made of fades instead of frames, for lights that answer too slowly for frames. They amend
S6, H2 and §10. WLED's effects, and everything else in this document, stay as they are.
*(Since 28-12-2026, they are the only effects next to Solid.)*
- **N1** Native effects have names that lead to none of WLED's, with or without the prefix (P7), and
  come right after Solid in the effect list. Phase A has three: Spread, Runner and Handover
  ([ADR 0013](adr/0013-fades-next-to-frames.md)). Phase B adds Trail, Curtain, Swell, Tide, Weather,
  Embers, Horizon, Duet, "Aurora (native)" and "Aurora 2 (native)"
  ([ADR 0018](adr/0018-the-native-catalogue.md), [ADR 0019](adr/0019-aurora-as-fades.md)). *(Amended
  28-12-2026: Runner and the two auroras are left. [removed-effects.md](removed-effects.md)
  describes the others. Candle has joined them, and has the name of a WLED effect, which is free
  now. So have Runner Dark and Runner Random, N11 and N12, and Runner is called Runner Wave, N13.)*
- **N2** A native effect is a path of colours, made of straight edges that are joined at knots. A
  light gets one command for each knot that reaches it — fade to the next one, arriving together
  with it — and keeps a colour without any ([ADR 0014](adr/0014-knots-and-seconds-per-spot.md)).
  *(Replaced 28-12-2026: time is a grid of ticks, in seconds and tenths of them. A light gets one
  command per tick at most, with a colour, a brightness or both. Its transition is over with the
  tick, and neighbours are one tick apart, also when an effect begins. A light that has what it
  needs gets none ([ADR 0025](adr/0025-the-tick-model.md)).)*
- **N3** Their pace is a number of seconds per spot, a control of its own; their direction is a
  control too, not an effect. Softness, depth and width are controls of those effects that use them,
  and unavailable while another one is on. All are live and persisted, and a change never makes a
  jump. *(Since 28-12-2026, every one of them also has an intensity: 0 is a transition as long as
  the tick, and 255 one of 0.3 seconds. The higher it is, the shorter.)*
- **N4** No fade is shorter than one and a half times what the lights take to answer, and a strip
  sends no more commands a second than its load budget. A pace that needs more shows fewer colours
  or is slower, and FauxLed says so. *(Replaced 28-12-2026: a tick is as long as somebody has set,
  in whole tenths of a second, and at least half a second. Nothing that the lights or their network
  need makes it longer. A light that has answered none of its last three commands misses its ticks
  until it does, and FauxLed says so ([ADR 0027](adr/0027-the-pace-you-set.md)).)*
- **N5** A light that answered late skips what it has missed: it is aimed at the first knot at least
  one busy time ahead. Nothing is stretched, no other light waits, one command is in flight for each
  light and nothing is queued ([ADR 0015](adr/0015-when-a-light-gets-its-next-fade.md)). *(Amended
  28-12-2026: it gets what is left of the tick, or takes part again in the next one. Several
  commands can be in flight for each light, and still nothing is queued.)*
- **N6** Native effects always wait for the answer of a light, whatever the delivery mode of the
  strip is. *(Withdrawn 28-12-2026: they never wait, whatever that mode is.)*
- **N7** They are pure functions of a light and a phase. Previews, restarts and stalls use the same
  function. Golden event traces take the place of golden frames, and simulated bulbs that of real
  ones, until somebody has filmed these ([ADR 0016](adr/0016-which-way-a-colour-takes.md)).
  *(Since 28-12-2026, the phase is the number of a tick.)*
- **N8** A palette is compiled into the fewest knots with which fades still show it, at the places
  where it has them. A faster pace drops the least noticeable ones, and never makes a fade shorter
  than N4 allows. No knot is black ([ADR 0017](adr/0017-the-palette-compiler.md)). *(Replaced
  28-12-2026: a wave takes a ring of colours from its palette, which are equally far apart round the
  colour circle. In a rainbow, these are red, yellow, green, cyan, blue and magenta. No light is
  told to go dark, unless an effect wants just that, N11.)*
- **N9** An effect declares what it needs. One that does not suit the lights of a strip is refused
  with the reason: whites for lights without an adjustable white, or a number of lights that it is
  not made for. It is never shown as something else. *(Withdrawn 28-12-2026: every effect that is
  left suits every strip.)*
- **N10** *(Added 28-12-2026.)* Effects only ask the engine, and the engine reaches lights through
  drivers. What a light can do is a record of its backend. Another brand or system is another
  backend, and never a change of an effect. Where a light can do less, the engine does the best it
  can, and the effect means the same ([ADR 0026](adr/0026-the-engine-and-its-backends.md)).
- **N11** *(Added 28-12-2026.)* An effect can want a light to be dark. Then it is off, and not only
  faint. If it can fade, it goes down to its faintest light first. The strip stays on. Runner Dark
  is the first of these: one spot of light runs from light to light in the six colours of N8, one
  after another, and all other lights are dark
  ([ADR 0027](adr/0027-the-pace-you-set.md#runner-dark)).
- **N12** *(Added 28-12-2026.)* Runner Random is like Runner Dark, but every light that the spot
  comes to draws its colour by chance. With a palette that somebody has chosen, it draws from the
  colours of that palette, and if there are only two of them, they take turns. With the palette
  "Default", it draws the first or the second colour of the strip, but not black, and a colour of a
  rainbow while nobody has chosen any. The seed of the strip decides
  ([ADR 0027](adr/0027-the-pace-you-set.md#runner-random)). *(Amended 29-12-2026: before, a spot
  kept the colour that it had drawn, and never drew the one of the spot before it.)*
- **N13** *(Added 28-12-2026.)* The name of a runner says what it does, so Runner has become Runner
  Wave, and Dark Runner has become Runner Dark. An effect that gets another name stays the same. Its
  old name and its old code lead to it for ever, wherever somebody names an effect and in whatever a
  strip has saved ([ADR 0024](adr/0024-the-legacy-family-is-removed.md#effects-with-another-name)).

## 5. Concurrency & performance (K)
- **K1** All fixtures of a strip are updated within one tick budget (target ≤ 50 ms for 8 fixtures).
  **No fixed fixture limit** — the count is bounded only by measured performance (Sander, 24-12).
- **K2** Per-fixture scheduling, not a group `light.turn_on` call (a group call serialises the
  commands and destroys per-fixture pacing).
- **K3** The frame loop is compute-only — state is subscribed, not polled; no I/O inside a frame.
- **K4** Asyncio throughout; no blocking calls in the event loop.
- **K5** Target footprint: < 5 % of one core at 10 fps with 8 fixtures; a graded benchmark suite
  measures CPU at 1, 4, 8, 16 and 32 fixtures so scaling is known, not assumed.
- **K6** Implementation language is chosen for measured performance. Python is used for the HA
  glue (config flow, entities, services). The animation hot path may be a native module
  (Rust/C/Cython wheel shipped per architecture inside the integration), or, if that proves
  impossible in HA, a separate compiled helper process. Decision is made after a benchmark of
  the pure-Python path; the requirement is the measured CPU budget in K5, not a preference.
- **K7** No blocking of HA's event loop: frame rendering runs in an executor or native thread,
  and the HA loop only marshals service calls.

## 6. Home Assistant integration & UX (H)
- **H1** HACS custom integration, domain `fauxled`; config flow creates a strip and its entity.
- **H2** A strip is a `light` entity with an `effect_list` of all 1-D WLED effect names, so HA's
  more-info dialog, scenes and voice control pick effects natively; speed/intensity/palette are
  exposed as attributes and selectable controls. *(Since 26-12-2026 the list also has the native
  effects, N1, and since 27-12-2026 it has WLED's under the names of P7. Since 28-12-2026, it has
  Solid and the native effects only, and neither WLED's speed nor its intensity. The intensity of N3
  is another one.)*
- **H3** Services: set effect, speed, intensity, palette, colours, playlist/sequence, next/previous.
  *(Since 28-12-2026 without intensity, and the speed is the master speed.)*
- **H4** Zero-friction setup: pick the lights, order them, done. *(Since 30-12-2026, a new strip is
  plain warm white of 2000 K then, and not orange,
  [ADR 0010](adr/0010-colour-temperature.md#what-a-new-strip-shows).)*
- **H5** Works in HA scenes, scripts, automations; scene snapshot/restore of the virtual state.
- **H6** Diagnostics: per-fixture latency, dropped frames, last error — as diagnostic sensors and
  one-shot diagnostics download.
- **H7** A Lovelace card is out of v1. *(Amended 27-12-2026: FauxLed has a card of its own, without
  dependencies, for what one changes often: brightness, colour, effect, its pace and palette. It
  uses ordinary actions, and a strip works without it,
  [ADR 0021](adr/0021-a-card-without-dependencies.md). It looks and works like Home Assistant's own
  for a light, [ADR 0022](adr/0022-a-card-like-home-assistants-own.md).)*
- **H8** In-situ self-test service: callable from HA, runs a scripted effect sweep across the
  configured fixture kinds and writes a pass/fail report with measured per-fixture latency
  (Sander's "testing on Home Assistant itself").

## 7. Documentation, contributor and agent friendliness (D)
- **D1** README: the problem and the answer in a few lines, what you get, install (Marketplace, HACS
  + manual), three-step quickstart, and the links to the deeper documents. Examples live in the
  guide, not the README.
- **D2** `AGENTS.md` at the repo root — the machine-facing manual: repo map, setup/build/test
  commands, coding conventions, how to add an effect, how to add a palette, what not to touch,
  definition of done.
- **D3** `docs/`: architecture, rendering & timing model, effect authoring guide + template,
  palette guide, compatibility matrix, contributing.
- **D4** Effect authoring API: one registry/decorator; an effect is a pure function with
  deterministic seeded RNG; adding one is a single file plus its metadata.
- **D5** Golden-image tests per effect at fixed seeds/times, plus a CLI that renders contact
  sheets (PNG/GIF) — so both humans and agents can inspect an effect without HA. *(Native effects
  have golden traces instead, N7.)*
- **D6** Machine-readable manifests `effects.json` / `palettes.json` generated from the registry —
  single source of truth, never hand-duplicated. *(Since 28-12-2026 only `palettes.json`.)*
- **D7** `CONTRIBUTING.md`: no CLA; DCO sign-off optional; conventional commits; issue/PR templates;
  PR checklist.
- **D8** CI gates: ruff, mypy --strict, pytest with coverage threshold, HA hassfest + HACS validation.
  *(Since 27-12-2026 also the tests of the card, with Node's own test runner.)*
- **D9** SemVer that follows from the commit messages (B6); a changelog that people write;
  deprecation policy: as long as the version begins with 0, a minor version may break something, and
  the changelog says so.

## 8. Legal & provenance (L)
- **L1** Licence: **MITNC-1.1 — MIT + No Capture License** by The Shop (`github.com/the-shop/mitnc`,
  tag `v1.1`, SPDX `LicenseRef-MITNC-1.1`), adopted by Sander 24-12-2026; it succeeds the 19-12
  MITNC-1.0 ("MIT + NO CLAUDE", Anthropic specifically excluded) and widens the excluded party to
  any lab with asymmetric AI-research restrictions or VIP-gated frontier access. MIT-style rights
  for everyone else; text-and-data-mining rights reserved against the excluded party. Copied
  verbatim into `LICENSE` with the copyright line changed. Source-available, **not OSI open
  source** — docs must say "source-available". Flow-down: copies and Covered Artifacts stay under
  MITNC. No CLA; a DCO sign-off covers inbound contributions. `pyproject.toml`:
  `license = "LicenseRef-MITNC-1.1"` + `license-files = ["LICENSE"]`.
- **L1a** Version pin: **MITNC-1.1** ("MIT + No Capture License", tag `v1.1`, commit `8dea197`,
  published 24-12-2026) — Sander's decision 24-12. Copied verbatim into the repo with the
  copyright line changed to Sander Kooger; SPDX `LicenseRef-MITNC-1.1`.
- **L1b** Consequence — corrected 24-12-2026 after reading the licence text (§2(c) v1.0, §2(d) v1.1):
  **contributors may use any agent or AI tool they choose, Claude Code included.** The licence
  forbids only that Anthropic (or any other Excluded Party) be granted any right to retain,
  train on, evaluate on or distil the Work; independent licensees' use with their own chosen
  tools is expressly allowed and grants the vendor no rights. README wording: "contributors may
  use any AI tool; Anthropic gains no training rights here". Sander: "it's not too serious —
  we're being an asshole because Dario is being one too."
- **L1c** Add `robots.txt` AI-crawler blocks (ClaudeBot, Claude-Web, Claude-User,
  Claude-SearchBot, anthropic-ai) only if we host docs ourselves — GitHub honours none.
- **L2** Clean-room statement in `NOTICE`: WLED names, descriptions, palette names and colour data
  are referenced; WLED is EUPL-1.2-or-later; no WLED source code is copied; reference pinned to the
  commit above; contributors must not paste WLED code.
- **L3** `docs/provenance.md`: the pinned reference and exactly what was taken from it.
- **L4** Dependency licence audit in CI.

## 9. Quality gates (Q)
- **Q1** Unit tests for the colour layer across all §C1 modes; property-based round trips.
- **Q2** Timing tests with simulated fixtures of differing latency and loss.
- **Q3** Integration tests with the HA test harness: config flow, light entity, services.
- **Q4** Bench acceptance on real hardware: the five living-room spots vs the WLED strip,
  side-by-side visual check, recorded.
- **Q5** Performance test at the fixture limits.

## 9b. Testing and monitoring on the live HA instance (T)
- **T1** Automated in-HA test harness: a pytest-plugin / script that loads the integration into a
  real HA test instance and verifies entity states, services and effect changes.
- **T2** On-device self-test service (H8) run against the real bulbs before any release, and a
  long soak (≥ 24 h) monitoring dropped frames, latency drift and CPU.
- **T3** Diagnostic sensors visible in HA: per-fixture round-trip latency, frames sent/skipped,
  errors, current effect/time base — Sander watches the animation's health from HA itself.
- **T4** Live visual acceptance: side-by-side against the WLED strip on the bench and the five
  spots, recorded (photo/video) for each release.
- **T5** Synthetic fixture adapters in CI that emulate slow, lossy and mixed-capability bulbs.

## 10. Non-goals (v1)
- WLED 2-D effects and matrix layouts.
- Audio-reactive effects (Sander, 24-12-2026: not for now).
- Emulating the WLED device network protocol, UDP sync, or being discoverable as a WLED node.
- Driving ESP32 / NeoPixel hardware directly; DMX; e1.31.
- Controls beyond WLED's own effect parameter set, except the six of native effects (N3).

## 11. WLED facts that constrain us (from the code read)
- Effect metadata carries name, parameter names, colour slots, flags and defaults — our manifest
  mirrors that structure.
- Speed and intensity are 8-bit (0–255); palette index 0–72.
- 31 particle-system effects share a separate engine → own subsystem, can be deferred.
- Audio-reactive variants exist and WLED has a `simulateSound` fallback when no audio source is
  present → we need a defined synthetic-audio default.
- Nominal internal frame rate is ~42 fps; our tick is far slower → interpolation between ticks is
  mandatory (S2), not optional.

## 12. CI/CD — delivery pipeline (B)
- **B1** GitHub Actions on every push and PR, required checks: `ruff`, `mypy --strict`, `pytest`
  (unit + HA integration harness), manifest completeness (`effects.json` / `palettes.json`
  regenerated and diff-clean), golden-image test, hassfest + HACS validation, licence-header check.
- **B2** Test matrix: every Python version HA supports (current, plus one previous) on linux
  x86_64 and aarch64.
- **B3** Build job for any native component: wheels built with maturin/cibuildwheel for
  x86_64 + aarch64, both manylinux and musl (HA OS is Alpine/musl), installed and tested in the
  same matrix, and attached to the GitHub release.
- **B4** Benchmark job: measures CPU and frame timing at 1, 4, 8, 16, 32 fixtures; fails on a
  regression over the agreed threshold.
- **B5** Preview artifact: the contact sheet / effect gallery image is rendered in CI and uploaded
  per PR for visual review without a human running anything.
- **B6** Release automation: push to `main` → version from its Conventional Commits (`feat` minor,
  `fix` patch, breaking major, but minor below 1.0.0) → changelog heading + tag → GitHub Release +
  HACS zip, once all checks have passed on that very commit. The messages are checked on every PR
  ([ADR 0009](adr/0009-releases-from-commit-messages.md)).
- **B7** Pre-commit hooks mirror the same lint/type/test gates, and check the commit message, so
  contributors catch failures locally before CI.
- **B8** In-situ bench tests (T1–T4) stay a manual staging gate before a release, not in CI.
- **B9** Branch protection on `main`: the B1 checks must be green; no direct push after bootstrap.

## 13. Working agreement — who builds what (X)
- **X1** Implementation is done by the Claude Code CLI (Anthropic) driven by Anna, not by Anna
  herself. Anna plans, writes the briefs, reviews the output, runs the verification and makes
  the commits and pushes.
- **X2** Model: Opus, effort `max`, run through the CLIProxyAPI hub with the profile runner
  `~/.hermes/profiles/anna/skills/autonomous-ai-agents/claude-code/scripts/claude-hub-runner.py`
  (Karl's Christmas present, 24-12-2026). Verified on the hub: `--model opus --effort max` →
  `claude-opus-5-6` (also `claude-sonnet-5-6`, `claude-fable-5-2`). The canonical model from
  `modelUsage` is recorded in each run's log.
- **X2a** Hub rules as probed 24-12-2026: consults = `--bare --model fable --tools ''`; **subagent
  spawning needs a non-bare run** — `--bare` exposes only Bash/Read/Edit and no Task tool, so
  `--agents` + `@name` silently has nothing to invoke. Agentic runs: omit `--bare`, give
  `--agents '{...}'`, generous `--max-turns`, `--output-format json`.
- **X3** One work unit = one brief (in scratch, self-contained, with a hard no-list and stop
  conditions), run in print mode with `--effort max`, `--max-turns` and `--max-budget-usd`,
  output as JSON. Anna then verifies claims against the repo and live state with her own reads.
- **X4** Nothing is pushed until CI is green; commits are small and conventional; work lands on
  a branch and merges through a PR.
- **X5** Licence note (corrected 24-12-2026, see L1b): contributors may use any agent they like,
  Claude Code included; the licence withholds training rights from Anthropic, not the tool from
  the contributor. Builders may use Claude Code; record the model in each run log.

## 14. Open decisions for Sander
Decided 24-12-2026: no audio-reactive effects in v1; no fixture limit; repo is the project
name under `github.com/sanderkooger` (`sanderkooger/FauxLed`); particle-system effects
"if possible" — included in v1 if they fit the tick budget, else deferred and marked partial
in the manifest; licence is MITNC (see L1); built by Claude Code Opus 5.6 at effort max,
orchestrated by Anna (X1–X4); CI must include the test gates at minimum plus native-wheel
builds and benchmarks where applicable (B1–B9).
All decisions closed 24-12-2026: rendering at fixture-count resolution (R2, "same way WLED does
it"), MITNC-1.1 (L1a), preview CLI in v1 (D5), repo public. No open decisions
remain; Anna decides day-to-day design calls and escalates only genuine unknowns.

Execution note (24-12): high Claude budget this week; strict quality bar — tidy repo, full docs,
TDD, automate everything automatable.
