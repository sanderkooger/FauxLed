# FauxLed

[![Licence: MITNC-1.1](https://img.shields.io/badge/licence-MITNC--1.1-blue)](LICENSE)

**A row of ordinary smart bulbs, turned into one programmable light strip — with WLED's effects,
inside Home Assistant.**

![135 effects on a strip of eight bulbs, 12 seconds from top to bottom](docs/images/gallery.png)

## The problem

Your smart bulbs can be switched on, dimmed and recoloured, and grouped so that they do the same
thing together. What they cannot do is act as a strip: a rainbow that runs along the wall, a fire
that spreads from one corner to the next, a wave of colour from bulb to bulb.

A [WLED](https://github.com/wled/WLED) strip can do that — once you have bought an ESP board, a
power supply and a reel of addressable LEDs, soldered or plugged it all together, and hung it
somewhere. For a ceiling full of bulbs, that is a second lighting installation.

## The answer

FauxLed treats every bulb as one pixel. Pick the lights in Home Assistant, put them in the order
in which they hang, and **135 of WLED's 165 1-D effects and all 73 palettes** run across them,
under the names, with the defaults and with the controls WLED uses.

No extra hardware, no second controller, no cloud: it is a custom integration that runs in your own
Home Assistant, and the strip is a normal light there — one entity to switch, dim, colour, warm or
whiten, that works in scenes, scripts, automations and voice, like any other light.

## The short version

- **Any mix of dimmable lights becomes a strip**, set up in the interface: pick them, drag them
  into order.
- **Colours and white that suit the fixtures.** Brightness and colour always; colour temperature
  too where the bulbs have a white channel, as IKEA's colour bulbs do. **Solid** is the first
  effect in the list, as plain light should be.
- **135 of WLED's 165 strip effects and all 73 palettes**, with WLED's defaults; 11 particle
  systems among them. Every control of an effect can be changed: speed, intensity, palette, three
  colours, custom sliders and checkboxes. Playlists play effects one after another.
- **Effects of its own for bulbs that answer slowly.** Runner, Handover and Spread tell a bulb where
  to fade and how long to take, once every few seconds instead of ten times in one. So far, they
  have only been tried on simulated lights. [Native effects](docs/guide.md#native-effects)
- **A self-test** that plays every effect and reports how many commands each light answered — so
  you know whether your bulbs keep up.
- **It tells the truth.** Where a light is slow, the strip slows with it; numbers mean what they
  say.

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
3. Switch on the new light and choose an effect.

A strip called Shelf is `light.shelf`. It works in scenes, scripts and automations like any other
light; the strip's own page has its sliders, and [the guide](docs/guide.md) has the services, an
example of each, and everything else.

## Look at the effects without a bulb

The core also draws pictures. You need [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/sanderkooger/FauxLed && cd FauxLed
uv sync --no-dev --extra cli
uv run --no-dev fauxled list                                               # effects and palettes
uv run --no-dev fauxled preview --effect "Rainbow Runner" --out runner.gif  # an animation
uv run --no-dev fauxled preview --effect "Color Clouds" --seconds 30 --out clouds.png
```

A `.gif` plays in real time; a `.png` shows the whole run at once, as above.

## Before you start

- **Some effects flash**, and some can pass three flashes a second. On more than ten lights, some
  can without speed or palette set high. That may trigger seizures in people with photosensitive
  epilepsy. [More about this](docs/guide.md#flashing)
- **Keep the lights of a strip out of Home Assistant's history**, or its database grows by
  gigabytes a day. [How](docs/guide.md#keep-the-lights-out-of-the-history)

## Documentation

The README is the short tour. The rest lives in its own files:

- [docs/guide.md](docs/guide.md) — using FauxLed in Home Assistant: lights that work, options,
  controls, services, playlists, the self-test, limitations, troubleshooting
- [docs/parity.md](docs/parity.md) — every WLED effect, and whether FauxLed has it
- [Benchmarks.md](Benchmarks.md) — how many frames a second real bulbs reach
- [CHANGELOG.md](CHANGELOG.md) — what changes from one version to the next
- [docs/requirements.md](docs/requirements.md) — the full specification
- [docs/architecture.md](docs/architecture.md) — how it is built, and what is still open
- [docs/provenance.md](docs/provenance.md) — what comes from WLED, and what was kept out
- [tools/PARSE_NOTES.md](tools/PARSE_NOTES.md) — how the lists of effects and palettes in
  [`data/`](src/fauxled/data) were derived from WLED

The decisions behind it, each with its reasons and measurements:

- [ADR 0001](docs/adr/0001-engine-design-and-language.md): the design of the engine, with benchmarks
- [ADR 0002](docs/adr/0002-shipping-the-core.md): how the core gets into Home Assistant
- [ADR 0003](docs/adr/0003-driving-real-lights.md): how lights are driven, and what that costs
- [ADR 0004](docs/adr/0004-what-an-effect-knows-of-the-past.md): what an effect knows of the past
- [ADR 0005](docs/adr/0005-particles-and-their-memory.md): particles and their memory
- [ADR 0006](docs/adr/0006-wleds-controls-in-home-assistant.md): WLED's controls in Home Assistant
- [ADR 0007](docs/adr/0007-playlists.md): playlists, and what they leave out
- [ADR 0008](docs/adr/0008-frame-rate-and-load.md): the frame rate, and what a strip costs
- [ADR 0009](docs/adr/0009-releases-from-commit-messages.md): how commit messages lead to a release
- [ADR 0010](docs/adr/0010-colour-temperature.md): colour temperature, and why Solid comes first
- [ADR 0011](docs/adr/0011-readback-or-send-only.md): waiting for the lights to answer, or not
- [ADR 0012](docs/adr/0012-frame-rate-slider-up-to-sixty.md): the frame rate slider goes up to sixty
- [ADR 0013](docs/adr/0013-fades-next-to-frames.md): native effects, which are fades and not frames
- [ADR 0014](docs/adr/0014-knots-and-seconds-per-spot.md): what they are made of, and their pace
- [ADR 0015](docs/adr/0015-when-a-light-gets-its-next-fade.md): when a light gets its next fade
- [ADR 0016](docs/adr/0016-which-way-a-colour-takes.md): which way a colour takes in between

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). [AGENTS.md](AGENTS.md) is the working manual for people and
coding agents alike.

## Licence

FauxLed is source-available under the [MIT + No Capture License (MITNC-1.1)](LICENSE): MIT-style
terms for everyone except the excluded party the licence defines. It is not OSI open source.

FauxLed is an independent project. It uses WLED's effect names, palette names and palette colours,
and none of its code. [docs/provenance.md](docs/provenance.md) lists exactly what was taken.
