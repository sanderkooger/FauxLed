"""Commit messages: which are refused, what is said about them, and what they do to the version."""

from pathlib import Path

import check_commits
import pytest
from check_commits import LIMIT, RULES, TYPES, Bump, broken, bump, main
from git_repository import Repository
from hypothesis import given
from hypothesis import strategies as st

NONE, PATCH, MINOR, MAJOR = Bump

RIGHT = [
    ("feat: a service for playlists", MINOR),
    ("feat(cli): previews of 60 seconds", MINOR),
    ("fix: the last frame of Sunrise", PATCH),
    ("fix(PS Fire 1D): `Fire` is as high as the strip", PATCH),
    ("docs: 3 more examples in the guide", NONE),
    ("chore(release): 1.2.3", NONE),
    ("feat!: playlists have to name every effect", MAJOR),
    ("fix(runtime)!: a strip that is off keeps no time", MAJOR),
    ("refactor: one loader\n\nWhy.\n\nBREAKING CHANGE: `load()` is gone.", MAJOR),
    ("build: drop Python 3.13\n\nCloses #12\nBREAKING-CHANGE: 3.14 is needed.", MAJOR),
    ("docs: what `BREAKING CHANGE: ` does", NONE),
    ("docs: how to break things\n\nWrite BREAKING CHANGE: and what breaks.", NONE),
    ("docs: how to break things\n\nbreaking change: no, in capitals.", NONE),
]

WRONG = [
    ("Add playlists", "type-empty"),
    ("feat playlists", "type-empty"),
    ("feat:playlists", "type-empty"),
    ("feat : playlists", "type-empty"),
    ("feat (cli): playlists", "type-empty"),
    ("feat(): playlists", "type-empty"),
    ("feat!(cli): playlists", "type-empty"),
    ("feat(cli)(guide): playlists", "type-empty"),
    (": playlists", "type-empty"),
    ("", "type-empty"),
    ('Revert "feat: playlists"', "type-empty"),
    ("fixup! feat: playlists", "type-empty"),
    ("feature: playlists", "type-enum"),
    ("merge: playlists into main", "type-enum"),
    ("Feat: playlists", "type-case"),
    ("FIX(cli): playlists", "type-case"),
    ("feat:", "subject-empty"),
    ("feat(cli)!:", "subject-empty"),
    ("feat: (#12)", "subject-empty"),
    ("feat: Playlists", "subject-case"),
    ("fix: Émile's strip", "subject-case"),
    ("feat: playlists.", "subject-full-stop"),
    ("feat: playlists. (#12)", "subject-full-stop"),
    ("feat:  playlists", "header-trim"),
    ("feat: playlists ", "header-trim"),
    ("feat: playlists\nThey show effects one after another.", "body-leading-blank"),
    ("feat: " + "x" * (LIMIT - 5), "header-max-length"),
    ("feat: " + "x" * (LIMIT - 14) + " (#12) again", "header-max-length"),
    ("feat: playlists\n\n" + "x" * (LIMIT + 1), "body-max-line-length"),
    ("feat: playlists\n\nCloses #12\n\n" + "x " * LIMIT, "body-max-line-length"),
    ("feat: x\n\nCo-Authored-By: Claude <noreply@anthropic.com>", "co-author-person"),
    ("feat: x\n\nCo-authored-by: Copilot <1+Copilot@users.noreply.github.com>", "co-author-person"),
    ("feat: x\n\nco-authored-by: a[bot] <2+a[bot]@users.noreply.github.com>", "co-author-person"),
]


@pytest.mark.parametrize(("message", "expected"), RIGHT)
def test_a_right_message_says_what_it_does_to_the_version(message: str, expected: Bump) -> None:
    assert broken(message) == []
    assert bump(message) is expected


@pytest.mark.parametrize(("message", "rule"), WRONG)
def test_a_wrong_message_breaks_the_rule_that_it_is_an_example_of(message: str, rule: str) -> None:
    assert broken(message) == [rule]


def test_every_rule_and_every_type_has_an_example() -> None:
    assert {rule for _, rule in WRONG} == set(RULES)
    assert {TYPES[name] for name in ("feat", "fix")} == {MINOR, PATCH}
    assert {bump(f"{name}: x") for name in TYPES.keys() - {"feat", "fix"}} == {NONE}
    assert all(bump(f"{name}!: x") is MAJOR for name in TYPES)


def test_several_rules_can_be_broken_at_once() -> None:
    assert broken("Feature: Playlists.\nAnd more") == [
        "type-enum",
        "subject-case",
        "subject-full-stop",
        "body-leading-blank",
    ]
    assert broken("fix:  Sunrise") == ["subject-case", "header-trim"]


@pytest.mark.parametrize(
    "message",
    [
        "feat: " + "x" * (LIMIT - 6),
        "feat: " + "x" * (LIMIT - 6) + " (#1234)",  # GitHub adds the number when it squashes
        "feat: x\n\n" + "x" * LIMIT,
        "feat: x\n\nSee https://example.org/" + "x" * LIMIT,  # a link cannot be broken
        "feat: x\n\nCo-authored-by: Claude Dupont <claude.dupont@example.org>",  # a person
        "feat: x\r\n\r\nWritten in a browser.\r\n",
    ],
)
def test_what_is_just_allowed(message: str) -> None:
    assert broken(message) == []


@pytest.mark.parametrize("message", [message for message, _ in WRONG])
def test_a_message_counts_for_the_version_if_its_beginning_can_be_read(message: str) -> None:
    unreadable = {"type-empty", "type-enum", "type-case", "subject-empty"}

    assert (bump(message) is None) == bool(unreadable & {*broken(message)})


