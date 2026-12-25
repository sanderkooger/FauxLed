"""Work out the next version from the commit messages, and write it into the files that carry it.

    uv run python tools/prepare_release.py           # a dry run, which changes nothing
    uv run python tools/prepare_release.py --write   # what the release workflow does

CONTRIBUTING.md says which messages lead to which version, and docs/adr/0009 why it is done like
this. The tool does not commit, tag or publish anything: .github/workflows/release.yml does.
"""

import argparse
import os
import re
import sys
from collections.abc import Iterable
from datetime import UTC, date, datetime
from difflib import unified_diff
from pathlib import Path

from check_commits import Bump, Commit, GitError, bump, commits, complaints, git, say

ROOT = Path(__file__).parents[1]
CHANGELOG = "CHANGELOG.md"
REPOSITORY = "https://github.com/sanderkooger/FauxLed"

# The files that carry the version, and what stands before it.
VERSIONS = {
    "src/fauxled/__init__.py": '__version__ = "',
    "custom_components/fauxled/manifest.json": '"version": "',
}

UNRELEASED = "\n## Unreleased\n"  # people write below this heading what changes for users

EFFECTS = {
    None: "does not count",
    Bump.NONE: "no release",
    Bump.PATCH: "patch",
    Bump.MINOR: "minor",
    Bump.MAJOR: "breaking",
}

FENCED = re.compile(r"(^ *```.*?^ *```$)", re.DOTALL | re.MULTILINE)
# A line break, unless a list item, a heading, a table, a quote or an empty line comes next.
WRAP = re.compile(r"(?<=\S)\n *(?![-*+] |\d+\. |#+ |[|>]|\s)")
RELATIVE = re.compile(r"\]\((?!https?://)")


class ReleaseError(Exception):
    """A reason not to release, in words for whoever has to mend it."""


def next_version(current: str, news: Iterable[Commit]) -> str | None:
    """Return the version after these commits, or None if none of them asks for a release."""
    change = max((bump(commit.message) or Bump.NONE for commit in news), default=Bump.NONE)
    major, minor, patch = map(int, current.split("."))
    if change is Bump.NONE:
        return None
    if change is Bump.PATCH:
        return f"{major}.{minor}.{patch + 1}"
    # No commit makes 1.0.0 by accident. The one that shall make it removes this condition.
    if change is Bump.MAJOR and major > 0:
        return f"{major + 1}.0.0"
    return f"{major}.{minor + 1}.0"


def version_in(text: str, before: str) -> str:
    """Return the version that a file carries."""
    found: list[str] = re.findall(rf'{re.escape(before)}(\d+\.\d+\.\d+)"', text)
    if len(found) != 1:
        raise ReleaseError(f"a file has {len(found)} versions after `{before}`, and not one")
    return found[0]


def stamped(text: str, before: str, version: str) -> str:
    """Return the text of a file with another version."""
    return text.replace(f'{before}{version_in(text, before)}"', f'{before}{version}"')


def released(changelog: str, version: str, day: date) -> str:
    """Return the changelog with a number and a date for what is unreleased."""
    before, heading, after = changelog.partition(UNRELEASED)
    if not heading:
        raise ReleaseError(f"{CHANGELOG} has no heading `{UNRELEASED.strip()}`")
    news, _, _ = after.partition("\n## ")
    if not re.search(r"^[^#\s]", news, re.MULTILINE):
        raise ReleaseError(
            f"{CHANGELOG} has nothing under `{UNRELEASED.strip()}`, and nobody else can say what "
            f"users will notice of {version}. Write it there: the next push to main releases it"
        )
    return f"{before}{heading}\n## {version} — {day.day} {day:%B %Y}\n{after}"


def notes(changelog: str, version: str) -> str:
    """Return what the changelog says about a version, in the form that a release needs.

    GitHub shows every line break of it, and HACS shows it in Home Assistant, where a relative link
    leads nowhere.
    """
    _, _, after = changelog.partition(f"\n## {version} — ")
    _, _, section = after.partition("\n")
    parts = FENCED.split(section.partition("\n## ")[0].strip())
    parts[::2] = [WRAP.sub(" ", part) for part in parts[::2]]
    return RELATIVE.sub(f"]({REPOSITORY}/blob/v{version}/", "".join(parts)) + "\n"


def last_version() -> str:
    """Return the version of the last release, on which the files and the tag have to agree."""
    versions = {
        version_in((ROOT / name).read_text(encoding="utf-8"), before)
        for name, before in VERSIONS.items()
    }
    try:
        tag = git("describe", "--tags", "--abbrev=0", "--match=v*").strip()
    except GitError as err:
        raise ReleaseError(f"no release found, so try `git fetch --tags`: {err}") from err
    if {tag} != {f"v{version}" for version in versions}:
        raise ReleaseError(
            f"the files say {' and '.join(sorted(versions))}, but the last release is {tag}. Only "
            "the release workflow changes the version"
        )
    return versions.pop()


def prepare(*, write: bool) -> None:
    """Say what the commits since the last release lead to, and write it if it is wanted."""
    current = last_version()
    news = commits(f"v{current}..HEAD")
    version = next_version(current, news)

    outcome = f"{current} → {version}" if version else f"{current} stays: nothing to release"
    effects = [f"- {EFFECTS[bump(commit.message)]}: {commit}" for commit in news]
    print("\n".join([outcome, "", *effects]), flush=True)
    for commit in news:
        uncounted = "; it does not count" if bump(commit.message) is None else ""
        for complaint in complaints(Commit(commit.number, commit.header)):
            say("warning", complaint + uncounted)
    if not version:
        return

    old = {name: (ROOT / name).read_text(encoding="utf-8") for name in (*VERSIONS, CHANGELOG)}
    new = {name: stamped(old[name], before, version) for name, before in VERSIONS.items()}
    new[CHANGELOG] = released(old[CHANGELOG], version, datetime.now(UTC).date())
    if not write:
        print("\n```diff")
        for name, text in new.items():
            lines = (old[name].splitlines(keepends=True), text.splitlines(keepends=True))
            sys.stdout.writelines(unified_diff(*lines, f"a/{name}", f"b/{name}", n=1))
        print("```\n\nThis was a dry run: nothing has changed.")
        return
    new["dist/notes.md"] = notes(new[CHANGELOG], version)
    (ROOT / "dist").mkdir(exist_ok=True)
    for name, text in new.items():
        (ROOT / name).write_text(text, encoding="utf-8")
    if output := os.environ.get("GITHUB_OUTPUT"):  # for the next steps of the workflow
        with Path(output).open("a", encoding="utf-8") as outputs:
            outputs.write(f"tag=v{version}\n")


def main(argv: list[str] | None = None) -> int:
    """Prepare a release for the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument(
        "--write", action="store_true", help="change the files, and write dist/notes.md"
    )
    args = parser.parse_args(argv)
    try:
        prepare(write=args.write)
    except (GitError, ReleaseError) as err:
        say("error", str(err))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
