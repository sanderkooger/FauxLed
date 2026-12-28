# ADR 0001: engine design and language

Date: 24 December 2026 · Status: accepted · Scope: Phase 1, the core package

*Amended on 28 December 2026:* [ADR 0024](0024-the-legacy-family-is-removed.md) has removed WLED's
effects, and with them what an effect could ask of a frame, the golden frames and `bench_frame.py`.
What this record says about the strip, its colours and its crossfades still holds.

*Phase 3, 25 December 2026:* 125 more effects, in seven batches. The first six needed no change to
these decisions, but a third way to blend, a way to say that a control does nothing, and one frame
of the past ([ADR 0004](0004-what-an-effect-knows-of-the-past.md)). The last 11 have particles,
which the engine keeps for them ([ADR 0005](0005-particles-and-their-memory.md)). The cost of all
135 effects is below.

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
| Solid | 0.012 | 0.026 | 0.042 | 0.077 | 0.136 | 0.04 % |
| Blink | 0.017 | 0.029 | 0.056 | 0.087 | 0.157 | 0.06 % |
| Breathe | 0.033 | 0.075 | 0.128 | 0.225 | 0.435 | 0.13 % |
| Wipe | 0.042 | 0.058 | 0.088 | 0.134 | 0.227 | 0.09 % |
| Wipe Random | 0.063 | 0.132 | 0.213 | 0.399 | 0.752 | 0.21 % |
| Random Colors | 0.046 | 0.129 | 0.244 | 0.442 | 0.862 | 0.24 % |
| Sweep | 0.041 | 0.059 | 0.083 | 0.129 | 0.233 | 0.08 % |
| Dynamic | 0.032 | 0.084 | 0.148 | 0.293 | 0.532 | 0.15 % |
| Colorloop | 0.029 | 0.062 | 0.109 | 0.191 | 0.375 | 0.11 % |
| Rainbow | 0.028 | 0.065 | 0.104 | 0.191 | 0.363 | 0.10 % |
| Scan | 0.020 | 0.081 | 0.110 | 0.156 | 0.254 | 0.11 % |
| Scan Dual | 0.023 | 0.096 | 0.138 | 0.206 | 0.307 | 0.14 % |
| Fade | 0.034 | 0.083 | 0.138 | 0.270 | 0.511 | 0.14 % |
| Theater | 0.023 | 0.051 | 0.083 | 0.148 | 0.275 | 0.08 % |
| Theater Rainbow | 0.029 | 0.065 | 0.113 | 0.207 | 0.390 | 0.11 % |
| Running | 0.034 | 0.087 | 0.151 | 0.264 | 0.489 | 0.15 % |
| Saw | 0.034 | 0.084 | 0.143 | 0.258 | 0.492 | 0.14 % |
| Twinkle | 0.025 | 0.082 | 0.202 | 0.643 | 2.468 | 0.20 % |
| Dissolve | 0.024 | 0.054 | 0.090 | 0.167 | 0.320 | 0.09 % |
| Dissolve Rnd | 0.030 | 0.069 | 0.124 | 0.227 | 0.464 | 0.12 % |
| Sparkle Dark | 0.024 | 0.050 | 0.083 | 0.155 | 0.305 | 0.08 % |
| Sparkle+ | 0.023 | 0.052 | 0.088 | 0.163 | 0.306 | 0.09 % |
| Strobe | 0.015 | 0.028 | 0.048 | 0.084 | 0.152 | 0.05 % |
| Strobe Rainbow | 0.016 | 0.032 | 0.049 | 0.094 | 0.168 | 0.05 % |
| Strobe Mega | 0.016 | 0.030 | 0.053 | 0.092 | 0.174 | 0.05 % |
| Blink Rainbow | 0.021 | 0.045 | 0.075 | 0.128 | 0.244 | 0.07 % |
| Android | 0.018 | 0.079 | 0.100 | 0.151 | 0.247 | 0.10 % |
| Chase | 0.040 | 0.082 | 0.105 | 0.148 | 0.250 | 0.11 % |
| Chase Random | 0.054 | 0.146 | 0.232 | 0.346 | 0.591 | 0.23 % |
| Chase Rainbow | 0.041 | 0.107 | 0.155 | 0.263 | 0.466 | 0.15 % |
| Chase Flash | 0.018 | 0.035 | 0.059 | 0.105 | 0.183 | 0.06 % |
| Chase Flash Rnd | 0.028 | 0.059 | 0.097 | 0.166 | 0.318 | 0.10 % |
| Rainbow Runner | 0.030 | 0.084 | 0.131 | 0.216 | 0.389 | 0.13 % |
| Colorful | 0.025 | 0.054 | 0.087 | 0.157 | 0.289 | 0.09 % |
| Traffic Light | 0.015 | 0.030 | 0.048 | 0.081 | 0.167 | 0.05 % |
| Sweep Random | 0.060 | 0.127 | 0.222 | 0.427 | 0.806 | 0.22 % |
| Chase 2 | 0.023 | 0.047 | 0.084 | 0.132 | 0.279 | 0.08 % |
| Aurora | 0.124 | 0.341 | 0.568 | 1.071 | 1.962 | 0.57 % |
| Color Clouds | 0.045 | 0.116 | 0.183 | 0.437 | 0.873 | 0.18 % |
| Stream | 0.044 | 0.130 | 0.218 | 0.419 | 0.842 | 0.22 % |
| Scanner | 0.056 | 0.126 | 0.200 | 0.333 | 0.616 | 0.20 % |
| Rain | 0.029 | 0.140 | 0.415 | 1.087 | 2.489 | 0.41 % |
| Pride 2015 | 0.036 | 0.089 | 0.160 | 0.303 | 0.567 | 0.16 % |
| Colorwaves | 0.038 | 0.093 | 0.177 | 0.322 | 0.619 | 0.18 % |
| Fireworks | 0.044 | 0.204 | 0.473 | 0.944 | 1.993 | 0.47 % |
| Tetrix | 0.050 | 0.128 | 0.194 | 0.321 | 0.579 | 0.19 % |
| Fire Flicker | 0.033 | 0.078 | 0.140 | 0.257 | 0.506 | 0.14 % |
| Gradient | 0.023 | 0.056 | 0.089 | 0.158 | 0.293 | 0.09 % |
| Loading | 0.017 | 0.071 | 0.107 | 0.175 | 0.315 | 0.11 % |
| Fairy | 0.034 | 0.055 | 0.093 | 0.175 | 0.327 | 0.09 % |
| Two Dots | 0.040 | 0.072 | 0.100 | 0.164 | 0.258 | 0.10 % |
| Fairytwinkle | 0.032 | 0.087 | 0.154 | 0.275 | 0.542 | 0.15 % |
| Running Dual | 0.029 | 0.067 | 0.112 | 0.201 | 0.393 | 0.11 % |
| Chase 3 | 0.020 | 0.043 | 0.067 | 0.118 | 0.231 | 0.07 % |
| Tri Wipe | 0.035 | 0.056 | 0.079 | 0.116 | 0.195 | 0.08 % |
| Tri Fade | 0.033 | 0.077 | 0.131 | 0.250 | 0.456 | 0.13 % |
| Lightning | 0.024 | 0.052 | 0.091 | 0.164 | 0.311 | 0.09 % |
| ICU | 0.033 | 0.078 | 0.144 | 0.249 | 0.499 | 0.14 % |
| Scanner Dual | 0.065 | 0.159 | 0.250 | 0.402 | 0.715 | 0.25 % |
| Stream 2 | 0.062 | 0.200 | 0.395 | 0.761 | 1.573 | 0.40 % |
| Oscillate | 0.027 | 0.075 | 0.111 | 0.180 | 0.296 | 0.11 % |
| Juggle | 0.099 | 0.331 | 0.626 | 1.208 | 2.443 | **0.63 %** |
| Palette | 0.028 | 0.062 | 0.107 | 0.198 | 0.361 | 0.11 % |
| Bpm | 0.036 | 0.090 | 0.156 | 0.313 | 0.603 | 0.16 % |
| Fill Noise | 0.036 | 0.091 | 0.160 | 0.301 | 0.582 | 0.16 % |
| Noise 1 | 0.038 | 0.097 | 0.168 | 0.311 | 0.623 | 0.17 % |
| Noise 2 | 0.037 | 0.092 | 0.177 | 0.311 | 0.607 | 0.18 % |
| Noise 3 | 0.036 | 0.090 | 0.162 | 0.311 | 0.584 | 0.16 % |
| Noise 4 | 0.035 | 0.089 | 0.169 | 0.306 | 0.575 | 0.17 % |
| Colortwinkles | 0.060 | 0.166 | 0.285 | 0.638 | 1.242 | 0.28 % |
| Lake | 0.033 | 0.088 | 0.157 | 0.306 | 0.578 | 0.16 % |
| Meteor | 0.060 | 0.151 | 0.246 | 0.459 | 0.852 | 0.25 % |
| Railway | 0.027 | 0.055 | 0.085 | 0.157 | 0.284 | 0.09 % |
| Ripple | 0.052 | 0.168 | 0.313 | 0.565 | 1.518 | 0.31 % |
| Twinklefox | 0.047 | 0.130 | 0.234 | 0.439 | 0.851 | 0.23 % |
| Twinklecat | 0.071 | 0.182 | 0.322 | 0.644 | 1.216 | 0.32 % |
| Halloween Eyes | 0.029 | 0.063 | 0.098 | 0.172 | 0.311 | 0.10 % |
| Solid Pattern | 0.016 | 0.030 | 0.049 | 0.090 | 0.165 | 0.05 % |
| Solid Pattern Tri | 0.014 | 0.027 | 0.041 | 0.073 | 0.137 | 0.04 % |
| Spots | 0.020 | 0.037 | 0.080 | 0.161 | 0.298 | 0.08 % |
| Spots Fade | 0.020 | 0.067 | 0.114 | 0.199 | 0.366 | 0.11 % |
| Lighthouse | 0.043 | 0.104 | 0.171 | 0.307 | 0.524 | 0.17 % |
| Fire 2012 | 0.037 | 0.095 | 0.168 | 0.317 | 0.591 | 0.17 % |
| Fireworks 1D | 0.075 | 0.173 | 0.345 | 0.829 | 2.292 | 0.34 % |
| Sparkle | 0.017 | 0.036 | 0.058 | 0.106 | 0.196 | 0.06 % |
| Glitter | 0.035 | 0.090 | 0.156 | 0.279 | 0.546 | 0.16 % |
| Solid Glitter | 0.020 | 0.047 | 0.082 | 0.146 | 0.298 | 0.08 % |
| Multi Comet | 0.048 | 0.124 | 0.242 | 0.440 | 0.799 | 0.24 % |
| Rolling Balls | 0.051 | 0.162 | 0.313 | 0.727 | 1.333 | 0.31 % |
| Fireworks Starburst | 0.058 | 0.170 | 0.309 | 0.598 | 2.298 | 0.31 % |
| Dancing Shadows | 0.134 | 0.311 | 0.499 | 1.110 | 3.001 | 0.50 % |
| Candle | 0.049 | 0.128 | 0.242 | 0.446 | 0.839 | 0.24 % |
| Bouncing Balls | 0.039 | 0.102 | 0.130 | 0.193 | 0.316 | 0.13 % |
| Popcorn | 0.058 | 0.135 | 0.215 | 0.393 | 0.723 | 0.21 % |
| Drip | 0.062 | 0.184 | 0.264 | 0.429 | 0.719 | 0.26 % |
| Sinelon | 0.052 | 0.121 | 0.191 | 0.323 | 0.583 | 0.19 % |
| Sinelon Dual | 0.070 | 0.170 | 0.261 | 0.423 | 0.699 | 0.26 % |
| Sinelon Rainbow | 0.059 | 0.155 | 0.275 | 0.504 | 0.909 | 0.27 % |
| Plasma | 0.027 | 0.068 | 0.118 | 0.225 | 0.438 | 0.12 % |
| Percent | 0.043 | 0.066 | 0.091 | 0.160 | 0.262 | 0.09 % |
| Ripple Rainbow | 0.087 | 0.281 | 0.550 | 1.031 | 2.592 | 0.55 % |
| Heartbeat | 0.032 | 0.072 | 0.131 | 0.228 | 0.422 | 0.13 % |
| Pacifica | 0.039 | 0.101 | 0.189 | 0.357 | 0.689 | 0.19 % |
| Candle Multi | 0.049 | 0.134 | 0.230 | 0.435 | 0.847 | 0.23 % |
| Sunrise | 0.022 | 0.050 | 0.085 | 0.155 | 0.309 | 0.09 % |
| Phased | 0.033 | 0.076 | 0.130 | 0.244 | 0.462 | 0.13 % |
| Twinkleup | 0.027 | 0.086 | 0.149 | 0.299 | 0.558 | 0.15 % |
| Noise Pal | 0.033 | 0.083 | 0.154 | 0.296 | 0.546 | 0.15 % |
| Sine | 0.035 | 0.093 | 0.155 | 0.296 | 0.554 | 0.15 % |
| Phased Noise | 0.036 | 0.087 | 0.158 | 0.280 | 0.558 | 0.16 % |
| Flow | 0.027 | 0.062 | 0.110 | 0.198 | 0.371 | 0.11 % |
| Chunchun | 0.032 | 0.129 | 0.191 | 0.409 | 0.738 | 0.19 % |
| Washing Machine | 0.027 | 0.060 | 0.103 | 0.191 | 0.364 | 0.10 % |
| Blends | 0.068 | 0.210 | 0.429 | 0.827 | 1.662 | 0.43 % |
| TV Simulator | 0.049 | 0.133 | 0.249 | 0.473 | 0.932 | 0.25 % |
| Dynamic Smooth | 0.056 | 0.159 | 0.297 | 0.579 | 1.108 | 0.30 % |
| PacMan | 0.041 | 0.095 | 0.170 | 0.312 | 0.574 | 0.17 % |
| Slow Transition | 0.016 | 0.030 | 0.050 | 0.090 | 0.170 | 0.05 % |
| Xmas Twinkle | 0.058 | 0.110 | 0.204 | 0.394 | 0.733 | 0.20 % |
| Perlin Move | 0.069 | 0.212 | 0.422 | 0.615 | 1.867 | 0.42 % |
| Flow Stripe | 0.028 | 0.065 | 0.110 | 0.201 | 0.374 | 0.11 % |
| Wavesins | 0.038 | 0.095 | 0.171 | 0.306 | 0.554 | 0.17 % |
| Shimmer | 0.040 | 0.071 | 0.116 | 0.214 | 0.390 | 0.12 % |
| Morse Code | 0.032 | 0.078 | 0.137 | 0.248 | 0.477 | 0.14 % |
| PS DripDrop | 0.084 | 0.148 | 0.194 | 0.308 | 0.536 | 0.19 % |
| PS Pinball | 0.096 | 0.170 | 0.239 | 0.313 | 0.488 | 0.24 % |
| PS Dancing Shadows | 0.090 | 0.138 | 0.183 | 0.274 | 0.526 | 0.18 % |
| PS Fireworks 1D | 0.084 | 0.156 | 0.197 | 0.350 | 0.601 | 0.20 % |
| PS Sparkler | 0.102 | 0.147 | 0.198 | 0.295 | 0.477 | 0.20 % |
| PS Hourglass | 0.099 | 0.232 | 0.456 | 0.790 | 1.743 | 0.46 % |
| PS Spray 1D | 0.106 | 0.165 | 0.217 | 0.283 | 0.428 | 0.22 % |
| PS 1D Balance | 0.097 | 0.137 | 0.232 | 0.413 | 0.702 | 0.23 % |
| PS Chase | 0.060 | 0.128 | 0.204 | 0.401 | 0.686 | 0.20 % |
| PS Starburst | 0.139 | 0.245 | 0.330 | 0.481 | 0.770 | 0.33 % |
| PS Fire 1D | 0.161 | 0.248 | 0.359 | 0.523 | 0.896 | 0.36 % |
| Color Clouds, busiest | 0.156 | 0.272 | 0.370 | 0.667 | 1.217 | 0.37 % |

