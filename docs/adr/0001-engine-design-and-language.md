# ADR 0001: engine design and language

Date: 24 December 2026 · Status: accepted · Scope: Phase 1, the core package

*Phase 3, 25 December 2026:* 94 more effects, in five batches. They needed no change to these
decisions, but a third way to blend, a way to say that a control does nothing, and one frame of the
past ([ADR 0004](0004-what-an-effect-knows-of-the-past.md)). The cost of all 104 effects was
measured again.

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
pipeline and the comparison with what was sent before. Rainbow on 32 fixtures took **0.36–0.39 ms
per frame** in five runs, each the median of five rounds of 2,000 frames. All effects, in ms per
frame:

| Fixtures | 1 | 4 | 8 | 16 | 32 | 8 at 10 fps |
|---|---|---|---|---|---|---|
| Solid | 0.011 | 0.022 | 0.038 | 0.067 | 0.133 | 0.04 % |
| Blink | 0.016 | 0.029 | 0.050 | 0.083 | 0.156 | 0.05 % |
| Breathe | 0.030 | 0.067 | 0.118 | 0.217 | 0.412 | 0.12 % |
| Wipe | 0.035 | 0.054 | 0.076 | 0.123 | 0.215 | 0.08 % |
| Wipe Random | 0.063 | 0.131 | 0.224 | 0.400 | 0.773 | 0.22 % |
| Random Colors | 0.044 | 0.122 | 0.225 | 0.436 | 0.853 | 0.23 % |
| Sweep | 0.036 | 0.054 | 0.082 | 0.129 | 0.216 | 0.08 % |
| Dynamic | 0.031 | 0.082 | 0.145 | 0.258 | 0.532 | 0.15 % |
| Colorloop | 0.028 | 0.059 | 0.099 | 0.184 | 0.366 | 0.10 % |
| Rainbow | 0.025 | 0.063 | 0.110 | 0.194 | 0.356 | 0.11 % |
| Scan | 0.020 | 0.082 | 0.106 | 0.151 | 0.253 | 0.11 % |
| Scan Dual | 0.021 | 0.096 | 0.147 | 0.192 | 0.295 | 0.15 % |
| Fade | 0.033 | 0.082 | 0.133 | 0.243 | 0.463 | 0.13 % |
| Theater | 0.022 | 0.048 | 0.083 | 0.142 | 0.262 | 0.08 % |
| Theater Rainbow | 0.028 | 0.064 | 0.107 | 0.199 | 0.390 | 0.11 % |
| Running | 0.032 | 0.080 | 0.142 | 0.254 | 0.470 | 0.14 % |
| Saw | 0.034 | 0.081 | 0.140 | 0.254 | 0.480 | 0.14 % |
| Twinkle | 0.023 | 0.079 | 0.208 | 0.619 | 2.303 | 0.21 % |
| Dissolve | 0.022 | 0.049 | 0.084 | 0.156 | 0.298 | 0.08 % |
| Dissolve Rnd | 0.027 | 0.068 | 0.121 | 0.223 | 0.446 | 0.12 % |
| Sparkle Dark | 0.022 | 0.047 | 0.081 | 0.147 | 0.278 | 0.08 % |
| Sparkle+ | 0.022 | 0.048 | 0.082 | 0.148 | 0.279 | 0.08 % |
| Strobe | 0.015 | 0.028 | 0.046 | 0.080 | 0.147 | 0.05 % |
| Strobe Rainbow | 0.015 | 0.031 | 0.051 | 0.091 | 0.176 | 0.05 % |
| Strobe Mega | 0.016 | 0.030 | 0.050 | 0.086 | 0.158 | 0.05 % |
| Blink Rainbow | 0.021 | 0.043 | 0.071 | 0.128 | 0.238 | 0.07 % |
| Android | 0.019 | 0.081 | 0.097 | 0.145 | 0.246 | 0.10 % |
| Chase | 0.041 | 0.077 | 0.101 | 0.150 | 0.249 | 0.10 % |
| Chase Random | 0.051 | 0.137 | 0.206 | 0.316 | 0.558 | 0.21 % |
| Chase Rainbow | 0.040 | 0.099 | 0.151 | 0.252 | 0.450 | 0.15 % |
| Chase Flash | 0.018 | 0.038 | 0.056 | 0.101 | 0.190 | 0.06 % |
| Chase Flash Rnd | 0.028 | 0.061 | 0.094 | 0.165 | 0.294 | 0.09 % |
| Rainbow Runner | 0.029 | 0.083 | 0.124 | 0.220 | 0.371 | 0.12 % |
| Colorful | 0.024 | 0.054 | 0.086 | 0.154 | 0.290 | 0.09 % |
| Traffic Light | 0.016 | 0.029 | 0.049 | 0.083 | 0.155 | 0.05 % |
| Sweep Random | 0.059 | 0.136 | 0.233 | 0.400 | 0.768 | 0.23 % |
| Chase 2 | 0.023 | 0.050 | 0.081 | 0.138 | 0.248 | 0.08 % |
| Aurora | 0.119 | 0.314 | 0.551 | 1.006 | 1.932 | 0.55 % |
| Color Clouds | 0.044 | 0.113 | 0.185 | 0.420 | 0.834 | 0.18 % |
| Stream | 0.048 | 0.122 | 0.220 | 0.446 | 0.852 | 0.22 % |
| Scanner | 0.053 | 0.122 | 0.203 | 0.331 | 0.609 | 0.20 % |
| Rain | 0.029 | 0.142 | 0.397 | 1.047 | 2.381 | 0.40 % |
| Pride 2015 | 0.037 | 0.091 | 0.180 | 0.288 | 0.542 | 0.18 % |
| Colorwaves | 0.037 | 0.095 | 0.172 | 0.315 | 0.581 | 0.17 % |
| Fireworks | 0.045 | 0.188 | 0.469 | 0.877 | 2.035 | 0.47 % |
| Tetrix | 0.048 | 0.122 | 0.182 | 0.304 | 0.557 | 0.18 % |
| Fire Flicker | 0.034 | 0.078 | 0.135 | 0.259 | 0.489 | 0.13 % |
| Gradient | 0.023 | 0.055 | 0.087 | 0.152 | 0.286 | 0.09 % |
| Loading | 0.017 | 0.069 | 0.107 | 0.178 | 0.302 | 0.11 % |
| Fairy | 0.032 | 0.053 | 0.091 | 0.166 | 0.302 | 0.09 % |
| Two Dots | 0.038 | 0.069 | 0.095 | 0.145 | 0.245 | 0.10 % |
| Fairytwinkle | 0.033 | 0.086 | 0.158 | 0.294 | 0.540 | 0.16 % |
| Running Dual | 0.027 | 0.064 | 0.110 | 0.200 | 0.374 | 0.11 % |
| Chase 3 | 0.019 | 0.041 | 0.068 | 0.116 | 0.207 | 0.07 % |
| Tri Wipe | 0.033 | 0.051 | 0.072 | 0.111 | 0.191 | 0.07 % |
| Tri Fade | 0.033 | 0.074 | 0.126 | 0.228 | 0.429 | 0.13 % |
| Lightning | 0.024 | 0.053 | 0.102 | 0.166 | 0.311 | 0.10 % |
| ICU | 0.031 | 0.074 | 0.133 | 0.241 | 0.467 | 0.13 % |
| Scanner Dual | 0.068 | 0.155 | 0.256 | 0.404 | 0.684 | 0.26 % |
| Stream 2 | 0.065 | 0.205 | 0.385 | 0.754 | 1.477 | 0.38 % |
| Oscillate | 0.027 | 0.071 | 0.102 | 0.159 | 0.274 | 0.10 % |
| Juggle | 0.094 | 0.310 | 0.588 | 1.234 | 2.245 | **0.59 %** |
| Palette | 0.027 | 0.061 | 0.103 | 0.195 | 0.353 | 0.10 % |
| Bpm | 0.036 | 0.090 | 0.174 | 0.343 | 0.557 | 0.17 % |
| Fill Noise | 0.033 | 0.086 | 0.155 | 0.294 | 0.562 | 0.15 % |
| Noise 1 | 0.034 | 0.088 | 0.159 | 0.305 | 0.571 | 0.16 % |
| Noise 2 | 0.036 | 0.092 | 0.164 | 0.300 | 0.576 | 0.16 % |
| Twinklefox | 0.045 | 0.126 | 0.228 | 0.427 | 0.782 | 0.23 % |
| Sparkle | 0.018 | 0.036 | 0.061 | 0.100 | 0.186 | 0.06 % |
| Heartbeat | 0.031 | 0.072 | 0.125 | 0.240 | 0.443 | 0.13 % |
| Sunrise | 0.022 | 0.047 | 0.082 | 0.148 | 0.283 | 0.08 % |
| Phased | 0.033 | 0.077 | 0.137 | 0.234 | 0.458 | 0.14 % |
| Twinkleup | 0.025 | 0.076 | 0.144 | 0.276 | 0.520 | 0.14 % |
| Noise Pal | 0.033 | 0.081 | 0.143 | 0.273 | 0.536 | 0.14 % |
| Sine | 0.034 | 0.085 | 0.168 | 0.297 | 0.556 | 0.17 % |
| Phased Noise | 0.034 | 0.082 | 0.148 | 0.278 | 0.541 | 0.15 % |
| Flow | 0.027 | 0.059 | 0.101 | 0.188 | 0.357 | 0.10 % |
| Chunchun | 0.034 | 0.124 | 0.184 | 0.416 | 0.744 | 0.18 % |
| Washing Machine | 0.027 | 0.058 | 0.099 | 0.177 | 0.341 | 0.10 % |
| Blends | 0.065 | 0.207 | 0.390 | 0.778 | 1.508 | 0.39 % |
| TV Simulator | 0.046 | 0.131 | 0.242 | 0.459 | 0.914 | 0.24 % |
| Dynamic Smooth | 0.053 | 0.151 | 0.281 | 0.543 | 1.041 | 0.28 % |
| PacMan | 0.043 | 0.107 | 0.172 | 0.304 | 0.581 | 0.17 % |
| Slow Transition | 0.015 | 0.030 | 0.049 | 0.088 | 0.165 | 0.05 % |
| Xmas Twinkle | 0.060 | 0.112 | 0.200 | 0.382 | 0.738 | 0.20 % |
| Perlin Move | 0.071 | 0.195 | 0.414 | 0.619 | 1.843 | 0.41 % |
| Flow Stripe | 0.026 | 0.059 | 0.102 | 0.186 | 0.358 | 0.10 % |
| Wavesins | 0.037 | 0.089 | 0.156 | 0.291 | 0.557 | 0.16 % |
| Shimmer | 0.039 | 0.070 | 0.114 | 0.203 | 0.381 | 0.11 % |
| Morse Code | 0.031 | 0.078 | 0.134 | 0.244 | 0.480 | 0.13 % |
| Fireworks Starburst | 0.070 | 0.205 | 0.346 | 0.629 | 2.531 | 0.35 % |
| Dancing Shadows | 0.147 | 0.312 | 0.513 | 1.121 | 3.086 | 0.51 % |
| Candle | 0.049 | 0.127 | 0.224 | 0.421 | 0.874 | 0.22 % |
| Bouncing Balls | 0.039 | 0.096 | 0.136 | 0.193 | 0.318 | 0.14 % |
| Popcorn | 0.056 | 0.144 | 0.228 | 0.400 | 0.730 | 0.23 % |
| Drip | 0.058 | 0.177 | 0.260 | 0.435 | 0.748 | 0.26 % |
| Sinelon | 0.051 | 0.121 | 0.183 | 0.328 | 0.613 | 0.18 % |
| Sinelon Dual | 0.071 | 0.171 | 0.262 | 0.403 | 0.737 | 0.26 % |
| Sinelon Rainbow | 0.059 | 0.147 | 0.291 | 0.509 | 0.877 | 0.29 % |
| Plasma | 0.027 | 0.073 | 0.117 | 0.210 | 0.419 | 0.12 % |
| Percent | 0.042 | 0.067 | 0.102 | 0.158 | 0.263 | 0.10 % |
| Ripple Rainbow | 0.085 | 0.284 | 0.562 | 1.021 | 2.672 | 0.56 % |
| Pacifica | 0.040 | 0.103 | 0.198 | 0.437 | 0.723 | 0.20 % |
| Candle Multi | 0.053 | 0.138 | 0.244 | 0.449 | 0.968 | 0.24 % |
| Color Clouds, busiest | 0.153 | 0.245 | 0.348 | 0.668 | 1.257 | 0.35 % |

