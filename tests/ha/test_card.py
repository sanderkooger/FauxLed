"""The integration serves its card, and lets every page of Home Assistant load it (ADR 0021).

What the card itself does is tested in tests/js.
"""

import json
import re
import sys
from logging import WARNING
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.json import json_bytes
from homeassistant.setup import async_setup_component

import fauxled
from custom_components.fauxled import card
from fakes import FakeLight, FakeTime, add_strip, call
from fauxled.catalogue import CATALOGUE
from fauxled.natives import NATIVES
from harness import MockConfigEntry

ROOT = Path(__file__).parents[2]
MODULE = Path(card.__file__).parent / "www" / "fauxled-card.js"
# This much of the page matters here: it loads the modules of all integrations.
PAGE = """<script type="module">
{%- for extra_module in extra_modules %}import("{{ extra_module }}");{% endfor -%}
</script>"""


@pytest.fixture
async def frontend(hass: HomeAssistant, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Set up the frontend, with a page of its own instead of the package that has the real ones."""
    (tmp_path / "index.html").write_text(PAGE, encoding="utf-8")
    monkeypatch.setitem(sys.modules, "hass_frontend", SimpleNamespace(where=lambda: tmp_path))
    monkeypatch.setattr("homeassistant.components.onboarding.async_is_onboarded", lambda _: True)
    assert await async_setup_component(hass, "frontend", {})


async def modules(client: Any) -> list[str]:
    """Return the addresses of the modules that a page loads."""
    page = await client.get("/")
    assert page.status == 200
    return re.findall(r'import\("(.*?)"\)', await page.text())


async def stop(hass: HomeAssistant, clock: FakeTime) -> None:
    """Switch the strip off and let the last fades end, so that nothing is left behind."""
    switching = hass.async_create_task(call(hass, "light.turn_off"))
    await clock.passes(30)
    await switching


@pytest.mark.usefixtures("frontend")
async def test_every_page_loads_the_card(hass: HomeAssistant, hass_client_no_auth: Any) -> None:
    client = await hass_client_no_auth()
    assert await modules(client) == []

    await add_strip(hass, FakeLight("a"))
    desk = MockConfigEntry(domain="fauxled", title="Desk", options={"fixtures": ["light.a"]})
    desk.add_to_hass(hass)
    assert await hass.config_entries.async_setup(desk.entry_id)

    (address,) = await modules(client)  # once, however many strips there are
    assert address.startswith("/api/fauxled/fauxled-card.js?v=")
    # A browser asks for a module without the token of the user.
    answer = await client.get(address)
    assert answer.status == 200
    assert answer.content_type in ("text/javascript", "application/javascript")
    assert await answer.read() == MODULE.read_bytes()


@pytest.mark.usefixtures("frontend")
async def test_a_browser_keeps_the_card_until_there_is_another_one(
    hass: HomeAssistant, hass_client_no_auth: Any
) -> None:
    client = await hass_client_no_auth()
    await add_strip(hass, FakeLight("a"))

    (address,) = await modules(client)

    answer = await client.get(address)
    assert answer.headers["Cache-Control"] == "public, max-age=2678400"
    # So a new version needs a new address, and so does another file of the same version.
    version, checksum = address.partition("?v=")[2].rsplit("-", 1)
    assert version == fauxled.__version__
    assert checksum == card.checksum(MODULE.read_bytes())
    assert re.fullmatch(r"[0-9a-f]{8}", checksum)
    assert checksum != card.checksum(MODULE.read_bytes() + b"\n")
    # Up to 2026.10, the frontend keeps for ever what is below such a directory, and does not look
    # at what comes after the question mark.
    assert not re.search(r"/(static|frontend_latest|frontend_es5)/", address)


async def test_a_strip_does_without_a_frontend(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    await add_strip(hass, FakeLight("a"))

    assert hass.states.get("light.shelf") is not None
    assert "frontend" not in hass.config.components
    # Home Assistant warns of every custom integration.
    troubles = [
        r for r in caplog.records if r.levelno >= WARNING and r.name != "homeassistant.loader"
    ]
    assert troubles == []


async def test_the_card_is_tested_with_what_a_strip_really_reports(
    hass: HomeAssistant, clock: FakeTime
) -> None:
    lights = [FakeLight(f"l{i}", clock, modes=("color_temp", "xy")) for i in range(9)]
    for light in lights:
        light._attr_min_color_temp_kelvin, light._attr_max_color_temp_kelvin = 1801, 6535
    await add_strip(hass, *lights)
    await call(hass, "light.turn_on", effect="Aurora (native)", brightness=158)

    # The tests in tests/js begin with these states. They have all that the card reads, but only
    # some of the effects and palettes.
    example = json.loads((ROOT / "tests/js/strip.json").read_text(encoding="utf-8"))
    for entity_id, expected in example.items():
        state = hass.states.get(entity_id)
        assert state is not None
        reported = json.loads(json_bytes(state.attributes))
        for name, value in expected["attributes"].items():
            if name in ("effect_list", "options"):
                assert [one for one in reported[name] if one in value] == value
            elif name == "gradients":
                assert {key: reported[name][key] for key in value} == value
            else:
                assert reported[name] == value, name
        assert state.state == expected["state"]

    await stop(hass, clock)


async def test_the_strip_says_which_number_is_the_pace_of_an_effect(hass: HomeAssistant) -> None:
    await add_strip(hass, *(FakeLight(f"l{i}", modes=("color_temp", "xy")) for i in range(5)))
    numbers = {"seconds_per_spot": "seconds_per_spot", "speed": "effect_speed"}

    seen = {}
    for spec in CATALOGUE.values():
        await call(hass, "fauxled.set_effect", effect=spec.name)
        strip = hass.states.get("light.shelf")
        assert strip is not None
        seen[spec.name] = [name for name in numbers if name in strip.attributes["controls"]]
        for name in seen[spec.name]:
            number = hass.states.get(f"number.shelf_{numbers[name]}")
            assert number is not None
            assert float(number.state) == strip.attributes[name]

    # The popup of the card has a row for that number, and none for an effect without a pace.
    paces = {
        spec.name: ["seconds_per_spot" if code in NATIVES else "speed"]
        for code, spec in CATALOGUE.items()
    }
    still = ("Solid", "Spread", "L-Fireworks", "L-Solid Glitter", "L-Solid Pattern Tri")
    assert seen == paces | {name: [] for name in still}
