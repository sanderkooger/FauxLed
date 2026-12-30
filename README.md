# FauxLed

[![Licence: MITNC-1.1](https://img.shields.io/badge/licence-MITNC--1.1-blue)](LICENSE)

**A row of ordinary smart bulbs, turned into one programmable light strip, with effects that are
made for bulbs — inside Home Assistant.**

The six effects on a strip of eight bulbs (animated, drawn with `fauxled preview`):

| **Aurora (native)** | **Aurora 2 (native)** |
|:---:|:---:|
| ![Aurora (native): northern lights drifting over the strip](docs/images/effects/aurora.gif) | ![Aurora 2 (native): a second aurora drifting over the strip](docs/images/effects/aurora-2.gif) |
| **Candle** | **Runner Dark** |
| ![Candle: the bulbs flicker like the light of a flame](docs/images/effects/candle.gif) | ![Runner Dark: one spot of light runs from bulb to bulb, the rest off](docs/images/effects/runner-dark.gif) |
| **Runner Random** | **Runner Wave** |
| ![Runner Random: one spot of light runs along the strip, its colour drawn at random from the palette](docs/images/effects/runner-random.gif) | ![Runner Wave: a wave of colours runs from bulb to bulb](docs/images/effects/runner-wave.gif) |

## The problem

Your smart bulbs can be switched on, dimmed and recoloured, and grouped so that they do the same
thing together. What they cannot do is act as a strip: a rainbow that runs along the wall, northern
lights that drift over the ceiling, a wave of colour from bulb to bulb.

A [WLED](https://github.com/wled/WLED) strip can do that — once you have bought an ESP board, a
power supply and a reel of addressable LEDs, soldered or plugged it all together, and hung it
somewhere. For a ceiling full of bulbs, that is a second lighting installation.

## The answer

FauxLed treats every bulb as one pixel. Pick the lights in Home Assistant, put them in the order in
which they hang, and a wave of colours or northern lights run across them, in any of 74 palettes, 73
of which are WLED's. An LED strip gets a new colour many times a second, which is too fast for a
smart bulb. So FauxLed tells a bulb where to fade and how long to take, and the bulb does the rest
by itself.

No extra hardware, no second controller, no cloud: it is a custom integration that runs in your own
Home Assistant, and the strip is a normal light there — one entity to switch, dim, colour, warm or
whiten, that works in scenes, scripts, automations and voice, like any other light.

## The short version

- **Any mix of dimmable lights becomes a strip**, set up in the interface: pick them, drag them
  into order.
- **Colours and white that suit the fixtures.** Brightness and colour always; colour temperature
  too where the bulbs have a white channel, as IKEA's colour bulbs do. **Solid** is the first
  effect in the list, as plain light should be.
- **Six effects for bulbs that answer slowly**: **Runner Wave**, a wave of colours, **Runner Dark**,
  a single spot of light that runs along a dark strip, **Runner Random**, where each bulb draws its
  colour by chance, **Candle**, which flickers, and two auroras, **Aurora (native)** and
  **Aurora 2 (native)**. A bulb gets one command a second instead of ten, and fades until the next
  one. On five real bulbs, a wave that was sent like that by hand was completely smooth, and since
  then, 0.7.0 and 0.8.0 have run on them. Runner Random is newer, and has only been tried on
  simulated lights. [Native effects](docs/guide.md#native-effects)
- **The pace that you set is the pace that you get**, down to half a second from bulb to bulb.
  FauxLed does not wait until a slow bulb has answered.
  [Seconds per spot](docs/guide.md#seconds-per-spot)
- **WLED's 73 palettes, and one for Christmas**, five directions, and sliders for the pace, the
  intensity, the softness, the depth and the width. Playlists play effects one after another.
- **Earlier versions had more effects**, 134 of them from WLED. They asked too much of most bulbs,
  and are gone. [What they did](docs/removed-effects.md), and
  [what becomes of a strip that had one](docs/guide.md#effects-of-earlier-versions)
- **A card for dashboards** that looks and works like Home Assistant's own for a light, and also has
  all palettes with their colours. There is nothing else to install.
  [The FauxLed card](docs/guide.md#the-fauxled-card)
- **A self-test** that plays every effect and reports how many commands each light answered — so
  you know whether your bulbs keep up.
- **It tells the truth.** Where a light cannot keep up, it misses a step, and a sensor says so;
  numbers mean what they say.

Status: **Phase 4 — the first release is out.** Tested on simulated lights and on five real
bulbs. [Benchmarks.md](Benchmarks.md) collects the frame rates real bulbs reach.

## Install

Home Assistant 2026.2.3 or later.

**From the built-in Marketplace (Home Assistant 2026.12 and later):** add
`https://github.com/sanderkooger/FauxLed` as a custom integration repository in the Marketplace,
install FauxLed from it, and restart Home Assistant.

**With [HACS](https://hacs.xyz):** open the menu at the top right, choose **Custom repositories**,
add `https://github.com/sanderkooger/FauxLed` with the type **Integration**, download FauxLed, and
restart Home Assistant.

**By hand:** unpack `fauxled.zip` from a [release](https://github.com/sanderkooger/FauxLed/releases)
into `custom_components/fauxled` in your configuration, and restart.

All three need a release. The source code alone does not contain the core of FauxLed; for a build
of the working tree, `uv run --no-dev python tools/build_bundle.py` writes the zip to `dist/`.

## Add a strip

1. **Settings → Devices & services → Add integration**, and choose FauxLed.
2. Name the strip, pick its lights, and drag them into the order in which they hang.
3. Switch on the new light and choose an effect. After **Solid**, which is plain light, the list has
   the two auroras, **Candle**, **Runner Dark**, **Runner Random** and **Runner Wave**.
   [More about them](docs/guide.md#native-effects)

A strip called Shelf is `light.shelf`. It works in scenes, scripts and automations like any other
light; the strip's own page has its sliders, and [the guide](docs/guide.md) has the services, an
example of each, and everything else.

## Look at the effects without a bulb

The core also draws pictures. You need [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/sanderkooger/FauxLed && cd FauxLed
uv sync --no-dev --extra cli
uv run --no-dev fauxled list  # effects and palettes
uv run --no-dev fauxled preview --effect "Runner Wave" --seconds-per-spot 0.5 --out wave.gif
uv run --no-dev fauxled preview --effect "Aurora (native)" --seconds 60 --out aurora.png
```

A `.gif` plays in real time; a `.png` shows the whole run at once, as above.

## Before you start

- **No effect flashes more than three times a second**, whatever its settings are. More than that
  may trigger seizures in people with photosensitive epilepsy.
  [More about this](docs/guide.md#flashing)
- **Keep the lights of a strip out of Home Assistant's history**, or its database grows with every
  command to every bulb. [How](docs/guide.md#keep-the-lights-out-of-the-history)

## Documentation

The README is the short tour. The rest lives in its own files:

- [docs/guide.md](docs/guide.md) — using FauxLed in Home Assistant: lights that work, options, the
  card, controls, services, playlists, the self-test, limitations, troubleshooting
- [docs/removed-effects.md](docs/removed-effects.md) — what FauxLed's own effects of earlier
  versions did, and [docs/wled-1d-effects.md](docs/wled-1d-effects.md) — the same for WLED's
- [Benchmarks.md](Benchmarks.md) — how many frames a second real bulbs reach
- [CHANGELOG.md](CHANGELOG.md) — what changes from one version to the next
- [docs/requirements.md](docs/requirements.md) — the full specification
- [docs/architecture.md](docs/architecture.md) — how it is built, and what is still open
- [docs/provenance.md](docs/provenance.md) — what comes from WLED, and what was kept out
- [tools/PARSE_NOTES.md](tools/PARSE_NOTES.md) — how the list of palettes in
  [`data/`](src/fauxled/data) was derived from WLED

The decisions behind it, each with its reasons and measurements:

- [ADR 0001](docs/adr/0001-engine-design-and-language.md): the design of the engine, with benchmarks
- [ADR 0002](docs/adr/0002-shipping-the-core.md): how the core gets into Home Assistant
- [ADR 0003](docs/adr/0003-driving-real-lights.md): how lights are driven, and what that costs
- [ADR 0004](docs/adr/0004-what-an-effect-knows-of-the-past.md): what an effect knows of the past
  (superseded)
- [ADR 0005](docs/adr/0005-particles-and-their-memory.md): particles and their memory (superseded)
- [ADR 0006](docs/adr/0006-wleds-controls-in-home-assistant.md): WLED's controls in Home Assistant
- [ADR 0007](docs/adr/0007-playlists.md): playlists, and what they leave out
- [ADR 0008](docs/adr/0008-frame-rate-and-load.md): the frame rate, and what a strip costs
- [ADR 0009](docs/adr/0009-releases-from-commit-messages.md): how commit messages lead to a release
- [ADR 0010](docs/adr/0010-colour-temperature.md): colour temperature, why Solid comes first, and
  what a new strip shows
- [ADR 0011](docs/adr/0011-readback-or-send-only.md): waiting for the lights to answer, or not
- [ADR 0012](docs/adr/0012-frame-rate-slider-up-to-sixty.md): the frame rate slider goes up to sixty
- [ADR 0013](docs/adr/0013-fades-next-to-frames.md): native effects, which are fades and not frames
- [ADR 0014](docs/adr/0014-knots-and-seconds-per-spot.md): what they were made of, and their pace
  (superseded)
- [ADR 0015](docs/adr/0015-when-a-light-gets-its-next-fade.md): when a light gets its next fade
  (superseded)
- [ADR 0016](docs/adr/0016-which-way-a-colour-takes.md): which way a colour takes in between
- [ADR 0017](docs/adr/0017-the-palette-compiler.md): how a palette became a few knots (superseded)
- [ADR 0018](docs/adr/0018-the-native-catalogue.md): all native effects, and what they cost
- [ADR 0019](docs/adr/0019-aurora-as-fades.md): northern lights, made of fades
- [ADR 0020](docs/adr/0020-the-legacy-prefix.md): the prefix `L-` (superseded)
- [ADR 0021](docs/adr/0021-a-card-without-dependencies.md): the card for dashboards, without
  dependencies
- [ADR 0022](docs/adr/0022-a-card-like-home-assistants-own.md): why it looks and works like Home
  Assistant's own
- [ADR 0023](docs/adr/0023-per-bulb-control.md): each bulb by itself, without a service of our own
- [ADR 0024](docs/adr/0024-the-legacy-family-is-removed.md): why WLED's effects are gone, and what a
  strip shows that had one
- [ADR 0025](docs/adr/0025-the-tick-model.md): one command for each light in each tick
- [ADR 0026](docs/adr/0026-the-engine-and-its-backends.md): the engine, and how it reaches lights of
  any brand
- [ADR 0027](docs/adr/0027-the-pace-you-set.md): why no effect waits for a slow light, and how
  lights go dark

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). [AGENTS.md](AGENTS.md) is the working manual for people and
coding agents alike.

## Licence

FauxLed is source-available under the [MIT + No Capture License (MITNC-1.1)](LICENSE): MIT-style
terms for everyone except the excluded party the licence defines. It is not OSI open source.

FauxLed is an independent project. It uses WLED's palette names and palette colours, and none of its
code. [docs/provenance.md](docs/provenance.md) lists exactly what was taken.
