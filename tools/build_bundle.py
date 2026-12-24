"""Pack the integration and the core into one zip, the way HACS installs FauxLed.

    uv run python tools/build_bundle.py --out dist/fauxled.zip

The zip holds the files of custom_components/fauxled, with the core in the directory ``core``. The
repository itself has no such copy; see docs/adr/0002-shipping-the-core.md.
"""

import argparse
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import fauxled

ROOT = Path(__file__).parents[1]
INTEGRATION = ROOT / "custom_components" / "fauxled"
CORE = ROOT / "src" / "fauxled"


class BundleError(Exception):
    """The repository is not in a state that can be released."""


def build(out: Path) -> Path:
    """Write the zip and return its path."""
    version = json.loads((INTEGRATION / "manifest.json").read_text(encoding="utf-8"))["version"]
    if version != fauxled.__version__:
        raise BundleError(f"manifest.json has version {version}, the core {fauxled.__version__}")

    files = _files_in(INTEGRATION)
    if any(name.startswith("core/") for name in files):
        raise BundleError(f"{INTEGRATION / 'core'} hides the real core; remove it")
    files |= {f"core/{name}": path for name, path in _files_in(CORE).items()}
    files |= {name: ROOT / name for name in ("LICENSE", "NOTICE")}

    out.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(out, "w", ZIP_DEFLATED) as bundle:
        for name, path in sorted(files.items()):
            entry = ZipInfo(name)  # with a fixed date, so equal files make an equal zip
            entry.external_attr = 0o644 << 16
            bundle.writestr(entry, path.read_bytes(), ZIP_DEFLATED)
    return out


def _files_in(directory: Path) -> dict[str, Path]:
    """Return the files below a directory by their relative path, without Python's caches."""
    return {
        path.relative_to(directory).as_posix(): path
        for path in directory.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and not path.name.startswith(".")
    }


def main(argv: list[str] | None = None) -> int:
    """Build the zip for the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "fauxled.zip")
    parser.add_argument("--tag", help="the git tag of the release, which has to match the version")
    args = parser.parse_args(argv)
    try:
        if args.tag not in (None, f"v{fauxled.__version__}"):
            raise BundleError(f"the tag is {args.tag}, but the version is {fauxled.__version__}")
        print(build(args.out))
    except BundleError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
