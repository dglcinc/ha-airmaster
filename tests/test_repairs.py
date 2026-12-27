# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""The repairs raised when an entry's address answers as another unit, and their fixes."""

from homeassistant.config_entries import SOURCE_ZEROCONF, ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.airmaster.const import DOMAIN, INFO_INTERVAL

from .conftest import HOST, load, serve
from .test_config_flow import discovery
from .test_init import setup, tick

OTHER = "192.168.1.182"


def info(serial: str, name: str = "Utility") -> dict:
    return {**load("info.json"), "serial": serial, "name": name}


def issue(hass, kind: str, entry) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(DOMAIN, f"{kind}_{entry.entry_id}")


async def fix(hass, hass_client, found: ir.IssueEntry, user_input: dict | None = None) -> dict:
    """Open the issue's fix flow and submit its form once."""
    assert await async_setup_component(hass, "repairs", {})
    client = await hass_client()
    resp = await client.post("/api/repairs/issues/fix", json={"handler": DOMAIN, "issue_id": found.issue_id})
    step = await resp.json()
    assert step["type"] == "form", step
    resp = await client.post(f"/api/repairs/issues/fix/{step['flow_id']}", json=user_input or {})
    result = await resp.json()
    await hass.async_block_till_done()
    return result


async def test_new_board_raises_unit_replaced(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, info=info("AM-0007"))
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY

    found = issue(hass, "unit_replaced", entry)
    assert found.is_fixable
    assert found.translation_placeholders == {"name": "Utility", "serial": "AM-0006", "found": "AM-0007", "found_name": "AM-0007", "host": HOST}
    assert issue(hass, "wrong_address", entry) is None


async def test_fix_moves_the_entry_and_keeps_every_entity(hass, aioclient_mock, hass_client, entry) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)
    entities = er.async_get(hass)
    before = {e.entity_id: e.unique_id for e in er.async_entries_for_config_entry(entities, entry.entry_id)}
    assert before["sensor.utility_return_air"] == "AM-0006_aret"
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)

    # The board is swapped; Home Assistant restarts, or the entry reloads.
    serve(aioclient_mock, info=info("AM-0007"))
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY

    result = await fix(hass, hass_client, issue(hass, "unit_replaced", entry))
    assert result["type"] == "create_entry", result

    assert entry.unique_id == "AM-0007"
    assert entry.state is ConfigEntryState.LOADED
    after = {e.entity_id: e.unique_id for e in er.async_entries_for_config_entry(entities, entry.entry_id)}
    assert set(after) == set(before)
    assert after["sensor.utility_return_air"] == "AM-0007_aret"
    assert all(unique.startswith("AM-0007_") for unique in after.values())
    (moved,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert moved.id == device.id
    assert moved.identifiers == {(DOMAIN, "AM-0007")}
    assert moved.serial_number == "AM-0007"
    assert hass.states.get("sensor.utility_return_air").state == "70.15"
    assert issue(hass, "unit_replaced", entry) is None


async def test_fix_ends_the_new_units_discovery(hass, aioclient_mock, hass_client, entry) -> None:
    serve(aioclient_mock, info=info("AM-0007"))
    await setup(hass, entry)
    await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery(serial="AM-0007"))
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN)

    await fix(hass, hass_client, issue(hass, "unit_replaced", entry))

    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_fix_refuses_when_the_old_board_is_back(hass, aioclient_mock, hass_client, entry) -> None:
    serve(aioclient_mock, info=info("AM-0007"))
    await setup(hass, entry)
    found = issue(hass, "unit_replaced", entry)
    serve(aioclient_mock)

    result = await fix(hass, hass_client, found)

    assert (result["type"], result["reason"]) == ("abort", "unit_changed")
    assert entry.unique_id == "AM-0006"


async def test_another_entrys_unit_raises_wrong_address(hass, aioclient_mock, hass_client, entry) -> None:
    """The 2026-12-24 case: the entry holds the address of a unit that has its own entry."""
    mbr = MockConfigEntry(domain=DOMAIN, unique_id="AM-0001", title="Master Bedroom", data={"host": OTHER})
    mbr.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, data={"host": OTHER})
    serve(aioclient_mock, host=OTHER, info=info("AM-0001", "Master Bedroom"))
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY

    found = issue(hass, "wrong_address", entry)
    assert found.translation_placeholders["found_name"] == "Master Bedroom"
    assert issue(hass, "unit_replaced", entry) is None

    # An address where the same wrong unit answers is refused; the unit's own is stored.
    assert await async_setup_component(hass, "repairs", {})
    client = await hass_client()
    step = await (await client.post("/api/repairs/issues/fix", json={"handler": DOMAIN, "issue_id": found.issue_id})).json()
    again = await (await client.post(f"/api/repairs/issues/fix/{step['flow_id']}", json={"host": OTHER})).json()
    assert again["errors"] == {"base": "another_unit"}
    aioclient_mock.get(f"http://{HOST}/api/info", json=load("info.json"))
    aioclient_mock.get(f"http://{HOST}/data", json=load("data.json"))
    done = await (await client.post(f"/api/repairs/issues/fix/{step['flow_id']}", json={"host": HOST})).json()
    await hass.async_block_till_done()

    assert done["type"] == "create_entry", done
    assert entry.data["host"] == HOST
    assert entry.unique_id == "AM-0006"
    assert entry.state is ConfigEntryState.LOADED
    assert issue(hass, "wrong_address", entry) is None


async def test_the_right_unit_clears_the_repair(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, info=info("AM-0007"))
    await setup(hass, entry)
    assert issue(hass, "unit_replaced", entry)

    serve(aioclient_mock)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert issue(hass, "unit_replaced", entry) is None


async def test_removing_the_entry_clears_the_repair(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, info=info("AM-0007"))
    await setup(hass, entry)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not ir.async_get(hass).issues


async def test_a_board_swapped_under_a_loaded_entry_stops_the_reading(hass, aioclient_mock, entry, freezer) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)
    assert hass.states.get("sensor.utility_return_air").state == "70.15"

    serve(aioclient_mock, info=info("AM-0007"), data={**load("data.json"), "t_aret": 99.0})
    await tick(hass, freezer, INFO_INTERVAL)

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert hass.states.get("sensor.utility_return_air").state == "unavailable"
    assert issue(hass, "unit_replaced", entry)
