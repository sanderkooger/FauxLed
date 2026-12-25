# ADR 0001: engine design and language

Date: 24 December 2026 · Status: accepted · Scope: Phase 1, the core package

*Phase 3, 25 December 2026:* 40 more effects, in two batches. They needed no change to these
decisions, but a third way to blend. The cost of all 50 effects was measured again.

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
pipeline and the comparison with what was sent before. Rainbow on 32 fixtures took **0.341 ms per
frame**, the median of five rounds of 2,000 frames. All effects, in ms per frame:

| Fixtures | 1 | 4 | 8 | 16 | 32 | 8 at 10 fps |
|---|---|---|---|---|---|---|
| Solid | 0.010 | 0.021 | 0.035 | 0.064 | 0.121 | 0.04 % |
| Blink | 0.014 | 0.027 | 0.045 | 0.078 | 0.147 | 0.04 % |
| Breathe | 0.028 | 0.066 | 0.114 | 0.208 | 0.395 | 0.11 % |
| Wipe | 0.035 | 0.053 | 0.075 | 0.120 | 0.207 | 0.07 % |
| Wipe Random | 0.056 | 0.122 | 0.206 | 0.369 | 0.702 | 0.21 % |
| Random Colors | 0.040 | 0.113 | 0.205 | 0.389 | 0.759 | 0.20 % |
| Sweep | 0.035 | 0.053 | 0.077 | 0.121 | 0.208 | 0.08 % |
| Dynamic | 0.030 | 0.077 | 0.138 | 0.254 | 0.491 | 0.14 % |
| Colorloop | 0.025 | 0.057 | 0.096 | 0.173 | 0.331 | 0.10 % |
| Rainbow | 0.024 | 0.057 | 0.099 | 0.182 | 0.342 | 0.10 % |
| Scan | 0.018 | 0.076 | 0.099 | 0.145 | 0.236 | 0.10 % |
| Scan Dual | 0.019 | 0.094 | 0.132 | 0.187 | 0.294 | 0.13 % |
| Fade | 0.032 | 0.077 | 0.132 | 0.244 | 0.459 | 0.13 % |
| Theater | 0.021 | 0.047 | 0.081 | 0.142 | 0.257 | 0.08 % |
| Theater Rainbow | 0.026 | 0.061 | 0.108 | 0.196 | 0.366 | 0.11 % |
| Running | 0.031 | 0.079 | 0.134 | 0.247 | 0.467 | 0.13 % |
| Saw | 0.032 | 0.080 | 0.143 | 0.254 | 0.477 | 0.14 % |
| Twinkle | 0.022 | 0.074 | 0.195 | 0.623 | 2.228 | 0.20 % |
| Dissolve | 0.021 | 0.047 | 0.082 | 0.147 | 0.283 | 0.08 % |
| Dissolve Rnd | 0.025 | 0.064 | 0.115 | 0.211 | 0.416 | 0.12 % |
| Sparkle Dark | 0.021 | 0.046 | 0.080 | 0.145 | 0.270 | 0.08 % |
| Sparkle+ | 0.021 | 0.047 | 0.079 | 0.142 | 0.274 | 0.08 % |
| Strobe | 0.014 | 0.028 | 0.045 | 0.077 | 0.144 | 0.04 % |
| Strobe Rainbow | 0.014 | 0.029 | 0.047 | 0.084 | 0.153 | 0.05 % |
| Strobe Mega | 0.015 | 0.029 | 0.047 | 0.084 | 0.153 | 0.05 % |
| Android | 0.016 | 0.073 | 0.097 | 0.141 | 0.228 | 0.10 % |
| Chase | 0.037 | 0.074 | 0.094 | 0.143 | 0.236 | 0.09 % |
| Chase Random | 0.051 | 0.139 | 0.198 | 0.319 | 0.565 | 0.20 % |
| Chase Rainbow | 0.039 | 0.099 | 0.148 | 0.242 | 0.435 | 0.15 % |
| Chase Flash | 0.017 | 0.034 | 0.056 | 0.098 | 0.183 | 0.06 % |
| Chase Flash Rnd | 0.027 | 0.057 | 0.095 | 0.163 | 0.292 | 0.10 % |
| Rainbow Runner | 0.027 | 0.075 | 0.116 | 0.198 | 0.352 | 0.12 % |
| Traffic Light | 0.014 | 0.027 | 0.045 | 0.078 | 0.145 | 0.04 % |
| Sweep Random | 0.057 | 0.124 | 0.220 | 0.388 | 0.703 | 0.22 % |
| Chase 2 | 0.019 | 0.043 | 0.074 | 0.129 | 0.233 | 0.07 % |
| Color Clouds | 0.042 | 0.116 | 0.207 | 0.418 | 0.811 | 0.21 % |
| Scanner | 0.052 | 0.120 | 0.183 | 0.312 | 0.569 | 0.18 % |
| Fireworks | 0.039 | 0.213 | 0.470 | 0.898 | 1.915 | 0.47 % |
| Gradient | 0.023 | 0.055 | 0.085 | 0.153 | 0.276 | 0.09 % |
| Loading | 0.014 | 0.066 | 0.099 | 0.162 | 0.324 | 0.10 % |
| Running Dual | 0.024 | 0.063 | 0.110 | 0.195 | 0.386 | 0.11 % |
| Chase 3 | 0.017 | 0.040 | 0.071 | 0.122 | 0.219 | 0.07 % |
| Tri Wipe | 0.037 | 0.051 | 0.068 | 0.118 | 0.177 | 0.07 % |
| Tri Fade | 0.030 | 0.069 | 0.121 | 0.225 | 0.425 | 0.12 % |
| Lightning | 0.022 | 0.051 | 0.091 | 0.163 | 0.310 | 0.09 % |
| Scanner Dual | 0.063 | 0.155 | 0.240 | 0.391 | 0.693 | 0.24 % |
| Juggle | 0.092 | 0.314 | 0.594 | 1.150 | 2.433 | **0.59 %** |
| Twinklefox | 0.045 | 0.118 | 0.208 | 0.390 | 0.788 | 0.21 % |
| Sparkle | 0.015 | 0.032 | 0.055 | 0.097 | 0.178 | 0.06 % |
| Heartbeat | 0.030 | 0.068 | 0.122 | 0.225 | 0.421 | 0.12 % |
| Color Clouds, busiest | 0.156 | 0.259 | 0.379 | 0.654 | 1.167 | 0.38 % |

"Busiest" is during a crossfade, with the palette that is computed anew for every frame. Each number
is the median of three runs. These differed by 4 % at the median, and by up to 42 % in a few cells,
because the machine had other work too. On Python 3.13.17, Juggle was the most expensive as well,
with 0.61 ms for 8 fixtures.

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
  That slider is the first one, if its name in WLED speaks of a speed: "Effect speed" for most
  effects, and "Repeat speed" for Dissolve. `strip_t` leaves it out. It is for motion that another
  slider controls.
- **Speed law.** A slider value `v` means a factor of 2^((v − 128) / 64), so ¼ at 0, 1 at 128 and
  almost 4 at the top. WLED does not document its own law. Two public previews fit ours: Wipe Random
  at 192 runs 1.95 times as fast as Wipe at 127, and ours would be 2.02.
- **Randomness by key.** `ctx.random(7, 3)` always gives the same number for a seed. Nothing depends
  on the order or number of calls (R4), so the same seed gives the same frames at any tick rate
  (R5).
- **The price.** Effects that build on their previous frame, such as fire and the particle systems,
  do not fit this model. They will need state that the engine keeps for them. None of the first 50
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
