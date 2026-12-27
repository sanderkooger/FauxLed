"""All effects that a strip can show, in the order in which people see them, and their names.

There are two families. The effects of WLED are frames, which ``fauxled.effect`` draws. The native
ones are fades, which ``fauxled.native`` describes and ``fauxled.planner`` gives to the lamps.

An effect has a code, which is what a strip saves, and a name for people. WLED's effects answer to
WLED's names as well. Those were their names here before they got the prefix, so they are in
people's automations and scenes. docs/adr/0020 has the rules.
"""

from collections.abc import Mapping
from types import MappingProxyType

from fauxled.effect import SOLID, EffectSpec, listed
from fauxled.effects import EFFECTS
from fauxled.native import NativeSpec
from fauxled.natives import NATIVES

type Spec = EffectSpec | NativeSpec

# Solid is plain light, which both families would show in the same way. It stays the first.
_SPECS: tuple[Spec, ...] = (
    EFFECTS[SOLID],
    *NATIVES.values(),
    *(EFFECTS[entry.code] for entry in listed(spec.meta for spec in EFFECTS.values())[1:]),
)
CATALOGUE: Mapping[str, Spec] = MappingProxyType({spec.code: spec for spec in _SPECS})

# The names that stay valid for ever although nobody sees them, and the codes of their effects.
ALIASES: Mapping[str, str] = MappingProxyType(
    {spec.meta.name: code for code, spec in EFFECTS.items() if spec.meta.name != spec.name}
)
# All names that lead to an effect, in small letters.
NAMES: Mapping[str, str] = MappingProxyType(
    {alias.casefold(): code for alias, code in ALIASES.items()}
    | {spec.name.casefold(): code for code, spec in CATALOGUE.items()}
)


def named(name: str) -> Spec:
    """Return the effect with a name or an alias, in any case.

    Raises ``ValueError`` if there is none.
    """
    if (code := NAMES.get(name.casefold())) is None:
        raise ValueError(f"there is no effect {name!r}")
    return CATALOGUE[code]


def find(effect: object) -> Spec:
    """Return the effect with a code; raises ``ValueError`` if there is none.

    This is for what was saved. That has codes, but whatever has a name or an alias instead is
    understood too.
    """
    if isinstance(effect, str):
        code = NAMES.get(effect.casefold(), effect)
        if code in CATALOGUE:
            return CATALOGUE[code]
    raise ValueError(f"effect {effect} is not implemented")
