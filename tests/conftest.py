# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""Fixtures: a unit answering from the JSON recorded in tests/fixtures."""

import json
from pathlib import Path

import pytest
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.airmaster.const import DOMAIN

FIXTURES = Path(__file__).parent / "fixtures"
HOST = "192.168.1.184"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def serve(aioclient_mock, host: str = HOST, info: dict | None = None, data: dict | None = None, **failure) -> None:
    """Make host answer /api/info and /data. Pass exc=... to make both fail."""
    aioclient_mock.clear_requests()
    if failure:
        aioclient_mock.get(f"http://{host}/api/info", **failure)
        aioclient_mock.get(f"http://{host}/data", **failure)
        return
    aioclient_mock.get(f"http://{host}/api/info", json=info if info is not None else load("info.json"))
    aioclient_mock.get(f"http://{host}/data", json=data if data is not None else load("data.json"))


@pytest.fixture(autouse=True)
def _setup(hass, enable_custom_integrations, mock_zeroconf):
    hass.config.units = US_CUSTOMARY_SYSTEM


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="AM-0006", title="Utility", data={"host": HOST})
    entry.add_to_hass(hass)
    return entry
