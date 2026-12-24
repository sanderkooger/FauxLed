# FauxLed

[![Licence: MITNC-1.1](https://img.shields.io/badge/licence-MITNC--1.1-blue)](LICENSE)

FauxLed is a Home Assistant custom integration, in development, that will make a group of ordinary
smart bulbs behave as one [WLED](https://github.com/wled/WLED) 1-D LED strip. Each bulb is one
pixel: pick the lights, put them in order, and run WLED's 1-D effects and palettes across them under
the names WLED uses.

## Status: Phase 0 — specification and manifest

There is nothing to install in Home Assistant yet. The repository currently holds:

- the full specification, in [docs/requirements.md](docs/requirements.md);
- a machine-readable list of WLED's effects and palettes, in [`data/`](src/fauxled/data), with
  [notes on how each field was derived](tools/PARSE_NOTES.md);
- a small typed Python package that loads those lists;
- the target design for the later phases, in [docs/architecture.md](docs/architecture.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). [AGENTS.md](AGENTS.md) is the working manual for people and
coding agents alike.

## Licence

FauxLed is source-available under the [MIT + No Capture License (MITNC-1.1)](LICENSE): MIT-style
terms for everyone except the excluded party the licence defines. It is not OSI open source.

FauxLed is an independent project. It uses WLED's effect names, palette names and palette colours,
and none of its code. [docs/provenance.md](docs/provenance.md) lists exactly what was taken.
