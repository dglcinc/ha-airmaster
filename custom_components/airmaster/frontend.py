# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright David Lewis
"""The dashboard card and the sidebar panel, served from this folder so nobody adds a Lovelace resource by hand."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

STATIC_URL = "/airmaster_static"
MODULE = "airmaster-card.js"
PANEL_URL_PATH = "airmaster"
PANEL_ELEMENT = "airmaster-panel"
PANEL_TITLE = "AirMaster"
PANEL_ICON = "airmaster:logo"  # the icon set airmaster-card.js registers

DATA_MODULE_URL = f"{DOMAIN}_module_url"


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the module and load it with every dashboard. Called once, when the integration is set up."""
    integration = await async_get_integration(hass, DOMAIN)
    # The version in the address makes a browser fetch the module again after an update.
    url = f"{STATIC_URL}/{MODULE}?v={integration.version}"
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www"), cache_headers=False)])
    frontend.add_extra_js_url(hass, url)
    hass.data[DATA_MODULE_URL] = url


async def async_register_panel(hass: HomeAssistant) -> None:
    """Add the sidebar panel, unless another unit's entry already did."""
    if PANEL_URL_PATH in hass.data.get(frontend.DATA_PANELS, {}):
        return
    # The panel is the same module as the card, at the same address, so a browser loads it once.
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_ELEMENT,
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        module_url=hass.data[DATA_MODULE_URL],
        embed_iframe=False,
        require_admin=False,
    )


def async_remove_panel(hass: HomeAssistant) -> None:
    """Take the sidebar panel away."""
    frontend.async_remove_panel(hass, PANEL_URL_PATH, warn_if_unknown=False)
