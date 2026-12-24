"""The repository's own deliverables exist and agree with each other."""

import hashlib
import re
from importlib.metadata import metadata, version
from pathlib import Path
from typing import Any

import pytest
import yaml

import fauxled

ROOT = Path(__file__).parents[1]
GATES = ("ruff check", "ruff format --check", "mypy src", "pytest -q")
DOCUMENTS = {
    "README.md": ("Phase 0", "source-available", "MITNC-1.1", "docs/requirements.md"),
    "AGENTS.md": ("uv sync", *GATES, "build_manifest.py", "Definition of done", "source-available"),
    "CONTRIBUTING.md": ("MITNC-1.1", "not OSI", "any AI tool", "git commit -s", "pre-commit"),
    "docs/provenance.md": ("8122976c6c2acfe03bd150af198edee12ea3be12", "wled/WLED", "EUPL"),
    "docs/architecture.md": ("Target design", "custom_components/fauxled", "monotonic", "R2"),
    "tools/PARSE_NOTES.md": ("219", "Flow Stripe", "Undetermined"),
}


def load_yaml(name: str) -> dict[Any, Any]:
    document: dict[Any, Any] = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))
    return document


def test_version_has_one_source() -> None:
    assert fauxled.__version__ == "0.1.0"
    assert version("fauxled") == fauxled.__version__


def test_licence_is_declared_and_unaltered() -> None:
    declared = metadata("fauxled")

    assert declared["License-Expression"] == "LicenseRef-MITNC-1.1"
    assert declared.get_all("License-File") == ["LICENSE"]
    assert (
        hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest()
        == "0d88fc79385a883a95046f890ed707688327f596d92a80092a61febe3b7b7a37"
    )


def test_data_directory_is_the_packaged_one() -> None:
    assert (ROOT / "data").resolve() == ROOT / "src" / "fauxled" / "data"


def test_ci_runs_every_gate_on_every_supported_python() -> None:
    workflow = load_yaml(".github/workflows/ci.yml")
    job = workflow["jobs"]["test"]
    commands = [step["run"] for step in job["steps"] if "run" in step]

    assert set(workflow[True]) == {"push", "pull_request"}  # YAML 1.1 reads the key `on` as true
    assert job["runs-on"] == "ubuntu-latest"
    assert job["strategy"]["matrix"]["python-version"] == ["3.13", "3.14"]
    for gate in ("uv sync --all-extras", *GATES, "--cov=fauxled --cov-fail-under=90"):
        assert any(gate in command for command in commands), gate


def test_pre_commit_mirrors_ci() -> None:
    (repo,) = load_yaml(".pre-commit-config.yaml")["repos"]
    entries = [hook["entry"] for hook in repo["hooks"]]

    for gate in GATES:
        assert any(gate in entry for entry in entries), gate


def test_generated_and_private_files_are_ignored() -> None:
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert {".venv/", "__pycache__/", ".env", "dist/", ".wled-ref"} <= set(ignored)


@pytest.mark.parametrize("name", DOCUMENTS)
def test_document_covers_its_subject(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")

    for phrase in DOCUMENTS[name]:
        assert phrase in text, phrase


@pytest.mark.parametrize("name", DOCUMENTS)
def test_document_never_claims_to_be_open_source(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")

    # Allowed only as a denial ("not OSI open source") or when quoting the forbidden phrase.
    assert not re.findall(r'(?<!not OSI )(?<!")open[ -]source', text, re.IGNORECASE)


@pytest.mark.parametrize("name", DOCUMENTS)
def test_relative_links_resolve(name: str) -> None:
    path = ROOT / name
    targets = re.findall(r"\]\((?!https?://|#)([^)#]+)", path.read_text(encoding="utf-8"))

    for target in targets:
        assert (path.parent / target).exists(), target