"Busiest" is during a crossfade, with the palette that is computed anew for every frame. Each number
is the median of three runs. These differed by 7 % at the median and by less than 25 % in 95 of 100
cells, but in one by a factor of two, because the machine had other work too. On Python 3.13.17,
Juggle was the most expensive as well, with 0.63 ms for 8 fixtures. The last 14 effects, from
Fireworks Starburst to Candle Multi, were measured later, in five runs. Ten of the others took 4 %
longer then, at the median.

The cost grows with the length of the strip, except for Twinkle: there it grows with the square,
because each pixel compares its random number with those of all others. In Rain, each pixel looks
for drops on the nine pixels above it, so the cost grows faster until a strip has about ten. The
stars of Fireworks Starburst and the waves of Ripple Rainbow come from zones of 16 pixels, and a
pixel looks into those next to its own as well, once a strip has several. A longer strip also has
more spotlights in Dancing Shadows, more dots in Perlin Move, and one bird more in Chunchun.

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

`render` is given an effect, its settings, the strip length, two times, a seed and the wrap mode,
and since [ADR 0004](0004-what-an-effect-knows-of-the-past.md) one frame of the past. It returns one
colour per pixel and keeps nothing between two calls. A native version could take over the effects
it knows and leave the others to Python. Two things would reopen this decision: effects that
simulate many particles, or a measured frame of more than about 2 ms for 8 fixtures.

