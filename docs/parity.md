# Parity with WLED

How far FauxLed is with each of WLED's 219 effects, and what they are called here. Programs find the
same in [`parity.json`](../src/fauxled/data/parity.json), and `fauxled list` shows the numbers.

FauxLed has two families of effects: its own, which are native, and WLED's. Solid is plain light and
stands before both. The first table has them in the order of the list in Home Assistant, where the
names of WLED's effects begin with `L-` ([why](adr/0020-the-legacy-prefix.md)). The second table and
the rest of this document have them as WLED does. In the manifest, `name` is WLED's name, and
`shown` is the one in the list.

| Status | What it means |
|---|---|
| `implemented` | It works, and a golden test makes sure that it still draws the same. |
| `planned` | It runs on a strip and needs no sound. It is still to come. |
| `partial` | Put off because it takes too much computing time ([P1](requirements.md)). No effect does: the particle systems for strips had this status until they were built. |
| `out_of_scope` | Not in version 1. It needs a matrix (`2d`), reacts to sound (`audio`), or copies another segment of the strip (`copy-segment`), and a strip here has only one. |

<!-- tools/build_parity.py writes the tables from here -->

| Family | Effects | Names in the list |
|---|---|---|
| `solid` | 1 | Solid |
| `native` | 13 | Aurora (native), Aurora 2 (native), Curtain, Duet, Embers, Handover, Horizon, Runner, Spread, Swell, Tide, Trail, Weather |
| `wled` | 134 | `L-` and WLED's name, as in L-Rainbow |

| Status | Reason | Effects | WLED's names |
|---|---|---|---|
| `implemented` |  | 135 | Solid, Blink, Breathe, Wipe, Wipe Random, Random Colors, Sweep, Dynamic, Colorloop, Rainbow, Scan, Scan Dual, Fade, Theater, Theater Rainbow, Running, Saw, Twinkle, Dissolve, Dissolve Rnd, Sparkle Dark, Sparkle+, Strobe, Strobe Rainbow, Strobe Mega, Blink Rainbow, Android, Chase, Chase Random, Chase Rainbow, Chase Flash, Chase Flash Rnd, Rainbow Runner, Colorful, Traffic Light, Sweep Random, Chase 2, Aurora, Color Clouds, Stream, Scanner, Rain, Pride 2015, Colorwaves, Fireworks, Tetrix, Fire Flicker, Gradient, Loading, Fairy, Two Dots, Fairytwinkle, Running Dual, Chase 3, Tri Wipe, Tri Fade, Lightning, ICU, Scanner Dual, Stream 2, Oscillate, Juggle, Palette, Bpm, Fill Noise, Noise 1, Noise 2, Noise 3, Noise 4, Colortwinkles, Lake, Meteor, Railway, Ripple, Twinklefox, Twinklecat, Halloween Eyes, Solid Pattern, Solid Pattern Tri, Spots, Spots Fade, Lighthouse, Fire 2012, Fireworks 1D, Sparkle, Glitter, Solid Glitter, Multi Comet, Rolling Balls, Fireworks Starburst, Dancing Shadows, Candle, Bouncing Balls, Popcorn, Drip, Sinelon, Sinelon Dual, Sinelon Rainbow, Plasma, Percent, Ripple Rainbow, Heartbeat, Pacifica, Candle Multi, Sunrise, Phased, Twinkleup, Noise Pal, Sine, Phased Noise, Flow, Chunchun, Washing Machine, Blends, TV Simulator, Dynamic Smooth, PacMan, Slow Transition, Xmas Twinkle, Perlin Move, Flow Stripe, Wavesins, Shimmer, Morse Code, PS DripDrop, PS Pinball, PS Dancing Shadows, PS Fireworks 1D, PS Sparkler, PS Hourglass, PS Spray 1D, PS 1D Balance, PS Chase, PS Starburst, PS Fire 1D |
| `planned` |  | 1 | Image |
| `out_of_scope` | `2d` | 54 | Rotozoomer, Spaceships, Crazy Bees, Ghost Rider, Blobs, Scrolling Text, Drift Rose, Distortion Waves, GEQ, Analog Clock 2D, Noise2D, Firenoise, Squared Swirl, DNA, Matrix, Metaballs, Funky Plank, Pulser, Drift, Waverly, Sun Radiation, Colored Bursts, Julia, Game Of Life, Tartan, Polar Lights, Swirl, Lissajous, Frizzles, Plasma Ball, Hiphotic, Sindots, DNA Spiral, Black Hole, Soap, Octopus, Waving Cell, Akemi, PS Volcano, PS Fire, PS Fireworks, PS Vortex, PS Fuzzy Noise, PS Ballpit, PS Box, PS Attractor, PS Impact, PS Waterfall, PS Spray, PS GEQ 2D, PS GEQ Nova, PS Ghost Rider, PS Blobs, PS Galaxy |
| `out_of_scope` | `audio` | 28 | Pixels, Pixelwave, Juggles, Matripix, Gravimeter, Plasmoid, Puddles, Midnoise, Noisemeter, Freqwave, Freqmatrix, Waterfall, Freqpixels, Noisefire, Puddlepeak, Noisemove, Ripple Peak, Freqmap, Gravcenter, Gravcentric, Gravfreq, DJ Light, Blurz, Rocktaves, PS GEQ 1D, PS Sonic Stream, PS Sonic Boom, PS Springy |
| `out_of_scope` | `copy-segment` | 1 | Copy Segment |

