# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""The card module is served and loaded once; the sidebar panel comes with the first unit and goes with the last."""

import json
import re
from pathlib import Path

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, DATA_PANELS
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.airmaster.const import DOMAIN
from custom_components.airmaster.frontend import MODULE, PANEL_ICON, PANEL_URL_PATH, STATIC_URL

from .conftest import load, serve

COMPONENT = Path(__file__).parent.parent / "custom_components" / DOMAIN
VERSION = json.loads((COMPONENT / "manifest.json").read_text())["version"]
MODULE_URL = f"{STATIC_URL}/{MODULE}?v={VERSION}"
OTHER_HOST = "192.168.1.50"


async def setup(hass, entry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def second_entry(hass, aioclient_mock) -> MockConfigEntry:
    """A second unit, answering beside the first."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="AM-0009", title="Attic", data={"host": OTHER_HOST})
    entry.add_to_hass(hass)
    aioclient_mock.get(f"http://{OTHER_HOST}/api/info", json=load("info_no_scb.json"))
    aioclient_mock.get(f"http://{OTHER_HOST}/data", json=load("data_no_scb.json"))
    return entry


def module_urls(hass) -> list[str]:
    return [url for url in hass.data[DATA_EXTRA_MODULE_URL].urls if url.startswith(STATIC_URL)]


async def test_module_is_served_and_loaded(hass, aioclient_mock, entry, hass_client) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)

    assert module_urls(hass) == [MODULE_URL]

    client = await hass_client()
    response = await client.get(MODULE_URL)
    assert response.status == 200
    assert "javascript" in response.headers["Content-Type"]
    body = await response.text()
    assert body == (COMPONENT / "www" / MODULE).read_text()
    assert 'customElements.define("airmaster-card"' in body
    assert 'customElements.define("airmaster-panel"' in body


async def test_panel(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)

    panel = hass.data[DATA_PANELS][PANEL_URL_PATH]
    assert panel.sidebar_title == "AirMaster"
    assert panel.sidebar_icon == "airmaster:logo"
    assert panel.require_admin is False
    assert panel.config["_panel_custom"]["name"] == "airmaster-panel"
    assert panel.config["_panel_custom"]["module_url"] == MODULE_URL  # the card's address, so it loads once
    assert panel.config["_panel_custom"]["embed_iframe"] is False


def test_the_module_registers_the_panel_icon() -> None:
    """The sidebar icon is drawn by the icon set the module registers, under the prefix and name the panel asks for."""
    prefix, name = PANEL_ICON.split(":")
    body = (COMPONENT / "www" / MODULE).read_text()
    assert prefix == DOMAIN
    assert "const ICON_PREFIX = DOMAIN;" in body
    assert "window.customIcons[ICON_PREFIX] = {" in body
    assert re.search(rf"const ICONS = \{{\s*{name}: \{{", body)
    # Registered before the wait for Home Assistant's root element, so the sidebar finds it as early as it can.
    assert body.index("\nregisterIcons();") < body.index("await window.customElements.whenDefined")


async def test_two_units_register_once_and_the_last_removes_the_panel(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock)
    other = second_entry(hass, aioclient_mock)
    await setup(hass, entry)  # sets up both: the first entry of a domain brings the rest with it
    assert entry.state.value == other.state.value == "loaded"
    panel = hass.data[DATA_PANELS][PANEL_URL_PATH]
    assert module_urls(hass) == [MODULE_URL]

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert hass.data[DATA_PANELS][PANEL_URL_PATH] is panel  # the other unit still shows there

    assert await hass.config_entries.async_unload(other.entry_id)
    assert PANEL_URL_PATH not in hass.data[DATA_PANELS]
    assert module_urls(hass) == [MODULE_URL]  # the card stays loaded for the dashboards that hold it

    await setup(hass, entry)
    assert PANEL_URL_PATH in hass.data[DATA_PANELS]
    assert module_urls(hass) == [MODULE_URL]


async def test_reload_keeps_the_panel(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert PANEL_URL_PATH in hass.data[DATA_PANELS]


async def test_no_panel_for_a_unit_that_did_not_load(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, exc=TimeoutError)
    await setup(hass, entry)
    assert PANEL_URL_PATH not in hass.data[DATA_PANELS]


async def test_the_keys_the_card_reads(hass, aioclient_mock) -> None:
    """The card finds a unit's entities by translation key; every extra probe carries the same one."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="AM-0009", title="Attic", data={"host": OTHER_HOST})
    entry.add_to_hass(hass)
    serve(aioclient_mock, host=OTHER_HOST, info=load("info_no_scb.json"), data=load("data_no_scb.json"))
    await setup(hass, entry)

    registry = er.async_get(hass)
    keys = {e.unique_id.removeprefix("AM-0009_"): e.translation_key for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    for key in ("wsup", "wret", "asup", "aret", "cfm", "rpm", "model", "g", "y1", "y2", "w1", "w2", "e"):
        assert keys[key] == key
    assert keys["t_ceil"] == keys["t_duct"] == "extra"
    assert hass.states.get("sensor.attic_temperature_ceil").attributes["friendly_name"] == "Attic Temperature ceil"
