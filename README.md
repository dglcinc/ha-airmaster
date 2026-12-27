<!-- SPDX-License-Identifier: CC-BY-NC-4.0 -->
<!-- Copyright David Lewis -->
# AirMaster for Home Assistant

A Home Assistant integration for AirMaster air-handler units. It finds each unit on the local network, reads it over HTTP every 30 seconds and creates its sensors. It needs no MQTT broker, and it only reads: it never logs in to a unit and never changes a setting.

## Requirements

- Home Assistant 2026.11 or later, which includes the Marketplace. Home Assistant 2026.3 to 2026.10 needs [HACS](https://www.hacs.xyz/) installed.
- AirMaster firmware 1.3.0 or later. The unit's own page shows its version and installs an update.
- For automatic discovery, Home Assistant and the units on the same network segment. mDNS does not cross VLANs; a unit on another segment can still be added by address.

## Install

1. In Home Assistant open **Settings > Marketplace** and accept its warning.
2. Select **Add from link** at the top right, enter `https://github.com/dglcinc/ha-airmaster` and select **Add**. The Marketplace asks to connect a GitHub account the first time.
3. Open **AirMaster** in the list and select **Install**. Restart Home Assistant if a repair asks for it.

On Home Assistant 2026.10 and earlier, use HACS: open its top-right menu, choose **Custom repositories**, enter the same address with the type **Integration**, then find **AirMaster**, select **Download** and restart Home Assistant.

To install by hand, copy `custom_components/airmaster` into the `custom_components` folder of the Home Assistant configuration directory and restart.

## Add the units

After the restart each unit on the network appears under **Settings > Devices & services** as "Discovered: AirMaster", with its name and serial number. Select **Add** on each one and confirm.

To add a unit that was not discovered, select **Add integration**, choose **AirMaster** and enter the unit's host name or IP address, such as `kitchen.local`.

Each unit is identified by its serial number. When a unit takes a new IP address, its next announcement updates the address Home Assistant uses, once the unit at that address has answered with the same serial number.

### Replacing a unit

When a new board takes the place of an old one at the same address, Home Assistant raises a repair under **Settings > Repairs**: "Kitchen now answers as AM-0012". Select it and submit to move the unit's entry to the new serial number. Every entity keeps its id and its history, so dashboards and automations carry on. Adding the new board as a new unit instead gives it new entity ids and leaves the old ones behind.

A second repair, "Kitchen points at the address of Utility", appears when a unit's entry holds the address of another unit that is also set up. It asks for the unit's own address and stores it once the unit there has answered with the right serial number.

## What appears

One device per unit, named as the unit is named, with its serial number, firmware version and a link to its page.

| Entity | Type | Unit |
|---|---|---|
| Coil water supply, Coil water return | temperature | °F |
| Supply air, Return air | temperature | °F |
| Temperature *name*, one per extra probe named on the unit | temperature | °F |
| Airflow | volume flow rate | ft³/min |
| Blower speed | sensor | rpm |
| Call G, Y1, Y2, W1, W2, E | binary sensor, running | |
| Unit type, such as "Unico 2430" | diagnostic | |
| Control board | diagnostic binary sensor, connectivity | |
| WiFi signal | diagnostic | dBm |
| Stored airflow for G, Y1, Y2, W1, W2, E | diagnostic | ft³/min |

Home Assistant converts temperatures to the unit system it is set to.

Airflow, blower speed, the calls, the stored airflows and the unit type come from the Unico control board. They read "unknown" on a unit with no control board connected, and whenever the board has sent nothing for 10 seconds. Control board reads "Disconnected" at those times and "Connected" otherwise. A temperature reads "unknown" while its probe fails to read.

An extra probe appears within 30 seconds of being named on the unit's page. After a probe's name is removed there, its entity goes at the next restart or reload of the unit's entry.

## The card and the panel

The integration carries a dashboard card and a sidebar panel and registers both itself. No Lovelace resource is added by hand, and both work with no internet connection.

**The panel.** **AirMaster** in the sidebar shows every unit as one card, sorted by name. It appears when the first unit loads and goes when the last is removed, and any user can open it.

**The card.** Edit a dashboard, select **Add card** and choose **AirMaster**. The card's settings take the unit and an optional title. In YAML:

```yaml
type: custom:airmaster-card
device_id: 0a0e39fd9d53303e108e421f615947c0
title: Upstairs
```

From top to bottom the card shows:

1. The unit's name, the unit type beneath it when the control board reports one, and a link that opens the unit's own page.
2. Two dials, **Coil water** and **Air**, each with its supply and return temperatures beneath it.
3. The thermostat call, airflow and blower speed.
4. Each extra probe named on the unit.

**The dials.** A dial's arc is a temperature scale with its ends marked. The lit span runs from the cooler probe to the warmer, and the number in the middle is the difference between them, ΔT. The span and the number are orange on a heating call (W1, W2 or E) and blue on a cooling call (Y1 or Y2). With no heating or cooling call the span is grey and the dial reads "idle", since the two probes then say nothing about the coil. On a unit with no control board the dial shows the size of the difference, orange when the supply is the warmer and blue when it is the cooler.

The scale is 80 to 140 °F for water and 60 to 130 °F for air in heating, and 35 to 75 °F and 45 to 85 °F in cooling, converted when Home Assistant is set to Celsius. A reading beyond an end stops at it.

ΔT is counted in the direction of the call, so a working coil reads positive: supply minus return in heating, return minus supply in cooling. A negative figure means the coil is working against the call. It is worked out from the two temperatures as Home Assistant displays them, so it is in the unit system Home Assistant is set to. The temperatures under a dial are rounded to a whole degree Fahrenheit or a tenth Celsius.

The call reads as the unit's own page words it, such as "Cooling, high", with the letters of every active call beneath, and "Idle" when none is active. With several calls active the strongest names the mode, in the order E, W2, W1, Y2, Y1, G.

Selecting a value opens that entity's details. A reading the unit left out shows as a dash. On a unit with no control board data the call, airflow and blower speed are dimmed and the card says so. A unit that did not answer the last poll is marked **Offline**.

The card finds its entities by device, so renamed entities still appear. A unit set up through MQTT rather than this integration has no card and is absent from the panel.

After an update of the integration, restart Home Assistant and reload the browser tab or the mobile app once to load the new card.

## HTTP or MQTT

A unit can also publish to Home Assistant through an MQTT broker, set on its own page. Use one path per unit: with both, every entity appears twice. MQTT suits a house that already runs a broker, units on a different VLAN, or several systems reading the same unit, because a unit serves one HTTP request at a time.

## Troubleshooting

- **No unit is discovered.** Check that the unit's page opens from a computer on the same network as Home Assistant, then add the unit by address. Discovery needs mDNS between Home Assistant and the unit.
- **"This unit runs firmware …".** Update the unit from its own page, then add it again.
- **"This unit's firmware is newer than this integration can read."** Update the integration under **Settings > Updates**, restart, then add the unit again.
- **"The unit did not answer."** The unit is off, on its setup network, or busy; try again in a few seconds.
- **Every entity of one unit shows "unavailable" and stays so.** Look under **Settings > Repairs**; see Replacing a unit.
- **Entities show "unavailable".** A poll failed or timed out after 8 seconds. They return at the next poll that succeeds. Check the WiFi signal entity's history for a weak link.
- **Entities show "unknown".** The unit answered and left that reading out; see What appears.
- **A card shows "Custom element doesn't exist: airmaster-card".** The browser holds the page from before the integration was installed or updated. Reload the tab; in the mobile app, close and reopen it.
- **Diagnostics.** The device page's **Download diagnostics** gives the unit's last two answers, with the WiFi and MQTT names removed.

## Development

```
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-test.txt
.venv/bin/python -m pytest
```

`tests/fixtures/info.json` and `data.json` were recorded from a unit on firmware 1.3.2, with its WiFi name, group id and addresses replaced. The `_no_scb` pair is written from the firmware's format for a unit with no control board, a failed probe and two named extra probes.

## Licensing

Free for personal and other noncommercial use. Commercial use needs a separate licence from the copyright holder; ask through [github.com/dglcinc](https://github.com/dglcinc).

| Content | Licence |
|---|---|
| Code | PolyForm Noncommercial 1.0.0 (`LICENSE`) |
| Documents | CC BY-NC 4.0 (`LICENSE-DOCS`) |
