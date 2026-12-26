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
CONF_DELIVERY_MODE = "delivery_mode"

MIN_FRAME_RATE, MAX_FRAME_RATE = 1, 60  # the slider's ends; 60 is for tests (docs/adr/0012)
DEFAULT_FRAME_RATE = 10  # what a strip starts at (docs/adr/0008)

# What a light has to do before it gets its next command (docs/adr/0011): to answer the last one,
# or nothing, once Home Assistant has accepted that. The first is the usual one.
READBACK, SEND_ONLY = "readback", "send_only"
DELIVERY_MODES = [READBACK, SEND_ONLY]

# WLED's names, from the manifest and the registry of effects, and in the order of every list.
EFFECT_CODES = {meta.name: meta.code for meta in listed(spec.meta for spec in EFFECTS.values())}
EFFECT_NAMES = list(EFFECT_CODES)
PALETTE_NAMES = [palette.name for palette in load_palettes()]  # the position is WLED's ID