## Effects

- An effect gets a `Context` and returns the colour of one pixel (R1). It holds the pixel, the strip
  length, the time, every WLED control, the palette and the random numbers.
- **Two times.** `t` is effect time. The engine has already applied the master speed and the
  effect's own speed slider, by adding up scaled ticks, so neither can make an animation jump (P2a).
  That slider is the first one, if its name in WLED speaks of a speed: "Effect speed" for most
  effects, "Repeat speed" for Dissolve and "Frequency" for Blink Rainbow. The "Shift" of Palette
  counts while its option "Animate Shift" is on. The "Gravity" of Bouncing Balls and Drip counts
  too, because everything that moves in them falls. `strip_t` leaves the slider out. It is for
  motion that another slider controls.
- **Speed law.** A slider value `v` means a factor of 2^((v − 128) / 64), so ¼ at 0, 1 at 128 and
  almost 4 at the top. WLED does not document its own law. Two public previews fit ours: Wipe Random
  at 192 runs 1.95 times as fast as Wipe at 127, and ours would be 2.02.
- **Randomness by key.** `ctx.random(7, 3)` always gives the same number for a seed. Nothing depends
  on the order or number of calls (R4), so the same seed gives the same frames at any tick rate
  (R5).
- **Idle controls.** WLED shows a few controls whose use nothing explains, and some effects show the
  first colour only with a palette that is made of it. `@effect(…, idle=("color1",))` says so in one
  place. The tests check that such a control changes nothing, and that every other one does. The
  integration hides the colour picker while the first colour is idle.
- **The price.** Effects that build on their previous frame, such as fire and the particle systems,
  do not fit this model. They will need state that the engine keeps for them. None of the effects so
  far needs it, so it is not designed yet. Even the pile of Tetrix follows from the time.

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
