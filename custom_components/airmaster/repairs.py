# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""Repairs for an entry whose address answers as another unit.

A unit's entry is keyed on its serial, and set-up refuses an address that gives another one. Two cases reach that
refusal, and each gets a repair with a fix:

- unit_replaced: the serial found has no entry of its own, so a new board stands where the old one did. The fix moves
  the entry, its device and its entities to the new serial; every entity id and its history stay.
- wrong_address: the serial found is another entry's unit, so this entry holds that unit's address. The fix takes the
  right address and checks the unit there before it stores it.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.repairs import RepairsFlow
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AirMasterClient, AirMasterError, clean_host
from .const import DOMAIN

UNIT_REPLACED = "unit_replaced"
WRONG_ADDRESS = "wrong_address"


def issue_id(kind: str, entry: ConfigEntry) -> str:
    return f"{kind}_{entry.entry_id}"


@callback
def async_raise_mismatch(hass: HomeAssistant, entry: ConfigEntry, host: str, found: str) -> None:
    """The unit at host gave the serial found, and the entry is another's. Raise the repair that fits."""
    other = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, found)
    kind, stale = (WRONG_ADDRESS, UNIT_REPLACED) if other is not None else (UNIT_REPLACED, WRONG_ADDRESS)
    ir.async_delete_issue(hass, DOMAIN, issue_id(stale, entry))
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id(kind, entry),
        is_fixable=True,
        severity=ir.IssueSeverity.ERROR,
        translation_key=kind,
        translation_placeholders={
            "name": entry.title,
            "serial": entry.unique_id or "",
            "found": found,
            "found_name": other.title if other is not None else found,
            "host": host,
        },
        data={"entry_id": entry.entry_id, "host": host, "found": found},
    )


@callback
def async_clear_mismatch(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """The entry's own unit answered, or the entry is gone."""
    for kind in (UNIT_REPLACED, WRONG_ADDRESS):
        ir.async_delete_issue(hass, DOMAIN, issue_id(kind, entry))


@callback
def async_move_entry(hass: HomeAssistant, entry: ConfigEntry, serial: str) -> None:
    """Give the entry, its device and its entities a new serial, keeping every entity id."""
    old = entry.unique_id or ""
    entities = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(entities, entry.entry_id):
        if entity.unique_id.startswith(f"{old}_"):
            entities.async_update_entity(entity.entity_id, new_unique_id=f"{serial}_{entity.unique_id[len(old) + 1 :]}")
    devices = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if (DOMAIN, old) in device.identifiers:
            devices.async_update_device(device.id, new_identifiers={(DOMAIN, serial)}, serial_number=serial)
    hass.config_entries.async_update_entry(entry, unique_id=serial)
    # The new unit announced itself and waits under Discovered; it is now this entry.
    for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN):
        if flow["context"].get("unique_id") == serial:
            hass.config_entries.flow.async_abort(flow["flow_id"])


class _MismatchFlow(RepairsFlow):
    def __init__(self, data: dict[str, Any]) -> None:
        self._entry_id: str = data["entry_id"]
        self._host: str = data["host"]
        self._found: str = data["found"]

    @property
    def _entry(self) -> ConfigEntry | None:
        return self.hass.config_entries.async_get_entry(self._entry_id)

    def _placeholders(self) -> dict[str, str] | None:
        issue = ir.async_get(self.hass).async_get_issue(self.handler, self.issue_id)
        return issue.translation_placeholders if issue else None

    async def _async_serial_at(self, host: str) -> str | None:
        """The serial the unit at host gives, or None when nothing answers."""
        try:
            info = await AirMasterClient(async_get_clientsession(self.hass), host).async_info()
        except AirMasterError:
            return None
        return info.get("serial") or ""


class UnitReplacedFlow(_MismatchFlow):
    """Confirm that a new board took the old one's place."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is not None:
            entry = self._entry
            if entry is None:
                return self.async_abort(reason="entry_gone")
            # The board may have been swapped back, or the address may have moved, since the repair was raised.
            if await self._async_serial_at(self._host) != self._found:
                return self.async_abort(reason="unit_changed", description_placeholders=self._placeholders())
            if self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, self._found) is not None:
                return self.async_abort(reason="unit_changed", description_placeholders=self._placeholders())
            async_move_entry(self.hass, entry, self._found)
            self.hass.config_entries.async_schedule_reload(entry.entry_id)
            return self.async_create_entry(data={})
        return self.async_show_form(step_id="confirm", data_schema=vol.Schema({}), description_placeholders=self._placeholders())


class WrongAddressFlow(_MismatchFlow):
    """Take the unit's own address and check it."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return await self.async_step_address()

    async def async_step_address(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            entry = self._entry
            if entry is None:
                return self.async_abort(reason="entry_gone")
            host = clean_host(user_input[CONF_HOST])
            serial = await self._async_serial_at(host)
            if serial is None:
                errors["base"] = "cannot_connect"
            elif serial != entry.unique_id:
                errors["base"] = "another_unit"
            else:
                self.hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_HOST: host})
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_create_entry(data={})
        return self.async_show_form(
            step_id="address",
            data_schema=self.add_suggested_values_to_schema(vol.Schema({vol.Required(CONF_HOST): str}), user_input),
            description_placeholders=self._placeholders(),
            errors=errors,
        )


async def async_create_fix_flow(hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None) -> RepairsFlow:
    """The repairs platform's entry point."""
    assert data is not None
    return UnitReplacedFlow(data) if issue_id.startswith(UNIT_REPLACED) else WrongAddressFlow(data)
