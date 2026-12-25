# ADR 0001: engine design and language

Date: 24 December 2026 · Status: accepted · Scope: Phase 1, the core package

*Phase 3, 25 December 2026:* 20 more effects. They needed no change to these decisions, but a third
way to blend. The cost of all 30 effects was measured again.

## Decision

1. **The engine is pure Python and needs only the standard library.** Drawing a frame for 8 fixtures
   at 10 frames a second takes at most 0.6 % of a core. The budget is 5 % (K5).
2. **An effect is a stateless function of time.** Any frame can be drawn on its own, so the tick
   rate, a restart and a change of speed cannot disturb an effect.
3. **One function, `fauxled.effect.render`, is the seam for a native core**, should one ever be
   needed.

Codes such as K5 refer to [requirements.md](../requirements.md).

## Language: the evidence

All numbers are processor time on one machine: Python 3.14.4 on a virtual machine with an Intel Xeon
E5-2673 v3 at 2.40 GHz. At 10 frames a second, 1 ms per frame is 1 % of a core.

### What the engine costs

`uv run python tools/bench_frame.py` measures `Strip.advance`: effect, palette lookup, colour
pipeline and the comparison with what was sent before. Rainbow on 32 fixtures took **0.362 ms per
frame**, the median of five rounds of 2,000 frames. All effects, in ms per frame:

| Fixtures | 1 | 4 | 8 | 16 | 32 | 8 at 10 fps |
|---|---|---|---|---|---|---|
| Solid | 0.010 | 0.022 | 0.036 | 0.064 | 0.126 | 0.04 % |
| Blink | 0.012 | 0.025 | 0.042 | 0.077 | 0.145 | 0.04 % |
| Breathe | 0.025 | 0.063 | 0.118 | 0.232 | 0.458 | 0.12 % |
| Wipe | 0.034 | 0.050 | 0.075 | 0.115 | 0.205 | 0.07 % |
| Wipe Random | 0.051 | 0.116 | 0.201 | 0.371 | 0.793 | 0.20 % |
| Sweep | 0.031 | 0.050 | 0.073 | 0.117 | 0.204 | 0.07 % |
| Rainbow | 0.021 | 0.055 | 0.096 | 0.178 | 0.335 | 0.10 % |
| Fade | 0.028 | 0.071 | 0.127 | 0.236 | 0.468 | 0.13 % |
| Theater | 0.017 | 0.043 | 0.080 | 0.140 | 0.259 | 0.08 % |
| Theater Rainbow | 0.021 | 0.057 | 0.102 | 0.192 | 0.373 | 0.10 % |
| Running | 0.027 | 0.074 | 0.162 | 0.245 | 0.463 | 0.16 % |
| Saw | 0.028 | 0.075 | 0.137 | 0.252 | 0.510 | 0.14 % |
| Twinkle | 0.017 | 0.074 | 0.192 | 0.640 | 2.186 | 0.19 % |
| Strobe | 0.011 | 0.024 | 0.040 | 0.072 | 0.136 | 0.04 % |
| Strobe Rainbow | 0.013 | 0.025 | 0.042 | 0.076 | 0.153 | 0.04 % |
| Strobe Mega | 0.012 | 0.025 | 0.043 | 0.077 | 0.147 | 0.04 % |
| Chase | 0.031 | 0.065 | 0.092 | 0.133 | 0.244 | 0.09 % |
| Chase Rainbow | 0.033 | 0.096 | 0.141 | 0.249 | 0.437 | 0.14 % |
| Rainbow Runner | 0.023 | 0.071 | 0.116 | 0.195 | 0.394 | 0.12 % |
| Chase 2 | 0.015 | 0.055 | 0.088 | 0.123 | 0.243 | 0.09 % |
| Color Clouds | 0.036 | 0.109 | 0.199 | 0.435 | 1.016 | 0.20 % |
| Fireworks | 0.046 | 0.244 | 0.485 | 0.939 | 1.935 | 0.48 % |
| Gradient | 0.018 | 0.050 | 0.083 | 0.154 | 0.298 | 0.08 % |
| Loading | 0.012 | 0.062 | 0.102 | 0.178 | 0.311 | 0.10 % |
| Running Dual | 0.026 | 0.063 | 0.108 | 0.203 | 0.382 | 0.11 % |
| Lightning | 0.020 | 0.051 | 0.085 | 0.169 | 0.304 | 0.09 % |
| Juggle | 0.089 | 0.302 | 0.579 | 1.132 | 2.361 | **0.58 %** |
| Twinklefox | 0.038 | 0.108 | 0.197 | 0.377 | 0.740 | 0.20 % |
| Sparkle | 0.012 | 0.029 | 0.052 | 0.092 | 0.176 | 0.05 % |
| Heartbeat | 0.028 | 0.065 | 0.119 | 0.232 | 0.421 | 0.12 % |
| Color Clouds, busiest | 0.147 | 0.247 | 0.367 | 0.633 | 1.134 | 0.37 % |

