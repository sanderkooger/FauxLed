"""The effects that are made of frames. Solid is the only one that is left (docs/adr/0024)."""

from collections.abc import Mapping
from types import MappingProxyType

from fauxled.effect import EffectSpec
from fauxled.effects import solid

EFFECTS: Mapping[str, EffectSpec] = MappingProxyType({solid.SPEC.code: solid.SPEC})
