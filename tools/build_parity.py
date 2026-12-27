"""Write down how far FauxLed is with each effect, and what it is called.

    uv run python tools/build_parity.py

The status of an effect follows from the effects manifest and from the effects that are registered,
so run this after adding one of either family. It writes the parity manifest,
src/fauxled/data/parity.json, and the tables in docs/parity.md.
"""

import json
from pathlib import Path

from fauxled.effect import PREFIX, SOLID, shown
from fauxled.effects import EFFECTS
from fauxled.manifest import Effect, load_effects
from fauxled.natives import NATIVES

ROOT = Path(__file__).parents[1]
MANIFEST = ROOT / "src" / "fauxled" / "data" / "parity.json"
DOCUMENT = ROOT / "docs" / "parity.md"
START = "<!-- tools/build_parity.py writes the tables from here -->"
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
    return "planned", None if effect.dimension == 1 else "undetermined-dimension"


def manifest() -> str:
    """Return the text of the parity manifest, in the same form as the other manifests.

    The families follow each other as in the list that people see. The effects of WLED keep WLED's
    order, in which Solid is the first.
    """
    solid, *others = map(_entry, load_effects())
    native = [
        {
            "code": spec.code,
            "name": spec.name,
            "family": "native",
            "shown": spec.name,
            "status": "implemented",
            "reason": None,
        }
        for spec in NATIVES.values()
    ]
    effects = [solid, *native, *others]
    return json.dumps({"effects": effects}, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _entry(effect: Effect) -> dict[str, str | None]:
    state, reason = status(effect)
    return {
        "code": effect.code,
        "name": effect.name,
        "family": "solid" if effect.code == SOLID else "wled",
        "shown": shown(effect),
        "status": state,
        "reason": reason,
    }


def updated(document: str) -> str:
    """Return the text of the document with new tables between its markers."""
    before, start, rest = document.partition(START)
    _, end, after = rest.partition(END)
    if not start or not end:
        raise ValueError(f"a marker is missing: {START} or {END}")
    return f"{before}{START}\n\n{_families()}\n\n{_table()}\n\n{END}{after}"


def _families() -> str:
    example = shown(next(effect for effect in load_effects() if effect.name == "Rainbow"))
    rows = [
        ("solid", 1, "Solid"),
        ("native", len(NATIVES), ", ".join(spec.name for spec in NATIVES.values())),
        ("wled", len(EFFECTS) - 1, f"`{PREFIX}` and WLED's name, as in {example}"),
    ]
    lines = ["| Family | Effects | Names in the list |", "|---|---|---|"]
    return "\n".join([*lines, *(f"| `{family}` | {n} | {names} |" for family, n, names in rows)])


def _table() -> str:
    names: dict[tuple[str, str | None], list[str]] = {}
    for effect in load_effects():
        names.setdefault(status(effect), []).append(effect.name)
    lines = ["| Status | Reason | Effects | WLED's names |", "|---|---|---|---|"]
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
