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
from check_commits import LIMIT, RULES, TYPES, Commit, broken
from prepare_release import next_version

import fauxled

ROOT = Path(__file__).parents[1]
WORKFLOWS = sorted(path.stem for path in (ROOT / ".github/workflows").iterdir())
PACKAGE = ROOT / "src" / "fauxled"
INTEGRATION = ROOT / "custom_components" / "fauxled"
GATES = ("ruff check", "ruff format --check", "mypy src custom_components", "pytest -q")
CARD_GATE = "node --test tests/js/*.test.mjs"
ARCHITECTURE = "docs/architecture.md"
DOCUMENTS = {
    "README.md": (
        "Phase 4",
        "source-available",
        "MITNC-1.1",
        "fauxled preview",
        "Custom repositories",
        "fauxled.zip",
        "**Solid**",
        "**Aurora (native)**",
        "**Aurora 2 (native)**",
        "**Candle**",
        "**Runner Dark**",
        "**Runner Random**",
        "**Runner Wave**",
        "one for Christmas",
        "docs/removed-effects.md",
        "docs/wled-1d-effects.md",
    ),
    "AGENTS.md": (
        "uv sync",
        *GATES,
        "build_manifest.py",
        "tests/test_golden_traces.py",
        "tools/bench_lights.py",
        "tools/bench_load.py",
        "tools/build_bundle.py",
        "tests/ha",
        "The names of effects",
        "Adding a palette",
        "Adding a native effect",
        "Adding a backend",
        "Adding a service or an entity",
        "Definition of done",
        "source-available",
        "Commit messages and releases",
        "What to type, and what happens next",
        "tools/check_commits.py --message",
        "tools/prepare_release.py",
        "`## Unreleased`",
        "git pull --rebase",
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
        "Where they are checked",
        "tools/check_commits.py",
        "How a release is made",
        "tools/prepare_release.py",
        "gh workflow run release.yml",
        "`## Unreleased`",
        "git pull --rebase",
    ),
    "Benchmarks.md": (
        "| Bulb type | Connected by | Bulbs | Delivery mode | Framerate |",
        "commands that all bulbs answered ÷ seconds ÷ number of bulbs",
        "each bulb, not for the strip",
        "--delivery-mode send_only",
        "commands for a bulb that Home Assistant accepted in a second",
        "tools/bench_lights.py",
    ),
    "CHANGELOG.md": (
        "0.0.1",
        "25 December 2026",
        "first release",
        "135 of WLED's 165",
        "Semantic Versioning",
        "flash",
        "### Breaking change",
        "silently never true again",
        "The old names still work, and always will",
    ),
    "docs/provenance.md": (
        "8122976c6c2acfe03bd150af198edee12ea3be12",
        "wled/WLED",
        "EUPL",
        "read in Phase 1",
        "read in Phase 2",
        "read in Phase 3",
        "read in Phase 4",
        "FauxLed's own palettes",
        "FauxLed's own effects",
        "What remains of WLED are its palettes",
        "Undetermined",
    ),
    "docs/removed-effects.md": (
        "## Curtain",
        "## Duet",
        "## Embers",
        "## Handover",
        "## Horizon",
        "## Spread",
        "## Swell",
        "## Tide",
        "## Trail",
        "## Weather",
        "| Control | What it was for |",
        "wled-1d-effects.md",
    ),
    ARCHITECTURE: ("custom_components/fauxled", "monotonic", "R2"),
    "docs/guide.md": (
        "Lights that work",
        "Old names of effects",
        "Effects of earlier versions",
        "goes on with Solid",
        "removed-effects.md",
        "wled-1d-effects.md",
        "Calibrat",
        "Playlists",
        "Frame rate",
        "Delivery mode",
        "nobody notices if a light falls behind",
        "Native effects",
        "### Christmas",
        "### Seconds per spot",
        "What you set is what you get",
        "Runner Dark",
        "Runner Random",
        "### Intensity",
        "Softness",
        "## The FauxLed card",
        "Warm white is 2000 K",
        "A new strip is warm white",
        "### A single bulb",
        "**Tap its lightbulb** to switch the bulb on or off",
        "**Tap its name** to open Home Assistant's own dialog",
        "**Hold the lightbulb or the name for half a second**",
        "To make all bulbs the same again, choose the colour of the strip once more",
        "`gradients`",
        "Fades on time",
        "only been tried on simulated lights",
        "recorder",
        "flash",
        "tools/bench_lights.py",
        "Remove",
    ),
    "docs/adr/0001-engine-design-and-language.md": ("pure Python", "K5", "seam", "ms per frame"),
    "docs/adr/0002-shipping-the-core.md": ("fauxled.zip", "PyPI", "HACS", "pytest-homeassistant"),
    "docs/adr/0003-driving-real-lights.md": (
        "S5",
        "K5",
        "recorder",
        "three flashes",
        "A light that joins in gets its colour first",
        "Left open",
    ),
    "docs/adr/0004-what-an-effect-knows-of-the-past.md": ("ctx.before", "S9", "Left open"),
    "docs/adr/0005-particles-and-their-memory.md": ("recall", "S9", "ms per frame", "Left open"),
    "docs/adr/0006-wleds-controls-in-home-assistant.md": ("P2", "H2", "H5", "0 to 31", "Left open"),
    "docs/adr/0007-playlists.md": ("H3", "S9", "Rounds", "What v1 leaves out"),
    "docs/adr/0008-frame-rate-and-load.md": ("K5", "bench_load.py", "recorder", "Left open"),
    "docs/adr/0009-releases-from-commit-messages.md": (
        "B6",
        "python-semantic-release",
        "commitlint",
        "GITHUB_TOKEN",
        "git bundle",
        "1.0.0",
        "Left open",
    ),
    "docs/adr/0010-colour-temperature.md": (
        "S4",
        "S5",
        "`color_temp`",
        "mireds",
        "A new strip shows plain white of 2000 K",
        "Left open",
    ),
    "docs/adr/0011-readback-or-send-only.md": (
        "S6",
        "`select`",
        "`accepted`",
        "`answered`",
        "Matter",
        "fall behind",
        "Left open",
    ),
    "docs/adr/0012-frame-rate-slider-up-to-sixty.md": (
        "Frame rate",
        "60",
        "commands a second",
        "ADR 0008",
        "been measured",
    ),
    "docs/adr/0013-fades-next-to-frames.md": ("K5", "S4", "unavailable", "Left open"),
    "docs/adr/0014-knots-and-seconds-per-spot.md": ("P2a", "five commands a second", "Left open"),
    "docs/adr/0015-when-a-light-gets-its-next-fade.md": (
        "This amends S6",
        "one busy time ahead",
        "0.2 seconds longer",
        "Left open",
    ),
    "docs/adr/0016-which-way-a-colour-takes.md": ("S3", "S4", "Oklab", "xy", "Left open"),
    "docs/adr/0017-the-palette-compiler.md": ("Oklab", "faintest light", "Left open"),
    "docs/adr/0018-the-native-catalogue.md": (
        "S4",
        "unavailable",
        "`unsuitable_effects`",
        "`L-Aurora`",
        "Left open",
    ),
    "docs/adr/0019-aurora-as-fades.md": ("sixty frames", "Four times fewer", "Left open"),
    "docs/adr/0020-the-legacy-prefix.md": (
        "`PREFIX`",
        "`named()`",
        "`find()`",
        "stay valid for ever",
        "What an alias cannot do",
        '"Aurora (native)"',
        "Left open",
    ),
    "docs/adr/0021-a-card-without-dependencies.md": (
        "This amends H7",
        "`gradients`",
        "`unsuitable_reasons`",
        "`add_extra_js_url()`",
        "`hass-more-info`",
        "`dialog-closed`",
        "`node --test tests/js/*.test.mjs`",
        "Left open",
    ),
    "docs/adr/0022-a-card-like-home-assistants-own.md": (
        "This amends the tile and the popup of [ADR 0021]",
        "Nothing was copied",
        "`ha-card-border-width: 0`",
        "`light.toggle`",
        "500 ms",
        "`color_mode`",
        "### Warm white",
        "Left open",
    ),
    "docs/adr/0023-per-bulb-control.md": (
        "This amends the popup of [ADR 0022]",
        "`members`",
        "`brightness_pct`",
        "FauxLed has no new service",
        "An effect has the last word",
        "Both work also while an effect plays",
        "## The row of a bulb",
        "### A tap on the lightbulb",
        "`light.toggle`",
        "## The dialog of a bulb",
        "### The same once more",
        "S5",
        "Left open",
    ),
    "docs/adr/0024-the-legacy-family-is-removed.md": (
        "This supersedes",
        "What a strip had saved",
        "`FX_MODE_`",
        "`find_saved()`",
        "keeps the frames",
        "Left open",
    ),
    "docs/adr/0025-the-tick-model.md": (
        "takes the place of the knots",
        "one command at most",
        "The transition is the intensity",
        "intensity ÷ 255",
        "red, yellow, green, cyan, blue and magenta",
        "215 commands",
        "S5",
        "Left open",
    ),
    "docs/adr/0026-the-engine-and-its-backends.md": (
        "Effects only ask the engine",
        "`Driver`",
        "`Abilities`",
        "KAJPLATS",
        "Adding a backend",
        "K7",
        "Left open",
    ),
    "docs/adr/0027-the-pace-you-set.md": (
        "This amends [ADR 0025]",
        "whether or not it has answered the one before",
        "gone silent",
        "`DARK`",
        "The strip stays on",
        "**Two colours take turns**",
        "S6",
        "Left open",
    ),
    "tools/PARSE_NOTES.md": ("73", "565", "Christmas has to keep its number", "Undetermined"),
}


