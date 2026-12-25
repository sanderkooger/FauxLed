# ADR 0009: releases from commit messages

Date: 25 December 2026 · Status: accepted · Scope: versions, releases and commit messages

## Decision

1. **The commit messages decide on the version.** `feat` makes a minor version, `fix` a patch, and a
   breaking change a major one. Everything else waits for the next release.
   [CONTRIBUTING.md](../../CONTRIBUTING.md#commit-messages) has the rules for people, and
   [AGENTS.md](../../AGENTS.md#commit-messages-and-releases) has the same ones, word for word, for
   bots.
2. **As long as the version begins with 0, a breaking change makes a minor version.** So `feat`
   leads from 0.0.1 to 0.1.0, and nothing leads to 1.0.0 by accident.
3. **A push to `main` that asks for a release gets one, without anybody's help.** All of CI passes
   twice before anything is published: on that push, and then on the commit that is released.
4. **People write the changelog.** The release gives their text a version and a date. Without a text
   there is no release.
5. **Two small tools of our own do the work.** `tools/check_commits.py` checks messages, and
   `tools/prepare_release.py` works out the version. Both read a message with the same code.
6. **A wrong message is refused on the pull request**, by rules as strict as those of commitlint. A
   hook refuses it before the commit already, for those who ran `uvx pre-commit install`.

This settles B6 and D9 of the [requirements](../requirements.md).

## Why tools of our own

We tried the usual ones on 25 December 2026, on copies of this repository with its 18 commits:

| | [python-semantic-release](https://python-semantic-release.readthedocs.io/) 10.7.0 | [commitizen](https://commitizen-tools.github.io/commitizen/) 4.21.1 | Our own |
|---|---|---|---|
| Next version | 0.1.0 if it is told to stay below 1.0.0, otherwise 1.0.0 | 0.1.0 | 0.1.0 |
| Writes it into both files | yes | yes | yes |
| `CHANGELOG.md` | puts the subjects of the commits above what people wrote, or replaces all of it, or leaves the file alone | adds the subjects of the commits and deletes what is under "Unreleased", or leaves the file alone | gives what people wrote a version and a date |
| A badly named commit | passes over it, and does not say so | lets a capital, a full stop, a first line of any length and a type `bump` pass | refuses it, and warns if it is on `main` |
| Installs | 29 packages | 16 packages | nothing |

python-semantic-release can run a script of ours before it commits, and with that it would have
worked. But the script would do the part that matters here, which is the changelog. What would be
left for the 29 packages is a few dozen lines: reading a first line, adding one to a number, and
four commands of git and gh. The check of the messages would still be missing, and it would have its
own idea of what a message means.

[commitlint](https://commitlint.js.org/) has the right rules, but it needs Node. So we took over its
rules with their names, and compared the two on 5,988 messages: the 18 of this repository, and
others that a script put together at random from right and wrong parts.

| | Messages |
|---|---|
| Both refuse | 5,475 |
| Both accept | 251 |
| Only ours refuses: extra spaces, an empty or a second scope, an ellipsis, a full stop before ` (#12)`, or text in the second line, which commitlint only warns about | 258 |
| Only commitlint refuses: more than 100 characters because GitHub added the number of the pull request | 4 |

commitlint also warns if no empty line comes before a footer such as `BREAKING CHANGE`. Ours does
not, because it counts such a line wherever it stands. Of the 16 earlier commits that are not
merges, 9 break a rule: 8 have lines of more than 100 characters, and one begins with a capital
after the colon.

## Why the checks come before the push

If a workflow pushes something with `GITHUB_TOKEN`, GitHub
[starts no other workflow](https://docs.github.com/en/actions/concepts/security/github_token#when-github_token-triggers-workflow-runs)
for it. So CI would never see the commit of a release. A personal token would change that, but
somebody would have to make it, renew it and keep it safe, and the release would be out before its
checks were done. So one workflow does it all:

1. **`prepare`** makes the commit and the tag in its own clone, and hands them on as a file that
   `git bundle` makes.
2. **`checks`** is all of CI, on the commit from that file. Only the check of HACS looks at `main`
   instead, because it asks GitHub for the repository.
3. **`publish`** pushes the commit from that file. So what is released has the same hash as what was
   checked. The commit and the tag arrive together or not at all, and only then does the release
   appear.

Only `publish` may write, and all that it runs is git, gh and two of GitHub's own actions. The code
of FauxLed and its packages run in jobs that may only read.

| Alternative | Why not |
|---|---|
| A pull request for each release, as release-please opens it | a button that somebody has to press, and with `GITHUB_TOKEN` its checks wait until somebody approves them |
| A branch for the commit until it is checked | the first job would have to be allowed to write, and somebody would have to tidy up |
| Making the commit again in each job | another hash, so not what was checked |
| Checking in the job that pushes | all packages of the tests would run next to a token that may write |

## When it starts

`release.yml` starts when CI is done with `main`. It goes on only if CI passed, if CI ran because of
a push, and if that commit is still the newest. It asks for a push because a pull request from a
branch called `main` looks the same otherwise. After several pushes in a row, the last one releases
them all, also if somebody pushes while a release is being checked.

## What counts

- **Merge commits do not.** Their text comes from git or GitHub. The commits that they bring in do
  count.
- **The title of a pull request does.** GitHub makes it the message if it squashes several commits.
- **A commit on `main` without a known type does not, and the workflow warns about it.** Its message
  can no longer be changed, so it would help nobody to stop the release. An empty commit with the
  right message makes up for it.
- **`perf` and `revert` do not**, like every type that is not about what users notice. If users do
  notice it, it is a `fix`.

## Below 1.0.0

The changelog has said since the first release that a minor version may break something as long as
the version begins with 0. [Semantic Versioning](https://semver.org/#spec-item-4) allows that. The
alternative was to raise only the last number for a `feat` as well. Then the version would no longer
say whether something is new or mended.

1.0.0 is a promise, and one exclamation mark should not be enough to make it. Whoever decides on it
takes the condition `and major > 0` out of `next_version` in `tools/prepare_release.py`, in a commit
such as `feat!: the first stable version`. That commit then leads to 1.0.0. The tests name the
sentences in the documents that are no longer true.

## Consequences

- **A `feat` or a `fix` on `main` is a release.** After the merge it is too late to try it on real
  lights before users get it (B8, T2). So that has to happen before the merge, and the form for pull
  requests asks for it.
- **After a release, `main` has one more commit.** Whoever works on it needs `git pull --rebase`
  before the next push.
- **A release comes after CI has run twice.** Once has taken 11 to 22 minutes so far.
- **Pushing a tag no longer does anything.**
- **The commit of a release has no check mark on GitHub.** Its checks ran before it was there. They
  are in the run of `release.yml`.
- **The release on GitHub has the text of the changelog.** GitHub keeps every line break of it, and
  HACS shows it in Home Assistant, where relative links lead nowhere. So the tool joins the lines
  and completes the links.

## Left open

- **None of this has run on GitHub yet.** The tests run the commands of the workflows against a
  repository on disk, with stand-ins for uv and gh. A rehearsal did so with the real uv, and all of
  CI's commands passed on the commit that came out of it. But only the first push shows whether the
  trigger, the permissions of the token and the files between the jobs work as GitHub describes
  them.
- **Protecting `main` (B9).** It is not protected today. Once it is, GitHub refuses the push of a
  release. It allows exceptions for somebody
  [only in organisations](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).
  Rulesets, its other way of protecting a branch, know exceptions for apps. Whether that includes
  the one behind `GITHUB_TOKEN` is undetermined. If not, a release needs a secret, and that is for
  the maintainer to decide.
- **Something new that is taken back before its release.** Its `feat` still counts, so the workflow
  asks for an entry in the changelog. That can only happen if a release did not go through.