@given(
    st.lists(
        st.sampled_from(
            [
                *("feat", "docs", "Feat", "wip", "(a)", "()", "!", ":", ": ", " ", "x", "X", "."),
                *(" (#12)", "\n", "\n\n", "BREAKING CHANGE: ", "\0", "\u2028"),
            ]
        ),
        max_size=6,
    ).map("".join)
)
def test_the_check_and_the_version_never_disagree(message: str) -> None:
    unreadable = {"type-empty", "type-enum", "type-case", "subject-empty"}

    assert (bump(message) is None) == bool(unreadable & {*broken(message)})


# --- the command ----------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repository:
    """Give the tool a repository with a branch that has something new."""
    here = Repository(tmp_path / "here")
    here.commit("chore: the first one")
    here.git("update-ref", "refs/remotes/origin/main", "HEAD")
    monkeypatch.setattr(check_commits, "ROOT", here.path)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("GIT_DIR", raising=False)
    return here


def test_the_commits_of_a_branch_are_checked(
    repository: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    repository.commit("feat: a service for playlists")
    bad = repository.commit("Add playlists\n\nThey show effects one after another.")
    worse = repository.commit("fix: Playlists.")

    assert main([]) == 1

    out, err = capsys.readouterr()
    assert out == ""
    assert err.splitlines()[:3] == [
        f'error: {worse} "fix: Playlists." breaks subject-case: {RULES["subject-case"]}',
        f'error: {worse} "fix: Playlists." breaks subject-full-stop: {RULES["subject-full-stop"]}',
        f'error: {bad} "Add playlists" breaks type-empty: {RULES["type-empty"]}',
    ]
    assert "CONTRIBUTING.md" in err
    assert "git rebase" in err


def test_a_branch_with_right_messages_passes(
    repository: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    repository.commit("feat: a service for playlists")
    repository.commit("fix: the last frame of Sunrise")

    assert main([]) == 0

    out, err = capsys.readouterr()
    assert "2" in out
    assert err == ""


def test_only_the_named_commits_count_and_merges_never_do(repository: Repository) -> None:
    repository.commit("Work in progress")
    repository.git("switch", "--quiet", "--create", "branch")
    repository.commit("feat: playlists")
    repository.git("switch", "--quiet", "main")
    repository.commit("fix: the last frame of Sunrise")
    repository.git("merge", "--quiet", "branch", "--message", "Merge branch 'branch'")

    assert main([]) == 1
    assert main(["HEAD~2..HEAD"]) == 0
    # A pull request: GitHub has merged the branch, which is the second parent, into main.
    assert main(["HEAD^1..HEAD^2"]) == 0


def test_the_title_of_a_pull_request_is_a_message_too(
    repository: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    repository.commit("feat: a service for playlists")

    assert main(["--message", "feat: a service for playlists", "HEAD~1..HEAD"]) == 0
    assert main(["--message", "Playlists", "HEAD~1..HEAD"]) == 1
    assert '"Playlists" breaks type-empty' in capsys.readouterr().err


def test_a_message_alone_is_checked_without_the_commits(repository: Repository) -> None:
    repository.commit("Work in progress")

    assert main(["--message", "feat: a service for playlists"]) == 0
    assert main(["--message", "Playlists"]) == 1


def test_on_github_the_errors_are_shown_with_the_pull_request(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")

    main(["--message", "Playlists"])

    assert capsys.readouterr().err.startswith('::error::"Playlists" breaks type-empty: ')


def test_a_range_that_git_does_not_know_is_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["nowhere..HEAD"]) == 1

    assert "nowhere..HEAD" in capsys.readouterr().err


# --- the hook -------------------------------------------------------------------------------------

EDITED = f"""\
feat: a service for playlists

They show effects one after another.

# Please enter the commit message for your changes. Lines starting with '#' will be ignored.
# Changes to be committed: {"a" * LIMIT}
# ------------------------ >8 ------------------------
# Do not modify or remove the line above.
diff --git a/a b/a
+{"x" * (LIMIT + 1)}
"""


def test_the_hook_reads_what_git_will_keep_of_the_file(repository: Repository) -> None:
    message = repository.path / "COMMIT_EDITMSG"

    message.write_text(EDITED, encoding="utf-8")
    assert main(["--file", str(message)]) == 0
    message.write_text(f"\n\n{EDITED}", encoding="utf-8")
    assert main(["--file", str(message)]) == 0
    message.write_text(EDITED.replace("feat: a", "A"), encoding="utf-8")
    assert main(["--file", str(message)]) == 1


def test_the_hook_says_how_to_go_on_and_not_to_amend_the_commit_before(
    repository: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    message = repository.path / "COMMIT_EDITMSG"
    message.write_text("Add playlists\n", encoding="utf-8")

    assert main(["--file", str(message)]) == 1

    err = capsys.readouterr().err
    assert err.startswith('error: "Add playlists" breaks type-empty')
    assert f"git commit --edit --file {message}" in err
    assert "--amend" not in err


def test_the_hook_lets_a_merge_pass(repository: Repository) -> None:
    repository.git("switch", "--quiet", "--create", "branch")
    repository.commit("feat: playlists")
    repository.git("switch", "--quiet", "main")
    message = repository.path / "MERGE_MSG"
    message.write_text("Merge branch 'branch'\n", encoding="utf-8")
    assert main(["--file", str(message)]) == 1

    repository.git("merge", "--quiet", "--no-ff", "--no-commit", "branch")

    assert main(["--file", str(message)]) == 0