def load_yaml(name: str) -> dict[Any, Any]:
    document: dict[Any, Any] = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))
    return document


def load_json(name: str) -> dict[str, Any]:
    document: dict[str, Any] = json.loads((ROOT / name).read_text(encoding="utf-8"))
    return document


def test_the_version_is_the_same_everywhere() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    unreleased, last, *_ = re.findall(r"^## (.+)$", changelog, re.MULTILINE)

    assert version("fauxled") == fauxled.__version__
    assert load_json("custom_components/fauxled/manifest.json")["version"] == fauxled.__version__
    assert unreleased == "Unreleased"
    number, _, day = last.partition(" — ")
    assert number == fauxled.__version__
    assert re.fullmatch(r"\d{1,2} [A-Z][a-z]+ 20\d\d", day)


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
    allowed = re.compile(r"math|collections\.abc|fauxled\.(color|effect)")

    for path in (PACKAGE / "effects").glob("[!_]*.py"):
        assert all(allowed.fullmatch(name) for name in imports(path)), path
        assert not re.search(r"\b(open|print|input|global)\b[ (]", path.read_text("utf-8")), path


def test_a_native_effect_can_only_compute_either() -> None:
    # Above all, it cannot know a lamp or how one is told something (ADR 0026).
    allowed = re.compile(r"math|typing|collections\.abc|fauxled\.(color|native|natives\.\w+)")

    for path in (PACKAGE / "natives").glob("[!_]*.py"):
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


