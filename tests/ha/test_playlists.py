"""Playlists in Home Assistant: starting, stepping through, ending and remembering them (H3)."""

from typing import Any

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError

from fakes import SELF_TEST, FakeLight, FakeTime, add_strip, call, control
from harness import async_capture_events, mock_restore_cache_with_extra_data

RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
SIGNALS = [
    {"effect": "Solid", "duration": 2, "color1": list(RED)},
    {"effect": "solid", "duration": "00:00:03", "color1": list(GREEN)},
    {"effect": "SOLID", "duration": {"minutes": 0.1}, "color1": list(BLUE)},
]


def attribute(hass: HomeAssistant, name: str) -> Any:
    return hass.states.get("light.shelf").attributes.get(name)


async def start(hass: HomeAssistant, *lights: FakeLight, **options: Any) -> None:
    """Start red for 2 seconds, green for 3 and blue for 6 on a strip that is on."""
    await add_strip(hass, *lights)
    await call(hass, "light.turn_on")
    clock = lights[0].time
    assert clock is not None
    await clock.passes(1)
    await call(hass, "fauxled.start_playlist", **{"entries": SIGNALS, "transition": 0} | options)


# --- what plays -----------------------------------------------------------------------------------


async def test_the_entries_follow_each_other_on_the_lights(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await start(hass, light)
    await clock.passes(0.15)  # until the first frame of the playlist

    seen = []
    for _ in range(23):
        seen.append(light.rgb_color)
        await clock.passes(1)

    assert seen == ([RED] * 2 + [GREEN] * 3 + [BLUE] * 6) * 2 + [RED]


async def test_the_strip_says_what_plays(hass: HomeAssistant, clock: FakeTime) -> None:
    await add_strip(hass, FakeLight("a", clock))
    assert (attribute(hass, "playlist"), attribute(hass, "playlist_entry")) == (None, None)
    entries = [
        {
            "effect": "runner wave",
            "palette": "lava",
            "seconds_per_spot": 3,
            "color2": [1, 2, 3],
            "direction": "backward",
        },
        {"effect": "Solid", "duration": 2.5},
    ]
    await call(hass, "light.turn_on")

    await call(hass, "fauxled.start_playlist", entries=entries)

    assert attribute(hass, "playlist") == [
        {
            "effect": "Runner Wave",
            "duration": 10,  # like WLED, if nothing else is said
            "palette": "Lava",
            "seconds_per_spot": 3,
            "color2": [1, 2, 3],
            "direction": "backward",
        },
        {"effect": "Solid", "duration": 2.5},
    ]
    names = ("effect", "palette", "seconds_per_spot", "direction")
    look = [attribute(hass, name) for name in names]
    assert (look, attribute(hass, "playlist_entry")) == (["Runner Wave", "Lava", 3, "backward"], 1)
    await clock.passes(10.5)
    look = [attribute(hass, name) for name in names]
    assert (look, attribute(hass, "playlist_entry")) == (["Solid", "Default", 1, "forward"], 2)
    await clock.passes(2.5)
    assert (attribute(hass, "effect"), attribute(hass, "playlist_entry")) == ("Runner Wave", 1)


async def test_only_another_entry_changes_the_state_of_the_strip(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    await start(hass, FakeLight("a", clock))
    await control(hass, "number.shelf_seconds_per_spot", 7)
    states = async_capture_events(hass, "state_changed")

    await clock.passes(11.5)

    for entity_id, count in (("light.shelf", 3), ("number.shelf_seconds_per_spot", 1)):
        assert len([e for e in states if e.data["entity_id"] == entity_id]) == count
    assert hass.states.get("number.shelf_seconds_per_spot").state == "1.0"


async def test_one_entry_fades_over_to_the_next(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await start(hass, light, transition=2, entries=SIGNALS[:2])
    await clock.passes(1.9)
    light.calls.clear()

    await clock.passes(3)

    # A light can do that by itself.
    assert [one.data for one in light.calls] == [{"rgb_color": GREEN, "transition": 2}]


async def test_a_playlist_ends_after_its_last_round(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await start(hass, light, repeat=2)

    await clock.passes(21.5)
    assert attribute(hass, "playlist_entry") == 3
    await clock.passes(1)

    assert (attribute(hass, "playlist"), attribute(hass, "playlist_entry")) == (None, None)
    await clock.passes(60)
    assert (light.rgb_color, attribute(hass, "rgb_color")) == (BLUE, BLUE)


# --- by hand --------------------------------------------------------------------------------------


async def test_the_user_can_step_through_a_playlist(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await start(hass, light)
    seen = []
    for service in ("next", "next", "next", "previous", "previous", "previous"):
        await call(hass, f"fauxled.{service}_effect")
        await clock.passes(1)
        seen.append((attribute(hass, "playlist_entry"), light.rgb_color))

    assert seen == [(2, GREEN), (3, BLUE), (1, RED), (3, BLUE), (2, GREEN), (1, RED)]


async def test_a_playlist_can_be_stopped(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await start(hass, light)
    await clock.passes(3)

    await call(hass, "fauxled.stop_playlist")
    await call(hass, "fauxled.stop_playlist")  # which does no harm
    await clock.passes(60)

    assert (light.rgb_color, attribute(hass, "playlist")) == (GREEN, None)
    assert hass.states.get("light.shelf").state == "on"


@pytest.mark.parametrize(
    ("service", "data"),
    [
        ("light.turn_on", {"effect": "Runner Wave"}),
        ("light.turn_on", {"effect": "Solid"}),  # which is on already
        ("fauxled.set_effect", {"effect": "solid"}),
    ],
)
async def test_choosing_an_effect_ends_a_playlist(
    hass: HomeAssistant, clock: FakeTime, service: str, data: dict[str, Any]
) -> None:
    await start(hass, FakeLight("a", clock))
    await clock.passes(1)

    await call(hass, service, **data)

    assert attribute(hass, "playlist") is None
    await clock.passes(5)
    assert attribute(hass, "effect").casefold() == data["effect"].casefold()


async def test_other_changes_hold_until_the_next_entry(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await start(hass, light)

    await call(hass, "light.turn_on", rgb_color=(255, 255, 0), brightness=100)
    await clock.passes(1.5)
    assert (light.rgb_color, light.brightness) == ((255, 255, 0), 100)
    await clock.passes(1)

    assert (light.rgb_color, light.brightness) == (GREEN, 100)
    assert attribute(hass, "playlist_entry") == 2


async def test_a_playlist_waits_while_the_strip_is_off(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await start(hass, light)
    await clock.passes(3)

    await call(hass, "light.turn_off")
    await clock.passes(60)
    await call(hass, "light.turn_on")
    await clock.passes(1)

    assert (light.rgb_color, attribute(hass, "playlist_entry")) == (GREEN, 2)
    await clock.passes(2)
    assert light.rgb_color == BLUE


async def test_a_playlist_for_a_strip_that_is_off_starts_once_it_is_on(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    light = FakeLight("a", clock)
    await add_strip(hass, light)

    await call(hass, "fauxled.start_playlist", entries=SIGNALS)
    await clock.passes(60)
    assert (light.calls, hass.states.get("light.shelf").state) == ([], "off")

    await call(hass, "light.turn_on")
    await clock.passes(1)
    assert light.colors == [RED]


# --- refusing and remembering ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entry", "says"),
    [
        ({"effect": "Sunbeam"}, "no effect called Sunbeam"),
        ({"effect": "Solid", "palette": "Beige"}, "no palette called Beige"),
    ],
)
async def test_an_entry_that_does_not_exist_is_refused_in_words(
    hass: HomeAssistant, entry: dict[str, Any], says: str
) -> None:
    await add_strip(hass, FakeLight("a"))

    with pytest.raises(ServiceValidationError, match=says):
        await call(hass, "fauxled.start_playlist", entries=[*SIGNALS, entry])
    assert attribute(hass, "playlist") is None


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"entries": []},
        {"entries": SIGNALS * 34},
        {"entries": ["Solid"]},
        {"entries": [{"duration": 3}]},
        {"entries": [{"effect": "Solid", "duration": 0.9}]},
        {"entries": [{"effect": "Solid", "duration": "25:00:00"}]},
        {"entries": [{"effect": "Runner Wave", "seconds_per_spot": 61}]},
        {"entries": [{"effect": "Aurora (native)", "depth": 101}]},
        {"entries": [{"effect": "Solid", "color1": [1, 2]}]},
        {"entries": [{"effect": "Solid", "brightness": 5}]},
        {"entries": SIGNALS, "repeat": -1},
        {"entries": SIGNALS, "transition": -1},
    ],
)
async def test_an_impossible_playlist_is_refused(hass: HomeAssistant, data: dict[str, Any]) -> None:
    await add_strip(hass, FakeLight("a"))

    with pytest.raises(vol.Invalid):
        await call(hass, "fauxled.start_playlist", **data)


async def test_a_playlist_goes_on_after_a_restart(hass: HomeAssistant, clock: FakeTime) -> None:
    entry = await add_strip(hass, FakeLight("a", clock))
    await call(hass, "light.turn_on")
    await call(hass, "fauxled.start_playlist", entries=SIGNALS)
    await clock.passes(4)
    saved: dict[str, Any] = entry.runtime_data.saved
    await hass.config_entries.async_remove(entry.entry_id)
    mock_restore_cache_with_extra_data(hass, [(State("light.shelf", "on"), saved)])
    light = FakeLight("b", clock)

    await add_strip(hass, light)

    assert attribute(hass, "playlist_entry") == 2
    assert [entry["duration"] for entry in attribute(hass, "playlist")] == [2, 3, 6]
    await clock.passes(0.5)
    assert light.rgb_color == GREEN
    await clock.passes(1.5)
    assert light.rgb_color == BLUE


async def test_a_playlist_goes_on_after_the_self_test(hass: HomeAssistant, clock: FakeTime) -> None:
    light = FakeLight("a", clock)
    await start(hass, light)
    await clock.passes(3)

    testing = hass.async_create_task(call(hass, "fauxled.self_test"))
    await clock.passes(SELF_TEST)
    assert testing.done()

    assert attribute(hass, "playlist") is not None
    seen = set()
    for _ in range(12):
        await clock.passes(1)
        seen.add(light.rgb_color)
    assert seen == {RED, GREEN, BLUE}