<!-- to here -->

Two effects are special:

- **Flow Stripe.** WLED's metadata does not say whether it needs a matrix
  ([why](../tools/PARSE_NOTES.md#undetermined)). WLED's documentation lists it as an effect for
  strips, so here it is one. That makes 165 of them, although the metadata names only 164.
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

## The third batch

The next 20 were taken in WLED's order, as far as its documentation and its previews show how they
look and the engine can already draw them:

| Effect | Why it was chosen |
|---|---|
| Random Colors | One random colour after another for the whole strip |
| Dynamic | A random colour for every bulb, with or without a fade |
| Colorloop | A palette that runs through time, and colours that get paler |
| Scan | A block that turns back at the ends of the strip |
| Scan Dual | Two lights of different colours that pass each other |
| Dissolve | Bulbs that change in random order, and two sliders for two speeds |
| Dissolve Rnd | The same with a random colour for every bulb |
| Sparkle Dark | Sparkle the other way round: single lights go out |
| Sparkle+ | Many random lights at once, and at least one on a short strip |
| Android | A block that grows and shrinks while it runs |
| Chase Random | Chase with a trail that changes its colour on every lap |
| Chase Flash | Flashes that move along the strip |
| Chase Flash Rnd | The same with a trail |
| Traffic Light | Colours that neither the user nor a palette chooses |
| Sweep Random | Sweep with the colours of Wipe Random |
| Scanner | A dot that runs back over its own trail |
| Chase 3 | Chase 2 with a third colour |
| Tri Wipe | Wipe with a third colour |
| Tri Fade | Fade with a third colour |
| Scanner Dual | Two dots and their trails |

None of the 20 keeps anything between two frames either. A pixel of Dissolve, for example, asks
which of the passes so far was the last one to reach it. Thirteen effects that lay in between were
passed over, and came with the next batch.

## The fourth batch

These are the first 20 that were left in WLED's order, except for Image. Some had been passed over
because nothing showed how they look in detail. An old page of WLED and previews from 2019
([provenance](provenance.md#what-was-read-in-phase-3)) have since answered most of these questions:

| Effect | What it brings |
|---|---|
| Blink Rainbow | Blink in one colour of the rainbow after the other |
| Colorful | A pattern of four colours that moves on in steps |
| Aurora | Waves whose light adds up where they meet |
| Stream | Bands in random colours that flow to the end |
| Rain | Random lights that fall |
| Pride 2015 | A rainbow that gets wider and narrower, with fine waves of brightness |
| Colorwaves | The same with a palette |
| Tetrix | Bricks that fall and pile up |
| Fire Flicker | A slight flicker, different for every bulb |
| Fairy | Random colours, and some bulbs that keep going out for a moment |
| Two Dots | Two dots that chase each other round the strip |
| Fairytwinkle | Random colours that die away and come back |
| ICU | A pair of eyes that look around and blink |
| Stream 2 | A flow in which only red, green or blue changes at a time |
| Oscillate | Three areas that swing at two speeds and mix where they overlap |
| Palette | A palette that can be moved, stretched and turned round |
| Bpm | Pulses with a beat that the user sets |
| Fill Noise | Smooth noise, unrelated from bulb to bulb |
| Noise 1 | Large shapes of noise that sway |
| Noise 2 | Small shapes of noise that run along the strip |

They need no memory either. A brick of Tetrix knows where it is from the time that all bricks before
it took to fall, and the eyes of ICU look up where they were in the turn before.

## The fifth batch

These are the next 20 in WLED's order, again without Image:

| Effect | What it brings |
|---|---|
| Noise 3 | Small shapes of noise that change quickly in place |
| Noise 4 | Noise that is unrelated from bulb to bulb, faster than Fill Noise |
| Colortwinkles | Random lights in random colours, on a timetable |
| Lake | Two waves and a tide, whose height sets both light and colour |
| Meteor | A bright head with a trail that crumbles away |
| Railway | Two colours that the bulbs swap by turns, through the whole palette |
| Ripple | Waves that run both ways from random places |
| Twinklecat | Lights that come at once and go slowly, or the other way round |
| Halloween Eyes | Two eyes that open in random places and blink |
| Solid Pattern | A pattern that stands still, with sliders for its two parts |
| Solid Pattern Tri | The same in three colours |
| Spots | Soft spots at even distances |
| Spots Fade | Spots that get bigger and smaller |
| Lighthouse | A dot with a trail that fades slowly |
| Fire 2012 | Flames that rise and cool |
| Fireworks 1D | A rocket that climbs and bursts into sparks |
| Glitter | White sparkles over a palette that moves |
| Solid Glitter | The same over one colour |
| Multi Comet | Comets that follow each other at random times |
| Rolling Balls | Balls that pass each other or bounce off each other |

Five of them look as if each frame built on the one before it. Here they follow from the time and
the seed, so the engine need not remember anything for them:

- **Fire 2012.** A bulb shows how hot the fire was when the flame that reaches it set out.
- **Fireworks 1D.** A rocket and its sparks fly on curves that are known from the start.
- **Rolling Balls.** Balls of the same weight that bounce swap their speeds. That looks the same as
  if they passed through each other and swapped their colours.
- **Colortwinkles** and **Twinklecat.** Nothing counts which lights are on. In short turns, one bulb
  of a group lights up, or none.

**Image** stays planned. It shows a picture file, and without one it has nothing to show. A picture
that FauxLed brings along would be another effect under the same name. To load one, an effect would
have to read files, which none may do, and Home Assistant would need a place to choose the file.

## The last 20 in WLED's order

These are the last 20 effects for strips in WLED's order, without those that need sound or the
particle engine. What lies between the fifth batch and Sunrise was left for a batch of its own.

| Effect | What it brings |
|---|---|
| Sunrise | A speed that is a number of minutes |
| Phased | Lights that fall out of step and find it again |
| Twinkleup | Lights that swell and sink, while others stay dark |
| Noise Pal | A palette that changes itself |
| Sine | Waves of light that run over colours that stay |
| Phased Noise | Phased in irregular groups |
| Flow | Parts of the strip that mirror each other |
| Chunchun | Birds that turn softly at the ends of the strip |
| Washing Machine | A palette that gets faster, slows down and turns round |
| Blends | Colours that are blended with those of the last moments |
| TV Simulator | One colour for the whole strip, with hard cuts and soft ones |
| Dynamic Smooth | Dynamic with its option "Smooth" |
| PacMan | A game, with eight sliders and checkboxes |
| Slow Transition | A change that starts from whatever the strip showed |
| Xmas Twinkle | Bulbs that go on and off, each in a rhythm that is not regular |
| Perlin Move | Dots that drift as softly as noise, and their trails |
| Flow Stripe | A palette that is stretched and let go again |
| Wavesins | Waves of light and waves of colour at the same time |
| Shimmer | A light that comes only now and then, and can have a grain |
| Morse Code | A message |

Slow Transition is the first effect that cannot work out its past. The engine keeps one frame for it
([ADR 0004](adr/0004-what-an-effect-knows-of-the-past.md)). The other 19 need nothing but the seed
and the time. PacMan, for example, counts the steps since the start of the game.

## The last 14

These lie between Rolling Balls and Sunrise in WLED's order. Heartbeat, which is among them, came
with the second batch.

| Effect | What it brings |
|---|---|
| Fireworks Starburst | Stars that break into fragments, and a slider for chance |
| Dancing Shadows | Spotlights that wander over a dark strip, each at a pace of its own |
| Candle | A flame that flickers irregularly |
| Bouncing Balls | Gravity: balls that bounce lower and lower |
| Popcorn | Kernels that pop at uneven times, fly up and fall back |
| Drip | Drops that swell, fall faster and faster, and splash |
| Sinelon | A dot that swings like a pendulum, and a trail that fades behind it |
| Sinelon Dual | Two of them, which cross each other's trail |
| Sinelon Rainbow | A trail that keeps the colours that the dot had on its way |
| Plasma | Bubbles that melt together and part again, in light and colour |
| Percent | A bar that fills up from wherever it stands |
| Ripple Rainbow | Waves that run to both sides from where they start |
| Pacifica | Waves that run through each other, with white crests where they meet |
| Candle Multi | A candle for every pixel |

Percent is the second effect that needs the frame of the past, after Slow Transition. The other 13
need nothing but the seed and the time. The bounces of a ball, for example, follow from how long ago
it was let go. "Gravity" in Bouncing Balls and Drip counts as a speed: everything that moves there
falls.

So that a few bulbs can show them, and do not flash too often, some of them are calmer or smaller
than in WLED. There are fewer balls and kernels, the waves of Ripple Rainbow are slower, and those
of Plasma and Pacifica are shorter. [provenance.md](provenance.md#undetermined) lists what nothing
explained.

## The particle systems

WLED has an engine of its own for effects that are made of particles: points that fly, fall, bounce
and glow. Of its 31 particle systems, 16 need a matrix and four react to sound. These are the other
11, all that work on a strip without sound:

| Effect | What it brings |
|---|---|
| PS DripDrop | Drops that fall, leave a puddle and splash, or rain that does not |
| PS Pinball | Balls that are shot in, roll back and bounce off each other |
| PS Dancing Shadows | Spotlights that rush across the strip, some of them with dark lines in them |
| PS Fireworks 1D | A rocket that bursts into sparks, and a slider with four ways to colour them |
| PS Sparkler | Sparklers that run along the strip unseen, and the sparks that they throw |
| PS Hourglass | Sand that falls grain by grain, piles up and goes back |
| PS Spray 1D | A nozzle anywhere on the strip that sprays to either side, against gravity or with it |
| PS 1D Balance | A strip that tilts like a seesaw, and balls that roll and pile up on it |
| PS Chase | Lights at even distances, or "Playful" ones that keep changing |
| PS Starburst | Stars that burst into glowing fragments, which can push each other |
| PS Fire 1D | Flames that rise from the embers and cool down |

Some have the same subject as an older effect, such as PS Fireworks 1D and Fireworks 1D. In WLED,
the new one replaces the old one if the firmware has the particle engine. FauxLed has both, because
WLED's list of effects does.

These are the first effects that cannot work out where everything is from the time alone. A ball
that has been pushed is where it is because of all the pushes before. So each of them has a second
function that takes its particles on by a step of 25 ms, and the engine keeps the particles in
between and saves them ([ADR 0005](adr/0005-particles-and-their-memory.md)). The same seed still
gives the same frames, which is not so in WLED.

A few bulbs show less than the 75 LEDs of WLED's previews, and they must not flash too often. So
some things are different here:

- **Fewer at a time.** At its default speed, no effect adds more than two or three drops, balls,
  shadows, stars or flames a second, however long the strip is. WLED's previews show more of them.
- **Faint droplets and flames.** The droplets of PS DripDrop and the small flames of PS Fire 1D give
  less than a tenth of the light of white.
- **Speeds that grow with the strip.** They are parts of the strip per second and not numbers of
  pixels, so that an effect looks alike on five and on fifty bulbs. Only the lights of PS Chase and
  the balls of PS 1D Balance also need some time for every bulb.
- **Grains that go back together.** With "Fast Reset", all grains of PS Hourglass take the same 1.2
  seconds to go back. In WLED's preview they do so one after another, about nine a second.

[provenance.md](provenance.md#undetermined) lists what nothing explained, and
[the guide](guide.md#flashing) when they flash too often.
