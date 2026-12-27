# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""Adds a unit found by its _airmaster._tcp mDNS record, or by an address the user types."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import AirMasterClient, AirMasterError, api_supported, clean_host, firmware_supported
from .const import DOMAIN, MIN_FIRMWARE


class AirMasterConfigFlow(ConfigFlow, domain=DOMAIN):
    """One config entry per unit, keyed on its serial."""

    VERSION = 1

    def __init__(self) -> None:
        self._host = ""
        self._name = ""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A host name or address the user typed."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = clean_host(user_input[CONF_HOST])
            try:
                info = await AirMasterClient(async_get_clientsession(self.hass), host).async_info()
            except AirMasterError:
                errors["base"] = "cannot_connect"
            else:
                return await self._async_create(host, info)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(vol.Schema({vol.Required(CONF_HOST): str}), user_input),
            errors=errors,
        )

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """A unit announced itself. Its TXT record carries serial, name and host, and from firmware 1.3.3 fw and api."""
        properties = discovery_info.properties
        serial = properties.get("serial")
        if not serial:
            return self.async_abort(reason="not_airmaster")
        await self.async_set_unique_id(serial)
        host = discovery_info.host
        known = self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, serial)
        if known is not None and known.data.get(CONF_HOST) != host and not await self._async_answers_as(host, serial):
            # The record names an address where another unit, or nothing, answers. The unit that holds airmaster.local
            # answers on that name for the whole group, so a unit that takes the name for a moment is announced there.
            return self.async_abort(reason="already_configured")
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        fw = properties.get("fw")
        if fw and not firmware_supported(fw):
            return self._abort_too_old(fw)
        if not api_supported(properties.get("api")):
            return self.async_abort(reason="integration_too_old")
        self._host = discovery_info.host
        self._name = properties.get("name") or serial
        self.context["title_placeholders"] = {"name": self._name, "serial": serial}
        return await self.async_step_zeroconf_confirm()

    async def _async_answers_as(self, host: str, serial: str) -> bool:
        """Whether the unit at host gives this serial in /api/info."""
        try:
            info = await AirMasterClient(async_get_clientsession(self.hass), host).async_info()
        except AirMasterError:
            return False
        return info.get("serial") == serial

    async def async_step_zeroconf_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The user confirms the discovered unit, which is then read once."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await AirMasterClient(async_get_clientsession(self.hass), self._host).async_info()
            except AirMasterError:
                errors["base"] = "cannot_connect"
            else:
                return await self._async_create(self._host, info)
        return self.async_show_form(
            step_id="zeroconf_confirm",
            description_placeholders={"name": self._name, "serial": self.unique_id or "", "host": self._host},
            errors=errors,
        )

    async def _async_create(self, host: str, info: dict[str, Any]) -> ConfigFlowResult:
        serial = info.get("serial")
        if not serial:
            return self.async_abort(reason="not_airmaster")
        fw = str(info.get("fw", ""))
        if not firmware_supported(fw):
            return self._abort_too_old(fw)
        if not api_supported(info.get("api")):
            return self.async_abort(reason="integration_too_old")
        await self.async_set_unique_id(serial, raise_on_progress=False)
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        return self.async_create_entry(title=info.get("name") or serial, data={CONF_HOST: host})

    def _abort_too_old(self, fw: str) -> ConfigFlowResult:
        return self.async_abort(reason="firmware_too_old", description_placeholders={"version": fw or "unknown", "minimum": MIN_FIRMWARE})