"Busiest" is during a crossfade, with the palette that is computed anew for every frame. Each number
is the median of three runs. These differed by 12 % at the median, and by a factor of two in a few
cells, because the machine had other work too. On Python 3.13.17, Juggle was the most expensive as
well, with 0.54 ms for 8 fixtures.

The cost grows with the length of the strip, except for Twinkle: there it grows with the square,
because each pixel compares its random number with those of all others.

### What Home Assistant adds

The engine is the smaller part of the work. A throwaway script called `light.turn_on` for each
fixture and frame in Home Assistant 2026.12.3, with fake lights that only store their colour and
write their state. There was no recorder, user interface or real light protocol, so a real
installation costs more. Two runs gave:

| Lights | Sending one frame | At 10 fps |
|---|---|---|
| 8 | 1.7 and 1.9 ms | 1.7–1.9 % |
| 32 | 6.6 and 6.7 ms | 6.6–6.7 % |

### Projection: 8 fixtures at 10 Hz

| | Share of a core |
|---|---|
| Drawing the most expensive effect | 0.6 % |
| Sending, without a real light protocol | 1.9 % |
| **Together** | **2.5 %**, against a budget of 5 % |

On a processor four times slower, drawing would take 2.4 % and sending 7.6 %. A slow home server
would exceed the budget because of the service calls, not because of the engine.

### Alternatives

- **A native core (Rust with PyO3).** It could save at most the 0.6 % and nothing of the 1.9 %. In
  return, every release would need wheels for two processor types and two C libraries (B3). Not
  worth it.
- **numpy.** The same Rainbow, with identical colours, took 0.071 ms instead of 0.083 ms for 8
  pixels and 0.074 ms instead of 0.271 ms for 32. That is hardly a gain at the size that matters,
  and it would add a dependency to the core. Worth another look only for strips of many dozens of
  fixtures.

### The seam

`render` is given an effect, its settings, the strip length, two times, a seed and the wrap mode. It
returns one colour per pixel and keeps nothing between two calls. A native version could take over
the effects it knows and leave the others to Python. Two things would reopen this decision: effects
that simulate many particles, or a measured frame of more than about 2 ms for 8 fixtures.

## Effects

- An effect gets a `Context` and returns the colour of one pixel (R1). It holds the pixel, the strip
  length, the time, every WLED control, the palette and the random numbers.
- **Two times.** `t` is effect time. The engine has already applied the master speed and the
  effect's own speed slider, by adding up scaled ticks, so neither can make an animation jump (P2a).
  `strip_t` leaves out the speed slider. It is for motion that another slider controls.
- **Speed law.** A slider value `v` means a factor of 2^((v − 128) / 64), so ¼ at 0, 1 at 128 and
  almost 4 at the top. WLED does not document its own law. Two public previews fit ours: Wipe Random
  at 192 runs 1.95 times as fast as Wipe at 127, and ours would be 2.02.
- **Randomness by key.** `ctx.random(7, 3)` always gives the same number for a seed. Nothing depends
  on the order or number of calls (R4), so the same seed gives the same frames at any tick rate
  (R5).
- **The price.** Effects that build on their previous frame, such as fire and the particle systems,
  do not fit this model. They will need state that the engine keeps for them. None of the first 30
  needs it, so it is not designed yet.

## The first ten effects

They were chosen to cover the whole effect API, not to be the ten prettiest. The controls are the
ones WLED shows, with its labels; "speed" and "intensity" are its own labels for the first two
sliders.

