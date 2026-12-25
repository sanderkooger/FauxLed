"""The repository's own deliverables exist and agree with each other."""

import ast
import hashlib
import json
import re
import sys
import tomllib
from importlib.metadata import metadata, version
from pathlib import Path
from typing import Any

import pytest
import yaml

import fauxled
from fauxled.effects import EFFECTS

ROOT = Path(__file__).parents[1]
PACKAGE = ROOT / "src" / "fauxled"
INTEGRATION = ROOT / "custom_components" / "fauxled"
GATES = ("ruff check", "ruff format --check", "mypy src custom_components", "pytest -q")
EFFECT_COUNT = f"{len(EFFECTS)} of WLED's 165"
DOCUMENTS = {
    "README.md": (
        "Phase 4",
        EFFECT_COUNT,
        "source-available",
        "MITNC-1.1",
        "fauxled preview",
        "Custom repositories",
        "fauxled.zip",
    ),
    "AGENTS.md": (
        "uv sync",
        *GATES,
        "build_manifest.py",
        "tests/test_golden.py",
        "tools/bench_frame.py",
        "tools/bench_lights.py",
        "tools/bench_load.py",
        "tools/build_bundle.py",
        "tools/build_parity.py",
        "tests/ha",
        "Adding an effect",
        "An effect with particles",
        "Adding a service or an entity",
        "Definition of done",
        "source-available",
    ),
    "CONTRIBUTING.md": (
        "MITNC-1.1",
        "not OSI",
        "any AI tool",
        "git commit -s",
        "pre-commit",
        "Conventional Commits",
        "tools/bench_lights.py",
        "Benchmarks.md",
    ),
    "Benchmarks.md": (
        "| Bulb type | Connected by | Bulbs | Framerate |",
        "commands that all bulbs answered ÷ seconds ÷ number of bulbs",
        "each bulb, not for the strip",
        "tools/bench_lights.py",
    ),
    "CHANGELOG.md": (
        "0.0.1",
        "25 December 2026",
        "first release",
        EFFECT_COUNT,
        "Semantic Versioning",
        "flash",
    ),
    "docs/provenance.md": (
        "8122976c6c2acfe03bd150af198edee12ea3be12",
        "wled/WLED",
        "EUPL",
        "read in Phase 1",
        "read in Phase 2",
        "read in Phase 3",
        "read in Phase 4",
        "Undetermined",
    ),
    "docs/parity.md": (
        "parity.json",
        "tools/build_parity.py",
        "Flow Stripe",
        "second batch",
        "third batch",
        "fourth batch",
        "fifth batch",
        "**Image**",
        "last 20",
        "last 14",
        "The particle systems",
    ),
    "docs/architecture.md": (EFFECT_COUNT, "custom_components/fauxled", "monotonic", "R2"),
    "docs/guide.md": (
        EFFECT_COUNT,
        "Lights that work",
        "Calibrat",
        "Playlists",
        "Frame rate",
        "recorder",
        "flash",
        "tools/bench_lights.py",
        "Remove",
    ),
    "docs/adr/0001-engine-design-and-language.md": ("pure Python", "K5", "seam", "ms per frame"),
    "docs/adr/0002-shipping-the-core.md": ("fauxled.zip", "PyPI", "HACS", "pytest-homeassistant"),
    "docs/adr/0003-driving-real-lights.md": ("S5", "K5", "recorder", "three flashes", "Left open"),
    "docs/adr/0004-what-an-effect-knows-of-the-past.md": ("ctx.before", "S9", "Left open"),
    "docs/adr/0005-particles-and-their-memory.md": ("recall", "S9", "ms per frame", "Left open"),
    "docs/adr/0006-wleds-controls-in-home-assistant.md": ("P2", "H2", "H5", "0 to 31", "Left open"),
    "docs/adr/0007-playlists.md": ("H3", "S9", "Rounds", "What v1 leaves out"),
    "docs/adr/0008-frame-rate-and-load.md": ("K5", "bench_load.py", "recorder", "Left open"),
    "tools/PARSE_NOTES.md": ("219", "Flow Stripe", "Undetermined"),
}


def load_yaml(name: str) -> dict[Any, Any]:
    document: dict[Any, Any] = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))
    return document


def load_json(name: str) -> dict[str, Any]:
    document: dict[str, Any] = json.loads((ROOT / name).read_text(encoding="utf-8"))
    return document


def test_version_has_one_source() -> None:
    assert fauxled.__version__ == "0.0.1"
    assert version("fauxled") == fauxled.__version__
    assert load_json("custom_components/fauxled/manifest.json")["version"] == fauxled.__version__


