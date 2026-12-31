"""Making a strip from lights, and changing it afterwards."""

from typing import Any

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from fakes import FakeLight, FakeTime, add_lights, add_strip, call, control
from harness import MockConfigEntry


async def submit(hass: HomeAssistant, name: str, *lights: str) -> Any:
    """Fill in the form for a new strip."""
    flow = await hass.config_entries.flow.async_init("fauxled", context={"source": SOURCE_USER})
    assert (flow["type"], flow["step_id"], flow["errors"]) == (FlowResultType.FORM, "user", None)
    return await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"name": name, "fixtures": list(lights)}
    )


async def options_step(hass: HomeAssistant, entry: MockConfigEntry, step: str) -> Any:
    """Open the options of a strip and choose from the menu."""
    menu = await hass.config_entries.options.async_init(entry.entry_id)
    assert menu["type"] == FlowResultType.MENU
    return await hass.config_entries.options.async_configure(
        menu["flow_id"], {"next_step_id": step}
    )


async def fill_in(hass: HomeAssistant, form: Any, **values: Any) -> Any:
    assert form["type"] == FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(form["flow_id"], values)
    await hass.async_block_till_done()
    return result


# --- a new strip (H1, H4) -------------------------------------------------------------------------


async def test_a_name_and_some_lights_make_a_strip(hass: HomeAssistant) -> None:
    await add_lights(hass, FakeLight("a"), FakeLight("b", modes=("brightness",)))

    result = await submit(hass, "Shelf", "light.b", "light.a")
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert (result["title"], result["data"]) == ("Shelf", {})
    assert result["options"] == {"fixtures": ["light.b", "light.a"], "calibration": {}}
    assert hass.states.get("light.shelf").state == "off"


@pytest.mark.parametrize(
    ("lights", "error", "named"),
    [
        ([], "no_lights", ""),
        (["light.a", "light.a"], "duplicate", "a"),
        (["light.a", "light.relay"], "only_switches", "relay"),
        (["light.a", "light.gone", "light.away"], "not_found", "light.gone, light.away"),
        (["light.a", "light.shelf"], "is_a_strip", "Shelf"),
    ],
)
async def test_a_list_that_cannot_work_is_refused_and_can_be_corrected(
    hass: HomeAssistant, lights: list[str], error: str, named: str
) -> None:
    await add_strip(hass, FakeLight("a"), FakeLight("b"))
    await add_lights(hass, FakeLight("relay", modes=("onoff",)))

    refused = await submit(hass, "Other", *lights)

    assert refused["type"] == FlowResultType.FORM
    assert refused["errors"] == {"fixtures": error}
    assert refused["description_placeholders"] == {"lights": named}
    # What was filled in is still there.
    suggested = {key: key.description["suggested_value"] for key in refused["data_schema"].schema}
    assert suggested == {"name": "Other", "fixtures": lights}

    accepted = await hass.config_entries.flow.async_configure(
        refused["flow_id"], {"name": "Other", "fixtures": ["light.a"]}
    )
    assert accepted["type"] == FlowResultType.CREATE_ENTRY


async def test_a_light_that_is_not_loaded_yet_can_be_chosen(hass: HomeAssistant) -> None:
    er.async_get(hass).async_get_or_create(
        "light", "test", "1", suggested_object_id="late", capabilities=None
    )

    assert (await submit(hass, "Shelf", "light.late"))["type"] == FlowResultType.CREATE_ENTRY


async def test_the_same_strip_cannot_be_made_twice(hass: HomeAssistant) -> None:
    await add_strip(hass, FakeLight("a"), FakeLight("b"))

    again = await submit(hass, "Copy", "light.a", "light.b")
    turned = await submit(hass, "The other way round", "light.b", "light.a")

    assert (again["type"], again["reason"]) == (FlowResultType.ABORT, "already_configured")
    assert turned["type"] == FlowResultType.CREATE_ENTRY


# --- changing the lights --------------------------------------------------------------------------


