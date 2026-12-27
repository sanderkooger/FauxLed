"""The strip as a light entity."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import fields, replace
from datetime import timedelta
from typing import Any, Literal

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

from fauxled.catalogue import CATALOGUE, named
from fauxled.color import RGB, ColorTemperature, rgb_to_temperature, temperature_to_rgb
from fauxled.effect import SOLID, from_json, plain_white
from fauxled.engine import Strip
from fauxled.native import Motion, UnfitError
from fauxled.natives import NATIVES
from fauxled.playlist import Entry, Playlist

from .adapters import COLOR_MODES
from .const import DOMAIN, EFFECT_NAMES, PALETTE_NAMES
from .fixture import SOFT
from .runtime import FauxLedConfigEntry

PARALLEL_UPDATES = 0  # nothing here waits for a device, and the lights have their own pace


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FauxLedConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the light of a strip."""
    async_add_entities([StripLight(entry)])


class StripLight(LightEntity, RestoreEntity):
    """A strip that can be used like any other light.

    What it advertises is honest about the lights behind it: colour if one of them can show colour,
    colour temperature if one of them has whites of a temperature, and only brightness if none of
    them has either. Colour means RGB, because that is what WLED's colour selectors hold, so no
    conversion can change what the user chose. While the colour has no influence on what is shown,
    the strip says that only its brightness can be adjusted.

    With both, a temperature stands for plain white light: the effect Solid in that white. It is the
    only look that is reported as a temperature (ADR 0010).
    """

    _attr_has_entity_name = True
    _attr_name = None  # it is the device, so it takes the name of the strip
    _attr_should_poll = False
    _attr_translation_key = "strip"
    _attr_supported_features = LightEntityFeature.EFFECT | LightEntityFeature.TRANSITION
    _attr_effect_list = EFFECT_NAMES
    _unrecorded_attributes = frozenset(
        {
            "controls",
            "members",
            "palette_list",
            "playlist",
            "unsuitable_effects",
            "unsuitable_reasons",
        }
    )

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
        modes = {ColorMode.RGB} if any(c.mode in COLOR_MODES for c in capabilities) else set()
        if whites := [c for c in capabilities if c.white is not None]:
            modes.add(ColorMode.COLOR_TEMP)
            self._attr_min_color_temp_kelvin = min(c.min_kelvin for c in whites)
            self._attr_max_color_temp_kelvin = max(c.max_kelvin for c in whites)

        spec = CATALOGUE[look["effect"]]
        palette = PALETTE_NAMES[look["palette"]]
        shown = dict(spec.controls)
        first: RGB | ColorTemperature = from_json(look["color1"])
        if isinstance(first, ColorTemperature):
            color, kelvin = temperature_to_rgb(first).color, first.kelvin
        else:
            color, kelvin = first, rgb_to_temperature(first).color.kelvin
        plain = plain_white(look["effect"], first) is not None
        if "color1" not in shown and not ("palette" in shown and palette.startswith("* Color")):
            mode = ColorMode.BRIGHTNESS
        elif whites and (plain or ColorMode.RGB not in modes):
            mode = ColorMode.COLOR_TEMP
        else:
            mode = ColorMode.RGB if ColorMode.RGB in modes else ColorMode.BRIGHTNESS
        playlist = look["playlist"]
        unfit = {native.name: runtime.unfit(native.code) for native in NATIVES.values()}
        refused = {name: str(runtime.refusal(err)) for name, err in unfit.items() if err}

        self._attr_available = any(fixture.ready for fixture in runtime.fixtures)
        self._attr_is_on = runtime.on
        self._attr_supported_color_modes = modes or {ColorMode.BRIGHTNESS}
        self._attr_color_mode = mode
        self._attr_brightness = runtime.brightness
        self._attr_rgb_color = color
        self._attr_color_temp_kelvin = self._in_range(kelvin) if whites else None
        self._attr_effect = spec.name
        self._attr_extra_state_attributes = {
            "speed": look["speed"],
            "master_speed": look["master_speed"],
            "intensity": look["intensity"],
            "palette": palette,
            "colors": [list(color), look["color2"], look["color3"]],
            **{name: look[name] for name in ("custom1", "custom2", "custom3")},
            **{name: look[name] for name in ("check1", "check2", "check3")},
            **{control.name: look[control.name] for control in fields(Motion)},
            "controls": shown,
            "playlist": playlist and list(map(_as_asked_for, playlist["entries"])),
            "playlist_entry": playlist and playlist["entry"] % len(playlist["entries"]) + 1,
            "delivery_mode": runtime.delivery_mode_now,
            "palette_list": PALETTE_NAMES,
            "unsuitable_effects": [*refused],
            "unsuitable_reasons": refused,
            "members": [{"entity_id": f.entity_id, "name": f.name} for f in runtime.fixtures],
        }

    def _in_range(self, kelvin: int) -> int:
        """Return the nearest temperature that one of the lights can show."""
        return min(max(kelvin, self.min_color_temp_kelvin), self.max_color_temp_kelvin)

    # --- on and off -------------------------------------------------------------------------------

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the strip on, or change it while it is on."""
        fade: float | None = kwargs.get(ATTR_TRANSITION)
        effect: str | None = kwargs.get(ATTR_EFFECT)
        code = None if effect is None else _effect_code(effect)
        color: tuple[int, int, int] | None = kwargs.get(ATTR_RGB_COLOR)
        first: RGB | ColorTemperature | None = None if color is None else RGB(*color)
        if (kelvin := kwargs.get(ATTR_COLOR_TEMP_KELVIN)) is not None:
            first = ColorTemperature(self._in_range(kelvin))
            # Next to colours, a temperature by itself means plain white light. Lights that have
            # only whites have no other colour for an effect, so there it goes on in the new one.
            if code is None and ColorMode.RGB in (self.supported_color_modes or ()):
                code = SOLID
        select = None if code is None else _selection(code, restart=not self._runtime.on)

        def change(strip: Strip) -> None:
            if select is not None:
                select(strip)
            if first is not None:
                strip.settings = replace(strip.settings, color1=first)

        await self._runtime.async_change(change, fade)
        self._runtime.async_turn_on(kwargs.get(ATTR_BRIGHTNESS), fade)
        self._runtime.async_tell()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the strip and its lights off."""
        await self._runtime.async_turn_off(kwargs.get(ATTR_TRANSITION))

    # --- services ---------------------------------------------------------------------------------
    # They change what the strip shows, and leave a strip that is off, off.

    async def async_set_effect(self, effect: str) -> None:
        """Show another effect."""
        await self._change(_selection(_effect_code(effect)))

    async def async_next_effect(self) -> None:
        """Show the next entry of the playlist, or else the effect that follows in the list."""
        await self._change(_step(1))

    async def async_previous_effect(self) -> None:
        """Show the entry before in the playlist, or else the effect before in the list."""
        await self._change(_step(-1))

    async def async_set_speed(self, **speeds: float) -> None:
        """Change the speed of the effect, of the whole strip, or both."""
        await self._set(("speed", "master_speed"), speeds)

    async def async_set_intensity(self, intensity: int) -> None:
        """Change the second control of the effect; what it does depends on the effect."""
        await self._runtime.async_set(intensity=intensity)

    async def async_set_palette(self, palette: str) -> None:
        """Take the colours from another palette, given by name or by WLED's ID."""
        await self._runtime.async_set(palette=_palette_id(palette))

    async def async_set_colors(self, **colors: tuple[int, int, int]) -> None:
        """Change some of the three colours of the strip."""
        await self._set(("color1", "color2", "color3"), colors)

    async def async_set_custom_sliders(self, **sliders: int) -> None:
        """Change some of the sliders that mean something else in every effect."""
        await self._set(("custom1", "custom2", "custom3"), sliders)

    async def async_set_checkboxes(self, **checkboxes: bool) -> None:
        """Turn options of the effect on or off."""
        await self._set(("check1", "check2", "check3"), checkboxes)

    async def async_start_playlist(
        self, entries: list[dict[str, Any]], repeat: int, transition: float = SOFT
    ) -> None:
        """Show one look after another, each for a while."""
        playlist = Playlist(tuple(map(_playlist_entry, entries)), repeat, transition * 1000)
        await self._change(lambda strip: strip.play(playlist), transition)

    async def async_stop_playlist(self) -> None:
        """Stay on the entry that is on now."""
        await self._change(lambda strip: strip.play(None))

    async def async_self_test(
        self, duration: timedelta, effects: Iterable[str] | None = None
    ) -> dict[str, Any]:
        """Play every effect, or only some, for a while and return how the lights coped (H8).

        Without a choice, effects that do not suit the strip are left out.
        """
        if effects is None:
            codes = [code for code in CATALOGUE if self._runtime.unfit(code) is None]
        else:
            codes = list(dict.fromkeys(map(_effect_code, effects)))
        return await self._runtime.async_self_test(codes, duration.total_seconds())

    async def _set(self, names: Sequence[str], given: Mapping[str, Any]) -> None:
        """Change those of the named controls that were given; one is the least."""
        if not given:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="nothing_given",
                translation_placeholders={"fields": ", ".join(names)},
            )
        await self._runtime.async_set(**_settings(given))

    async def _change(self, change: Callable[[Strip], None], fade: float | None = None) -> None:
        await self._runtime.async_change(change, fade)
        self._runtime.async_tell()


