# AGENTS.md

The working manual for coding agents and people. [docs/requirements.md](docs/requirements.md) is the
specification. FauxLed is in Phase 0: no effects, colour maths or integration code yet.

## Repo map

| Path | What it is |
|---|---|
| `src/fauxled/` | Core package. Must never import `homeassistant`. |
| `src/fauxled/manifest.py` | Typed loaders: `load_effects()`, `load_palettes()` |
| `src/fauxled/data/` | `effects.json`, `palettes.json`. Generated; never edit by hand. |
| `data` | Symlink to `src/fauxled/data` |
| `tools/build_manifest.py` | Generates the manifests from a WLED clone (standard library only) |
| `tools/PARSE_NOTES.md` | How every manifest field was derived, and what is undetermined |
| `tests/` | The test suite |
| `docs/architecture.md` | Target design for the later phases |
| `docs/provenance.md` | What was taken from WLED and what was not |

## Commands

You need [uv](https://docs.astral.sh/uv/).

```sh
uv sync --all-extras                                  # set up the environment
uv run ruff check                                     # lint
uv run ruff format --check                            # formatting (drop --check to fix)
uv run mypy src                                       # strict typing
uv run pytest -q                                      # tests
uv run pytest -q --cov=fauxled --cov-fail-under=90    # tests as CI runs them
uvx pre-commit run --all-files                        # all gates at once
```

### Regenerating the manifest

The regeneration test needs a WLED clone and is skipped without one. Put it in `.wled-ref`, which
git ignores, or set `FAUXLED_WLED_REF` to its path.

```sh
git clone --filter=blob:none --sparse https://github.com/wled/WLED .wled-ref
git -C .wled-ref sparse-checkout set wled00
git -C .wled-ref checkout 8122976c6c2acfe03bd150af198edee12ea3be12
uv run python -I tools/build_manifest.py .wled-ref --out data/
```

If the output changes on purpose, update the golden hashes in `tests/test_manifest.py` and repeat
the checks in `tools/PARSE_NOTES.md`.

## Rules

- **Clean room.** Never copy, paste or translate WLED code, comments or variable names. From the
  reference, take only names, user-facing descriptions and palette colour data. Do not open effect
  implementations.
- **Do not commit or push** if you are an agent. Leave changes in the working tree for review.
- **Tests first.** Every deliverable has a test that fails without it.
- **Strict typing.** `mypy --strict` stays clean on `src/fauxled`.
- **No guessing.** A rule for reading WLED data must hold on at least three entries checked by hand.
  Otherwise keep the raw string, store null and add it to "Undetermined" in `tools/PARSE_NOTES.md`.
- **Licence wording.** Write "source-available, MIT-style terms except the excluded party". Never
  call the project "open source". Do not edit `LICENSE`.

## Adding an effect (from Phase 1)

The registry does not exist yet. The intended steps are:

1. Pick an entry with `dimension` 1 from `effects.json`. Its name, controls and defaults come from
   there; do not repeat them in code.
2. Write the golden-image test first, with a fixed seed and fixed times.
3. Add one file in `src/fauxled/effects/` with a pure function of state, position and time: no I/O,
   no clock reads, no global randomness. Register it under its `FX_MODE_*` code.
4. Work from WLED's documentation and from how the effect looks, never from its source.
5. Render a contact sheet with the preview CLI and look at it before you call it done.

## Definition of done

- `ruff check`, `ruff format --check`, `mypy src` and `pytest -q` all pass.
- New behaviour has a test that failed before the change.
- The docs match the code, and anything undetermined is written down.
- Nothing from WLED was copied beyond what [docs/provenance.md](docs/provenance.md) lists.
