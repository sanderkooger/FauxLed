# ADR 0002: shipping the core

Date: 24 December 2026 · Status: accepted · Scope: Phase 2, packaging, releases and test versions

## Decision

1. **A release carries the core inside the integration.** `tools/build_bundle.py` packs
   `custom_components/fauxled`, a copy of `src/fauxled` in its subdirectory `core/` and the licence
   files into `fauxled.zip`. HACS downloads that file from the GitHub release.
2. **The repository holds no copy.** In a checkout, the integration uses the installed package,
   which `uv sync` links to `src/fauxled`.
3. **A small loader hides the difference.** `custom_components/fauxled/_core.py` runs before
   anything else of the integration. If there is a `core/` next to it, it registers that directory
   under the name `fauxled`. The same `from fauxled…` lines then work in both cases, and a release
   contains exactly the code that was tested.

## The problem

HACS installs `custom_components/fauxled` and nothing else, but the core lives in `src/fauxled`. Its
source, read on 24 December 2026, gives two ways to install:

| `hacs.json` | What arrives in Home Assistant |
|---|---|
| without `zip_release` | the files below `custom_components/fauxled` in the repository, so no core |
| `zip_release` and `filename` | that one file from the GitHub release, unpacked in place |

## Why not PyPI

Publishing the core and naming it in `requirements` is the usual way to share a library. For a
library that has one user, in the same repository, it costs more than it brings:

- **Two releases that must match.** The core has to be on PyPI before the integration that needs it
  can be tested or released, for every change that touches both.
- **`main` could not be tried out.** Home Assistant would install the released core, not the one in
  the checkout or the pull request.
- **More to look after**: an account, a trusted publisher and a second place that can be attacked.
- **Nothing in return.** `requirements` saves work when a library has dependencies or compiled
  parts. The core has neither.

The name `fauxled` was still free on PyPI on 24 December 2026. If other projects ever want the core,
publishing it is possible next to this decision.

## Other alternatives

| Alternative | Why not |
|---|---|
| Commit a copy of the core in the integration | two sources of truth |
| Move the core into the integration directory | the core could no longer be installed or used without Home Assistant files around it |
| A symlink from the integration to `src/fauxled` | HACS copies the files it finds in the repository's tree and does not follow links |
| Rewrite `from fauxled…` to relative imports while packing | the released code would differ from the tested code |
| Pack the core as `vendor/fauxled` and put `vendor` on `sys.path` | a change to the search path of all of Home Assistant, for one package |

## Releasing

`.github/workflows/release.yml` builds the zip, runs all checks and creates the GitHub release with
it. [ADR 0009](0009-releases-from-commit-messages.md) says when it does so, and what decides on the
version. The version is in `src/fauxled/__init__.py` and again in `manifest.json`, because Home
Assistant reads it there. The workflow writes both, a test keeps them equal, and `build_bundle.py`
compares them with the tag.

The same files give the same zip, byte for byte, with the same version of Python. Tests unpack it
and use the integration in a process that cannot see `src/`.

**Consequences**

- HACS can install FauxLed only once there is a release. `hide_default_branch` keeps it from
  offering `main`, which would arrive without a core.
- FauxLed has to be added to HACS as a custom repository. The default list accepts only licences
  approved by the OSI, and MITNC-1.1 is not one. For the same reason the CI job for HACS skips its
  `license` check, and only that one.
- A native core ([ADR 0001](0001-engine-design-and-language.md)) would need a file per processor
  type, and `requirements` would be worth another look.

## Which versions are tested

CI runs all tests on two versions of Python. Home Assistant supports one version of Python at a
time, so each comes with its own Home Assistant and its own test package:

| Python | Home Assistant | Test package |
|---|---|---|
| 3.14 | 2026.12.3, the current one | `pytest-homeassistant` 2026.12.3 |
| 3.13 | 2026.2.3, the last for Python 3.13 | `pytest-homeassistant-custom-component` 0.13.316 |

The Phase 2 brief asks for the second package only. Its makers stopped on 3 November 2026. Their
readme now calls it broken and sends custom integrations to `pytest-homeassistant`, which Home
Assistant publishes itself. The last release of the old package tests Home Assistant 2026.10.4, so
the current version can only be tested with the new one. `tests/ha/harness.py` takes what the tests
need from whichever is installed.

`hacs.json` asks for Home Assistant 2026.2.3 or later, the oldest version that is tested. The tests
also passed on 2026.10.4, when run by hand.
