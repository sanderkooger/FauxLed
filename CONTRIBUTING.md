# Contributing

Thanks for helping. [AGENTS.md](AGENTS.md) has the setup, the commands and the conventions.

## Licence and sign-off

- FauxLed is licensed under [MITNC-1.1](LICENSE): source-available, not OSI open source.
- You may use any AI tool. Anthropic gains no training rights here.
- There is no CLA. You can sign off your commits with `git commit -s`, which certifies the
  [Developer Certificate of Origin](https://developercertificate.org/), but you do not have to.

## Reporting something

[Open an issue](https://github.com/sanderkooger/FauxLed/issues/new/choose). There is a form for bugs
and one for effects that look different from WLED. The diagnostics of the strip help with both.

## Before you open a pull request

Never paste or translate WLED's code. FauxLed is written from how WLED looks and from its
documentation; [docs/provenance.md](docs/provenance.md) says what may be used.

Run every gate with `uvx pre-commit run --all-files`, or install the hooks once with
`uvx pre-commit install`. CI runs the same checks on Python 3.13 and 3.14.

### Try it on your lights

The tests use simulated lights. So before you push a change to the integration, to the engine or to
an effect, run it on real ones:

```sh
export HASS_URL=http://homeassistant.local:8123 HASS_TOKEN=…   # a long-lived access token
uv run python tools/bench_lights.py --ssh root@homeassistant.local   # or --config DIR
```

It installs your working tree in your Home Assistant, **restarts that**, tests every effect on your
strip and measures the framerate. That takes about ten minutes, and in the end your lights are as
they were. [The guide](docs/guide.md#try-a-change-on-your-own-lights) explains the options, such as
testing only the effect that you changed.

**Put the row that it writes into [Benchmarks.md](Benchmarks.md) in your pull request.** If an
effect fails, mend it first. If you have no lights to try it on, say so in the pull request.

### Commits

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/), such as
`feat: a service for playlists` or `fix: the last frame of Sunrise`. The form for pull requests has
[a checklist](.github/PULL_REQUEST_TEMPLATE.md).
