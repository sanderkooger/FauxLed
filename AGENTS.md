# AGENTS.md

The working manual for coding agents and people. [docs/requirements.md](docs/requirements.md) is the
specification. FauxLed is in Phase 4, and 0.0.1 was its first release. It has seven effects: Solid,
which is plain light, and six [native effects](#adding-a-native-effect), which are made of ticks.
WLED's effects, which it had up to 0.6.0, [are gone](docs/adr/0024-the-legacy-family-is-removed.md).
[docs/architecture.md](docs/architecture.md#open-questions) says what is still open.

## Repo map

| Path | What it is |
|---|---|
| `src/fauxled/` | Core package. Must never import `homeassistant`; standard library only. |
| `src/fauxled/engine.py` | `Strip`: time, crossfades, skipped targets, saved state. `Engine`: plays a native effect on lamps, through their drivers |
| `src/fauxled/driver.py` | The boundary between the engine and the lamps: `Driver`, `Abilities`, `Command`, and [the contract](#adding-a-backend) |
| `src/fauxled/effect.py` | `Settings`, which are the palette and the colours of a strip, and what an effect made of frames is |
| `src/fauxled/effects/` | The only one of these: `solid.py`, plain light |
| `src/fauxled/native.py` | The API of native effects, which are made of ticks: `Course`, `Look`, the `@native` registry, their controls, and how long a fade takes |
| `src/fauxled/ring.py` | The colour ring: a palette as a few colours that are equally far apart |
| `src/fauxled/natives/` | The native effects, one file each |
| `src/fauxled/planner.py` | `Planner`: which lamp is told what in which tick. `Strip` has one while a native effect is on. |
| `src/fauxled/catalogue.py` | `CATALOGUE`: all effects, in the order in which people see them, the [names](#the-names-of-effects) that lead to them, `ALIASES` with those from before a rename, and what is shown for one that is gone |
| `src/fauxled/playlist.py` | `Playlist`: which look is on at which moment. `Strip` plays it. |
| `src/fauxled/palette.py`, `color.py`, `rng.py` | Palettes, colour conversions and blending, seeded randomness |
| `src/fauxled/cli.py` | The `fauxled` command. Its pictures need Pillow, the `cli` extra. |
| `src/fauxled/manifest.py` | The typed loader `load_palettes()` |
| `src/fauxled/data/` | `palettes.json`. Generated; never edit by hand. |
| `data` | Symlink to `src/fauxled/data` |
| `custom_components/fauxled/` | The Home Assistant integration. It imports the core through `_core.py`. |
| `…/runtime.py` | `Runtime`: the loop of a strip, for frames and for ticks, and its worker thread |
| `…/fixture.py` | `Fixture`: what one light has yet to hear and in what order, whether it does that, its pace, latency and failures, and that it stays off. It is the `Driver` of the engine. |
| `…/adapters.py` | `Adapter`: what a light can do, and how a colour or plain white light becomes a call of `light.turn_on` |
| `…/light.py`, `services.py` | The strip as a light, and the services that act on it |
| `…/www/fauxled-card.js` | The card for dashboards: one file of plain JavaScript, which nothing builds |
| `…/card.py` | Serves the card, and has every page of Home Assistant load it |
| `…/number.py`, `select.py`, `sensor.py` | The numbers, the lists of palettes, directions and delivery modes, and the sensors; `entity.py` has what they share |
| `…/config_flow.py`, `diagnostics.py`, `self_test.py` | Setting up, the file for bug reports, the self-test |
| `…/strings.json`, `translations/en.json` | All texts. The two files are the same. |
| `hacs.json` | Tells HACS to install `fauxled.zip` from a release |
| `tools/build_manifest.py` | Generates `palettes.json` from a WLED clone, and [adds our own](#adding-a-palette) (standard library only) |
| `tools/PARSE_NOTES.md` | How every field of it was derived, and what is undetermined |
| `tools/bench_load.py` | Measures what a strip costs in a real Home Assistant (K5) |
| `tools/bench_lights.py` | Runs this checkout in somebody's own Home Assistant, tests it on their lights and measures the frame rate |
| `tools/build_bundle.py` | Packs the integration and the core into `fauxled.zip` |
| `tools/check_commits.py` | Checks commit messages, and says what each type does to the version |
| `tools/prepare_release.py` | Works out the next version, and writes it into the files that have it |
| `.github/workflows/` | `ci.yml` runs all checks, `commits.yml` checks the messages of a pull request, and `release.yml` makes the releases |
| `tests/` | The tests of the core. `golden_traces.json` holds who is told what in which tick of a native effect. `backends.py` has several kinds of lamps that are made up, and an engine that drives them in fake time. `courses.py` puts a native effect on a strip. `old_names.py` has the names that effects had before. |
| `tests/ha/` | The tests of the integration, with fake lights and fake time in `fakes.py` |
| `tests/js/` | The tests of the card. `dom.mjs` is a page that is made up, `css.mjs` works out the lengths in the stylesheet, and `strip.json` has what a real strip reports. |
| `docs/guide.md` | How to use FauxLed in Home Assistant. Tests run its examples and those in the README. |
| `docs/removed-effects.md` | What the native effects did that FauxLed had once |
| `docs/wled-1d-effects.md` | The same for WLED's. Leave it as it is: it describes the last version that had them. |
| `docs/architecture.md` | How it is built, and what is still open |
| `docs/adr/` | Decisions, with their reasons and measurements |
| `docs/provenance.md` | What was taken from WLED, what was read, and what is undetermined |
| `Benchmarks.md` | The frame rates of real bulbs, and what they mean. `tools/bench_lights.py` writes the table. |
| `CHANGELOG.md` | What changes for users |

## Commands

You need [uv](https://docs.astral.sh/uv/).

```sh
uv sync --all-extras                                  # set up the environment
uv run ruff check                                     # lint
uv run ruff format --check                            # formatting (drop --check to fix)
uv run mypy src custom_components                     # strict typing
uv run pytest -q                                      # all tests
uv run pytest -q --ignore=tests/ha                    # only the core
uv run pytest -q tests/ha                             # only the integration
node --test tests/js/*.test.mjs                       # the card; needs Node 20, and no packages
uvx pre-commit run --all-files                        # all gates for Python at once

uv run fauxled list                                   # effects and palettes
uv run fauxled preview --effect Candle --out a.png    # a row for each frame; .gif for an animation
uv run fauxled gallery --seed 4 --seconds 60 --fps 2 --out docs/images/gallery.png  # for the README
uv run fauxled preview --effect Candle --fixtures 8 --scale 40 --seconds 6 --out candle.gif  # also
uv run python tests/test_golden_traces.py             # store new traces of the native effects
uv run python tools/bench_load.py                     # load of a real Home Assistant, 6 minutes
uv run python tools/build_bundle.py                   # what a release installs: dist/fauxled.zip
uv run python tools/check_commits.py --message "fix: …"  # is this commit message right?
uv run python tools/prepare_release.py                # a dry run: the next version, and why
uv run python tools/bench_lights.py --ssh USER@HOST   # try this checkout on real lights, 5 minutes
```

The last one **restarts the Home Assistant of a home** and makes its lights flash. If you are an
agent, run it only when you were asked to, and say so before you do.
[The guide](docs/guide.md#try-a-change-on-your-own-lights) has its options. It needs `HASS_URL` and
`HASS_TOKEN` in the environment. No test may touch a real Home Assistant.

CI also asks for 90 % test coverage, of the core and of the integration: add `--cov=fauxled` or
`--cov=custom_components.fauxled` to the commands above.

Python 3.14 comes with the newest Home Assistant, and Python 3.13 with the oldest that FauxLed
supports ([ADR 0002](docs/adr/0002-shipping-the-core.md#which-versions-are-tested)). CI tests both.
To run the tests on the other one:

```sh
uv run --isolated --python 3.13 --all-extras pytest -q tests/ha
```

If a golden test fails, what the lights are told in a native effect has changed. Only if that was
the plan, look at a preview and store the new traces. The numbers in
[ADR 0008](docs/adr/0008-frame-rate-and-load.md) come from `tools/bench_load.py`.

### Regenerating the manifest

The regeneration test needs a WLED clone and is skipped without one. Put it in `.wled-ref`, which
git ignores, or set `FAUXLED_WLED_REF` to its path.

```sh
git clone --filter=blob:none --sparse https://github.com/wled/WLED .wled-ref
git -C .wled-ref sparse-checkout set wled00
git -C .wled-ref checkout 8122976c6c2acfe03bd150af198edee12ea3be12
uv run python -I tools/build_manifest.py .wled-ref --out data/
```

If the output changes on purpose, update the golden hash in `tests/test_manifest.py` and repeat
the checks in `tools/PARSE_NOTES.md`.

### Adding a palette

WLED's palettes come from the reference, and nobody changes them. FauxLed's own are in
`OWN_PALETTES` in `tools/build_manifest.py`. **Add a new one at the end.** A strip saves the number
of its palette, so none of them may ever get another number. Then

1. choose the colours yourself, and never take them from somebody's collection,
2. regenerate the manifest, which has to leave all other palettes as they are,
3. add it to the tests in `tests/test_palette.py` and `tests/test_ring.py`,
4. describe it in [the guide](docs/guide.md#christmas) and in
   [provenance.md](docs/provenance.md#fauxleds-own-palettes).

## Rules

- **Clean room.** Never copy, paste or translate WLED code, comments or variable names. From the
  reference, take only names, user-facing descriptions and palette colour data. Do not open effect
  implementations.
- **One direction.** The integration imports the core, never the other way round. Do not copy the
  core into the integration; a release does that.
- **Do not commit or push** if you are an agent. Leave changes in the working tree for review.
- **No AI co-author trailers.** Commit messages are authored by Sander Kooger alone. Never add
  `Co-Authored-By:` (or similar) lines naming an AI tool or model. The check refuses them.
- **Commit messages decide on the version.** They have
  [binding rules](#commit-messages-and-releases), also for one that you propose in a report.
- **Tests first.** Every deliverable has a test that fails without it.
- **Strict typing.** `mypy --strict` stays clean on `src/fauxled` and `custom_components/fauxled`.
- **No guessing.** A rule for reading WLED data must hold on at least three entries checked by hand.
  Otherwise keep the raw string, store null and add it to "Undetermined" in `tools/PARSE_NOTES.md`.
  What you cannot find out about an effect goes to "Undetermined" in `docs/provenance.md`.
- **Licence wording.** Write "source-available, MIT-style terms except the excluded party". Never
  call the project "open source". Do not edit `LICENSE`.

## The names of effects

An effect has a code, which is what gets saved, and a name that people see.

- **`named()` finds an effect by what somebody wrote**, and `find()` by a code or a name. Both know
  the names from before a rename, and raise an error if there is no such effect. They are in
  `catalogue.py`. Never look through a list of names yourself.
- **`find_saved()` is for what a strip has saved**, and for nothing else. It gives Solid for an
  effect that an earlier version had, whether that was one of WLED's or a native one.
  [ADR 0024](docs/adr/0024-the-legacy-family-is-removed.md#what-a-strip-had-saved) has the reasons.
- **A code only changes together with its name**, and the old ones stay valid for ever. To rename an
  effect, put both into `ALIASES` in `catalogue.py` and into `tests/old_names.py`, and never take
  anything out of these. An alias only helps those who choose an effect. A template that compares
  the effect of a strip needs the new name, so a rename is a breaking change
  ([ADR 0024](docs/adr/0024-the-legacy-family-is-removed.md#effects-with-another-name)).
- **No effect gets a code that another one had**, or a name that is in `ALIASES`. With the code of
  [a removed one](docs/removed-effects.md), it comes up on every strip that had saved that one.
- **Write what people see** in texts, in examples, and in a test that does what a user does.

## Adding a native effect

A native effect is made of ticks instead of frames, for lights that answer slowly. In every tick,
each lamp gets one command at most: a colour, a brightness or both, with a transition that is over
when the next tick begins. [ADR 0025](docs/adr/0025-the-tick-model.md) has the reasons.
[`runner_wave.py`](src/fauxled/natives/runner_wave.py) is a small example, and
[`candle.py`](src/fauxled/natives/candle.py) one that is made of light.

1. **Find a name** that no other effect has. `@native` makes [its code](#the-names-of-effects) from
   it, and refuses one that is taken.
2. **Write tests** in `tests/test_native_catalogue.py` for what makes it recognisable. `course()`
   puts it on a strip with any controls, and `looks()` returns what a lamp shows tick by tick. The
   tests in `tests/test_ticks.py` and `tests/test_native.py` check every native effect by
   themselves: one command for each lamp in a tick, the transition, how it begins, whether it is a
   pure function, is only dark where it wants to be, and is the same on every backend. Others look
   for flashes, and compare the controls that it declares with those that really change it.
3. **Write the effect** in `src/fauxled/natives/`, in a file named after it. Its docstring starts
   with the name and has the line `Source: FauxLed's own`. It is one pure function of a `course`, a
   `lamp` and a `tick`, and returns the `Look` that the lamp has at the end of that tick.
   - **Leave the brightness out** if the effect is about colours: `Look(color)`. What is animated in
     the brightness looks jagged on real bulbs sooner than anything else. If it is made of light,
     give it as a part of the strip's: `Look(color, light)`, from 0 to 1.
   - **`DARK` is the only look without any light**, and switches the lamp off. A light of 0 is the
     faintest that the lamp has. [ADR 0027](docs/adr/0027-the-pace-you-set.md#dark) has the reasons,
     and [`runner_dark.py`](src/fauxled/natives/runner_dark.py) is an example.
   - A colour is always at full value. How bright it is belongs into the light.
   - `course.color(number)` is a colour of the ring, and `course.along(position)` what a palette has
     at a place, with its light. `course.pool(number)` has the colours that chance can choose from.
   - `course.passed(lamp, tick)` is how many colours have passed a lamp. With it, a lamp has what
     the one before it had a tick ago, in every direction. `course.place(lamp)` is the tick in which
     the effect comes to a lamp, and `course.places` how many of these ticks there are.
   - Chance is `course.random(…)`, which returns the same number for the same key. Use nothing from
     `random` or `time`, and keep nothing between calls.
   - **An effect knows nothing about lamps**, how long a tick is, or how they are told something. If
     you need that, it belongs into the engine or into [a backend](#adding-a-backend).
4. **Declare what it needs** in `@native(…)`. `NativeSpec` explains every word of it:
   - `controls`, and what each of them is for. A pace and an intensity have to be there, because
     every effect has ticks and fades. `directions`, if not all of them.
   - `ring` is how many colours it takes from its palette, equally far apart. Six are right for a
     rainbow. `closed=False` is for a palette that does not go round.
   - `default_palette` is what the palette Default stands for. In an effect that declares `palette`,
     `color1` and `color2`, that is these two colours, as soon as somebody has chosen any.
5. **Look at it**: `uv run fauxled preview --effect "Runner Wave" --out wave.gif`.
6. **Store its traces** with `uv run python tests/test_golden_traces.py`. Only those of your effect
   may be new. Draw the README's gallery again.
7. **Describe it** in the table in [docs/guide.md](docs/guide.md#native-effects). What it costs at
   most is the same for all of them, and is
   [in ADR 0027](docs/adr/0027-the-pace-you-set.md#the-pace).

## Adding a backend

A backend brings the commands of the engine to lamps: today that is Home Assistant, in
`custom_components/fauxled`. **A new brand or system is a new backend, and never a change of an
effect.** [ADR 0026](docs/adr/0026-the-engine-and-its-backends.md#adding-a-backend) has the steps,
and [`driver.py`](src/fauxled/driver.py) the interface and the contract of both sides.

- **What a lamp can do goes into its `Abilities`**: transitions, colours, steps of brightness, and
  what a command costs the network. Measure it, and write down where each number comes from.
- **The engine does not wait for answers**, so commands overlap. A driver keeps them in their order,
  and says that a lamp is not `free` when it has left too many of them unanswered
  ([ADR 0027](docs/adr/0027-the-pace-you-set.md#when-the-lights-cannot-keep-up)).
- **Never name a brand, a protocol or a service** in the effects, `native.py`, `ring.py`,
  `planner.py` or `engine.py`. A test looks for that, and another one makes sure that no effect can
  import the engine or a driver.
- **Test it with all effects**, like the backends in `tests/backends.py`. If one of them looks wrong
  on it, mend the record, the driver or the planner.

## Adding a service or an entity

A test of the integration sets up a strip called Shelf over fake lights, tells it something and
looks at what the lights were told:

```python
async def test_a_dimmed_strip_dims_its_lights(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock, modes=("xy",), latency=0.05)
    await add_strip(hass, light)

    await call(hass, "light.turn_on", brightness=100)
    await clock.passes(1)

    assert light.last["brightness"] == 100
```

- `hass` comes from Home Assistant's test package, and everything else that is needed from it
  through `harness.py`: there is one package for each version of Python.
- Time stands still until `clock.passes(seconds)`. Nothing waits for real.
- A `FakeLight` can be slow, fail with an `error`, or go away with `goes(available=False)`. It is
  off, unless it is made with `on=True`, and what it `misses` it answers and does not do. A
  `MatterBulb` also knows which colour somebody would see, and that can be another one than it says.
  A `Kajplats` writes down as `mistakes` every colour and brightness that it gets while it is off,
  and every off in the middle of a fade.

**A service:**

1. Write the test in `tests/ha/test_services.py`, and add the name to the list at the top.
2. Add the name and its fields to `_SERVICES` in `services.py`, and a method called `async_` plus
   the name to `StripLight` in `light.py`. Change controls with `Runtime.async_set`, and anything
   else with `_change`. Both do it in the worker thread and then tell all entities.
3. Describe it in `services.yaml`, `icons.json` and `strings.json`, and copy the last one to
   `translations/en.json`.
4. Add it to the table in [docs/guide.md](docs/guide.md#services).

**A slider or a list:** write the test in `tests/ha/test_controls.py`, and add the slider to
`NUMBERS` in `number.py`. If it means nothing while a native effect is on, say so with
`for_frames=True`. If only some native effects have it, it goes into `Motion` and `LIMITS` in
`native.py`, and `_of_native_effects` makes a number of it. The strip holds the value, so the entity
must not keep one ([ADR 0006](docs/adr/0006-wleds-controls-in-home-assistant.md)).

**A sensor:** write the test in `tests/ha/test_diagnostics.py`, and add the sensor to `SENSORS` in
`sensor.py`, to `icons.json`, to both files with texts and to the guide. **Another kind of entity**
needs a file of its own, named after the platform, and a place in `PLATFORMS` in `__init__.py`.

## Changing the card

`www/fauxled-card.js` is what a browser loads: there is nothing to build.
[ADR 0021](docs/adr/0021-a-card-without-dependencies.md) has the reasons for all of this, and
[ADR 0022](docs/adr/0022-a-card-like-home-assistants-own.md) says how the card looks and works.

- **No dependencies.** No package, nothing from another address, and none of Home Assistant's
  elements, such as `ha-card`. A test looks for these. Never copy code from its frontend or from a
  library.
- **It only knows what Home Assistant documents for cards**: `setConfig()`, `hass.states`,
  `hass.callService()` and the few others that the ADR lists. If it has to know something about a
  strip, make that an attribute of the entity.
- **It looks and works like Home Assistant's own** tile and dialog for a light. Before you change a
  size or what a tap does, find out what those do, in a browser. What we add has the same shape.
- **Never add anything to a variable of the theme**, and take nothing off it. Themes may write `0`
  without a unit, and then a browser leaves out
  [the whole line](docs/adr/0022-a-card-like-home-assistants-own.md#themes-and-a-border-of-0).
- **Never fail because something is missing.** An older FauxLed has fewer attributes, and a light
  that is not there has none. Hide what cannot be shown.
- **Write the test first**, in `tests/js/card.test.mjs`: find a control by its role and its name,
  like a screen reader does, use it, and look at `home.calls`. What needs no page is a plain
  function, with its test in `helpers.test.mjs`.
- **If a strip reports something new**, add it to `tests/js/strip.json`. A test in
  `tests/ha/test_card.py` compares that file with a real strip.
- **Look at it in a real Home Assistant**, in the newest version and in 2026.2.3. The page of the
  tests has no sizes, no colours and no fingers, and older frontends
  [do some things differently](docs/adr/0021-a-card-without-dependencies.md#home-assistant-before-202611).
- **Describe it** in [the guide](docs/guide.md#the-fauxled-card). The examples there are tests too.

## Commit messages and releases

<!-- The same in CONTRIBUTING.md and AGENTS.md, from here -->
The version of the next release follows from the commit messages. So these rules are binding, for
people and for bots alike. They are
[Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/), checked as strictly as
[commitlint](https://commitlint.js.org/) does by default:

```text
type(scope)!: subject

body

BREAKING CHANGE: what breaks, and what to do about it
```

Only `type: subject` is required, with no space before the colon and one after it. The scope names a
part of FauxLed, such as `cli`. The type decides what happens to the version:

| Type | For | Next version |
|---|---|---|
| `feat` | something new that users notice | minor: 0.1.2 → 0.2.0 |
| `fix` | something that was wrong, if users could notice it | patch: 0.1.2 → 0.1.3 |
| `docs` | documents | no release |
| `test` | tests | no release |
| `refactor` | code that is built differently and does the same | no release |
| `perf` | code that does the same at less cost | no release |
| `style` | the form of the code, such as line breaks | no release |
| `build` | packaging and dependencies | no release |
| `ci` | the workflows and what they run | no release |
| `revert` | taking back what was not released yet | no release |
| `chore` | anything else that users do not notice | no release |
| any of these with `!`, or with a line that begins with `BREAKING CHANGE: ` | whatever makes users change something | major: 1.2.3 → 2.0.0 |

What users notice decides, not how much work it was. Mending a test is `test`. An effect that has
become visibly smoother is a `fix`. Taking back something that users have is a `fix` too, or `fix!`
if they have to change something. A commit that does several things takes the type that does the
most to the version. A release of several commits goes by the one that does the most.

**As long as the version begins with 0**, a breaking change raises only the second number: `feat!`
means 0.1.2 → 0.2.0. A zero in the middle changes nothing: `feat` means 0.0.1 → 0.1.0, and `fix`
means 0.0.1 → 0.0.2. No message leads to 1.0.0. The maintainer decides on that.

A message that breaks one of these rules is refused. All but the last are commitlint's:

| Rule | Wrong | Right |
|---|---|---|
| `type-empty` | `Add playlists`, `feat:playlists` | `feat: a service for playlists` |
| `type-enum` | `feature: playlists` | one of the types above |
| `type-case` | `Feat: playlists` | `feat: playlists` |
| `subject-empty` | `feat:` | `feat: playlists` |
| `subject-case` | `fix: Sunrise ends too early` | `fix: the last frame of Sunrise`, or a name between backticks |
| `subject-full-stop` | `fix: the last frame of Sunrise.` | `fix: the last frame of Sunrise` |
| `header-trim` | two spaces after the colon, or one at the end | one after the colon |
| `header-max-length` | a first line of more than 100 characters | 100 or fewer |
| `body-leading-blank` | text in the second line | an empty second line |
| `body-max-line-length` | another line of more than 100 characters | 100 or fewer, unless it has a link |
| `co-author-person` | `Co-Authored-By: Claude <noreply@anthropic.com>` | only people are authors |

Merge commits are exempt, and nothing else is. The messages that `git revert` and
`git commit --fixup` write have to be changed.
<!-- to here -->

### What to type, and what happens next

You are an agent and have changed something:

1. **Choose the type** from the first table. Tests, documents, tools and workflows are never a
   `feat` or a `fix`, because users do not notice them.
2. **For a `feat`, a `fix` or a breaking change, write an entry** below `## Unreleased` in
   `CHANGELOG.md`: what users will notice, in their words, and not which files you changed. Without
   it, the check of the pull request fails, and so does the release.
3. **Check your message.** If this refuses it, change the message and not the rules:

   ```sh
   uv run python tools/check_commits.py --message "feat: a service for playlists"
   ```

4. **End your report with the message**, because you [do not commit](#rules). Only if you were asked
   to, type `git commit -m "feat: a service for playlists"`. Never name a tool as an author, and
   never use `--no-verify` to get around the hook that checks the message.
5. **The rest happens by itself.** On a pull request, `commits.yml` checks the title and every
   commit. After the merge, CI runs on `main`. If it passes, and there is a `feat`, a `fix` or a
   breaking change, `release.yml` works out the version, commits and tags it in the name of Sander
   Kooger, runs all of CI on that commit, pushes it and publishes the release. Nobody has to press a
   button: a `feat` on `main` is a release. After any other type, nothing more happens.

**Never** change the version, rename `## Unreleased`, make a tag or publish a release. The workflow
does that. After a release, `main` has a new commit, so whoever pushes next needs
`git pull --rebase` first.

`uv run python tools/prepare_release.py` says what would be released now, and changes nothing. A
commit on `main` without one of the types above does not count, and the workflow warns about it.
[CONTRIBUTING.md](CONTRIBUTING.md#how-a-release-is-made) describes every step, and
[ADR 0009](docs/adr/0009-releases-from-commit-messages.md) has the reasons.

## Definition of done

- `ruff check`, `ruff format --check`, `mypy src custom_components`, `pytest -q` and
  `node --test tests/js/*.test.mjs` all pass.
- New behaviour has a test that failed before the change.
- What changes how lights are driven was tried on real ones with `tools/bench_lights.py`, and
  `Benchmarks.md` has the row. If that was not possible, say so.
- The docs match the code, `CHANGELOG.md` names what users will notice, and anything undetermined is
  written down.
- `tools/check_commits.py --message` accepts the commit message that you propose.
- Nothing from WLED was copied beyond what [docs/provenance.md](docs/provenance.md) lists.
