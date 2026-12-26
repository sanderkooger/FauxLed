# FauxLed

[![Licence: MITNC-1.1](https://img.shields.io/badge/licence-MITNC--1.1-blue)](LICENSE)

FauxLed is a Home Assistant custom integration that makes a group of ordinary smart bulbs behave as
one [WLED](https://github.com/wled/WLED) 1-D LED strip. Each bulb is one pixel: pick the lights, put
them in order, and run WLED's 1-D effects and palettes across them under the names WLED uses.

![135 effects on a strip of eight bulbs, 12 seconds from top to bottom](docs/images/gallery.png)

Each column is a bulb, and time runs from top to bottom: 12 seconds on a strip of 8 bulbs. Sunrise
is still dark then, because it takes an hour.

## Status: Phase 4 — the first release is out

- Any mix of lights that can be dimmed becomes a strip, in Home Assistant's user interface. It has
  the controls that its lights have: brightness, colour and colour temperature.
- 135 of WLED's 165 strip effects and all 73 palettes work, with WLED's defaults, and 11 of its
  particle systems are among them. [The list of all effects](docs/parity.md) says why the others do
  not: nearly all of them react to sound.
- Every control of an effect can be changed: speed, intensity, palette, three colours, custom
  sliders and checkboxes. Playlists show effects one after another.
- A self-test shows whether the lights keep up.

It is tested with simulated lights and on [five real bulbs](CHANGELOG.md).
[Benchmarks.md](Benchmarks.md) is for the frame rates that real bulbs reach.

## Before you start

- **Some effects flash**, such as Strobe, Chase Flash, Lightning and Blink. With more speed or some
  palettes, many effects can pass three flashes a second. On more than ten lights, some can without
  either. That may trigger seizures in people with photosensitive epilepsy.
  [More about this](docs/guide.md#flashing)
- **Keep the lights of a strip out of Home Assistant's history**, or its database grows by gigabytes
  a day. [How to do that](docs/guide.md#keep-the-lights-out-of-the-history)

## Install

You need Home Assistant 2026.2.3 or later.

**With [HACS](https://hacs.xyz):**

1. In HACS, open the menu at the top right and choose **Custom repositories**.
2. Add `https://github.com/sanderkooger/FauxLed` with the type **Integration**.
3. Find FauxLed in HACS, download it and restart Home Assistant.

**By hand:** unpack `fauxled.zip` from a [release](https://github.com/sanderkooger/FauxLed/releases)
into the directory `custom_components/fauxled` of your Home Assistant configuration, and restart.

Both need a release. The source code alone does not contain the core of FauxLed. To try a version
that is not released, build the zip yourself: `uv run --no-dev python tools/build_bundle.py` writes
it to `dist/`.

## Add a strip

1. Go to **Settings → Devices & services → Add integration** and choose FauxLed.
2. Name the strip, pick its lights and drag them into the order in which they hang.
3. Switch on the light that appears, and choose an effect.

A strip called Shelf becomes `light.shelf`. It works in scenes, scripts and automations like any
other light. For the rest there are [services](docs/guide.md#services), and
[sliders](docs/guide.md#the-controls-of-an-effect) on the page of the strip:

```yaml
- action: light.turn_on
  target:
    entity_id: light.shelf
  data:
    effect: Rainbow Runner
    brightness_pct: 60
- action: fauxled.set_palette
  target:
    entity_id: light.shelf
  data:
    palette: Ocean
- action: fauxled.set_speed
  target:
    entity_id: light.shelf
  data:
    speed: 90
```

[The guide](docs/guide.md) covers the rest: which lights work, options, controls, services,
playlists, the self-test, limitations, troubleshooting and how to remove FauxLed.

## Look at effects without a bulb

The core also draws pictures. You need [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/sanderkooger/FauxLed && cd FauxLed
uv sync --no-dev --extra cli
uv run --no-dev fauxled list                                               # effects and palettes
uv run --no-dev fauxled preview --effect "Rainbow Runner" --out runner.gif  # an animation
uv run --no-dev fauxled preview --effect "Color Clouds" --seconds 30 --out clouds.png
```

A `.gif` plays in real time. A `.png` shows the whole run at once, as above.
`uv run --no-dev fauxled preview --help` lists the options for palette, speed and more.

## Documentation

- [docs/guide.md](docs/guide.md): using FauxLed in Home Assistant
- [docs/parity.md](docs/parity.md): every WLED effect, and whether FauxLed has it
- [Benchmarks.md](Benchmarks.md): how many frames a second real bulbs reach
- [CHANGELOG.md](CHANGELOG.md): what changes from one version to the next
- [docs/requirements.md](docs/requirements.md): the full specification
- [docs/architecture.md](docs/architecture.md): how it is built, and what is still open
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
- [tools/PARSE_NOTES.md](tools/PARSE_NOTES.md): how the lists of effects and palettes in
  [`data/`](src/fauxled/data) were derived from WLED

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). [AGENTS.md](AGENTS.md) is the working manual for people and
coding agents alike.

## Licence

FauxLed is source-available under the [MIT + No Capture License (MITNC-1.1)](LICENSE): MIT-style
terms for everyone except the excluded party the licence defines. It is not OSI open source.

FauxLed is an independent project. It uses WLED's effect names, palette names and palette colours,
and none of its code. [docs/provenance.md](docs/provenance.md) lists exactly what was taken.
