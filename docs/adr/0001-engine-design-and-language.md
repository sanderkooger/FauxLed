# ADR 0001: engine design and language

Date: 24 December 2026 · Status: accepted · Scope: Phase 1, the core package

*Phase 3, 25 December 2026:* 80 more effects, in four batches. They needed no change to these
decisions, but a third way to blend, and a way to say that a control does nothing. The cost of the
first 70 effects was measured again, and that of the last 20 after that.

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
pipeline and the comparison with what was sent before. Rainbow on 32 fixtures took **0.347 ms per
frame**, the median of five rounds of 2,000 frames. All effects, in ms per frame:

| Fixtures | 1 | 4 | 8 | 16 | 32 | 8 at 10 fps |
|---|---|---|---|---|---|---|
| Solid | 0.011 | 0.022 | 0.038 | 0.066 | 0.124 | 0.04 % |
| Blink | 0.015 | 0.028 | 0.048 | 0.081 | 0.150 | 0.05 % |
| Breathe | 0.029 | 0.068 | 0.117 | 0.214 | 0.406 | 0.12 % |
| Wipe | 0.036 | 0.054 | 0.079 | 0.123 | 0.213 | 0.08 % |
| Wipe Random | 0.060 | 0.128 | 0.215 | 0.385 | 0.728 | 0.21 % |
| Random Colors | 0.041 | 0.114 | 0.209 | 0.399 | 0.786 | 0.21 % |
| Sweep | 0.037 | 0.054 | 0.080 | 0.124 | 0.215 | 0.08 % |
| Dynamic | 0.031 | 0.078 | 0.139 | 0.264 | 0.505 | 0.14 % |
| Colorloop | 0.026 | 0.057 | 0.098 | 0.181 | 0.341 | 0.10 % |
| Rainbow | 0.025 | 0.059 | 0.101 | 0.186 | 0.352 | 0.10 % |
| Scan | 0.019 | 0.078 | 0.103 | 0.151 | 0.244 | 0.10 % |
| Scan Dual | 0.021 | 0.097 | 0.137 | 0.194 | 0.302 | 0.14 % |
| Fade | 0.033 | 0.078 | 0.139 | 0.250 | 0.470 | 0.14 % |
| Theater | 0.022 | 0.048 | 0.085 | 0.148 | 0.265 | 0.09 % |
| Theater Rainbow | 0.028 | 0.064 | 0.113 | 0.202 | 0.400 | 0.11 % |
| Running | 0.032 | 0.081 | 0.144 | 0.255 | 0.485 | 0.14 % |
| Saw | 0.035 | 0.084 | 0.147 | 0.264 | 0.498 | 0.15 % |
| Twinkle | 0.023 | 0.076 | 0.197 | 0.626 | 2.204 | 0.20 % |
| Dissolve | 0.022 | 0.048 | 0.084 | 0.150 | 0.286 | 0.08 % |
| Dissolve Rnd | 0.026 | 0.067 | 0.116 | 0.218 | 0.428 | 0.12 % |
| Sparkle Dark | 0.022 | 0.047 | 0.081 | 0.148 | 0.278 | 0.08 % |
| Sparkle+ | 0.022 | 0.049 | 0.082 | 0.149 | 0.281 | 0.08 % |
| Strobe | 0.015 | 0.028 | 0.046 | 0.078 | 0.149 | 0.05 % |
| Strobe Rainbow | 0.015 | 0.030 | 0.050 | 0.086 | 0.158 | 0.05 % |
| Strobe Mega | 0.016 | 0.030 | 0.049 | 0.086 | 0.158 | 0.05 % |
| Blink Rainbow | 0.020 | 0.043 | 0.070 | 0.127 | 0.241 | 0.07 % |
| Android | 0.017 | 0.074 | 0.097 | 0.142 | 0.231 | 0.10 % |
| Chase | 0.038 | 0.075 | 0.097 | 0.145 | 0.240 | 0.10 % |
| Chase Random | 0.052 | 0.137 | 0.202 | 0.336 | 0.596 | 0.20 % |
| Chase Rainbow | 0.041 | 0.104 | 0.153 | 0.251 | 0.451 | 0.15 % |
| Chase Flash | 0.019 | 0.036 | 0.057 | 0.098 | 0.183 | 0.06 % |
| Chase Flash Rnd | 0.027 | 0.059 | 0.097 | 0.168 | 0.304 | 0.10 % |
| Rainbow Runner | 0.030 | 0.080 | 0.125 | 0.202 | 0.368 | 0.12 % |
| Colorful | 0.024 | 0.052 | 0.085 | 0.152 | 0.284 | 0.09 % |
| Traffic Light | 0.015 | 0.028 | 0.045 | 0.083 | 0.147 | 0.04 % |
| Sweep Random | 0.058 | 0.123 | 0.214 | 0.388 | 0.718 | 0.21 % |
| Chase 2 | 0.020 | 0.045 | 0.074 | 0.129 | 0.233 | 0.07 % |
| Aurora | 0.131 | 0.323 | 0.552 | 1.005 | 1.900 | 0.55 % |
| Color Clouds | 0.042 | 0.116 | 0.208 | 0.422 | 0.821 | 0.21 % |
| Stream | 0.042 | 0.117 | 0.213 | 0.414 | 0.834 | 0.21 % |
| Scanner | 0.056 | 0.127 | 0.201 | 0.326 | 0.586 | 0.20 % |
| Rain | 0.027 | 0.135 | 0.382 | 1.044 | 2.452 | 0.38 % |
| Pride 2015 | 0.034 | 0.083 | 0.149 | 0.273 | 0.525 | 0.15 % |
| Colorwaves | 0.034 | 0.092 | 0.171 | 0.298 | 0.567 | 0.17 % |
| Fireworks | 0.041 | 0.213 | 0.482 | 0.915 | 1.910 | 0.48 % |
| Tetrix | 0.044 | 0.116 | 0.189 | 0.301 | 0.544 | 0.19 % |
| Fire Flicker | 0.031 | 0.076 | 0.135 | 0.249 | 0.475 | 0.14 % |
| Gradient | 0.023 | 0.054 | 0.087 | 0.152 | 0.284 | 0.09 % |
| Loading | 0.016 | 0.067 | 0.102 | 0.166 | 0.299 | 0.10 % |
| Fairy | 0.032 | 0.053 | 0.092 | 0.167 | 0.308 | 0.09 % |
| Two Dots | 0.037 | 0.071 | 0.097 | 0.149 | 0.244 | 0.10 % |
| Fairytwinkle | 0.031 | 0.082 | 0.146 | 0.268 | 0.529 | 0.15 % |
| Running Dual | 0.026 | 0.065 | 0.113 | 0.198 | 0.375 | 0.11 % |
| Chase 3 | 0.019 | 0.040 | 0.068 | 0.112 | 0.210 | 0.07 % |
| Tri Wipe | 0.033 | 0.047 | 0.069 | 0.107 | 0.184 | 0.07 % |
| Tri Fade | 0.031 | 0.072 | 0.125 | 0.227 | 0.430 | 0.12 % |
| Lightning | 0.024 | 0.053 | 0.091 | 0.167 | 0.319 | 0.09 % |
| ICU | 0.030 | 0.072 | 0.130 | 0.238 | 0.459 | 0.13 % |
| Scanner Dual | 0.064 | 0.157 | 0.242 | 0.383 | 0.694 | 0.24 % |
| Stream 2 | 0.064 | 0.204 | 0.387 | 0.752 | 1.445 | 0.39 % |
| Oscillate | 0.028 | 0.071 | 0.100 | 0.160 | 0.274 | 0.10 % |
| Juggle | 0.092 | 0.306 | 0.598 | 1.188 | 2.360 | **0.60 %** |
| Palette | 0.027 | 0.063 | 0.108 | 0.196 | 0.350 | 0.11 % |
| Bpm | 0.035 | 0.090 | 0.156 | 0.295 | 0.559 | 0.16 % |
| Fill Noise | 0.034 | 0.109 | 0.158 | 0.302 | 0.570 | 0.16 % |
| Noise 1 | 0.034 | 0.089 | 0.161 | 0.297 | 0.560 | 0.16 % |
| Noise 2 | 0.035 | 0.092 | 0.169 | 0.309 | 0.589 | 0.17 % |
| Noise 3 | 0.036 | 0.087 | 0.159 | 0.293 | 0.571 | 0.16 % |
| Noise 4 | 0.033 | 0.086 | 0.152 | 0.287 | 0.551 | 0.15 % |
| Colortwinkles | 0.059 | 0.164 | 0.284 | 0.611 | 1.219 | 0.28 % |
| Lake | 0.033 | 0.088 | 0.158 | 0.294 | 0.538 | 0.16 % |
| Meteor | 0.058 | 0.143 | 0.238 | 0.435 | 0.880 | 0.24 % |
| Railway | 0.028 | 0.064 | 0.104 | 0.139 | 0.281 | 0.10 % |
| Ripple | 0.057 | 0.192 | 0.359 | 0.614 | 1.617 | 0.36 % |
| Twinklefox | 0.048 | 0.126 | 0.229 | 0.427 | 0.863 | 0.23 % |
| Twinklecat | 0.087 | 0.217 | 0.310 | 0.623 | 1.235 | 0.31 % |
| Halloween Eyes | 0.027 | 0.065 | 0.097 | 0.164 | 0.297 | 0.10 % |
| Solid Pattern | 0.015 | 0.029 | 0.046 | 0.083 | 0.156 | 0.05 % |
| Solid Pattern Tri | 0.013 | 0.030 | 0.052 | 0.072 | 0.126 | 0.05 % |
| Spots | 0.018 | 0.037 | 0.076 | 0.144 | 0.270 | 0.08 % |
| Spots Fade | 0.017 | 0.071 | 0.112 | 0.207 | 0.380 | 0.11 % |
| Lighthouse | 0.046 | 0.101 | 0.160 | 0.319 | 0.576 | 0.16 % |
| Fire 2012 | 0.034 | 0.092 | 0.164 | 0.294 | 0.556 | 0.16 % |
| Fireworks 1D | 0.070 | 0.163 | 0.336 | 0.863 | 2.289 | 0.34 % |
| Sparkle | 0.017 | 0.036 | 0.056 | 0.098 | 0.185 | 0.06 % |
| Glitter | 0.033 | 0.083 | 0.139 | 0.298 | 0.581 | 0.14 % |
| Solid Glitter | 0.023 | 0.050 | 0.076 | 0.144 | 0.286 | 0.08 % |
| Multi Comet | 0.052 | 0.123 | 0.219 | 0.414 | 0.902 | 0.22 % |
| Rolling Balls | 0.059 | 0.154 | 0.348 | 0.733 | 1.271 | 0.35 % |
| Heartbeat | 0.030 | 0.075 | 0.123 | 0.231 | 0.433 | 0.12 % |
| Color Clouds, busiest | 0.158 | 0.302 | 0.412 | 0.676 | 1.198 | 0.41 % |

