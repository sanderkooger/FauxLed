"""The next version follows from the commit messages, and only three files change for it.

The release itself runs these tests too, on the commit that has the new version. So nothing here may
depend on the version of FauxLed, or on what CHANGELOG.md says at the moment.
"""

import json
import re
from datetime import date
from pathlib import Path

import check_commits
import prepare_release
import pytest
from check_commits import parsed
from git_repository import Repository
from hypothesis import given
from hypothesis import strategies as st
from prepare_release import VERSIONS, ReleaseError, main, next_version, notes, released, stamped

ROOT = Path(__file__).parents[1]
DAY = date(2027, 1, 5)


def log(*messages: str) -> str:
    """Return what `git log -z --format=%h%n%B` prints for these messages."""
    return "".join(f"{number:07x}\n{message}\n\0" for number, message in enumerate(messages))


# --- the next version -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("current", "messages", "expected"),
    [
        ("1.2.3", ["fix: x"], "1.2.4"),
        ("1.2.3", ["feat: x"], "1.3.0"),
        ("1.2.3", ["feat!: x"], "2.0.0"),
        ("1.2.3", ["chore: x\n\nWhy.\n\nBREAKING CHANGE: y"], "2.0.0"),
        ("1.2.9", ["fix: x", "fix: y"], "1.2.10"),  # once for a release, not for a commit
        ("1.2.3", ["docs: a", "fix: b", "feat(cli): c", "fix: d", "chore: e"], "1.3.0"),
        # As long as the version begins with 0, a breaking change raises the second number.
        ("0.0.1", ["fix: x"], "0.0.2"),
        ("0.0.1", ["feat: x"], "0.1.0"),
        ("0.1.2", ["feat!: x"], "0.2.0"),
        ("0.9.9", ["fix: x\n\nBREAKING CHANGE: y", "feat: z"], "0.10.0"),
        # Nothing to release.
        ("1.2.3", [], None),
        ("1.2.3", ["docs: a", "chore: b", "ci: c", "test: d", "refactor: e", "perf: f"], None),
        ("1.2.3", ["Add playlists", "feat:x", "Merge branch 'x'", "Fix: x", "feature: x"], None),
    ],
)
def test_the_next_version(current: str, messages: list[str], expected: str | None) -> None:
    assert next_version(current, parsed(log(*messages))) == expected


@given(
    st.tuples(*[st.integers(0, 30)] * 3),
    st.lists(st.sampled_from(["fix: x", "feat: x", "fix!: x", "docs: x", "x"])),
)
def test_a_release_is_always_newer_and_the_order_does_not_matter(
    current: tuple[int, int, int], messages: list[str]
) -> None:
    version = next_version(".".join(map(str, current)), parsed(log(*messages)))

    assert (version is None) == ({*messages} <= {"docs: x", "x"})
    assert version is None or tuple(map(int, version.split("."))) > current
    assert version == next_version(".".join(map(str, current)), parsed(log(*reversed(messages))))


