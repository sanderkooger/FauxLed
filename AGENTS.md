# AGENTS.md

The working manual for coding agents and people. [docs/requirements.md](docs/requirements.md) is the
specification. FauxLed is in Phase 4: it has all of WLED's effects for strips that need no sound,
except Image, and 0.0.1 is its first release. [docs/parity.md](docs/parity.md) says how far it is
with each effect, and [docs/architecture.md](docs/architecture.md#open-questions) what is still
open. Next to them it has thirteen [native effects](#adding-a-native-effect), which are its own.

## Repo map

| Path | What it is |
|---|---|
| `src/fauxled/` | Core package. Must never import `homeassistant`; standard library only. |
| `src/fauxled/engine.py` | `Strip`: time, crossfades, skipped targets, saved state |
| `src/fauxled/effect.py` | The effect API: `Settings`, `Context`, the `@effect` registry, `render()`, `recall()` for particles, and `listed()` for the order of every list |
| `src/fauxled/effects/` | WLED's effects, one file each. Those that begin with `ps_` have particles. |
| `src/fauxled/native.py` | The API of native effects, which are fades: `Course`, `Edge`, the `@native` registry, their controls, and the limits of lights and networks |
| `src/fauxled/compiler.py` | The palette compiler: which colours of a palette there is time for |
| `src/fauxled/natives/` | The native effects, one file each |
| `src/fauxled/planner.py` | `Planner`: which light needs which fade, and when. `Strip` has one while a native effect is on. |
| `src/fauxled/catalogue.py` | `CATALOGUE`: all effects of both families, in the order in which people see them, and the [names](#the-names-of-effects) that lead to them |
| `src/fauxled/playlist.py` | `Playlist`: which look is on at which moment. `Strip` plays it. |
| `src/fauxled/particles.py` | How particles move, collide, leave a tail and give light |
| `src/fauxled/palette.py`, `color.py`, `rng.py` | Palettes, colour conversions and blending, seeded randomness |
| `src/fauxled/cli.py` | The `fauxled` command. Its pictures need Pillow, the `cli` extra. |
| `src/fauxled/manifest.py` | Typed loaders: `load_effects()`, `load_palettes()`, `load_parity()` |
| `src/fauxled/data/` | `effects.json`, `palettes.json`, `parity.json`. Generated; never edit by hand. |
| `data` | Symlink to `src/fauxled/data` |
| `custom_components/fauxled/` | The Home Assistant integration. It imports the core through `_core.py`. |
| `…/runtime.py` | `Runtime`: the loop of a strip, for frames and for fades, and its worker thread |
| `…/fixture.py` | `Fixture`: pace, latency and failures of one light |
| `…/adapters.py` | `Adapter`: turns a colour, or plain white light, into a command for one light |
| `…/light.py`, `services.py` | The strip as a light, and the services that act on it |
| `…/www/fauxled-card.js` | The card for dashboards: one file of plain JavaScript, which nothing builds |
| `…/card.py` | Serves the card, and has every page of Home Assistant load it |
| `…/number.py`, `select.py`, `sensor.py` | The numbers, the lists of palettes, directions and delivery modes, and the sensors; `entity.py` has what they share |
| `…/config_flow.py`, `diagnostics.py`, `self_test.py` | Setting up, the file for bug reports, the self-test |
| `…/strings.json`, `translations/en.json` | All texts. The two files are the same. |
| `hacs.json` | Tells HACS to install `fauxled.zip` from a release |
| `tools/build_manifest.py` | Generates the first two manifests from a WLED clone (standard library only) |
| `tools/PARSE_NOTES.md` | How every field of them was derived, and what is undetermined |
| `tools/build_parity.py` | Generates `parity.json`, the family, the names and the status of every effect, and the tables in `docs/parity.md` |
| `tools/bench_frame.py` | Measures the processor time per frame |
| `tools/bench_load.py` | Measures what a strip costs in a real Home Assistant (K5) |
| `tools/bench_lights.py` | Runs this checkout in somebody's own Home Assistant, tests it on their lights and measures the frame rate |
| `tools/build_bundle.py` | Packs the integration and the core into `fauxled.zip` |
| `tools/check_commits.py` | Checks commit messages, and says what each type does to the version |
| `tools/prepare_release.py` | Works out the next version, and writes it into the files that have it |
| `.github/workflows/` | `ci.yml` runs all checks, `commits.yml` checks the messages of a pull request, and `release.yml` makes the releases |
| `tests/` | The tests of the core. `golden_frames.json` holds a hash of what each of WLED's effects draws, and `golden_traces.json` who is told what and when in a native one. `bulbs.py` has simulated bulbs that fade, `courses.py` puts a native effect on a strip, and `old_names.py` has the names that WLED's effects had before their prefix. |
| `tests/ha/` | The tests of the integration, with fake lights and fake time in `fakes.py` |
| `tests/js/` | The tests of the card. `dom.mjs` is a page that is made up, `css.mjs` works out the lengths in the stylesheet, and `strip.json` has what a real strip reports. |
| `docs/guide.md` | How to use FauxLed in Home Assistant. Tests run its examples and those in the README. |
| `docs/parity.md` | Which WLED effects are implemented, planned, partial or out of scope, and why |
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

uv run fauxled list                                   # effects (* marks the built ones), palettes
uv run fauxled preview --effect "L-Wipe" --out a.png  # a row for each frame; .gif for an animation
uv run fauxled gallery --seed 4 --seconds 12 --out docs/images/gallery.png  # for the README
uv run python tests/test_golden.py                    # store new golden hashes
uv run python tests/test_golden_traces.py             # store new traces of the native effects
uv run python tools/build_parity.py                   # parity.json, after adding an effect
uv run python tools/bench_frame.py                    # processor time per frame, 1.5 minutes
uv run python tools/bench_load.py                     # load of a real Home Assistant, 6 minutes
uv run python tools/build_bundle.py                   # what a release installs: dist/fauxled.zip
uv run python tools/check_commits.py --message "fix: …"  # is this commit message right?
uv run python tools/prepare_release.py                # a dry run: the next version, and why
uv run python tools/bench_lights.py --ssh USER@HOST   # try this checkout on real lights, 10 minutes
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

If a golden test fails, the pictures changed, or what the lights are told in a native effect. Only
if that was the plan, look at a preview and store the new hashes or traces. The numbers in
[ADR 0001](docs/adr/0001-engine-design-and-language.md) and
[ADR 0008](docs/adr/0008-frame-rate-and-load.md) come from the two benchmarks; run them again after
a change to the frame path.

### Regenerating the manifest

The regeneration test needs a WLED clone and is skipped without one. Put it in `.wled-ref`, which
git ignores, or set `FAUXLED_WLED_REF` to its path.

```sh
git clone --filter=blob:none --sparse https://github.com/wled/WLED .wled-ref
git -C .wled-ref sparse-checkout set wled00
git -C .wled-ref checkout 8122976c6c2acfe03bd150af198edee12ea3be12
uv run python -I tools/build_manifest.py .wled-ref --out data/
uv run python tools/build_parity.py
```

If the output changes on purpose, update the golden hashes in `tests/test_manifest.py` and repeat
the checks in `tools/PARSE_NOTES.md`.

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

An effect has a code, which is what gets saved, and a name that people see. For one of WLED's, that
is `L-` and WLED's name. [ADR 0020](docs/adr/0020-the-legacy-prefix.md) has the reasons.

- **`spec.name` is what people see**, and `spec.meta.name` what WLED calls it. The prefix is written
  down once, as `PREFIX` in `effect.py`.
- **`named()` finds an effect by what somebody wrote**, and `find()` by what was saved. Both are in
  `catalogue.py`, and both know the names from before the prefix. Never look through a list of names
  yourself, or the old ones do not work there.
- **An old name stays valid for ever.** Never take one out of `tests/old_names.py`. If a new version
  of WLED renames an effect, its earlier names have to go on working too.
- **Write what people see** in texts and examples, and in a test that does what a user does:
  L-Rainbow, not Rainbow. The manifests, the documents about WLED and the tests of the effects
  themselves have WLED's names.

## Adding an effect

1. **Pick one** that is planned: `uv run fauxled list` marks it neither with `*` nor with `-`.
   `--json` shows its code, controls and defaults. They come from `effects.json`; do not repeat them
   in code. Only Image is left, and [docs/parity.md](docs/parity.md#the-fifth-batch) says what it
   lacks. A new version of WLED brings others.
2. **Find out how it looks** from [WLED's effect list](https://kno.wled.ge/features/effects/) and
   the preview there, never from its source.
3. **Write tests** in `tests/test_effects.py` for what makes it recognisable. The tests at the top
   of that file check every effect by themselves. Some name the effects that they are about, such as
   those that change suddenly, use chance, move along the strip or do not spread a palette over it.
   Add yours where it belongs. A control that only matters together with another one goes into
   `TOGETHER`.
4. **Write the effect** in `src/fauxled/effects/`, in a file named after it. It is found and
   registered by itself. [`blink.py`](src/fauxled/effects/blink.py) is a complete, small example.
   - The docstring starts with the name and has one line `Source: …` that says where the behaviour
     comes from.
   - `ctx.t` is the time in ms with both speed controls already applied, so do not use `ctx.speed`
     for motion. `ctx.strip_t` leaves out the speed slider, for motion that another slider controls.
   - `ctx.palette(position)` takes 0–1. Pass `moving=True` if the palette slides along the strip.
     Name the palette that "Default" stands for if it is not the first colour:
     `@effect("FX_MODE_…", default_palette="Rainbow")`. For a background,
     `ctx.palette_or(ctx.color2)` is the second colour until the user chooses a palette.
   - If nothing explains what one of WLED's controls is for, let it do nothing, and say so:
     `@effect("FX_MODE_…", idle=("color3",))`. The same goes for the first colour if it only shows
     with a palette that is made of it: then the strip reports no colour while the effect is on.
   - `ctx.random(1, 7)` always gives the same number for a seed, and `ctx.random.noise()` is smooth.
     Use nothing from `random` or `time`, and keep nothing between calls.
   - Work out the past from the time, as Blends and PacMan do. If that is not possible because
     things push each other, give the effect [particles](#an-effect-with-particles). What the strip
     showed before the user changed something is given: `ctx.before` is the colour of the pixel
     then, and `ctx.since` the time in ms since
     ([ADR 0004](docs/adr/0004-what-an-effect-knows-of-the-past.md)).
   - `mix` is for levels of light, `crossfade` for going from one colour to another, and `cover` for
     what moves along the strip and covers only a part of a pixel. A light that is evenly blended
     between two bulbs flickers.
   - Colours that change while they are blended need `mix`, also inside `cover`. A crossfade jumps
     when one of them passes the opposite of the other on the colour circle. That also happens where
     three colours meet on a pixel. If two of them are lights that meet over a background, first
     share the light between these two, as `together` in `scan_dual.py` does. Otherwise they turn
     white where they meet.
   - At its default speed, an effect may not flash more than three times a second. If every pixel
     lights up by chance on its own, a few bulbs together sometimes do. `lit` in `colortwinkles.py`
     is a timetable that prevents it. What is faint on a dark strip can flash on a light one: a
     level of light of 0.5 is an eighth of white, but takes away seven eighths of it. Let something
     faint `cover` a small part of a pixel, like the spark in `drip.py`.
5. **Look at it**, on very short strips too:
   `uv run fauxled preview --effect "L-Blink" --fixtures 3 --out blink.png`.
6. **Store its golden hash** with `uv run python tests/test_golden.py`. Only the line of your effect
   may change. Then run `uv run python tools/build_parity.py`, draw the README's gallery again and
   update the counts in the documents.

### An effect with particles

Such an effect has a second pure function, its step, which returns the particles as they are 25 ms
later. The engine keeps them in between
([ADR 0005](docs/adr/0005-particles-and-their-memory.md)).
[`ps_spray_1d.py`](src/fauxled/effects/ps_spray_1d.py) is a small example.

- **A particle** is a tuple: its place, its speed, the end of its tail, its age, its hue and its
  kind. Places are in pixels, and 0 is the middle of the first one. The last two mean what the
  effect wants them to.
- **The step.** `@effect("FX_MODE_…", step=step)` registers `step(now, particles)`. Let the old
  particles go on with `moved(particles, blur)`, change their speeds, leave out those that are too
  old or `lost`, and add new ones. The first step is given none.
- **When something happens.** `now.due(600)` is true about every 600 ms. With 400 ms or more, that
  is never four times in a second. `now.random(1, now.number)` is another number in every step.
- **Walls and collisions.** `bounced` turns a particle round at a wall. `pushed` lets balls bounce
  off each other and pile up.
- **Coming and going.** Nothing may light up or vanish at once, and no tail either. A particle that
  is `width` pixels wide shines up to `(width + 1) / 2` pixels away. So let it come in from that far
  outside the strip, or light up with `flare`. `lost` waits until its tail has left the strip too.
- **Strips of any length.** Let speeds and sizes grow with `now.length`. A place that is worked out
  from it must still make sense after the strip has got longer or shorter.
- **Drawing.** `ctx.near(width, blur)` yields the particles that shine on the pixel, each with a
  part of its light. Add them up with `added(ctx.color2, lights)`. `flare(age + ctx.lag, …)` lets a
  particle light up and fade. `faint` is how much of a colour does not count as a flash.
- **Cost.** A step runs four times in a frame at the usual speed, and up to 79 times at the highest
  ones. So look up random numbers when a particle is made, and not in every step.
- **Tests.** `moves` in `tests/test_effects.py` returns the particles after each step, and `tracks`
  follows each of them.

## Adding a native effect

A native effect is made of fades instead of frames, for lights that answer slowly. It is FauxLed's
own, so nothing about it comes from WLED. [ADR 0014](docs/adr/0014-knots-and-seconds-per-spot.md)
explains knots, spots and the phase, [ADR 0018](docs/adr/0018-the-native-catalogue.md) what the
effects have in common, and [ADR 0015](docs/adr/0015-when-a-light-gets-its-next-fade.md) when a
light gets a command. [`curtain.py`](src/fauxled/natives/curtain.py) is a small example.

1. **Find a name** that none of WLED's effects has, and that does not begin with `L-`. `@native`
   refuses the others, because [each name leads to one effect](#the-names-of-effects).
2. **Write tests** in `tests/test_native_catalogue.py` for what makes it recognisable. `course()`
   puts it on a strip with any controls, and `edges()` returns what a lamp does. The tests in
   `tests/test_native.py`, `tests/test_planner.py` and `tests/test_effects.py` check every native
   effect by themselves: whether its fades join end to end, keep to the limits, never go dark and
   never flash, and whether a strip sends as many commands as the effect declares. Another test
   compares the controls that it declares with those that really change it.
3. **Write the effect** in `src/fauxled/natives/`, in a file named after it. Its docstring starts
   with the name and has the line `Source: FauxLed's own`. It is one pure function, which returns
   the `Edge` that a lamp is on at a phase: from where to where, and from which colour to which.
   - An edge begins at the phase where the last one ended, in the colour in which that one ended.
     A lamp that rests is on an edge from a colour to the same one, and gets no command for it.
   - `course.wave(lamp, phase, places, color)` is for a wave that sets all lamps in motion, with
     its knots at these places. For a light that runs along the strip, `course.passes(lamp, phase)`
     says when it was here last and comes next. Both know all directions. An effect without a wave
     gives each lamp a moment of its own, with `stagger(lamp)`.
   - Colours come from the compiled palette: `course.color(knot, wave)`, `course.shade(number)` for
     one after another, and `course.along(position)` for a place between two knots.
     `course.palette(position)` looks it up as it is. None of them is ever black, because a lamp
     that is told to go dark switches off. Use `dimmed` and `glow` for less light.
   - `course.ramp` is how many spots its fade takes. If it makes another one,
     `course.lasting(spots)` says how long that has to be.
   - Chance comes from `course.random(lamp, number)`. Use nothing from `random` or `time`, and keep
     nothing between calls.
4. **Declare what it needs** in `@native(…)`. `NativeSpec` explains every word of it:
   - `controls`, and what each of them is for; `channels`, what its fades change; `directions`.
   - `knots` is how many fades fit into a wave, and `fades` how many a lamp makes in one. The length
     of a fade and the number of commands follow from these. `passing` says that only the lamps near
     a light are in motion, `along=False` that a wave can be shorter than the strip, and `once` that
     everything stands still in the end. `slow` and `ramp` are for fades that take longer than they
     have to, or only a part of the time, as with `softness`.
   - `follows` is for a path that is the palette itself, and `grain` for an effect that only takes
     colours from it. Without either, the palette is not compiled.
   - `least` and `most` are for an effect that does not suit every number of lamps.
5. **Look at it**: `uv run fauxled preview --effect "Runner" --seconds-per-spot 2 --out runner.gif`.
6. **Store its traces** with `uv run python tests/test_golden_traces.py`. Only those of your effect
   may be new. Then run `uv run python tools/build_parity.py`, which adds it to `parity.json`.
7. **Describe it** in the table in [docs/guide.md](docs/guide.md#native-effects), and put its load
   into the one in [ADR 0018](docs/adr/0018-the-native-catalogue.md#what-they-cost). If a number
   there is wrong, a test says so.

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
- A `FakeLight` can be slow, fail with an `error`, or go away with `goes(available=False)`.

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
