"""Check commit messages, because the version of the next release follows from them.

    uv run python tools/check_commits.py                      # what your branch adds to origin/main
    uv run python tools/check_commits.py HEAD~3..HEAD         # other commits
    uv run python tools/check_commits.py --message "fix: …"   # a message that is not committed yet

CONTRIBUTING.md has the rules. They are those that commitlint has by default, under the same names,
and one of our own about co-authors. Merge commits are exempt.
"""

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from enum import IntEnum
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).parents[1]


class Bump(IntEnum):
    """Which number of the version a change raises."""

    NONE = 0
    PATCH = 1
    MINOR = 2
    MAJOR = 3


# What users notice makes a release. Everything else waits for the next one.
TYPES = {
    "feat": Bump.MINOR,
    "fix": Bump.PATCH,
    "build": Bump.NONE,
    "chore": Bump.NONE,
    "ci": Bump.NONE,
    "docs": Bump.NONE,
    "perf": Bump.NONE,
    "refactor": Bump.NONE,
    "revert": Bump.NONE,
    "style": Bump.NONE,
    "test": Bump.NONE,
}

LIMIT = 100  # characters in a line

# The rules, and what to do if a message breaks one.
RULES = {
    "type-empty": "begin with `type: ` or `type(scope): `, as in `fix: the last frame of Sunrise`",
    "type-enum": f"use one of these types: {', '.join(TYPES)}",
    "type-case": "write the type in small letters",
    "subject-empty": "say after the colon what changes",
    "subject-case": "begin with a small letter after the colon, or put a name between `backticks`",
    "subject-full-stop": "leave out the full stop at the end",
    "header-trim": "leave out the extra space after the colon or at the end",
    "header-max-length": f"keep the first line within {LIMIT} characters",
    "body-leading-blank": "leave the second line empty",
    "body-max-line-length": f"keep every line within {LIMIT} characters, unless it has a link",
    "co-author-person": "leave out the Co-Authored-By line of a tool, which is no author",
}

HEADER = re.compile(r"(?P<type>[^\s:()!]+)(\([^()]+\))?(?P<breaking>!)?:( (?P<subject>.*))?")
BREAKING = re.compile(r"BREAKING[ -]CHANGE: ")
SQUASHED = re.compile(r" \(#\d+\)$")  # GitHub adds the number of the pull request
TOOL = re.compile(
    r"co-authored-by:.*(@anthropic\.com|@openai\.com|@cursor\.com|@aider\.chat|copilot@|\[bot\]@)",
    re.IGNORECASE,
)
SCISSORS = " ------------------------ >8 ------------------------\n"  # git drops what is below

AGAIN = "Nothing was committed. To go on with this message: git commit --edit --file {}"
REWORD = """\
`git commit --amend` changes the last message, and `git rebase -i origin/main` those before it.
The title of a pull request counts too: it is the message if GitHub squashes the commits."""


class GitError(Exception):
    """Git refuses a command."""


class Commit(NamedTuple):
    """A commit, or a message that may become one and has no number yet."""

    number: str
    message: str

    @property
    def header(self) -> str:
        """Return the first line."""
        return (self.message.splitlines() or [""])[0]

    def __str__(self) -> str:
        """Return what errors and lists call it."""
        return f'{self.number} "{self.header}"'.lstrip()


def _read(message: str) -> tuple[str, re.Match[str] | None, list[str]]:
    """Return the first line of a message, its parts if they can be read, and the other lines."""
    header, *body = message.splitlines() or [""]
    header = SQUASHED.sub("", header)
    return header, HEADER.fullmatch(header), body


def broken(message: str) -> list[str]:
    """Return the names of the rules that a message breaks."""
    header, match, body = _read(message)
    kind, subject = (match["type"], match["subject"] or "") if match else ("", "")
    known = kind.lower() in TYPES
    verdicts = {
        "type-empty": match is None,
        "type-enum": match is not None and not known,
        "type-case": known and kind not in TYPES,
        "subject-empty": match is not None and not subject.strip(),
        "subject-case": subject.strip()[:1].isupper(),
        "subject-full-stop": subject.rstrip().endswith("."),
        "header-trim": bool(subject.strip()) and subject != subject.strip(),
        "header-max-length": len(header) > LIMIT,
        "body-leading-blank": bool(body and body[0].strip()),
        "body-max-line-length": any(len(line) > LIMIT and "://" not in line for line in body),
        "co-author-person": any(TOOL.match(line) for line in body),
    }
    return [rule for rule in RULES if verdicts[rule]]


def bump(message: str) -> Bump | None:
    """Return what a message does to the version, or None if its first line cannot be read."""
    _, match, body = _read(message)
    if match is None or match["type"] not in TYPES or not (match["subject"] or "").strip():
        return None
    if match["breaking"] or any(BREAKING.match(line) for line in body):
        return Bump.MAJOR
    return TYPES[match["type"]]


def complaints(commit: Commit) -> Iterator[str]:
    """Say for each rule that a commit breaks how to mend that."""
    for rule in broken(commit.message):
        yield f"{commit} breaks {rule}: {RULES[rule]}"


def say(kind: str, text: str) -> None:
    """Print an error or a warning, which GitHub shows with the pull request or the run."""
    mark = f"::{kind}::" if os.environ.get("GITHUB_ACTIONS") else f"{kind}: "
    print(f"{mark}{text}", file=sys.stderr)


def git(*command: str, stdin: str = "") -> str:
    """Return what a git command prints."""
    done = subprocess.run(
        ["git", *command],
        cwd=ROOT,
        input=stdin,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if done.returncode:
        raise GitError(done.stderr.strip() or f"git {command[0]} ended with {done.returncode}")
    return done.stdout


def commits(which: str) -> list[Commit]:
    """Return the commits that `git log` shows for a range, the newest first, without merges."""
    return parsed(git("log", "--no-merges", "-z", "--format=%h%n%B", which, "--"))


def parsed(log: str) -> list[Commit]:
    """Return the commits in the output of `git log -z --format=%h%n%B`."""
    entries = (entry.partition("\n") for entry in log.split("\0") if entry)
    return [Commit(number, message) for number, _, message in entries]


def edited(text: str) -> str:
    """Return what git keeps of the file that it gave to an editor."""
    return git("stripspace", "--strip-comments", stdin=text.partition(SCISSORS)[0])


def merging() -> bool:
    """Return whether the next commit is a merge."""
    try:
        return bool(git("rev-parse", "--quiet", "--verify", "MERGE_HEAD"))
    except GitError:
        return False


def main(argv: list[str] | None = None) -> int:
    """Check messages for the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("commits", nargs="?", help="as in git log; usually origin/main..HEAD")
    parser.add_argument("--message", help="check this one, such as the title of a pull request")
    parser.add_argument("--file", type=Path, help="check the one that git gives to the hook")
    args = parser.parse_args(argv)

    try:
        found = []
        if args.file and not merging():
            found.append(Commit("", edited(args.file.read_text(encoding="utf-8"))))
        if args.message is not None:
            found.append(Commit("", args.message))
        if args.commits or (args.message is None and not args.file):
            found += commits(args.commits or "origin/main..HEAD")
    except GitError as err:
        say("error", str(err))
        return 1

    wrong = [complaint for commit in found for complaint in complaints(commit)]
    for complaint in wrong:
        say("error", complaint)
    if not wrong:
        print(f"No rule is broken in {len(found)} messages.")
        return 0
    print('CONTRIBUTING.md has the rules, under "Commit messages".', file=sys.stderr)
    # The hook runs before the commit, so --amend would change the one before it.
    print(REWORD if not args.file else AGAIN.format(args.file), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
