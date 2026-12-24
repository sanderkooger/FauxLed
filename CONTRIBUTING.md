# Contributing

Thanks for helping. [AGENTS.md](AGENTS.md) has the setup, the commands and the conventions.

## Licence and sign-off

- FauxLed is licensed under [MITNC-1.1](LICENSE): source-available, not OSI open source.
- You may use any AI tool. Anthropic gains no training rights here.
- There is no CLA. Sign off your commits with `git commit -s` to certify the
  [Developer Certificate of Origin](https://developercertificate.org/).

## Before you open a pull request

Run every gate with `uvx pre-commit run --all-files`, or install the hooks once with
`uvx pre-commit install`. CI runs the same checks on Python 3.13 and 3.14.

- [ ] There is a test that failed before the change.
- [ ] All gates pass.
- [ ] No WLED code was copied or translated ([docs/provenance.md](docs/provenance.md)).
- [ ] Manifests were regenerated with the tool, not edited by hand.
- [ ] The docs match the change.
- [ ] Commits are signed off.