"Busiest" is during a crossfade, with the palette that is computed anew for every frame. We measured
everything three times, with three to five runs each time, and took their median. Each number is the
middle one of the three. These differed by 7 % at the median and by less than 22 % in 95 of 100
cells, but in one by a factor of 2.5, because the machine had other work too. On Python 3.13.17,
Juggle was the most expensive as well, with 0.62 ms for 8 fixtures.

The cost grows with the length of the strip, except for Twinkle: there it grows with the square,
because each pixel compares its random number with those of all others. In Rain, each pixel looks
for drops on the nine pixels above it, so the cost grows faster until a strip has about ten. The
same goes for the sparks of Fireworks 1D, of which there are more on a longer strip, up to 24 on 32
pixels, and for the balls of Rolling Balls, up to eight on 16 pixels. The stars of Fireworks
Starburst and the waves of Ripple Rainbow come from zones of 16 pixels, and a pixel looks into those
next to its own as well, once a strip has several. A longer strip also has more spotlights in
Dancing Shadows, more dots in Perlin Move, and one bird more in Chunchun. In the particle systems,
every pixel looks at all particles, and most of them have more on a longer strip.

The particle systems, whose names begin with "PS", were measured later in the same way. With them we
measured six of the others again, which came out 2 to 16 % above the table for 8 fixtures. So
their own numbers are a little too high rather than too low.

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

