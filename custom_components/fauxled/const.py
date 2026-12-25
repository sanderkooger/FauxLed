"""Names that several modules of the integration share."""

from fauxled.effect import listed
from fauxled.effects import EFFECTS
from fauxled.manifest import load_palettes

DOMAIN = "fauxled"

# The options of a config entry. The order of the fixtures is the order of the pixels (R3).
CONF_FIXTURES = "fixtures"
CONF_CALIBRATION = "calibration"
CONF_BRIGHTNESS = "brightness"
CONF_TRANSITION = "transition"
CONF_FRAME_RATE = "frame_rate"  # in frames per second

MIN_FRAME_RATE, MAX_FRAME_RATE = 1, 10  # the highest is also the usual one (docs/adr/0008)

# WLED's names, from the manifest and the registry of effects, and in the order of every list.
EFFECT_CODES = {meta.name: meta.code for meta in listed(spec.meta for spec in EFFECTS.values())}
EFFECT_NAMES = list(EFFECT_CODES)
PALETTE_NAMES = [palette.name for palette in load_palettes()]  # the position is WLED's ID