def test_the_card_needs_nothing_but_a_browser_and_home_assistant() -> None:
    card = (INTEGRATION / "www" / "fauxled-card.js").read_text(encoding="utf-8")
    header = card.partition("\n\n")[0]

    assert all(part in header for part in ("FauxLed card", "MITNC-1.1", "Dependencies: none"))
    assert not re.search(r"^\s*import\b|\bimport\(|\bfrom \"|\brequire\(", card, re.MULTILINE)
    assert not re.search(r"\b(fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon)\b", card)
    assert set(re.findall(r"https?://[^\s\"]+", card)) == {
        "http://www.w3.org/2000/svg",  # a name, which nobody asks for
        "https://github.com/sanderkooger/FauxLed/blob/main/docs/guide.md#the-fauxled-card",
    }
    # An element with a hyphen would be one of Home Assistant's, and those change without notice.
    assert not [tag for tag in re.findall(r"\bel\(\s*\"(.+?)\"", card) if "-" in tag]
    # Somebody else may choose the names of lights, so they must never be read as HTML.
    assert not re.search(r"(inner|outer)HTML|insertAdjacentHTML|document\.write|\beval\b", card)


def test_the_tests_of_the_card_need_nothing_but_node() -> None:
    imported = re.compile(r"(?:\bfrom |^import |\bimport\()\"(.+?)\"", re.MULTILINE)

    assert not list(ROOT.glob("package*.json"))
    for path in (ROOT / "tests" / "js").glob("*.mjs"):
        sources = imported.findall(path.read_text(encoding="utf-8"))
        assert all(source.startswith(("node:", "./", "../")) for source in sources), path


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
    assert workflow[True]["push"] == {"branches": ["**"]}
    assert job["runs-on"] == "ubuntu-latest"
    assert job["strategy"]["matrix"]["python-version"] == ["3.13", "3.14"]
    coverage = [
        f"--cov={name} --cov-fail-under=90" for name in ("fauxled", "custom_components.fauxled")
    ]
    for gate in ("uv sync --all-extras", *GATES, *coverage):
        assert any(gate in command for command in commands), gate


