# Parity with WLED

How far FauxLed is with each of WLED's 219 effects. Programs find the same in
[`parity.json`](../src/fauxled/data/parity.json), and `fauxled list` shows the numbers.

| Status | What it means |
|---|---|
| `implemented` | It works, and a golden test makes sure that it still draws the same. |
| `planned` | It runs on a strip and needs no sound. It is still to come. |
| `partial` | Put off, and none of them works yet: the particle systems for strips. Whether they come in version 1 depends on their computing time ([P1](requirements.md)). |
| `out_of_scope` | Not in version 1. It needs a matrix (`2d`), reacts to sound (`audio`), or copies another segment of the strip (`copy-segment`), and a strip here has only one. |

<!-- tools/build_parity.py writes the table from here -->

| Status | Reason | Effects | Names |
|---|---|---|---|
| `implemented` |  | 30 | Solid, Blink, Breathe, Wipe, Wipe Random, Sweep, Rainbow, Fade, Theater, Theater Rainbow, Running, Saw, Twinkle, Strobe, Strobe Rainbow, Strobe Mega, Chase, Chase Rainbow, Rainbow Runner, Chase 2, Color Clouds, Fireworks, Gradient, Loading, Running Dual, Lightning, Juggle, Twinklefox, Sparkle, Heartbeat |
| `planned` |  | 94 | Random Colors, Dynamic, Colorloop, Scan, Scan Dual, Dissolve, Dissolve Rnd, Sparkle Dark, Sparkle+, Blink Rainbow, Android, Chase Random, Chase Flash, Chase Flash Rnd, Colorful, Traffic Light, Sweep Random, Aurora, Stream, Scanner, Rain, Pride 2015, Colorwaves, Tetrix, Fire Flicker, Fairy, Two Dots, Fairytwinkle, Image, Chase 3, Tri Wipe, Tri Fade, ICU, Scanner Dual, Stream 2, Oscillate, Palette, Bpm, Fill Noise, Noise 1, Noise 2, Noise 3, Noise 4, Colortwinkles, Lake, Meteor, Railway, Ripple, Twinklecat, Halloween Eyes, Solid Pattern, Solid Pattern Tri, Spots, Spots Fade, Lighthouse, Fire 2012, Fireworks 1D, Glitter, Solid Glitter, Multi Comet, Rolling Balls, Fireworks Starburst, Dancing Shadows, Candle, Bouncing Balls, Popcorn, Drip, Sinelon, Sinelon Dual, Sinelon Rainbow, Plasma, Percent, Ripple Rainbow, Pacifica, Candle Multi, Sunrise, Phased, Twinkleup, Noise Pal, Sine, Phased Noise, Flow, Chunchun, Washing Machine, Blends, TV Simulator, Dynamic Smooth, PacMan, Slow Transition, Xmas Twinkle, Perlin Move, Wavesins, Shimmer, Morse Code |
| `planned` | `undetermined-dimension` | 1 | Flow Stripe |
| `partial` | `particle` | 11 | PS DripDrop, PS Pinball, PS Dancing Shadows, PS Fireworks 1D, PS Sparkler, PS Hourglass, PS Spray 1D, PS 1D Balance, PS Chase, PS Starburst, PS Fire 1D |
| `out_of_scope` | `2d` | 54 | Rotozoomer, Spaceships, Crazy Bees, Ghost Rider, Blobs, Scrolling Text, Drift Rose, Distortion Waves, GEQ, Analog Clock 2D, Noise2D, Firenoise, Squared Swirl, DNA, Matrix, Metaballs, Funky Plank, Pulser, Drift, Waverly, Sun Radiation, Colored Bursts, Julia, Game Of Life, Tartan, Polar Lights, Swirl, Lissajous, Frizzles, Plasma Ball, Hiphotic, Sindots, DNA Spiral, Black Hole, Soap, Octopus, Waving Cell, Akemi, PS Volcano, PS Fire, PS Fireworks, PS Vortex, PS Fuzzy Noise, PS Ballpit, PS Box, PS Attractor, PS Impact, PS Waterfall, PS Spray, PS GEQ 2D, PS GEQ Nova, PS Ghost Rider, PS Blobs, PS Galaxy |
| `out_of_scope` | `audio` | 28 | Pixels, Pixelwave, Juggles, Matripix, Gravimeter, Plasmoid, Puddles, Midnoise, Noisemeter, Freqwave, Freqmatrix, Waterfall, Freqpixels, Noisefire, Puddlepeak, Noisemove, Ripple Peak, Freqmap, Gravcenter, Gravcentric, Gravfreq, DJ Light, Blurz, Rocktaves, PS GEQ 1D, PS Sonic Stream, PS Sonic Boom, PS Springy |
| `out_of_scope` | `copy-segment` | 1 | Copy Segment |

<!-- to here -->

Two effects are special:

- **Flow Stripe.** WLED's metadata does not say whether it needs a matrix
  ([why](../tools/PARSE_NOTES.md#undetermined)). WLED's documentation lists it as an effect for
  strips, so it is planned.
- **PS Springy.** WLED's metadata says that it reacts to sound, and its documentation does not. Here
  the metadata counts.

The status follows from the metadata in [`effects.json`](../src/fauxled/data/effects.json) and from
the effects that are registered, so do not edit it by hand. `uv run python tools/build_parity.py`
writes the manifest and the table above, and the tests fail if either is out of date.

## The second batch

The first ten effects are in
[ADR 0001](adr/0001-engine-design-and-language.md#the-first-ten-effects). The next 20 were chosen
among the simplest that were left, so that each asks something new of the engine or shares the shape
of one that does:

| Effect | Why it was chosen |
|---|---|
| Fade | The simplest change of light: the whole strip, evenly from one colour to another and back |
| Heartbeat | A rhythm, with two beats and a rest |
| Strobe | Flashes that last equally long at any speed |
| Strobe Rainbow | A colour that changes from flash to flash |
| Strobe Mega | Two rhythms at once: one of the flashes, one of the pauses |
| Running | Waves with a width that the user sets |
| Saw | Waves with a steep and a gentle side |
| Running Dual | Waves in both directions, and the first use of the third colour |
| Gradient | A soft spot that grows with the strip |
| Loading | A sharp front with a tail |
| Theater | Single lights that must not flicker on their way from bulb to bulb |
| Theater Rainbow | A palette that runs through time instead of along the strip |
| Chase | Two blocks and a background, with a palette for the background only |
| Chase Rainbow | The same blocks over a background that changes all the time |
| Chase 2 | Blocks that are measured in bulbs and not in parts of the strip |
| Sparkle | One random light at a time, and the first "Overlay" |
| Twinkle | Lights that stay on while others join them |
| Twinklefox | A rhythm of its own for every bulb |
| Lightning | Random events with a place, a length and a strength |
| Juggle | Eight movements at once, with trails |

Twinkle, Twinklefox and the trails of Juggle look as if they remember the past. They work it out
from the seed and the time instead, so the engine still keeps nothing between two frames.
