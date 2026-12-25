"""The commands of the workflows that release, run as they are written, but far from GitHub.

A bare repository in a temporary directory plays GitHub, a folder holds the artifacts, and `gh` only
writes down what it is asked. The actions that a job uses are not run: this does what they are for.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, NamedTuple
from zipfile import ZipFile

import pytest
import yaml
from check_commits import broken, parsed
from git_repository import Repository
from prepare_release import VERSIONS, next_version

import fauxled

ROOT = Path(__file__).parents[1]
OURS = re.compile(r"(GIT|GITHUB|GH)_")  # variables of whoever runs the tests, which may be GitHub
NOW = fauxled.__version__
CHANGELOG = f"""\
# Changelog

## Unreleased

- **Playlists**, which show effects one after another.
  [How to](docs/guide.md#playlists)

## {NOW} — 1 December 2026

The release before.
"""


def after(*messages: str) -> str:
    """Return the version that follows from these messages."""
    version = next_version(NOW, parsed("".join(f"1234567\n{message}\0" for message in messages)))
    assert version
    return version


def workflow(name: str) -> dict[Any, Any]:
    text = (ROOT / f".github/workflows/{name}.yml").read_text(encoding="utf-8")
    document: dict[Any, Any] = yaml.safe_load(text)
    return document


def evaluate(expression: str, context: Mapping[str, str]) -> Any:
    """Return the value of an expression, as far as these workflows need more than a name."""
    expression = re.sub(r"^\$\{\{|\}\}$", "", expression.strip())
    names = re.sub(r"\w+(\.\w+)+", lambda name: repr(context.get(name[0], "")), expression)
    code = names.replace("&&", "and").replace("||", "or").replace("!cancelled()", "True")
    return eval(" ".join(code.split()), {"__builtins__": {}})


class Job(NamedTuple):
    """What is left of a job."""

    failed: bool
    outputs: dict[str, str]
    log: str
    workspace: Path

    @property
    def version(self) -> str:
        """Return the version of what is checked out."""
        manifest = self.workspace / "custom_components/fauxled/manifest.json"
        version: str = json.loads(manifest.read_text(encoding="utf-8"))["version"]
        return version


class GitHub:
    """GitHub, as the workflows see it."""

    def __init__(self, path: Path, template: Path) -> None:
        self.path = path
        self.remote = path / "remote.git"
        self.laptop = Repository(path / "laptop")
        self.laptop.git("pull", "--quiet", "--tags", str(template), "main")
        self.laptop.git("init", "--quiet", "--bare", "--initial-branch=main", str(self.remote))
        self.laptop.git("remote", "add", "origin", str(self.remote))
        self.laptop.git("push", "--quiet", "--tags", "origin", "main", "main:another-branch")
        (path / "bin").mkdir()
        self.program("uv", f'until [ "$1" = python ]; do shift; done; shift\n{sys.executable} "$@"')
        self.program("gh", f'test "$GH_TOKEN" && printf "%s\\n" "$*" >> {path}/gh.log')

    def program(self, name: str, script: str) -> None:
        """Give the jobs a program of this name, which they run instead of the real one."""
        program = self.path / "bin" / name
        program.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
        program.chmod(0o755)

    def push(self, *messages: str) -> str:
        """Push commits to main, as a person does, and return the newest."""
        for message in messages:
            self.laptop.commit(message)
        self.laptop.git("push", "--quiet", "origin", "main")
        return self.laptop.git("rev-parse", "HEAD")

    def refs(self) -> dict[str, str]:
        """Return what everybody can see: the branches and tags, and what they point to."""
        lines = self.laptop.git("ls-remote", str(self.remote)).splitlines()
        return {name: number for number, name in (line.split("\t") for line in lines)}

    def releases(self) -> list[str]:
        """Return what `gh` was asked."""
        log = self.path / "gh.log"
        return log.read_text(encoding="utf-8").splitlines() if log.exists() else []

    def run(self, name: str, job: str, sha: str, until: str = "", **context: str) -> Job:
        """Run the steps of a job on a new computer, until one that uses a certain action."""
        workspace = self.path / f"computer-{len([*self.path.glob('computer-*')])}"
        known = {key.replace("__", "."): value for key, value in context.items()}
        known["github.token"] = "a token"
        document = workflow(name)
        spec = document["jobs"][job]
        # Unless a workflow names the shell, a command that fails before a pipe is not noticed.
        named = document.get("defaults") == {"run": {"shell": "bash"}}
        shell = ["bash", *(["--noprofile", "--norc", "-eo", "pipefail"] if named else ["-e"])]
        failed, log = False, ""
        for step in spec["steps"]:
            condition = str(step.get("if", True))
            if until and step.get("uses", "").startswith(until):
                break
            if not evaluate(condition, known) or (failed and "cancelled()" not in condition):
                continue
            if "uses" in step:
                self._use(step["uses"].partition("@")[0], step.get("with", {}), workspace, sha)
                continue
            files = {key: self.path / key for key in ("GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY")}
            for file in files.values():
                file.write_text("")
            done = subprocess.run(
                [*shell, "-c", step["run"]],
                cwd=workspace,
                env={
                    **{key: os.environ[key] for key in os.environ if not OURS.match(key)},
                    **{key: str(file) for key, file in files.items()},
                    **{key: evaluate(value, known) for key, value in step.get("env", {}).items()},
                    "GIT_CONFIG_GLOBAL": os.devnull,
                    "GITHUB_ACTIONS": "true",
                    "GITHUB_SHA": sha,
                    "PATH": f"{self.path / 'bin'}:{os.environ['PATH']}",
                    "PYTHONPATH": "src",
                },
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=False,
            )
            log += done.stdout
            failed |= done.returncode != 0
            for line in files["GITHUB_OUTPUT"].read_text(encoding="utf-8").splitlines():
                key, _, value = line.partition("=")
                known[f"steps.{step['id']}.outputs.{key}"] = value
        outputs = {key: evaluate(value, known) for key, value in spec.get("outputs", {}).items()}
        return Job(failed, outputs, log, workspace)

    def _use(self, action: str, options: Mapping[str, Any], workspace: Path, sha: str) -> None:
        artifact = self.path / "artifacts" / str(options.get("name"))
        if action == "actions/checkout":
            # A whole clone or only the newest commit, without tags.
            depth = [] if options.get("fetch-depth") == 0 else ["--depth=1"]
            self.laptop.git(
                "clone", "--quiet", "--no-checkout", *depth, self.remote.as_uri(), str(workspace)
            )
            self.laptop.git("-C", str(workspace), "fetch", "--quiet", *depth, "origin", sha)
            self.laptop.git("-C", str(workspace), "checkout", "--quiet", "--detach", sha)
        elif action == "actions/upload-artifact":
            shutil.copytree(workspace / options["path"], artifact)
        elif action == "actions/download-artifact":
            shutil.copytree(artifact, workspace / options["path"])

    def prepare(self, sha: str, event: str = "workflow_run") -> Job:
        return self.run("release", "prepare", sha, github__event_name=event)

    def publish(self, sha: str, tag: str) -> Job:
        return self.run("release", "publish", sha, needs__prepare__outputs__tag=tag)


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a repository with everything that goes into a release, and the last one."""
    here = Repository(tmp_path_factory.mktemp("template"))
    for name in ("src/fauxled", "custom_components/fauxled", "tools"):
        shutil.copytree(ROOT / name, here.path / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("LICENSE", "NOTICE", ".gitignore"):
        shutil.copy(ROOT / name, here.path / name)
    (here.path / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
    here.commit(f"chore(release): {NOW}")
    here.git("tag", "--annotate", f"v{NOW}", "--message", f"FauxLed {NOW}")
    return here.path


@pytest.fixture
def github(tmp_path: Path, template: Path) -> GitHub:
    return GitHub(tmp_path, template)


# --- a release ------------------------------------------------------------------------------------


def test_a_feature_on_main_becomes_a_release(github: GitHub) -> None:
    messages = ("docs: how to hang the lights", "feat: a service for playlists")
    version, tag = after(*messages), f"v{after(*messages)}"
    sha = github.push(*messages)
    before = github.refs()

    prepared = github.prepare(sha)
    assert prepared.outputs == {"tag": tag}, prepared.log

    # CI sees the new version, and nobody else does.
    checked = [
        github.run("ci", job, sha, until, inputs__tag=tag)
        for job, until in (("test", "astral-sh/"), ("hassfest", "home-assistant/"))
    ]
    assert [job.version for job in checked] == [version] * 2
    assert github.refs() == before
    assert github.releases() == []

    published = github.publish(sha, tag)
    assert not published.failed, published.log
    assert github.releases() == [
        f"release create {tag} dist/fauxled.zip --verify-tag --title {tag}"
        " --notes-file dist/notes.md"
    ]

    # What is on main and what the tag names is the commit that CI has seen.
    refs = github.refs()
    released = refs["refs/heads/main"]
    assert refs == before | {
        "HEAD": released,
        "refs/heads/main": released,
        f"refs/tags/{tag}": refs[f"refs/tags/{tag}"],
        f"refs/tags/{tag}^{{}}": released,
    }
    for job in checked:
        assert github.laptop.git("-C", str(job.workspace), "rev-parse", "HEAD") == released


def test_ci_checks_an_ordinary_push_as_it_is(github: GitHub) -> None:
    sha = github.push("feat: a service for playlists")

    for job, until in (("test", "astral-sh/"), ("hassfest", "home-assistant/")):
        checked = github.run("ci", job, sha, until)
        assert not checked.failed, checked.log
        assert github.laptop.git("-C", str(checked.workspace), "rev-parse", "HEAD") == sha


def test_the_release_commit_is_sanders_and_changes_only_the_version(github: GitHub) -> None:
    sha = github.push("fix: the last frame of Sunrise")
    version = after("fix: x")
    prepared = github.prepare(sha)

    def show(*options: str) -> str:
        return github.laptop.git("-C", str(prepared.workspace), "show", "--no-patch", *options)

    person = "Sander Kooger <git@thisisfashion.tv>"
    message = f"chore(release): {version}"
    assert show("--format=%an <%ae>, %cn <%ce>", "HEAD") == f"{person}, {person}"
    assert show("--format=%B", "HEAD") == message  # and no trailers
    assert broken(message) == []
    assert show("--format=%P", "HEAD") == sha
    changed = show("--format=", "--name-only", "--patch", "HEAD").splitlines()
    assert sorted(changed) == sorted([*VERSIONS, "CHANGELOG.md"])
    tag = github.laptop.git("-C", str(prepared.workspace), "cat-file", "-p", f"v{version}")
    assert f"\ntagger {person} " in tag
    assert tag.endswith(f"\n\nFauxLed {version}")


def test_what_is_published_has_the_new_version_and_says_what_changed(github: GitHub) -> None:
    sha = github.push("feat!: playlists have to name every effect")
    tag = github.prepare(sha).outputs["tag"]

    dist = github.publish(sha, tag).workspace / "dist"

    # This fails if the version in the files and the tag are not the same.
    steps = workflow("release")["jobs"]["prepare"]["steps"]
    assert any('tools/build_bundle.py --tag "$TAG"' in step.get("run", "") for step in steps)
    with ZipFile(dist / "fauxled.zip") as bundle:
        assert json.loads(bundle.read("manifest.json"))["version"] == tag.removeprefix("v")
        assert f'__version__ = "{tag[1:]}"' in bundle.read("core/__init__.py").decode()
    assert (dist / "notes.md").read_text(encoding="utf-8") == (
        "- **Playlists**, which show effects one after another. [How to]"
        f"(https://github.com/sanderkooger/FauxLed/blob/{tag}/docs/guide.md#playlists)\n"
    )


# --- no release -----------------------------------------------------------------------------------


def test_nothing_is_released_if_no_message_asks_for_it(github: GitHub) -> None:
    sha = github.push("docs: how to hang the lights", "Add playlists")

    prepared = github.prepare(sha)

    assert not prepared.failed
    assert prepared.outputs == {"tag": ""}  # so the other jobs are skipped
    assert f"{NOW} stays" in prepared.log
    (warning,) = [line for line in prepared.log.splitlines() if line.startswith("::warning::")]
    assert '"Add playlists" breaks type-empty' in warning
    assert not (github.path / "artifacts").exists()


def test_after_a_release_there_is_nothing_left_to_release(github: GitHub) -> None:
    sha = github.push("feat: a service for playlists")
    github.publish(sha, github.prepare(sha).outputs["tag"])
    github.laptop.git("pull", "--quiet", "origin", "main")
    shutil.rmtree(github.path / "artifacts")

    prepared = github.prepare(github.push("docs: more about playlists"))

    assert prepared.outputs == {"tag": ""}, prepared.log


def test_a_dry_run_says_what_it_would_do(github: GitHub) -> None:
    sha = github.push("feat: a service for playlists")
    before = github.refs()

    dry = github.prepare(sha, "workflow_dispatch")

    assert not dry.failed
    assert f"{NOW} → {after('feat: x')}" in dry.log
    assert "nothing has changed" in dry.log
    assert (github.path / "GITHUB_STEP_SUMMARY").read_text(encoding="utf-8") in dry.log
    assert dry.outputs == {"tag": ""}
    assert dry.version == NOW
    assert github.refs() == before
    assert not (github.path / "artifacts").exists()


def test_a_release_without_an_entry_in_the_changelog_fails(github: GitHub) -> None:
    changelog = github.laptop.path / "CHANGELOG.md"
    changelog.write_text(re.sub(r"- \*\*.*?\n\n", "", CHANGELOG, flags=re.DOTALL), "utf-8")

    prepared = github.prepare(github.push("feat: a service for playlists"))

    assert prepared.failed
    assert "::error::CHANGELOG.md has nothing under" in prepared.log
    assert prepared.outputs == {"tag": ""}


def test_a_push_during_the_checks_leaves_the_release_to_its_own_run(github: GitHub) -> None:
    sha = github.push("feat: a service for playlists")
    tag = github.prepare(sha).outputs["tag"]
    newer = github.push("fix: the last frame of Sunrise")
    before = github.refs()

    published = github.publish(sha, tag)

    assert not published.failed, published.log
    assert "::notice::main has moved on" in published.log
    assert github.refs() == before
    assert github.releases() == []
    shutil.rmtree(github.path / "artifacts")
    assert github.prepare(newer).outputs == {"tag": tag}  # with both commits


def test_a_job_that_failed_after_the_push_can_run_again(github: GitHub) -> None:
    sha = github.push("feat: a service for playlists")
    tag = github.prepare(sha).outputs["tag"]
    gh = (github.path / "bin/gh").read_text(encoding="utf-8")
    github.program("gh", "echo no answer; exit 1")
    assert github.publish(sha, tag).failed
    done = github.refs()
    assert f"refs/tags/{tag}" in done

    # Somebody may have pushed in the meantime.
    github.laptop.git("pull", "--quiet", "origin", "main")
    newer = github.push("docs: more about playlists")
    (github.path / "bin/gh").write_text(gh, encoding="utf-8")
    again = github.publish(sha, tag)

    assert not again.failed, again.log
    assert github.refs() == done | {"HEAD": newer, "refs/heads/main": newer}
    assert len(github.releases()) == 1


def test_a_tag_that_somebody_else_pushed_stops_the_release(github: GitHub) -> None:
    sha = github.push("feat: a service for playlists")
    tag = github.prepare(sha).outputs["tag"]
    github.laptop.git("push", "--quiet", "origin", f"HEAD:refs/tags/{tag}")
    before = github.refs()

    published = github.publish(sha, tag)

    assert published.failed
    assert github.refs() == before  # not even main has changed
    assert github.releases() == []


def test_somebody_who_pushes_at_the_same_moment_loses_nothing(github: GitHub) -> None:
    sha = github.push("feat: a service for playlists")
    tag = github.prepare(sha).outputs["tag"]
    before = github.refs()
    github.laptop.commit("fix: the last frame of Sunrise")
    newer = github.laptop.git("rev-parse", "HEAD")
    git = shutil.which("git")
    first = f'if [ "$1" = push ]; then {git} -C {github.laptop.path} push --quiet origin main; fi'
    github.program("git", f'{first}\nexec {git} "$@"')

    published = github.publish(sha, tag)

    assert published.failed
    assert github.refs() == before | {"HEAD": newer, "refs/heads/main": newer}
    assert github.releases() == []


@pytest.mark.parametrize("refused", ["refs/heads/main", "refs/tags/*"])
def test_if_github_refuses_a_part_of_the_push_nothing_is_released(
    refused: str, github: GitHub
) -> None:
    sha = github.push("feat: a service for playlists")
    tag = github.prepare(sha).outputs["tag"]
    before = github.refs()
    # As it does with main once that is protected.
    hook = github.remote / "hooks" / "update"
    hook.write_text(f'#!/bin/sh\ncase "$1" in {refused}) exit 1;; esac\n', encoding="utf-8")
    hook.chmod(0o755)

    published = github.publish(sha, tag)

    assert published.failed
    assert github.refs() == before  # neither the commit nor the tag
    assert github.releases() == []


# --- when the jobs run ----------------------------------------------------------------------------

PUSHED = {
    "github.event_name": "workflow_run",
    "github.sha": "a1",
    "github.event.workflow_run.conclusion": "success",
    "github.event.workflow_run.event": "push",
    "github.event.workflow_run.head_sha": "a1",
}


@pytest.mark.parametrize(
    ("event", "runs"),
    [
        (PUSHED, True),
        ({"github.event_name": "workflow_dispatch", "github.sha": "a1"}, True),
        (PUSHED | {"github.event.workflow_run.conclusion": "failure"}, False),
        (PUSHED | {"github.event.workflow_run.conclusion": "cancelled"}, False),
        (PUSHED | {"github.event.workflow_run.conclusion": "skipped"}, False),
        # From a fork, whose branch is called main. This workflow may write, so it stays out.
        (PUSHED | {"github.event.workflow_run.event": "pull_request"}, False),
        (PUSHED | {"github.sha": "b2"}, False),  # main has a newer commit
    ],
)
def test_only_the_newest_commit_that_passed_ci_is_released(
    event: dict[str, str], runs: bool
) -> None:
    assert evaluate(workflow("release")["jobs"]["prepare"]["if"], event) is runs


def test_nothing_is_published_before_all_checks_have_passed() -> None:
    release, ci = workflow("release"), workflow("ci")
    prepare, checks, publish = (release["jobs"][name] for name in ("prepare", "checks", "publish"))

    # YAML 1.1 reads the key `on` as true.
    assert release[True] == {
        "workflow_run": {"workflows": [ci["name"]], "types": ["completed"], "branches": ["main"]},
        "workflow_dispatch": None,
    }
    assert checks["uses"] == "./.github/workflows/ci.yml"
    assert (checks["needs"], checks["if"]) == ("prepare", "needs.prepare.outputs.tag")
    assert checks["with"] == {"tag": "${{ needs.prepare.outputs.tag }}"}
    # Without an `if` of its own, a job is skipped if one that it needs has failed or was skipped.
    assert publish["needs"] == ["prepare", "checks"]
    assert "if" not in publish
    assert "tag" in ci[True]["workflow_call"]["inputs"]
    assert all(step.get("if", "") != "always()" for step in (*prepare["steps"], *publish["steps"]))


def keeps_the_token(job: Mapping[str, Any]) -> bool:
    """Return whether git may push in this job, which GitHub's checkout allows by default."""
    steps = [step for step in job.get("steps", ()) if "checkout@" in step.get("uses", "")]
    return any(step["with"].get("persist-credentials", True) for step in steps)


def test_only_the_last_job_may_write_and_it_runs_no_code_of_ours() -> None:
    release = workflow("release")
    publish = release["jobs"].pop("publish")

    assert release["permissions"] == {"contents": "read"}
    assert not any("permissions" in job for job in release["jobs"].values())
    assert publish["permissions"] == {"contents": "write"}
    # Only this job keeps the token, which it needs for the push.
    others = [*release["jobs"].values(), *workflow("ci")["jobs"].values()]
    assert keeps_the_token(publish)
    assert not any(keeps_the_token(job) for job in others)
    commands = [step["run"] for step in publish["steps"] if "run" in step]
    assert not re.search(r"\b(uv|python|npm|pip)\b", "\n".join(commands))
    text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert "secrets." not in text  # GitHub's own token is enough


# --- pull requests --------------------------------------------------------------------------------


def pull_request(github: GitHub, title: str, *messages: str) -> Job:
    """Open a pull request with these commits, and return how its messages were judged."""
    here = github.laptop
    here.git("switch", "--quiet", "--create", "branch")
    for message in messages:
        here.commit(message)
    here.git("switch", "--quiet", "--detach", "main")
    here.git("merge", "--quiet", "--no-ff", "branch", "--message", "Merge branch into main")
    here.git("push", "--quiet", "origin", "HEAD:refs/pull/1/merge")
    sha = here.git("rev-parse", "HEAD")
    return github.run("commits", "messages", sha, github__event__pull_request__title=title)


def test_a_pull_request_says_what_it_would_release(github: GitHub) -> None:
    judged = pull_request(
        github, "feat: playlists", "docs: how they work", "feat: a service for playlists"
    )

    assert not judged.failed, judged.log
    assert f"{NOW} → {after('feat: x')}" in judged.log


def test_wrong_messages_make_the_check_of_a_pull_request_fail(github: GitHub) -> None:
    github.push("Not the fault of this pull request")

    judged = pull_request(github, "Playlists; `rm -rf $HOME`", "fix: what it says.", "Try again")

    assert judged.failed
    errors = [line for line in judged.log.splitlines() if line.startswith("::error::")]
    assert len(errors) == 3
    assert '"Playlists; `rm -rf $HOME`" breaks type-empty' in errors[0]
    assert '"Try again" breaks type-empty' in errors[1]
    assert '"fix: what it says." breaks subject-full-stop' in errors[2]
    assert f"{NOW} → {after('fix: x')}" in judged.log  # the other half of the check runs as well


def test_a_pull_request_without_an_entry_in_the_changelog_fails(github: GitHub) -> None:
    changelog = github.laptop.path / "CHANGELOG.md"
    changelog.write_text(re.sub(r"- \*\*.*?\n\n", "", CHANGELOG, flags=re.DOTALL), "utf-8")

    judged = pull_request(github, "feat: playlists", "feat: a service for playlists")

    assert judged.failed
    assert "::error::CHANGELOG.md has nothing under" in judged.log


def test_a_new_title_is_checked_as_well() -> None:
    assert workflow("commits")[True] == {
        "pull_request": {"types": ["opened", "synchronize", "reopened", "edited"]}
    }
