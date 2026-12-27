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
`uvx pre-commit install`. CI runs the same checks on Python 3.13 and 3.14. If you change the card,
or what a strip reports, run `node --test tests/js/*.test.mjs` as well. That needs Node 20 or later,
and no packages. The next version depends on your commit messages, so they have
[rules](#commit-messages) too. The form for pull requests has
[a checklist](.github/PULL_REQUEST_TEMPLATE.md).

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

## Commit messages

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

### Where they are checked

1. **By you.** `uvx pre-commit install` sets up a hook that checks every message before the commit.
   Run it again if you installed the hooks before there was this one.
   `uv run python tools/check_commits.py` checks the commits that your branch adds to `origin/main`.
   With `--message "fix: …"` it checks a message that you have not used yet.
2. **On every pull request**, by [commits.yml](.github/workflows/commits.yml): each commit, and the
   title, because that becomes the message if GitHub squashes the commits. Every error names the
   commit, the rule and what to do. The same check says what merging would release.
3. **At the release.** By then a message can no longer be changed. A commit without one of the types
   above, such as `Add playlists` or `Feat: playlists`, does not count for the version, and the
   workflow warns about it. An empty commit makes up for it:
   `git commit --allow-empty -m "feat: …"`.

`git commit --amend` changes the last message, and `git rebase -i origin/main` those before it.
After that, `git push --force-with-lease` updates the pull request.

### The changelog

People write [CHANGELOG.md](CHANGELOG.md). Nothing in it comes from commit messages. Whoever makes a
`feat`, a `fix` or a breaking change writes below `## Unreleased` what users will notice, in words
for users and in the same pull request. The release gives that text its version and its date, and
leaves an empty `## Unreleased` above it. GitHub shows the text with the release, and HACS before an
update.

- **Without an entry there is no release.** The check of the pull request fails, and so does the
  release.
- **Leave the version and its heading to the release.** Never write them by hand.
- **Look where your entry is** if there was a release while you worked on it. After a merge or a
  rebase, git may have left it in the section of that release. Move it up again.

## How a release is made

Nobody makes one by hand. [release.yml](.github/workflows/release.yml) starts after every push to
`main`, once CI has passed:

1. It reads the messages since the last tag and works out the version. If none of them asks for a
   release, it ends here.
2. It writes the version into `src/fauxled/__init__.py` and
   `custom_components/fauxled/manifest.json`, and the heading into `CHANGELOG.md`. It commits that
   in the name of Sander Kooger, with the message `chore(release): X.Y.Z`, tags it `vX.Y.Z` and
   builds `fauxled.zip`. None of it is pushed yet.
3. All of CI runs once more, on that commit.
4. It pushes the commit to `main` together with the tag, and publishes the release with the zip. If
   somebody pushed to `main` in the meantime, it leaves everything to the run for that push.

If a check fails, nothing is pushed, tagged or released. If only the last step fails, start the
failed job again on GitHub. After a release, `main` has a commit that you do not have, so use
`git pull --rebase` before you push again.

Every `feat` and `fix` that reaches `main` is released like this, about as soon as CI has run twice.
So [try it on real lights](#try-it-on-your-lights) before the merge, and not after it.

**A dry run** says which version would come next, because of which commits, and what would change in
the files. It changes nothing:

```sh
uv run python tools/prepare_release.py   # for your checkout
gh workflow run release.yml              # for main; or on GitHub: Actions → Release → Run workflow
```

[ADR 0009](docs/adr/0009-releases-from-commit-messages.md) has the reasons, and says how to get to
1.0.0.
