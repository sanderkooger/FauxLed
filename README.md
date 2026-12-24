# FauxLed

[![Licence: MITNC-1.1](https://img.shields.io/badge/licence-MITNC--1.1-blue)](LICENSE)

FauxLed is a Home Assistant custom integration, in development, that will make a group of ordinary
smart bulbs behave as one [WLED](https://github.com/wled/WLED) 1-D LED strip. Each bulb is one
pixel: pick the lights, put them in order, and run WLED's 1-D effects and palettes across them under
the names WLED uses.

## Status: Phase 1 — the engine and its previews

There is nothing to install in Home Assistant yet. What works today is the core, a Python package
that computes the colour of every bulb:

- 10 of WLED's 164 strip effects and all 73 palettes, with WLED's controls and defaults;
- a strip that crossfades, changes speed without a jump, and saves and restores its state;
- a command that draws previews, so you can see an effect without owning a bulb.

![Ten effects on a strip of eight bulbs, 20 seconds from top to bottom](docs/images/gallery.png)

Each column is a bulb, and time runs from top to bottom: 20 seconds on a strip of 8 bulbs.

## Try it

You need [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/sanderkooger/FauxLed && cd FauxLed
uv sync --extra cli
uv run fauxled list                                               # effects and palettes
uv run fauxled preview --effect "Rainbow Runner" --out runner.gif  # an animation
uv run fauxled preview --effect "Color Clouds" --fixtures 8 --seconds 30 --out clouds.png
uv run fauxled gallery --out gallery.png                          # every effect on one sheet
```

A `.gif` plays in real time. A `.png` shows the whole run at once, as above.
`uv run fauxled preview --help` lists the options for palette, speed and more.

## Documentation

- [docs/requirements.md](docs/requirements.md): the full specification
- [docs/architecture.md](docs/architecture.md): how it is built, and what comes next
- [ADR 0001](docs/adr/0001-engine-design-and-language.md): the design of the engine, with benchmarks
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
