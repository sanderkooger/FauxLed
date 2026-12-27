<!-- What does this change, and why? -->

- [ ] There is a test that failed before the change.
- [ ] All gates pass: `uvx pre-commit run --all-files`, and for the card
      `node --test tests/js/*.test.mjs`.
- [ ] `tools/bench_lights.py` passed on my lights, and its row in Benchmarks.md is part of this. Or:
      this changes nothing that lights are told, or I have no lights to try it on.
- [ ] No WLED code was copied or translated (docs/provenance.md).
- [ ] Manifests were regenerated with the tools, not edited by hand.
- [ ] The docs match the change, and CHANGELOG.md says under "Unreleased" what users will notice.
- [ ] The title and all commit messages follow
      [the rules](https://github.com/sanderkooger/FauxLed/blob/main/CONTRIBUTING.md#commit-messages).
      The next version depends on them.