| Effect | Controls | What it brings |
|---|---|---|
| Solid | colour 1 | the simplest case |
| Blink | speed, Duty cycle, colours 1–2, palette | sudden changes |
| Breathe | speed, colours 1–2, palette | a changing level of light |
| Wipe | speed, intensity, colours 1–2, palette | a moving edge |
| Wipe Random | speed, palette | chance |
| Sweep | speed, intensity, colours 1–2, palette | a change of direction |
| Rainbow | speed, Size, palette | a palette that moves |
| Rainbow Runner | speed, Size, colour 1 (as "Bg"), palette | motion in circles, also on very short strips |
| Color Clouds | speed, intensity, Clouds, Colors, Distance, Cozy, palette | noise, custom sliders, a checkbox, the second clock |
| Fireworks | Frequency, colours 1–2, palette | independent events, no speed slider |

## The strip

- `advance(elapsed_ms)` is the whole engine: no clock, no I/O. `tick()` calls it with the time since
  the last tick, from a monotonic clock that tests can replace (S2).
- **Crossfades (S4).** A change that shows at once fades over in 750 ms, WLED's default. Each frame
  moves from what is shown towards what the effect wants at that moment. Measuring from the old
  colours all the time would make a jump when a moving effect passes the opposite hue. Changes of
  speed, and changes that do not show yet, need no fade.
- **Skipped targets (S7).** A target counts as unchanged if no channel differs by more than 1 from
  the colour that was last sent. Comparing with what was sent lets small steps add up. Black is
  always sent. `resend()` is for commands that were dropped or failed and for lights that return
  (S6, S8).
- **Saved state (S9, H5)** is a flat dictionary of JSON values. It includes both times and the seed,
  so a restored strip continues with the very next frame. A damaged state is refused as a whole.
- **Threads (K7).** A `Strip` has no locks. Phase 2 should give each strip one worker thread for
  everything: frames, changes and snapshots.

## Colour

- **Ranges are those of Home Assistant's light services**, so values can be passed on unchanged:
  channels 0–255, hue 0–360, saturation 0–100, temperature in kelvins. The Phase 1 brief says 0–1
  for saturation, but Home Assistant's documentation and code use 0–100.
- Conversions were checked against Home Assistant 2026.12.3. A conversion that cannot hold every
  colour returns `Fitted`, which tells whether the colour was clipped (C3).
- **Oklab for all blending (S3).** WLED blends RGB values, so between two stops our palettes differ
  slightly: by 0.014 on average and 0.145 at worst (in Tiamat), on a scale where black and white are
  1 apart.
- **Three ways to blend.** `mix` is the straight line, for levels of light. `crossfade` goes round
  the colour circle and never gets paler than its paler end. Bulbs show grey as white, and on the
  way from red to cyan the straight line gets 92 % white. `cover` is for a pixel that something
  covers in part, such as a light on its way from one bulb to the next. It gives the light of both
  parts together. With an even blend that light would almost go out between two bulbs, because half
  the lightness is an eighth of the light.

## Palettes

- **Stops are used exactly as stored.** This settles the open question about gamma: WLED's
  correction makes its LEDs match a monitor, so the stored values are monitor colours, as
  `rgb_color` is.
- Position 0 is the first stop and 1 the last. Sixteen-colour palettes are spread evenly.
- **"Palette wrapping"** has WLED's four options and its default. The seam between the last colour
  and the first takes 1/16 of a closed palette, as measured in WLED's previews.
- **The six computed palettes** follow the previews. `* Random Cycle` changes every 5 seconds, as in
  WLED, with our own rules for colours that go together. `Default` stands for a palette that each
  effect chooses; for most it is the first colour.

## Previews

The suffix decides. A `.gif` plays in real time. A `.png` contact sheet has a column for each
fixture and a row for each frame, so one still picture shows the motion. Tests compare decoded
pixels, since the bytes of a file depend on the version of Pillow.

## Left open

For Phase 2, which settled these points in [ADR 0003](0003-driving-real-lights.md):

- **Darkness against S5.** Blink, Wipe and Fireworks need fixtures to go dark. S5 says that a frame
  carries colour only. The fixture mapping has to reconcile the two.
- **Flashing.** Blink reaches 1.5 flashes a second at full speed, and 7.6 if the master speed is at
  its highest too. Accessibility guidelines (WCAG 2.3.1) draw the line at three. Decide on a limit
  or a warning.
- **Load on Home Assistant.** 8 fixtures at 10 fps cause up to 80 state changes a second. Measure
  what the recorder and real integrations make of that.
- **RGBWW conversion** (C1) belongs to the fixture mapping, together with the lights' own white
  points.

What could not be determined about WLED itself is listed in
[provenance.md](../provenance.md#undetermined).
