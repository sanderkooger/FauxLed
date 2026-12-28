"""All effects that a strip can show, in the order in which people see them, and their names.

Solid comes first: it is plain light, which any lights can show. All others are native effects, made
of fades, which ``fauxled.native`` describes and ``fauxled.planner`` gives to the lamps.

An effect has a code, which is what a strip saves, and a name for people. FauxLed once had many more
effects. Their names lead nowhere now, but strips have saved their codes. docs/adr/0024 says what
becomes of those.
"""

from collections.abc import Mapping
from types import MappingProxyType

from fauxled.effect import SOLID, EffectSpec
from fauxled.effects import EFFECTS
from fauxled.native import NativeSpec
from fauxled.natives import NATIVES

type Spec = EffectSpec | NativeSpec

CATALOGUE: Mapping[str, Spec] = MappingProxyType({**EFFECTS, **NATIVES})

# All names that lead to an effect, in small letters.
NAMES: Mapping[str, str] = MappingProxyType(
    {spec.name.casefold(): code for code, spec in CATALOGUE.items()}
)

# How the effects that are gone were saved: with one of WLED's codes, under a name with the prefix
# that WLED's effects had here, or with the code of a native effect.
_GONE = ("FX_MODE_", "L-", "FAUXLED_")


def named(name: str) -> Spec:
    """Return the effect with a name, in any case; raises ``ValueError`` if there is none."""
    if (code := NAMES.get(name.casefold())) is None:
        raise ValueError(f"there is no effect {name!r}")
    return CATALOGUE[code]


def find(effect: object) -> Spec:
    """Return the effect with a code or a name; raises ``ValueError`` if there is none."""
    if isinstance(effect, str):
        code = NAMES.get(effect.casefold(), effect)
        if code in CATALOGUE:
            return CATALOGUE[code]
    raise ValueError(f"there is no effect {effect!r}")


def is_gone(effect: object) -> bool:
    """Return whether a strip can have saved this for an effect that FauxLed does not have now."""
    return (
        isinstance(effect, str)
        and effect.upper().startswith(_GONE)
        and NAMES.get(effect.casefold(), effect) not in CATALOGUE
    )


def find_saved(effect: object) -> Spec:
    """Return the effect for what a strip has saved, which is Solid if that effect is gone.

    So a strip keeps its colours, its playlist and all the rest. Raises ``ValueError`` for whatever
    has never been an effect.
    """
    return CATALOGUE[SOLID] if is_gone(effect) else find(effect)