# --- the files ------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", VERSIONS)
def test_only_the_version_of_a_file_changes(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")

    changed = stamped(text, VERSIONS[name], "98.7.6")

    pairs = zip(text.splitlines(), changed.splitlines(), strict=True)
    ((before, after),) = [(old, new) for old, new in pairs if old != new]
    assert re.sub(r"\d+\.\d+\.\d+", "98.7.6", before) == after


def test_the_manifest_stays_what_it_is() -> None:
    (name,) = [name for name in VERSIONS if name.endswith(".json")]
    text = (ROOT / name).read_text(encoding="utf-8")

    changed = json.loads(stamped(text, VERSIONS[name], "98.7.6"))

    assert [*changed.items()] == [*(json.loads(text) | {"version": "98.7.6"}).items()]


@pytest.mark.parametrize("text", ["", '"version": "1.2"', '"version": "1.2.3"\n' * 2])
def test_a_file_without_exactly_one_version_is_refused(text: str) -> None:
    with pytest.raises(ReleaseError, match="version"):
        stamped(text, '"version": "', "1.2.4")


# --- the changelog --------------------------------------------------------------------------------

CHANGELOG = """\
# Changelog

What changes, and how "## Unreleased" gets its number.

## Unreleased

### Added

- **Playlists**, which show effects one after another, each for a while.
  [How to](docs/guide.md#playlists)
- Previews.

## 0.1.0 — 1 December 2026

The first release.
"""


def test_the_release_gets_what_was_unreleased() -> None:
    assert released(CHANGELOG, "0.2.0", DAY) == CHANGELOG.replace(
        "\n## Unreleased\n", "\n## Unreleased\n\n## 0.2.0 — 5 January 2027\n"
    )


def test_a_second_release_goes_on_top() -> None:
    once = released(CHANGELOG, "0.2.0", DAY)
    more = once.replace("## Unreleased\n", "## Unreleased\n\n- Something else.\n", 1)

    twice = released(more, "0.2.1", date(2027, 1, 31))

    assert re.findall("^## .*", twice, re.MULTILINE) == [
        "## Unreleased",
        "## 0.2.1 — 31 January 2027",
        "## 0.2.0 — 5 January 2027",
        "## 0.1.0 — 1 December 2026",
    ]
    assert notes(twice, "0.2.1") == "- Something else.\n"


@pytest.mark.parametrize("nothing", ["", "\n\n### Added\n\n### Fixed\n"])
def test_nobody_wrote_what_changes(nothing: str) -> None:
    before, _, after = CHANGELOG.partition("\n### Added")
    _, heading, rest = after.partition("\n## 0.1.0")

    with pytest.raises(ReleaseError, match="nothing under"):
        released(f"{before}{nothing}{heading}{rest}", "0.2.0", DAY)


def test_a_changelog_without_the_heading_is_refused() -> None:
    with pytest.raises(ReleaseError, match="## Unreleased"):
        released(CHANGELOG.replace("\n## Unreleased", "\n## Next"), "0.2.0", DAY)


def test_the_text_of_the_release_is_that_of_the_changelog() -> None:
    changelog = released(CHANGELOG, "0.2.0", DAY)
    at = "https://github.com/sanderkooger/FauxLed/blob/v0.2.0"

    # GitHub shows each line break in it, and HACS shows it in Home Assistant, far from docs/.
    assert notes(changelog, "0.2.0") == (
        "### Added\n\n"
        "- **Playlists**, which show effects one after another, each for a while. "
        f"[How to]({at}/docs/guide.md#playlists)\n"
        "- Previews.\n"
    )
    assert notes(changelog, "0.1.0") == "The first release.\n"


WRAPPED = """\
A paragraph
goes on, with `code` and
**bold** words. [WLED](https://kno.wled.ge)

- An entry
  - with one in it that
    goes on
* and
+ others

1. First
2. Second, which
   goes on

| a | b |
|---|---|
| c | d |

```yaml
action: light.turn_on
target:
  entity_id: light.shelf
```
"""

UNWRAPPED = """\
A paragraph goes on, with `code` and **bold** words. [WLED](https://kno.wled.ge)

- An entry
  - with one in it that goes on
* and
+ others

1. First
2. Second, which goes on

| a | b |
|---|---|
| c | d |

```yaml
action: light.turn_on
target:
  entity_id: light.shelf
```
"""


def test_only_lines_that_go_on_are_joined() -> None:
    changelog = f"# Changelog\n\n## Unreleased\n\n{WRAPPED}"

    assert notes(released(changelog, "1.0.0", DAY), "1.0.0") == UNWRAPPED


# --- the command ----------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repository:
    """Give the tool a repository with a release, and nothing after it."""
    here = Repository(tmp_path / "here")
    for name, before in VERSIONS.items():
        file = here.path / name
        file.parent.mkdir(parents=True)
        file.write_text(f'// a file\n{before}0.1.0"\n', encoding="utf-8")
    (here.path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    (here.path / ".gitignore").write_text("dist/\n", encoding="utf-8")
    here.commit("feat: the first release")
    here.git("tag", "--annotate", "v0.1.0", "--message", "FauxLed 0.1.0")
    monkeypatch.setattr(check_commits, "ROOT", here.path)
    monkeypatch.setattr(prepare_release, "ROOT", here.path)
    for name in ("GITHUB_ACTIONS", "GITHUB_OUTPUT", "GIT_DIR"):
        monkeypatch.delenv(name, raising=False)
    return here


def test_a_dry_run_says_what_would_change_and_changes_nothing(
    project: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    project.commit("docs: how to hang the lights")
    project.commit("feat: a service for playlists")

    assert main([]) == 0

    out, err = capsys.readouterr()
    assert "0.1.0 → 0.2.0" in out
    assert '"feat: a service for playlists"' in out
    assert '"docs: how to hang the lights"' in out
    assert '-__version__ = "0.1.0"\n+__version__ = "0.2.0"\n' in out
    assert '-"version": "0.1.0"\n+"version": "0.2.0"\n' in out
    assert "+## 0.2.0 — " in out
    assert err == ""
    assert project.git("status", "--porcelain", "--ignored") == ""


def test_the_files_are_written_on_request(
    project: Repository, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    project.commit("fix: the last frame of Sunrise")

    assert main(["--write"]) == 0

    changed = project.git("status", "--porcelain").replace(" M ", "").replace("M ", "").split("\n")
    assert sorted(changed) == sorted([*VERSIONS, "CHANGELOG.md"])
    for name, before in VERSIONS.items():
        assert f'{before}0.1.1"' in (project.path / name).read_text(encoding="utf-8")
    changelog = (project.path / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(
        r"^## Unreleased\n\n## 0\.1\.1 — \d{1,2} \w+ \d{4}\n\n### Added$", changelog, re.M
    )
    text = (project.path / "dist" / "notes.md").read_text(encoding="utf-8")
    assert text == notes(changelog, "0.1.1")
    assert (tmp_path / "output").read_text(encoding="utf-8") == "tag=v0.1.1\n"


@pytest.mark.parametrize("message", ["docs: how to hang the lights", None])
def test_without_news_for_users_nothing_happens(
    message: str | None,
    project: Repository,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    if message:
        project.commit(message)

    assert main(["--write"]) == 0

    assert "0.1.0 stays" in capsys.readouterr().out
    assert project.git("status", "--porcelain", "--ignored") == ""
    assert not (tmp_path / "output").exists()


def test_once_it_is_tagged_a_release_is_not_made_again(
    project: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    project.commit("feat: a service for playlists")
    assert main(["--write"]) == 0
    project.commit("chore(release): 0.2.0")
    project.git("tag", "--annotate", "v0.2.0", "--message", "FauxLed 0.2.0")
    capsys.readouterr()

    assert main(["--write"]) == 0

    assert "0.2.0 stays" in capsys.readouterr().out
    assert project.git("status", "--porcelain") == ""


def test_other_tags_are_no_releases(
    project: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    project.commit("feat: a service for playlists")
    project.git("tag", "--annotate", "tried-on-lights", "--message", "It works")

    assert main([]) == 0

    assert "0.1.0 → 0.2.0" in capsys.readouterr().out


def test_a_commit_that_does_not_count_is_pointed_out(
    project: Repository, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    unnamed = project.commit("Add playlists")
    untidy = project.commit("fix: the last frame of Sunrise.\n\n" + "x" * 200)

    assert main([]) == 0

    out, err = capsys.readouterr()
    first, second = err.splitlines()
    assert first.startswith(f'warning: {untidy} "fix: the last frame of Sunrise." breaks subject-')
    assert second.startswith(f'warning: {unnamed} "Add playlists" breaks type-empty')
    assert "does not count" in second
    assert "does not count" not in first
    assert "0.1.0 → 0.1.1" in out  # the untidy one does

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert main([]) == 0
    assert capsys.readouterr().err.count("::warning::") == 2


def refusal(capsys: pytest.CaptureFixture[str], project: Repository) -> str:
    """Return why the tool refuses to write, which changes nothing."""
    before = project.git("status", "--porcelain", "--ignored")
    assert main(["--write"]) == 1
    assert project.git("status", "--porcelain", "--ignored") == before
    return capsys.readouterr().err


def test_nothing_is_released_without_a_word_about_it(
    project: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    changelog = project.path / "CHANGELOG.md"
    text = changelog.read_text(encoding="utf-8")
    changelog.write_text(re.sub("### Added.*?(?=## 0)", "", text, flags=re.DOTALL), "utf-8")
    project.commit("feat: a service for playlists")

    assert "nothing under" in refusal(capsys, project)


def test_only_a_release_changes_the_version(
    project: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    core, manifest = (project.path / name for name in VERSIONS)
    core.write_text(core.read_text(encoding="utf-8").replace("0.1.0", "0.3.0"), "utf-8")
    project.commit("feat: a service for playlists")
    assert "0.3.0" in refusal(capsys, project)  # the two differ

    manifest.write_text(manifest.read_text(encoding="utf-8").replace("0.1.0", "0.3.0"), "utf-8")
    project.commit("feat: another")
    said = refusal(capsys, project)  # they agree, but there is no such release
    assert "0.3.0" in said
    assert "v0.1.0" in said


def test_a_checkout_without_tags_is_an_error(
    project: Repository, capsys: pytest.CaptureFixture[str]
) -> None:
    project.git("tag", "--delete", "v0.1.0")

    assert "git fetch --tags" in refusal(capsys, project)
