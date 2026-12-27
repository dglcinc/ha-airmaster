# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""The config flow: a unit found by mDNS, a typed address, a duplicate, old firmware, no answer."""

from ipaddress import ip_address
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from custom_components.airmaster.const import DOMAIN

from .conftest import HOST, load, serve


def discovery(host: str = HOST, **txt: str) -> ZeroconfServiceInfo:
    """The record firmware 1.3.2 sends; pass fw= for the one 1.3.3 sends."""
    return ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        port=80,
        hostname="utility.local.",
        type="_airmaster._tcp.local.",
        name="utility._airmaster._tcp.local.",
        properties={"serial": "AM-0006", "name": "Utility", "host": "utility", **txt},
    )


@pytest.fixture(autouse=True)
def no_setup():
    with patch("custom_components.airmaster.async_setup_entry", return_value=True):
        yield


async def start(hass, source, data=None):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": source}, data=data)


@pytest.mark.parametrize("txt", [{}, {"fw": "1.3.3", "api": "1"}])
async def test_zeroconf(hass, aioclient_mock, txt) -> None:
    serve(aioclient_mock)
    result = await start(hass, SOURCE_ZEROCONF, discovery(**txt))
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    assert result["description_placeholders"] == {"name": "Utility", "serial": "AM-0006", "host": HOST}
    assert aioclient_mock.call_count == 0  # nothing is asked of the unit until the user confirms

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Utility"
    assert result["data"] == {"host": HOST}
    assert result["result"].unique_id == "AM-0006"
    assert aioclient_mock.call_count == 1


async def test_zeroconf_too_old_in_txt(hass, aioclient_mock) -> None:
    result = await start(hass, SOURCE_ZEROCONF, discovery(fw="1.2.6"))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "firmware_too_old"
    assert result["description_placeholders"] == {"version": "1.2.6", "minimum": "1.3.0"}
    assert aioclient_mock.call_count == 0


async def test_zeroconf_too_old_in_info(hass, aioclient_mock) -> None:
    """A unit before 1.3.3 has no fw in its record, so /api/info decides."""
    serve(aioclient_mock, info=load("info.json") | {"fw": "1.2.6"})
    result = await start(hass, SOURCE_ZEROCONF, discovery())
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "firmware_too_old"


async def test_zeroconf_cannot_connect_then_recovers(hass, aioclient_mock) -> None:
    serve(aioclient_mock, exc=aiohttp.ClientConnectionError)
    result = await start(hass, SOURCE_ZEROCONF, discovery())
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    serve(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_zeroconf_known_unit_takes_new_address(hass, aioclient_mock, entry) -> None:
    """The unit answers with its serial at the address announced, so the entry follows it there."""
    serve(aioclient_mock, host="192.168.1.77")
    result = await start(hass, SOURCE_ZEROCONF, discovery(host="192.168.1.77"))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == {"host": "192.168.1.77"}


async def test_zeroconf_known_unit_announced_at_another_units_address(hass, aioclient_mock, entry) -> None:
    """A record that puts a known serial at an address where another unit answers leaves the entry alone."""
    serve(aioclient_mock, host="192.168.1.77", info=load("info.json") | {"serial": "AM-0001"})
    result = await start(hass, SOURCE_ZEROCONF, discovery(host="192.168.1.77"))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == {"host": HOST}


async def test_zeroconf_known_unit_announced_where_nothing_answers(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock, host="192.168.1.77", exc=aiohttp.ClientConnectionError)
    result = await start(hass, SOURCE_ZEROCONF, discovery(host="192.168.1.77"))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == {"host": HOST}


async def test_zeroconf_known_unit_at_its_own_address_is_not_read(hass, aioclient_mock, entry) -> None:
    result = await start(hass, SOURCE_ZEROCONF, discovery())
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == {"host": HOST}
    assert aioclient_mock.call_count == 0


async def test_zeroconf_without_serial(hass) -> None:
    info = discovery()
    info.properties.pop("serial")
    result = await start(hass, SOURCE_ZEROCONF, info)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_airmaster"


async def test_user(hass, aioclient_mock) -> None:
    serve(aioclient_mock, host="utility.local")
    result = await start(hass, SOURCE_USER)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": " http://utility.local/ "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Utility"
    assert result["data"] == {"host": "utility.local"}
    assert result["result"].unique_id == "AM-0006"


@pytest.mark.parametrize("exc", [aiohttp.ClientConnectionError, TimeoutError])
async def test_user_cannot_connect(hass, aioclient_mock, exc) -> None:
    serve(aioclient_mock, exc=exc)
    result = await start(hass, SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_not_json(hass, aioclient_mock) -> None:
    aioclient_mock.get(f"http://{HOST}/api/info", text="<html>a router</html>")
    result = await start(hass, SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_duplicate(hass, aioclient_mock, entry) -> None:
    serve(aioclient_mock)
    result = await start(hass, SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_user_too_old(hass, aioclient_mock) -> None:
    serve(aioclient_mock, info=load("info.json") | {"fw": "1.2.6"})
    result = await start(hass, SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "firmware_too_old"
    assert result["description_placeholders"] == {"version": "1.2.6", "minimum": "1.3.0"}


async def test_unit_newer_than_the_integration(hass, aioclient_mock) -> None:
    """A unit whose JSON bodies have moved past the version this integration reads says so as api."""
    result = await start(hass, SOURCE_ZEROCONF, discovery(fw="2.0.0", api="2"))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "integration_too_old"
    assert aioclient_mock.call_count == 0

    serve(aioclient_mock, info=load("info.json") | {"fw": "2.0.0", "api": 2})
    result = await start(hass, SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "integration_too_old"


async def test_user_unit_without_identity(hass, aioclient_mock) -> None:
    serve(aioclient_mock, info=load("info.json") | {"serial": ""})
    result = await start(hass, SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_airmaster"
