# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""Set-up, polling and the entities, against the JSON recorded from AM-0006 on firmware 1.3.2."""

from datetime import timedelta

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.airmaster.api import clean_host, firmware_supported
from custom_components.airmaster.const import DOMAIN, INFO_INTERVAL, SCAN_INTERVAL
from custom_components.airmaster.diagnostics import async_get_config_entry_diagnostics

from .conftest import HOST, load, serve


async def setup(hass, entry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def tick(hass, freezer, delta=SCAN_INTERVAL) -> None:
    freezer.tick(delta + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def the_device(hass, entry) -> dr.DeviceEntry:
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device


def state(hass, entity_id: str) -> str:
    return hass.states.get(entity_id).state


async def test_entities(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    expected = {
        "sensor.utility_coil_water_supply": "71.7",
        "sensor.utility_coil_water_return": "73.46",
        "sensor.utility_supply_air": "80.21",
        "sensor.utility_return_air": "70.15",
        "sensor.utility_airflow": "0",
        "sensor.utility_blower_speed": "0",
        "sensor.utility_wifi_signal": "-40",
        "sensor.utility_unit_type": "Unico 2430",
        "sensor.utility_stored_airflow_fan": "200",
        "sensor.utility_stored_airflow_cool_low": "300",
        "sensor.utility_stored_airflow_cool_high": "500",
        "sensor.utility_stored_airflow_heat_low": "300",
        "sensor.utility_stored_airflow_heat_high": "500",
        "sensor.utility_stored_airflow_emergency_heat": "500",
        "binary_sensor.utility_call_g_fan": "off",
        "binary_sensor.utility_call_y1_cool_low": "off",
        "binary_sensor.utility_call_y2_cool_high": "off",
        "binary_sensor.utility_call_w1_heat_low": "off",
        "binary_sensor.utility_call_w2_heat_high": "off",
        "binary_sensor.utility_call_e_emergency_heat": "off",
        "binary_sensor.utility_control_board": "on",
    }
    assert {s.entity_id: s.state for s in hass.states.async_all() if s.domain in ("sensor", "binary_sensor")} == expected

    supply = hass.states.get("sensor.utility_coil_water_supply")
    assert supply.attributes["unit_of_measurement"] == "°F"
    assert supply.attributes["device_class"] == "temperature"
    assert supply.attributes["state_class"] == "measurement"
    airflow = hass.states.get("sensor.utility_airflow")
    assert airflow.attributes["unit_of_measurement"] == "ft³/min"
    assert airflow.attributes["device_class"] == "volume_flow_rate"
    assert hass.states.get("sensor.utility_blower_speed").attributes["unit_of_measurement"] == "rpm"
    assert hass.states.get("sensor.utility_wifi_signal").attributes["unit_of_measurement"] == "dBm"
    assert hass.states.get("binary_sensor.utility_call_g_fan").attributes["device_class"] == "running"

    registry = er.async_get(hass)
    assert registry.async_get("sensor.utility_coil_water_supply").unique_id == "AM-0006_wsup"
    assert registry.async_get("sensor.utility_wifi_signal").entity_category == "diagnostic"
    assert registry.async_get("sensor.utility_unit_type").unique_id == "AM-0006_model"
    assert registry.async_get("sensor.utility_unit_type").entity_category == "diagnostic"
    board = registry.async_get("binary_sensor.utility_control_board")
    assert board.unique_id == "AM-0006_scb"
    assert board.entity_category == "diagnostic"
    assert hass.states.get("binary_sensor.utility_control_board").attributes["device_class"] == "connectivity"

    device = the_device(hass, entry)
    assert device.identifiers == {(DOMAIN, "AM-0006")}
    assert device.name == "Utility"
    assert device.manufacturer == "DL"
    assert device.model == "AirMaster"
    assert device.serial_number == "AM-0006"
    assert device.sw_version == "1.3.2"
    assert device.configuration_url == f"http://{HOST}/"


async def test_call_on(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, data=load("data.json") | {"g": 1, "y1": 1, "cfm": 300, "rpm": 1045})
    await setup(hass, entry)
    assert state(hass, "binary_sensor.utility_call_g_fan") == "on"
    assert state(hass, "binary_sensor.utility_call_y1_cool_low") == "on"
    assert state(hass, "binary_sensor.utility_call_y2_cool_high") == "off"
    assert state(hass, "sensor.utility_airflow") == "300"


async def test_board_reporting_before_it_names_its_type(hass, aioclient_mock, entry) -> None:
    """The unit leaves model out while the board's frames carry none; the board is connected all the same."""
    data = load("data.json")
    del data["model"]
    serve(aioclient_mock, data=data)
    await setup(hass, entry)
    assert state(hass, "sensor.utility_unit_type") == "unknown"
    assert state(hass, "binary_sensor.utility_control_board") == "on"


async def test_no_scb_and_extra_probes(hass, aioclient_mock) -> None:
    """With no SCB frame and a failed bead the unit leaves those keys out; named probes follow as t_<key>."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="AM-0009", title="Attic", data={"host": HOST})
    entry.add_to_hass(hass)
    serve(aioclient_mock, info=load("info_no_scb.json"), data=load("data_no_scb.json"))
    await setup(hass, entry)

    assert state(hass, "sensor.attic_coil_water_supply") == "49.81"
    assert state(hass, "sensor.attic_supply_air") == "unknown"
    assert state(hass, "sensor.attic_airflow") == "unknown"
    assert state(hass, "binary_sensor.attic_call_g_fan") == "unknown"
    assert state(hass, "sensor.attic_unit_type") == "unknown"
    assert state(hass, "binary_sensor.attic_control_board") == "off"  # the unit answers; its board does not
    assert state(hass, "sensor.attic_temperature_ceil") == "78.4"
    assert state(hass, "sensor.attic_temperature_duct") == "unknown"  # named, and off the bus
    assert er.async_get(hass).async_get("sensor.attic_temperature_ceil").unique_id == "AM-0009_t_ceil"


async def test_extra_probe_appears_and_goes(hass, aioclient_mock, entry, freezer) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)
    assert hass.states.get("sensor.utility_temperature_ceil") is None

    serve(aioclient_mock, data=load("data.json") | {"t_ceil": 78.4})
    await tick(hass, freezer)
    assert state(hass, "sensor.utility_temperature_ceil") == "78.4"

    serve(aioclient_mock)  # the owner unnamed it
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.utility_temperature_ceil") is None
    assert er.async_get(hass).async_get("sensor.utility_temperature_ceil") is None


async def test_unit_stops_answering(hass, aioclient_mock, entry, caplog, freezer) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)

    serve(aioclient_mock, exc=TimeoutError)
    await tick(hass, freezer)
    await tick(hass, freezer)
    assert state(hass, "sensor.utility_coil_water_supply") == "unavailable"
    assert state(hass, "binary_sensor.utility_call_g_fan") == "unavailable"
    assert caplog.text.count("Error fetching AirMaster Utility data") == 1  # logged once, not every poll

    serve(aioclient_mock)
    await tick(hass, freezer)
    assert state(hass, "sensor.utility_coil_water_supply") == "71.7"


async def test_requests_never_overlap(hass, aioclient_mock, entry, freezer) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)
    assert [str(call[1].path) for call in aioclient_mock.mock_calls] == ["/api/info", "/data"]

    await tick(hass, freezer)
    assert aioclient_mock.call_count == 3  # the data line alone on an ordinary poll

    serve(aioclient_mock, info=load("info.json") | {"fw": "1.3.3", "name": "Basement"})
    await tick(hass, freezer, INFO_INTERVAL)
    assert [str(call[1].path) for call in aioclient_mock.mock_calls] == ["/api/info", "/data"]
    device = the_device(hass, entry)
    assert device.sw_version == "1.3.3"
    assert device.name == "Basement"


async def test_setup_unit_unreachable(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, exc=aiohttp.ClientConnectionError)
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_firmware_too_old(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, info=load("info.json") | {"fw": "1.2.6"})
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert "needs 1.3.0 or later" in entry.reason


async def test_setup_firmware_newer_than_the_integration(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, info=load("info.json") | {"fw": "2.0.0", "api": 2})
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert "update the integration" in entry.reason


async def test_setup_firmware_1_3_3(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, info=load("info.json") | {"fw": "1.3.3", "api": 1})
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED


async def test_setup_another_unit_at_the_address(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, info=load("info.json") | {"serial": "AM-0002"})
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_diagnostics(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock)
    await setup(hass, entry)
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["info"]["ssid"] == "**REDACTED**"
    assert result["info"]["group"] == "**REDACTED**"
    assert result["info"]["serial"] == "AM-0006"
    assert result["data"]["wsup"] == 71.7


def test_helpers() -> None:
    assert clean_host(" http://kitchen.local/ ") == "kitchen.local"
    assert clean_host("192.168.1.40") == "192.168.1.40"
    assert firmware_supported("1.3.0")
    assert firmware_supported("1.3.2")
    assert firmware_supported("1.10.0")
    assert not firmware_supported("1.2.6")
    assert not firmware_supported("")
    assert not firmware_supported("dev")