def _selection(code: str, *, restart: bool = False) -> Callable[[Strip], None]:
    """Return a change that starts an effect.

    If it is the active one already, it goes on: scenes choose it every time. With ``restart``, it
    begins again. That is for a strip that was off, so that Sunrise works every morning. A playlist
    ends in any case, or it would soon show something else than what the user has chosen.
    """

    def select(strip: Strip) -> None:
        if strip.effect != code:
            strip.select(code)
        elif restart:
            strip.restart()
        else:
            strip.play(None)

    return select


def _step(step: Literal[1, -1]) -> Callable[[Strip], None]:
    """Return a change that goes on to the next effect, or back to the one before.

    Effects that do not suit the strip are left out.
    """

    def go(strip: Strip) -> None:
        if strip.playlist is not None:
            strip.skip(step)
            return
        codes = [*CATALOGUE]
        place = codes.index(strip.effect)
        while True:
            place = (place + step) % len(codes)
            try:
                strip.select(codes[place])
            except UnfitError:
                continue
            return

    return go


def _settings(given: Mapping[str, Any]) -> dict[str, Any]:
    """Return the fields of a service as settings of the core."""
    settings = {
        name: RGB(*value) if name.startswith("color") else value for name, value in given.items()
    }
    if "palette" in given:
        settings["palette"] = _palette_id(given["palette"])
    return settings


def _playlist_entry(asked_for: Mapping[str, Any]) -> Entry:
    """Return an entry of a playlist as the core wants it."""
    controls = dict(asked_for)
    effect: str = controls.pop("effect")
    duration: timedelta = controls.pop("duration")
    ms = round(duration.total_seconds() * 1000)
    return Entry(_effect_code(effect), ms, _settings(controls))


def _as_asked_for(saved: Mapping[str, Any]) -> dict[str, Any]:
    """Return an entry of a playlist the way a user writes it, from the state of the strip."""
    controls = dict(saved)
    effect, ms = CATALOGUE[controls.pop("effect")].name, controls.pop("ms")
    if "palette" in controls:
        controls["palette"] = PALETTE_NAMES[controls["palette"]]
    return {"effect": effect, "duration": ms / 1000, **controls}


def _effect_code(name: str) -> str:
    """Return the code of an effect, for its name or an alias in any case.

    Scenes and automations from before the prefix have the aliases (docs/adr/0020).
    """
    try:
        return named(name).code
    except ValueError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_effect",
            translation_placeholders={"effect": name},
        ) from err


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