*Added later in Phase 3:* the particles have come, with a second function of the same kind,
`recall`. They did not reopen the decision, because the most expensive of these effects takes 0.46
ms for 8 fixtures. Only at the highest speeds do two of them take a little more than 2 ms
([ADR 0005](0005-particles-and-their-memory.md#what-it-costs)).

## Effects

- An effect gets a `Context` and returns the colour of one pixel (R1). It holds the pixel, the strip
  length, the time, every WLED control, the palette and the random numbers.
- **Two times.** `t` is effect time. The engine has already applied the master speed and the
  effect's own speed slider, by adding up scaled ticks, so neither can make an animation jump (P2a).
  That slider is the first one, if its name in WLED speaks of a speed: "Effect speed" for most
  effects, "Repeat speed" for Dissolve and "Frequency" for Blink Rainbow. The "Shift" of Palette
  counts while its option "Animate Shift" is on. Two more names count as well: the "Spread" of Spots
  Fade, a wrong label for its speed, and the "Gravity" of Bouncing Balls and Drip, because
  everything that moves in them falls. `strip_t` leaves the slider out. It is for motion that
  another slider controls.
- **Speed law.** A slider value `v` means a factor of 2^((v − 128) / 64), so ¼ at 0, 1 at 128 and
  almost 4 at the top. WLED does not document its own law. Two public previews fit ours: Wipe Random
  at 192 runs 1.95 times as fast as Wipe at 127, and ours would be 2.02.
- **Randomness by key.** `ctx.random(7, 3)` always gives the same number for a seed. Nothing depends
  on the order or number of calls (R4), so the same seed gives the same frames at any tick rate
  (R5).
- **Idle controls.** WLED shows a few controls whose use nothing explains, and some effects show the
  first colour only with a palette that is made of it. `@effect(…, idle=("color1",))` says so in one
  place. The tests check that such a control changes nothing, and that every other one does. The
  integration reports no colour while the first colour is idle.
- **The price.** Effects that build on their previous frame do not fit this model. None of the first
  124 has to. Even the pile of Tetrix, the flames of Fire 2012 and the balls that collide in Rolling
  Balls
  [follow from the time](https://github.com/sanderkooger/FauxLed/blob/v0.6.0/docs/parity.md#the-fifth-batch).
  Only Slow Transition and Percent ask for
  [one frame of the past](0004-what-an-effect-knows-of-the-past.md). The 11 particle systems do need
  more, and [the engine keeps their particles for them](0005-particles-and-their-memory.md).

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
