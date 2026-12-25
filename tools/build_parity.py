"""Write down how far FauxLed is with each of WLED's effects.

    uv run python tools/build_parity.py

The status of an effect follows from the effects manifest and from the effects that are registered,
so run this after adding one. It writes the parity manifest, src/fauxled/data/parity.json, and the
table in docs/parity.md.
"""

import json
from pathlib import Path

from fauxled.effects import EFFECTS
from fauxled.manifest import Effect, load_effects

ROOT = Path(__file__).parents[1]
MANIFEST = ROOT / "src" / "fauxled" / "data" / "parity.json"
DOCUMENT = ROOT / "docs" / "parity.md"
START = "<!-- tools/build_parity.py writes the table from here -->"
END = "<!-- to here -->"

ORDER = ("implemented", "planned", "partial", "out_of_scope")


def status(effect: Effect) -> tuple[str, str | None]:
    """Return the status of an effect, and the reason if one is needed."""
    if effect.code in EFFECTS:
        return "implemented", None
    if effect.category == "copy":
        return "out_of_scope", "copy-segment"
    if effect.dimension == 2:
        return "out_of_scope", "2d"
    if {"v", "f"} & set(effect.flags_raw or ""):  # it listens to the volume or the frequencies
        return "out_of_scope", "audio"
    if effect.category == "particle":
        return "partial", "particle"
    return "planned", None if effect.dimension == 1 else "undetermined-dimension"


def manifest() -> str:
    """Return the text of the parity manifest, in the same form as the other manifests."""
    entries = []
    for effect in load_effects():
        state, reason = status(effect)
        entries.append(
            {"code": effect.code, "name": effect.name, "status": state, "reason": reason}
        )
    return json.dumps({"effects": entries}, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def updated(document: str) -> str:
    """Return the text of the document with a new table between its markers."""
    before, start, rest = document.partition(START)
    _, end, after = rest.partition(END)
    if not start or not end:
        raise ValueError(f"a marker is missing: {START} or {END}")
    return f"{before}{START}\n\n{_table()}\n\n{END}{after}"


def _table() -> str:
    names: dict[tuple[str, str | None], list[str]] = {}
    for effect in load_effects():
        names.setdefault(status(effect), []).append(effect.name)
    lines = ["| Status | Reason | Effects | Names |", "|---|---|---|---|"]
    # The largest group first where a status has several reasons.
    for (state, reason), group in sorted(
        names.items(), key=lambda item: (ORDER.index(item[0][0]), -len(item[1]))
    ):
        why = f"`{reason}`" if reason else ""
        lines.append(f"| `{state}` | {why} | {len(group)} | {', '.join(group)} |")
    return "\n".join(lines)


def main() -> None:
    """Write both files."""
    MANIFEST.write_text(manifest(), encoding="utf-8")
    DOCUMENT.write_text(updated(DOCUMENT.read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    main()