def test_ci_runs_the_tests_of_the_card() -> None:
    job = load_yaml(".github/workflows/ci.yml")["jobs"]["card"]

    assert job["runs-on"] == "ubuntu-latest"  # it comes with Node
    assert job["steps"][-1]["run"] == CARD_GATE
    # Like all others, it looks at the commit of a release, and not at what is pushed already.
    assert [step["if"] for step in job["steps"] if "if" in step] == ["inputs.tag", "inputs.tag"]


def test_ci_has_the_integration_validated() -> None:
    jobs = load_yaml(".github/workflows/ci.yml")["jobs"]
    hassfest, hacs = (jobs[name]["steps"][-1] for name in ("hassfest", "hacs"))

    assert hassfest["uses"].startswith("home-assistant/actions/hassfest@")
    assert hacs["uses"].startswith("hacs/action@")
    assert hacs["with"]["category"] == "integration"
    assert hacs["with"]["ignore"] == "license"  # the only check that FauxLed cannot pass


@pytest.mark.parametrize("name", WORKFLOWS)
def test_actions_are_pinned_to_commits(name: str) -> None:
    jobs = load_yaml(f".github/workflows/{name}.yml")["jobs"].values()
    actions = [step["uses"] for job in jobs for step in job.get("steps", ()) if "uses" in step]

    assert actions
    assert all(re.fullmatch(r"[\w/-]+@[0-9a-f]{40}", action) for action in actions), actions


def test_pre_commit_mirrors_ci() -> None:
    config = load_yaml(".pre-commit-config.yaml")
    (repo,) = config["repos"]
    *gates, message = repo["hooks"]

    for gate in GATES:
        assert any(gate in hook["entry"] for hook in gates), gate
    # `pre-commit install` then sets up both, and the gates do not run again for the message.
    assert config["default_install_hook_types"] == ["pre-commit", "commit-msg"]
    assert config["default_stages"] == ["pre-commit"]
    assert message["stages"] == ["commit-msg"]
    assert message["entry"] == "uv run python tools/check_commits.py --file"


# --- the rules for commit messages ----------------------------------------------------------------


def rulebook(name: str) -> str:
    """Return the rules for commit messages in a document."""
    text = (ROOT / name).read_text(encoding="utf-8")
    (rules,) = re.findall(
        r"<!-- The same in CONTRIBUTING\.md and AGENTS\.md, from here -->\n(.*?)<!-- to here -->",
        text,
        re.DOTALL,
    )
    return str(rules)