"Busiest" is during a crossfade, with the palette that is computed anew for every frame. Each number
is the median of three runs. These differed by 5 % at the median, but in a few cells by half, and in
one by a factor of 2.8, because the machine had other work too. On Python 3.13.17, Juggle was the
most expensive as well, with 0.64 ms for 8 fixtures. The 20 effects of the last batch, and
Twinklefox, were measured later on the same machine, when Solid, Rainbow and Juggle still took as
long as before.

The cost grows with the length of the strip, except for Twinkle: there it grows with the square,
because each pixel compares its random number with those of all others. In Rain, each pixel looks
for drops on the nine pixels above it, so the cost grows faster until a strip has about ten. The
same goes for the sparks of Fireworks 1D, of which there are more on a longer strip, up to 24 on 32
pixels, and for the balls of Rolling Balls, up to eight on 16 pixels.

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
  effects, "Repeat speed" for Dissolve and "Frequency" for Blink Rainbow. The "Shift" of Palette
  counts while its option "Animate Shift" is on, and so does the "Spread" of Spots Fade, a wrong
  label for its speed. `strip_t` leaves the slider out. It is for motion that another slider
  controls.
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
- **The price.** Effects that build on their previous frame, such as the particle systems, do not
  fit this model. They will need state that the engine keeps for them. None of the first 90 needs
  it, so it is not designed yet. Even the pile of Tetrix, the flames of Fire 2012 and the balls that
  collide in Rolling Balls [follow from the time](../parity.md#the-fifth-batch).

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
