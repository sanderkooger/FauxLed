"""The release zip: the integration with the core inside, usable without this repository."""

import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import build_bundle
import pytest
from build_bundle import BundleError, build, main

import fauxled

ROOT = Path(__file__).parents[1]

# Runs in an empty directory and without the core of the checkout, like in Home Assistant.
USE_IT = """
import sys
sys.path.remove(sys.argv[1])  # the core of the checkout
sys.path.insert(0, "config")

from custom_components.fauxled import config_flow, diagnostics, light, sensor
import fauxled
from fauxled.engine import Strip

print(fauxled.__file__, light.EFFECT_NAMES, len(light.PALETTE_NAMES))
print(Strip(["light.a"]).advance(0).colors[0])
"""


@pytest.fixture(scope="module")
def bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build(tmp_path_factory.mktemp("dist") / "fauxled.zip")


def test_the_zip_holds_the_integration_the_core_and_the_licence(bundle: Path) -> None:
    names = ZipFile(bundle).namelist()

    assert {
        "manifest.json",
        "__init__.py",
        "translations/en.json",
        "brand/icon.png",
        "www/fauxled-card.js",
        "core/__init__.py",
        "core/effects/solid.py",
        "core/natives/runner_wave.py",
        "core/data/palettes.json",
        "LICENSE",
        "NOTICE",
    } <= set(names)
    assert names == sorted(set(names))
    assert not [name for name in names if "__pycache__" in name or name.startswith((".", "/"))]


def test_every_file_is_the_one_in_the_repository(bundle: Path) -> None:
    with ZipFile(bundle) as contents:
        for name in contents.namelist():
            origins = {
                ROOT / "custom_components/fauxled" / name,
                ROOT / "src/fauxled" / name.removeprefix("core/"),
                ROOT / name,
            }
            packed = contents.read(name)
            assert any(path.is_file() and path.read_bytes() == packed for path in origins), name


def test_the_zip_works_without_the_repository(bundle: Path, tmp_path: Path) -> None:
    installed = tmp_path / "config" / "custom_components" / "fauxled"
    ZipFile(bundle).extractall(installed)

    run = subprocess.run(
        [sys.executable, "-P", "-W", "ignore", "-c", USE_IT, str(ROOT / "src")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert run.returncode == 0, run.stderr
    first, second = run.stdout.splitlines()
    assert "config/custom_components/fauxled/core/__init__.py ['Solid', 'Aurora (native)'" in first
    assert first.endswith("74")
    assert second == "RGB(red=255, green=139, blue=22)"


def test_the_source_code_alone_says_what_is_missing(tmp_path: Path) -> None:
    installed = tmp_path / "config" / "custom_components"
    installed.mkdir(parents=True)
    (installed / "fauxled").symlink_to(ROOT / "custom_components/fauxled")

    run = subprocess.run(
        [sys.executable, "-P", "-c", USE_IT, str(ROOT / "src")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert run.returncode != 0
    assert "Install FauxLed from fauxled.zip" in run.stderr


def test_the_same_files_give_the_same_zip(bundle: Path, tmp_path: Path) -> None:
    assert build(tmp_path / "again.zip").read_bytes() == bundle.read_bytes()


def test_the_command_writes_the_zip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "new" / "fauxled.zip"

    assert main(["--out", str(out), "--tag", f"v{fauxled.__version__}"]) == 0
    assert out.exists()
    assert str(out) in capsys.readouterr().out


def test_a_tag_that_does_not_match_the_version_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "fauxled.zip"

    assert main(["--out", str(out), "--tag", "v9.9.9"]) == 1
    assert not out.exists()
    assert "v9.9.9" in capsys.readouterr().err


def test_versions_that_differ_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fauxled, "__version__", "9.9.9")

    with pytest.raises(BundleError, match=r"9\.9\.9"):
        build(tmp_path / "fauxled.zip")


def test_a_copy_of_the_core_in_the_integration_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copied = tmp_path / "fauxled"
    (copied / "core").mkdir(parents=True)
    (copied / "core" / "__init__.py").touch()
    manifest = {"version": fauxled.__version__}
    (copied / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(build_bundle, "INTEGRATION", copied)

    with pytest.raises(BundleError, match="core"):
        build(tmp_path / "fauxled.zip")
