"""The strip as a light entity."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ATTR_TRANSITION,
    LightEntity,
)
from homeassistant.components.light.const import ColorMode, LightEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoredExtraData, RestoreEntity

from fauxled.color import RGB, ColorTemperature, rgb_to_temperature, temperature_to_rgb
from fauxled.effect import controls
from fauxled.effects import EFFECTS
from fauxled.engine import Strip
from fauxled.manifest import load_palettes

from .adapters import COLOR_MODES
from .const import DOMAIN
from .runtime import FauxLedConfigEntry

PARALLEL_UPDATES = 0  # nothing here waits for a device, and the lights have their own pace

# WLED's names, from the manifest and the registry of effects.
EFFECT_CODES = {spec.meta.name: code for code, spec in EFFECTS.items()}
EFFECT_NAMES = sorted(EFFECT_CODES)
PALETTE_NAMES = [palette.name for palette in load_palettes()]  # the position is WLED's ID


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FauxLedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the light of a strip."""
    async_add_entities([StripLight(entry)])


class StripLight(LightEntity, RestoreEntity):
    """A strip that can be used like any other light.

    What it advertises is honest about the lights behind it: colour if at least one of them can show
    colour, else colour temperature, else brightness. Colour means RGB, because that is what WLED's
    colour selectors hold, so no conversion can change what the user chose. While the colour has no
    influence on what is shown, the strip says that only its brightness can be adjusted.
    """

    _attr_has_entity_name = True
    _attr_name = None  # it is the device, so it takes the name of the strip
    _attr_should_poll = False
    _attr_translation_key = "strip"
    _attr_supported_features = LightEntityFeature.EFFECT | LightEntityFeature.TRANSITION
    _attr_effect_list = EFFECT_NAMES
    _unrecorded_attributes = frozenset({"palette_list"})

    def __init__(self, entry: FauxLedConfigEntry) -> None:
        """Describe the strip."""
        self._runtime = entry.runtime_data
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="FauxLed",
            model=f"Strip of {len(self._runtime.fixtures)} lights",
            entry_type=DeviceEntryType.SERVICE,
        )
        self._describe()

    async def async_added_to_hass(self) -> None:
        """Go on with what the strip did before the restart (S9)."""
        await super().async_added_to_hass()
        if (saved := await self.async_get_last_extra_data()) is not None:
            await self._runtime.async_restore(saved.as_dict())
        self.async_on_remove(self._runtime.async_listen(self._refresh))
        self._describe()

    @property
    def extra_restore_state_data(self) -> RestoredExtraData:
        """Return what has to survive a restart."""
        return RestoredExtraData(self._runtime.saved)

    # --- state ------------------------------------------------------------------------------------

    @callback
    def _refresh(self) -> None:
        self._describe()
        self.async_write_ha_state()

    def _describe(self) -> None:
        """Bring the state up to date with the strip."""
        runtime, look = self._runtime, self._runtime.look
        capabilities = [f.capabilities for f in runtime.fixtures if f.capabilities is not None]
        whites = [c for c in capabilities if c.mode == ColorMode.COLOR_TEMP]
        if any(c.mode in COLOR_MODES for c in capabilities):
            mode = ColorMode.RGB
        elif whites:
            mode = ColorMode.COLOR_TEMP
            self._attr_min_color_temp_kelvin = min(c.min_kelvin for c in whites)
            self._attr_max_color_temp_kelvin = max(c.max_kelvin for c in whites)
        else:
            mode = ColorMode.BRIGHTNESS

        spec = EFFECTS[look["effect"]]
        palette = PALETTE_NAMES[look["palette"]]
        shown = controls(spec.meta).keys() - spec.idle
        colorful = "color1" in shown or palette.startswith("* Color")
        red, green, blue = look["color1"]

        self._attr_available = any(fixture.ready for fixture in runtime.fixtures)
        self._attr_is_on = runtime.on
        self._attr_supported_color_modes = {mode}
        self._attr_color_mode = mode if colorful else ColorMode.BRIGHTNESS
        self._attr_brightness = runtime.brightness
        self._attr_rgb_color = (red, green, blue)
        self._attr_color_temp_kelvin = rgb_to_temperature(RGB(red, green, blue)).color.kelvin
        self._attr_effect = spec.meta.name
        self._attr_extra_state_attributes = {
            "speed": look["speed"],
            "master_speed": look["master_speed"],
            "intensity": look["intensity"],
            "palette": palette,
            "colors": [look["color1"], look["color2"], look["color3"]],
            "palette_list": PALETTE_NAMES,
        }

    # --- on and off -------------------------------------------------------------------------------

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the strip on, or change it while it is on."""
        fade: float | None = kwargs.get(ATTR_TRANSITION)
        effect: str | None = kwargs.get(ATTR_EFFECT)
        runs = self._runtime.on
        select = None if effect is None else _selection(_effect_code(effect), restart=not runs)
        color: tuple[int, int, int] | None = kwargs.get(ATTR_RGB_COLOR)
        if (kelvin := kwargs.get(ATTR_COLOR_TEMP_KELVIN)) is not None:
            color = temperature_to_rgb(ColorTemperature(kelvin)).color

        def change(strip: Strip) -> None:
            if select is not None:
                select(strip)
            if color is not None:
                strip.settings = replace(strip.settings, color1=RGB(*color))

        await self._runtime.async_change(change, fade)
        self._runtime.async_turn_on(kwargs.get(ATTR_BRIGHTNESS), fade)
        self._refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the strip and its lights off."""
        await self._runtime.async_turn_off(kwargs.get(ATTR_TRANSITION))

    # --- services ---------------------------------------------------------------------------------
    # They change what the strip shows, and leave a strip that is off, off.

    async def async_set_effect(self, effect: str) -> None:
        """Show another effect."""
        await self._change(_selection(_effect_code(effect)))

    async def async_next_effect(self) -> None:
        """Show the effect that follows in the list."""
        place = EFFECT_NAMES.index(EFFECTS[self._runtime.look["effect"]].meta.name)
        await self.async_set_effect(EFFECT_NAMES[(place + 1) % len(EFFECT_NAMES)])

    async def async_set_speed(
        self, speed: int | None = None, master_speed: float | None = None
    ) -> None:
        """Change the speed of the effect, of the whole strip, or both."""
        if speed is None and master_speed is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_speed")

        def change(strip: Strip) -> None:
            if speed is not None:
                strip.settings = replace(strip.settings, speed=speed)
            if master_speed is not None:
                strip.master_speed = master_speed

        await self._change(change)

    async def async_set_intensity(self, intensity: int) -> None:
        """Change the second control of the effect; what it does depends on the effect."""
        await self._set(intensity=intensity)

    async def async_set_palette(self, palette: str) -> None:
        """Take the colours from another palette, given by name or by WLED's ID."""
        await self._set(palette=_palette_id(palette))

    async def async_self_test(self) -> dict[str, Any]:
        """Play every effect for a moment and return how the lights coped (H8)."""
        return await self._runtime.async_self_test()

    async def _set(self, **settings: Any) -> None:
        def change(strip: Strip) -> None:
            strip.settings = replace(strip.settings, **settings)

        await self._change(change)

    async def _change(self, change: Callable[[Strip], None]) -> None:
        await self._runtime.async_change(change)
        self._refresh()


def _selection(code: str, *, restart: bool = False) -> Callable[[Strip], None]:
    """Return a change that starts an effect.

    If it is the active one already, it goes on: scenes choose it every time. With ``restart``, it
    begins again. That is for a strip that was off, so that Sunrise works every morning.
    """

    def select(strip: Strip) -> None:
        if strip.effect != code:
            strip.select(code)
        elif restart:
            strip.restart()

    return select


def _effect_code(name: str) -> str:
    """Return WLED's code for an effect, whatever the case of its name."""
    for known, code in EFFECT_CODES.items():
        if known.casefold() == name.casefold():
            return code
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="unknown_effect",
        translation_placeholders={"effect": name},
    )


def _palette_id(palette: str) -> int:
    """Return WLED's ID of a palette, for its name in any case or for the ID itself."""
    names = [name.casefold() for name in PALETTE_NAMES]
    if palette.casefold() in names:
        return names.index(palette.casefold())
    if palette.isdecimal() and int(palette) < len(names):
        return int(palette)
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="unknown_palette",
        translation_placeholders={"palette": palette},
    )