def table(header: str) -> list[list[str]]:
    """Return the cells of the table in the rules that has this header."""
    _, _, rest = rulebook("CONTRIBUTING.md").partition(f"\n{header}\n|---|---|---|\n")
    lines = rest.partition("\n\n")[0].splitlines()
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines]


def steps(text: str) -> set[tuple[str, str]]:
    """Return the versions in a text such as 0.1.2 → 0.2.0."""
    return set(re.findall(r"(\d+\.\d+\.\d+) → (\d+\.\d+\.\d+)", text))


def test_people_and_bots_have_the_same_rules() -> None:
    rules = rulebook("CONTRIBUTING.md")

    assert rules == rulebook("AGENTS.md")
    assert "type(scope)!: subject" in rules
    assert "Merge commits are exempt" in rules


def test_the_rules_say_what_each_type_does_to_the_version() -> None:
    *plain, breaking = table("| Type | For | Next version |")
    told = {}
    for names, _, effect in plain:
        for name in re.findall(r"`(\w+)`", names):
            told[name] = steps(effect)
            assert told[name] or effect == "no release"

    assert told.keys() == TYPES.keys()
    for name, versions in told.items():
        for old, new in versions or {("0.1.2", None), ("1.2.3", None)}:
            assert next_version(old, [Commit("", f"{name}: x")]) == new
    assert "`!`" in breaking[0]
    assert "`BREAKING CHANGE: `" in breaking[0]
    assert steps(breaking[2])
    for old, new in steps(breaking[2]):
        assert next_version(old, [Commit("", "docs!: x")]) == new
        assert next_version(old, [Commit("", "fix: x\n\nBREAKING CHANGE: y")]) == new


def test_the_rules_say_what_happens_before_version_one() -> None:
    (paragraph,) = re.findall(r"^\*\*As long as .*?(?=\n\n)", rulebook("AGENTS.md"), re.M | re.S)
    text = " ".join(paragraph.split())

    asked = re.findall(r"`(\w+!?)`[^`]*?(\d+\.\d+\.\d+ → \d+\.\d+\.\d+)", text)
    assert {kind for kind, _ in asked} == {"feat", "fix", "feat!"}
    for kind, step in asked:
        old, new = step.split(" → ")
        assert old.startswith("0.")
        assert next_version(old, [Commit("", f"{kind}: x")]) == new


def test_every_rule_is_told_with_an_example_that_breaks_it() -> None:
    told = table("| Rule | Wrong | Right |")

    assert [rule.strip("`") for rule, _, _ in told] == [*RULES]
    for rule, wrong, right in told:
        for example in re.findall(r"`([^`]+)`", wrong):
            message = f"fix: x\n\n{example}" if rule == "`co-author-person`" else example
            assert broken(message) == [rule.strip("`")], example
        for example in re.findall(r"`([^`]+)`", right):
            assert broken(example) == [], example
        assert ("max" in rule) == (f"more than {LIMIT} characters" in wrong)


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
    assert "CONTRIBUTING.md#commit-messages" in pull_request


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


def test_the_service_that_can_make_a_strip_flash_says_so() -> None:
    services = load_json("custom_components/fauxled/strings.json")["services"]

    assert "flash" in services["set_speed"]["description"]


def test_one_run_can_have_all_tests() -> None:
    # There are no packages, so pytest stops at a second file with the same name.
    names = [path.name for path in (ROOT / "tests").rglob("*.py")]

    assert sorted(names) == sorted({*names})


def test_every_decision_record_is_listed_and_checked() -> None:
    records = {f"docs/adr/{path.name}" for path in (ROOT / "docs/adr").iterdir()}
    readme, architecture = ((ROOT / name).read_text() for name in ("README.md", ARCHITECTURE))

    assert records == {name for name in DOCUMENTS if name.startswith("docs/adr/")}
    assert records == set(re.findall(r"^- \[ADR \d{4}\]\((.+?)\)", readme, re.MULTILINE))
    introduction = architecture.partition("## ")[0]
    assert records == {f"docs/{link}" for link in re.findall(r"\]\((adr/.+?)\)", introduction)}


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