async def test_lights_can_be_added_removed_and_reordered(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    a, b, c = lights = [FakeLight(name, clock) for name in "abc"]
    await add_lights(hass, *lights)
    entry = await add_strip(hass, a, b, calibration={"light.a": {"brightness": 50}})
    await call(hass, "light.turn_on", effect="Runner Wave")

    form = await options_step(hass, entry, "lights")
    (field,) = form["data_schema"].schema
    assert field.description["suggested_value"] == ["light.a", "light.b"]
    result = await fill_in(hass, form, fixtures=["light.c", "light.b"])

    assert result["type"] == FlowResultType.CREATE_ENTRY
    # The calibration of a light goes with it.
    assert entry.options == {"fixtures": ["light.c", "light.b"], "calibration": {}}
    # The change takes effect at once.
    assert [f.entity_id for f in entry.runtime_data.fixtures] == ["light.c", "light.b"]
    assert hass.states.get("light.shelf").state == "on"
    a.calls.clear()
    await clock.passes(1)
    assert (bool(a.calls), bool(b.calls), bool(c.calls)) == (False, True, True)


async def test_a_change_that_cannot_work_is_refused_too(hass: HomeAssistant) -> None:
    entry = await add_strip(hass, FakeLight("a"))
    before = dict(entry.options)

    refused = await fill_in(hass, await options_step(hass, entry, "lights"), fixtures=[])

    assert (refused["type"], refused["errors"]) == (FlowResultType.FORM, {"fixtures": "no_lights"})
    assert entry.options == before


# --- calibration (C5) -----------------------------------------------------------------------------


async def test_a_light_can_be_calibrated(hass: HomeAssistant, clock: FakeTime) -> None:
    a, b = lights = [FakeLight(name, clock) for name in "ab"]
    entry = await add_strip(hass, *lights)

    which = await options_step(hass, entry, "calibrate")
    form = await fill_in(hass, which, entity_id="light.b")
    assert form["description_placeholders"] == {"light": "b"}
    current = {str(key): key.description["suggested_value"] for key in form["data_schema"].schema}
    assert current == {"brightness": 100, "transition": True}
    await fill_in(hass, form, brightness=40, transition=False)

    assert entry.options["calibration"] == {"light.b": {"brightness": 40, "transition": False}}
    await call(hass, "light.turn_on")
    await clock.passes(1)
    assert a.last == {"brightness": 255, "transition": 0.75}
    assert [one.data for one in b.calls] == [
        {},
        {"rgb_color": (255, 139, 22)},
        {"brightness": 102},
    ]

    # The form shows what was set before, and other lights keep theirs.
    form = await fill_in(hass, await options_step(hass, entry, "calibrate"), entity_id="light.b")
    current = {str(key): key.description["suggested_value"] for key in form["data_schema"].schema}
    assert current == {"brightness": 40, "transition": False}
    form = await fill_in(hass, await options_step(hass, entry, "calibrate"), entity_id="light.a")
    await fill_in(hass, form, brightness=90, transition=True)
    assert set(entry.options["calibration"]) == {"light.a", "light.b"}


# --- setting up, reloading and removing -----------------------------------------------------------


async def test_a_strip_can_be_unloaded_and_loaded_again(hass: HomeAssistant) -> None:
    entry = await add_strip(hass, FakeLight("a"))
    assert entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert hass.states.get("light.shelf").state == "unavailable"

    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_remove(entry.entry_id)
    assert hass.states.get("light.shelf") is None


async def test_a_light_that_gets_a_new_entity_id_stays_in_the_strip(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    a, _ = lights = [FakeLight(name, clock) for name in "ab"]
    entry = await add_strip(hass, *lights, calibration={"light.a": {"brightness": 50}})
    await call(hass, "light.turn_on")
    a.calls.clear()

    er.async_get(hass).async_update_entity("light.a", new_entity_id="light.first")
    await hass.async_block_till_done()

    assert entry.options == {
        "fixtures": ["light.first", "light.b"],
        "calibration": {"light.first": {"brightness": 50}},
    }
    await clock.passes(1)
    assert a.last["brightness"] == 128


async def test_the_frame_rate_and_the_delivery_mode_survive_every_other_change(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    entry = await add_strip(hass, FakeLight("a", clock), FakeLight("b", clock))
    runtime = entry.runtime_data
    await control(hass, "number.shelf_frame_rate", 4)
    await control(hass, "select.shelf_delivery_mode", "send_only")
    assert (entry.options["frame_rate"], entry.options["delivery_mode"]) == (4, "send_only")
    assert entry.runtime_data is runtime  # nothing was interrupted

    await fill_in(hass, await options_step(hass, entry, "lights"), fixtures=["light.b"])
    form = await fill_in(hass, await options_step(hass, entry, "calibrate"), entity_id="light.b")
    await fill_in(hass, form, brightness=40, transition=True)
    er.async_get(hass).async_update_entity("light.b", new_entity_id="light.other")
    await hass.async_block_till_done()

    assert entry.options == {
        "fixtures": ["light.other"],
        "calibration": {"light.other": {"brightness": 40, "transition": True}},
        "frame_rate": 4,
        "delivery_mode": "send_only",
    }
    assert entry.runtime_data is not runtime
    assert hass.states.get("number.shelf_frame_rate").state == "4"
    assert hass.states.get("select.shelf_delivery_mode").state == "send_only"


async def test_other_changes_in_the_registry_do_not_matter(hass: HomeAssistant) -> None:
    entry = await add_strip(hass, FakeLight("a"))
    runtime = entry.runtime_data

    er.async_get(hass).async_update_entity("light.a", name="Another name")
    await hass.async_block_till_done()

    assert entry.runtime_data is runtime