def imports(path: Path) -> set[str]:
    """Return the full names of all modules that a file imports, wherever it does so."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add("." * node.level + (node.module or ""))
    return names


def test_the_core_needs_only_the_standard_library() -> None:
    allowed = sys.stdlib_module_names | {"fauxled"}

    for path in PACKAGE.rglob("*.py"):
        others = {name for name in imports(path) if name.partition(".")[0] not in allowed}
        assert others == ({"PIL"} if path.name == "cli.py" else set()), path
    assert all("extra ==" in needed for needed in metadata("fauxled").get_all("Requires-Dist", []))


def test_an_effect_has_no_way_to_do_more_than_compute() -> None:
    allowed = re.compile(r"math|collections\.abc|fauxled\.(color|effect|effects\.\w+|particles)")

    for path in (PACKAGE / "effects").glob("[!_]*.py"):
        assert all(allowed.fullmatch(name) for name in imports(path)), path
        assert not re.search(r"\b(open|print|input|global)\b[ (]", path.read_text("utf-8")), path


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


def test_the_integration_holds_no_copy_of_the_core() -> None:
    assert not (INTEGRATION / "core").exists()


def test_the_texts_are_the_same_in_both_places() -> None:
    texts = (INTEGRATION / "strings.json").read_bytes()

    assert (INTEGRATION / "translations" / "en.json").read_bytes() == texts


def test_hacs_installs_the_release_on_every_tested_home_assistant() -> None:
    hacs = load_json("hacs.json")
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    tested = [
        package["version"] for package in lock["package"] if package["name"] == "homeassistant"
    ]
    decision = (ROOT / "docs/adr/0002-shipping-the-core.md").read_text(encoding="utf-8")

    assert (hacs["zip_release"], hacs["filename"]) == (True, "fauxled.zip")
    assert hacs["hide_default_branch"] is True  # it would arrive without the core
    assert hacs["homeassistant"] == min(tested, key=lambda v: [int(n) for n in v.split(".")])
    assert all(f"| {release}" in decision for release in tested)


def test_ci_runs_every_gate_on_every_supported_python() -> None:
    workflow = load_yaml(".github/workflows/ci.yml")
    job = workflow["jobs"]["test"]
    commands = [step["run"] for step in job["steps"] if "run" in step]

    # YAML 1.1 reads the key `on` as true.
    assert set(workflow[True]) == {"push", "pull_request", "workflow_call"}
    assert job["runs-on"] == "ubuntu-latest"
    assert job["strategy"]["matrix"]["python-version"] == ["3.13", "3.14"]
    coverage = [
        f"--cov={name} --cov-fail-under=90" for name in ("fauxled", "custom_components.fauxled")
    ]
    for gate in ("uv sync --all-extras", *GATES, *coverage):
        assert any(gate in command for command in commands), gate


def test_ci_has_the_integration_validated() -> None:
    jobs = load_yaml(".github/workflows/ci.yml")["jobs"]
    hassfest, hacs = (jobs[name]["steps"][-1] for name in ("hassfest", "hacs"))

    assert hassfest["uses"].startswith("home-assistant/actions/hassfest@")
    assert hacs["uses"].startswith("hacs/action@")
    assert hacs["with"]["category"] == "integration"
    assert hacs["with"]["ignore"] == "license"  # the only check that FauxLed cannot pass


def test_a_tag_releases_the_zip_after_all_checks() -> None:
    workflow = load_yaml(".github/workflows/release.yml")
    release = workflow["jobs"]["release"]
    commands = "\n".join(step["run"] for step in release["steps"] if "run" in step)

    assert workflow[True] == {"push": {"tags": ["v*"]}}
    assert workflow["jobs"]["checks"]["uses"] == "./.github/workflows/ci.yml"
    assert release["needs"] == "checks"
    assert release["permissions"] == {"contents": "write"}
    assert 'tools/build_bundle.py --tag "$GITHUB_REF_NAME"' in commands
    assert 'gh release create "$GITHUB_REF_NAME" dist/fauxled.zip' in commands


@pytest.mark.parametrize("name", ["ci", "release"])
def test_actions_are_pinned_to_commits(name: str) -> None:
    jobs = load_yaml(f".github/workflows/{name}.yml")["jobs"].values()
    actions = [step["uses"] for job in jobs for step in job.get("steps", ()) if "uses" in step]

    assert actions
    assert all(re.fullmatch(r"[\w/-]+@[0-9a-f]{40}", action) for action in actions), actions


def test_pre_commit_mirrors_ci() -> None:
    (repo,) = load_yaml(".pre-commit-config.yaml")["repos"]
    entries = [hook["entry"] for hook in repo["hooks"]]

    for gate in GATES:
        assert any(gate in entry for entry in entries), gate


def test_there_are_forms_for_issues_and_pull_requests() -> None:
    forms = [load_yaml(f".github/ISSUE_TEMPLATE/{name}.yml") for name in ("bug", "effect")]

    for form in forms:
        assert {"name", "description", "body"} <= form.keys()
        fields = [field for field in form["body"] if field["type"] != "markdown"]
        assert all(field["id"] and field["attributes"]["label"] for field in fields)
        assert any(field.get("validations", {}).get("required") for field in fields)
    pull_request = (ROOT / ".github/PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")
    assert "No WLED code was copied" in pull_request
    assert "tools/bench_lights.py" in pull_request


def test_the_texts_name_every_field_of_every_service() -> None:
    texts = load_json("custom_components/fauxled/strings.json")

    for name, service in load_yaml("custom_components/fauxled/services.yaml").items():
        fields = service.get("fields", {})
        assert fields.keys() == texts["services"][name].get("fields", {}).keys(), name
        for field in fields.values():
            if form := field["selector"].get("object"):
                described = texts["selector"][form["translation_key"]]["fields"]
                assert form["fields"].keys() == described.keys()


def test_generated_and_private_files_are_ignored() -> None:
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert {".venv/", "__pycache__/", ".hypothesis/", ".env", "dist/", ".wled-ref"} <= set(ignored)


def test_the_guide_describes_every_service() -> None:
    guide = (ROOT / "docs/guide.md").read_text(encoding="utf-8")

    for service in load_yaml("custom_components/fauxled/services.yaml"):
        assert f"`fauxled.{service}`" in guide, service


@pytest.mark.parametrize(
    "service",
    [
        "set_effect",
        "next_effect",
        "previous_effect",
        "set_speed",
        "set_palette",
        "set_colors",
        "start_playlist",
        "self_test",
    ],
)
def test_a_service_that_can_make_a_strip_flash_says_so(service: str) -> None:
    strings = ROOT / "custom_components/fauxled/strings.json"
    services = json.loads(strings.read_text(encoding="utf-8"))["services"]

    assert "flash" in services[service]["description"]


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
