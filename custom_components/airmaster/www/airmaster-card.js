// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Copyright David Lewis
//
// The AirMaster dashboard card and the sidebar panel that shows one card per unit. The integration serves this module
// and loads it with every dashboard; it imports nothing, so it works with no internet connection.
//
// A unit's entities are found in the entity registry by device and translation key, the keys the integration sets,
// so renamed entities still resolve.

const DOMAIN = "airmaster";
const DASH = "–";

// The thermostat calls, strongest first, with the firmware page's wording. The first one that is on names the mode.
const CALLS = [
  ["e", "E", "Emergency heat", "heat"],
  ["w2", "W2", "Heating, high", "heat"],
  ["w1", "W1", "Heating, low", "heat"],
  ["y2", "Y2", "Cooling, high", "cool"],
  ["y1", "Y1", "Cooling, low", "cool"],
  ["g", "G", "Fan only", "fan"],
];
const TEMPERATURES = [
  ["wsup", "Water supply"],
  ["wret", "Water return"],
  ["asup", "Supply air"],
  ["aret", "Return air"],
];
// The two dials: title, supply key, return key, and the arc's scale in °F for heating and for cooling.
const DIALS = [
  ["Coil water", "wsup", "wret", [80, 140], [35, 75]],
  ["Air", "asup", "aret", [60, 130], [45, 85]],
];
// With no call to go by, a supply this far under its return, °F, puts a dial on the cooling scale.
const COOLING_MARGIN = 2;
const BLOWER = [
  ["cfm", "Airflow"],
  ["rpm", "Blower speed"],
];
const EXTRA = "extra";
const MODEL = "model";

const BADGE = `<svg class="badge" viewBox="-6 -6 12 12" aria-hidden="true"><circle r="5.4" fill="#135ea8"/><circle r="4.9" fill="none" stroke="#fff" stroke-width="0.22"/><path fill="#fff" fill-rule="evenodd" d="M-2.35 1.01V-2.51A.24 .24 0 0 1-2.11-2.75H-1.55A2 2 0 0 1-1.55 1.25H-2.11A.24 .24 0 0 1-2.35 1.01ZM-1.55-1.95V.45A1.2 1.2 0 0 0-1.55-1.95Z"/><path fill="#fff" d="M.8-1.23A.24 .24 0 0 1 1.04-1.47H1.36A.24 .24 0 0 1 1.6-1.23V1.59A.14 .14 0 0 0 1.74 1.73H2.793A.24 .24 0 0 1 3.033 1.97V2.29A.24 .24 0 0 1 2.793 2.53H1.04A.24 .24 0 0 1 .8 2.29Z"/></svg>`;

// The logo as one path in one colour, for the places Home Assistant draws an icon in the theme's colour: the disc,
// with the letters cut out of it. Home Assistant fills an icon's path by the nonzero rule, so the direction each
// outline is drawn in does the cutting: the disc one way, the letters the other, the D's counter the disc's way again.
const ICON_PREFIX = DOMAIN;
const ICONS = {
  logo: {
    viewBox: "-5.24 -5.24 10.48 10.48",
    path: "M0-4.8A4.8 4.8 0 1 0 0 4.8A4.8 4.8 0 1 0 0-4.8ZM-2.35 1.01V-2.51A.24 .24 0 0 1-2.11-2.75H-1.55A2 2 0 0 1-1.55 1.25H-2.11A.24 .24 0 0 1-2.35 1.01ZM-1.55-1.95V.45A1.2 1.2 0 0 0-1.55-1.95ZM.8-1.23A.24 .24 0 0 1 1.04-1.47H1.36A.24 .24 0 0 1 1.6-1.23V1.59A.14 .14 0 0 0 1.74 1.73H2.793A.24 .24 0 0 1 3.033 1.97V2.29A.24 .24 0 0 1 2.793 2.53H1.04A.24 .24 0 0 1 .8 2.29Z",
  },
};

/** Every ha-icon in the page showing one of this module's icons, through every shadow root. */
function iconElements(root, found = []) {
  for (const element of root.querySelectorAll("*")) {
    if (element.localName === "ha-icon" && String(element.icon || "").startsWith(`${ICON_PREFIX}:`)) found.push(element);
    if (element.shadowRoot) iconElements(element.shadowRoot, found);
  }
  return found;
}

/**
 * Register the icon set, so "airmaster:logo" works wherever Home Assistant takes an icon name.
 *
 * An ha-icon that asks for a prefix nobody has registered falls back to the retired iron-icon element, draws nothing
 * and never asks again. The sidebar can draw before this module arrives, so any icon that already fell back is sent
 * round once more.
 */
function registerIcons() {
  window.customIcons = window.customIcons || {};
  if (window.customIcons[ICON_PREFIX]) return;
  window.customIcons[ICON_PREFIX] = {
    getIcon: async (name) => ICONS[name] || { path: "" },
    getIconList: async () => Object.keys(ICONS).map((name) => ({ name, keywords: ["airmaster", "dl"] })),
  };
  for (const element of iconElements(document)) {
    if (!element._legacy) continue;
    const icon = element.icon;
    element._legacy = false;
    element.icon = "";
    element.icon = icon;
  }
}

const esc = (text) => String(text ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const deviceName = (device) => device.name_by_user || device.name || "AirMaster";

/** Every unit this integration set up, sorted by name. A unit set up through MQTT belongs to MQTT and is left out. */
function units(hass) {
  return Object.values(hass.devices || {})
    .filter((device) => (device.identifiers || []).some((id) => id[0] === DOMAIN))
    .sort((a, b) => deviceName(a).localeCompare(deviceName(b)));
}

/** One unit's entity ids: byKey maps a translation key (wsup, cfm, y1) to its entity, extras lists the extra probes. */
function entitiesOf(hass, deviceId) {
  const byKey = {};
  const extras = [];
  for (const entry of Object.values(hass.entities || {})) {
    if (entry.device_id !== deviceId || entry.platform !== DOMAIN || !entry.translation_key) continue;
    if (entry.translation_key === EXTRA) extras.push(entry.entity_id);
    else byKey[entry.translation_key] = entry.entity_id;
  }
  return { byKey, extras: extras.sort() };
}

/** The reading as a number in Home Assistant's unit system, or null when it is unknown, unavailable or missing. */
function reading(stateObj) {
  if (!stateObj || stateObj.state === "unknown" || stateObj.state === "unavailable" || stateObj.state === "") return null;
  const value = Number(stateObj.state);
  return Number.isFinite(value) ? value : null;
}

/** The value and unit as Home Assistant words them: its unit system, display precision and number format. */
function display(hass, stateObj) {
  if (reading(stateObj) === null) return { value: DASH, unit: "" };
  if (hass.formatEntityStateToParts) {
    const parts = hass.formatEntityStateToParts(stateObj);
    return {
      value: parts.filter((part) => part.type === "value").map((part) => part.value).join(""),
      unit: parts.filter((part) => part.type === "unit").map((part) => part.value).join(""),
    };
  }
  const unit = stateObj.attributes.unit_of_measurement || "";
  const text = hass.formatEntityState ? hass.formatEntityState(stateObj) : `${stateObj.state} ${unit}`;
  return unit && text.endsWith(unit) ? { value: text.slice(0, -unit.length).trim(), unit } : { value: text, unit: "" };
}

/** The decimals Home Assistant shows for an entity. */
function decimals(hass, stateObj) {
  const precision = hass.entities?.[stateObj.entity_id]?.display_precision;
  return Number.isInteger(precision) ? precision : (stateObj.state.split(".")[1] || "").length;
}

/** The locale that gives the number format the user chose in their profile. */
function numberLocale(locale) {
  switch (locale?.number_format) {
    case "comma_decimal":
      return "en-US";
    case "decimal_comma":
      return "de";
    case "space_comma":
      return "fr";
    case "quote_decimal":
      return "de-CH";
    case "system":
      return undefined;
    default:
      return locale?.language;
  }
}

/** first minus second, from the two values as displayed, with an explicit sign. */
// first minus second times direction (1 or -1); with direction 0, the size of the difference.
function difference(hass, first, second, direction) {
  const a = reading(first);
  const b = reading(second);
  if (a === null || b === null) return { value: DASH, unit: "" };
  const da = decimals(hass, first);
  const db = decimals(hass, second);
  const places = Math.max(da, db);
  const raw = Number((Number(a.toFixed(da)) - Number(b.toFixed(db))).toFixed(places));
  const value = direction ? direction * raw || 0 : Math.abs(raw);
  let text;
  try {
    text = new Intl.NumberFormat(numberLocale(hass.locale), { minimumFractionDigits: places, maximumFractionDigits: places }).format(value);
  } catch (err) {
    text = value.toFixed(places);
  }
  return { value: text.replace("-", "−"), unit: first.attributes.unit_of_measurement || "" };
}

/**
 * One dial. The arc is a temperature scale, 240 degrees and open at the bottom; the lit span runs from the cooler
 * probe to the warmer, and the middle holds the difference. mode is "heat", "cool", "idle" or "" when no control
 * board says which, and then the warmer side decides the colour.
 */
function dial(hass, supply, ret, mode, heating, cooling) {
  const a = reading(supply);
  const b = reading(ret);
  const celsius = (supply?.attributes.unit_of_measurement || "").includes("C");
  const local = (f) => (celsius ? Math.round((f - 32) / 1.8) : f);
  const margin = celsius ? COOLING_MARGIN / 1.8 : COOLING_MARGIN;
  const cool = mode === "cool" || (mode !== "heat" && a !== null && b !== null && a < b - margin);
  const [low, high] = (cool ? cooling : heating).map(local);
  const at = (t) => Math.min(1, Math.max(0, (t - low) / (high - low)));
  const point = (f) => {
    const angle = ((210 - 240 * f) * Math.PI) / 180;
    return `${(50 + 40 * Math.cos(angle)).toFixed(2)} ${(50 - 40 * Math.sin(angle)).toFixed(2)}`;
  };
  const arc = (f0, f1, cls) => `<path class="${cls}" d="M ${point(f0)} A 40 40 0 ${f1 - f0 > 0.75 ? 1 : 0} 1 ${point(f1)}"/>`;
  let body = arc(0, 1, "track");
  if (a === null || b === null) {
    body += `<text class="none" x="50" y="54">no reading</text>`;
  } else {
    const tone = mode === "idle" ? "idle" : mode || (a >= b ? "heat" : "cool");
    const from = at(Math.min(a, b));
    body += arc(from, Math.max(at(Math.max(a, b)), from + 0.004), `span ${tone}`);
    if (mode === "idle") {
      body += `<text class="big idle" x="50" y="52">idle</text>`;
    } else {
      const shown = difference(hass, supply, ret, mode === "heat" ? 1 : mode === "cool" ? -1 : 0);
      body += `<text class="big ${tone}" x="50" y="52">${esc(shown.value)}°</text><text class="small" x="50" y="62">ΔT</text>`;
    }
  }
  body += `<text class="small" x="7" y="81">${low}</text><text class="small" x="93" y="81">${high}</text>`;
  return `<svg viewBox="0 0 100 84" aria-hidden="true">${body}</svg>`;
}

/** An extra probe's own name, without the unit's name in front of it. */
function extraName(hass, stateObj, device) {
  if (hass.formatEntityName) {
    const name = hass.formatEntityName(stateObj, { type: "entity" });
    if (name) return name;
  }
  const name = stateObj.attributes.friendly_name || stateObj.entity_id;
  const prefix = `${deviceName(device)} `;
  return name.startsWith(prefix) ? name.slice(prefix.length) : name;
}

const CARD_STYLE = `
  :host { display: block; }
  ha-card { height: 100%; padding: 14px 16px 12px; box-sizing: border-box; color: var(--primary-text-color); }
  .head { display: flex; align-items: center; gap: 10px; min-height: 32px; }
  .badge { width: 26px; height: 26px; flex: none; }
  .titles { flex: 1; min-width: 0; }
  .model { font-size: 12.5px; line-height: 1.3; color: var(--secondary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .name { font-size: 18px; font-weight: 500; line-height: 1.25; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pill { flex: none; border: 1px solid var(--error-color, #b42318); color: var(--error-color, #b42318); border-radius: 12px; padding: 1px 9px; font-size: 12px; font-weight: 500; }
  .open { flex: none; display: flex; padding: 4px; margin-right: -4px; border-radius: 50%; color: var(--secondary-text-color); --mdc-icon-size: 20px; }
  .open:hover, .open:focus-visible { color: var(--primary-color); }
  .row { display: grid; gap: 4px 12px; padding: 10px 0; border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.3)); }
  .head + .row { margin-top: 10px; }
  .dials { grid-template-columns: 1fr 1fr; gap: 4px 16px; }
  .dial { min-width: 0; }
  .dial .l { font-weight: 500; }
  .dial svg { display: block; width: 100%; max-width: 220px; margin: 0 auto -14%; }
  .dial path { fill: none; stroke-width: 7; stroke-linecap: round; }
  .dial .track { stroke: var(--divider-color, rgba(127, 127, 127, 0.3)); }
  .dial path.heat { stroke: var(--state-climate-heat-color, #ff8100); }
  .dial path.cool { stroke: var(--state-climate-cool-color, #2b9af9); }
  .dial path.idle { stroke: var(--disabled-color, #bdbdbd); }
  .dial text { text-anchor: middle; fill: var(--secondary-text-color); font-variant-numeric: tabular-nums; }
  .dial text.big { font-size: 21px; font-weight: 500; }
  .dial text.heat { fill: var(--state-climate-heat-color, #ff8100); }
  .dial text.cool { fill: var(--state-climate-cool-color, #2b9af9); }
  .dial text.small { font-size: 6.5px; }
  .dial text.none { font-size: 12px; }
  .pair { display: grid; grid-template-columns: 1fr 1fr; position: relative; width: 64%; margin: 0 auto; }
  .pair .tile { text-align: center; }
  .pair .v { font-size: 16px; }
  .three { grid-template-columns: 1.25fr 1fr 1fr; }
  .three .v.call { font-size: 17px; }
  .grid { grid-template-columns: 1fr 1fr; }
  .wrap { min-width: 0; }
  .tile { min-width: 0; margin: 0; padding: 2px 0; border: 0; background: none; color: inherit; font: inherit; text-align: left; border-radius: 6px; }
  button.tile { cursor: pointer; }
  button.tile:hover .v, button.tile:focus-visible .v { color: var(--primary-color); }
  button.tile:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .v { font-size: 20px; font-weight: 500; line-height: 1.25; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .u { margin-left: 3px; font-size: 0.6em; font-weight: 400; color: var(--secondary-text-color); }
  .l { font-size: 12.5px; line-height: 1.3; color: var(--secondary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .heat { color: var(--state-climate-heat-color, #ff8100); }
  .cool { color: var(--state-climate-cool-color, #2b9af9); }
  .fan { color: var(--primary-color); }
  .dim .v, .dim .l, .dim svg { opacity: 0.45; }
  .note { padding-bottom: 10px; font-size: 12.5px; color: var(--secondary-text-color); }
  .empty { padding: 12px 0 4px; color: var(--secondary-text-color); font-size: 14px; }
  @container (max-width: 300px) {
    .three { grid-template-columns: 1fr 1fr; }
    .three .wrap { grid-column: 1 / -1; }
    .dials { grid-template-columns: 1fr; }
    .v { font-size: 17px; }
    .l { white-space: normal; }
  }
  ha-card { container-type: inline-size; }
`;

class AirMasterCard extends HTMLElement {
  static getConfigForm() {
    return {
      schema: [
        { name: "device_id", required: true, selector: { device: { filter: { integration: DOMAIN } } } },
        { name: "title", selector: { text: {} } },
      ],
      computeLabel: (field) => (field.name === "device_id" ? "AirMaster unit" : "Title (optional)"),
      computeHelper: (field) => (field.name === "title" ? "Shown in place of the unit's name." : undefined),
    };
  }

  static getStubConfig(hass) {
    return { device_id: units(hass)[0]?.id || "" };
  }

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("click", (event) => {
      const tile = event.target.closest("[data-entity]");
      if (tile) this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: tile.dataset.entity } }));
    });
  }

  setConfig(config) {
    this._config = config || {};
    this._seen = undefined;
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _render() {
    const hass = this._hass;
    const config = this._config;
    if (!hass || !config) return;
    const device = hass.devices?.[config.device_id];
    const found = device ? entitiesOf(hass, device.id) : { byKey: {}, extras: [] };
    const ids = [...Object.values(found.byKey), ...found.extras];

    // Home Assistant sets hass on every state change in the house; redraw only when this unit's part of it changed.
    const seen = JSON.stringify([
      config,
      device && [deviceName(device), device.configuration_url],
      hass.locale,
      ids.map((id) => [id, hass.states[id]?.state, hass.states[id]?.attributes.unit_of_measurement, hass.entities[id]?.display_precision, hass.entities[id]?.name]),
    ]);
    if (seen === this._seen) return;
    this._seen = seen;

    this.shadowRoot.innerHTML = `<style>${CARD_STYLE}</style><ha-card>${device ? this._unit(hass, config, device, found) : this._missing(config)}</ha-card>`;
  }

  _missing(config) {
    const text = config.device_id ? "This AirMaster unit is no longer set up. Choose another in the card's settings." : "Choose an AirMaster unit in the card's settings.";
    return `<div class="head">${BADGE}<div class="titles"><div class="name">${esc(config.title || "AirMaster")}</div></div></div><div class="empty">${text}</div>`;
  }

  _unit(hass, config, device, { byKey, extras }) {
    const state = (key) => hass.states[byKey[key]];
    const primary = [...TEMPERATURES, ...BLOWER, ...CALLS].map(([key]) => state(key));
    const offline = primary.every((stateObj) => !stateObj || stateObj.state === "unavailable");
    // With no control board connected, or one that has gone quiet, the unit leaves the board's keys out of its answer.
    const noBoard = !offline && [...BLOWER, ...CALLS].every(([key]) => !state(key) || state(key).state === "unknown" || state(key).state === "unavailable");

    const tile = (label, shown, entityId, extra = "") => {
      const body = `<div class="v ${extra}">${esc(shown.value)}${shown.unit ? `<span class="u">${esc(shown.unit)}</span>` : ""}</div><div class="l">${esc(label)}</div>`;
      return entityId ? `<button class="tile" data-entity="${esc(entityId)}" title="${esc(label)}">${body}</button>` : `<div class="tile">${body}</div>`;
    };
    const value = ([key, label]) => tile(label, display(hass, state(key)), byKey[key]);
    // Under a dial a temperature is a whole degree Fahrenheit or a tenth Celsius; the entity's details hold the rest.
    const degrees = (key, label) => {
      const value = reading(state(key));
      const celsius = (state(key)?.attributes.unit_of_measurement || "").includes("C");
      return tile(label, { value: value === null ? DASH : `${value.toFixed(celsius ? 1 : 0)}°`, unit: "" }, byKey[key]);
    };

    const active = CALLS.filter(([key]) => state(key)?.state === "on");
    // ΔT is counted in the direction of the call, supply minus return in heating and the reverse in cooling, so a working coil reads positive.
    // The dials' mode: the call's side, "idle" with a board and no heating or cooling call, "" with no board to say.
    const side = active.length ? active[0][3] : "fan";
    const mode = offline || noBoard ? "" : side === "fan" ? "idle" : side;
    let call;
    if (offline || noBoard) call = tile("Call", { value: DASH, unit: "" }, byKey.g);
    else if (active.length) call = tile(`Call ${active.map(([, code]) => code).reverse().join(" · ")}`, { value: active[0][2], unit: "" }, byKey[active[0][0]], `call ${active[0][3]}`);
    else call = tile("Call", { value: "Idle", unit: "" }, byKey.g, "call");

    // The air handler's type, as the model sensor words it; left out while the control board has not said.
    const model = state(MODEL);
    const type = model && !["unknown", "unavailable", ""].includes(model.state) ? `<div class="model">${esc(model.state)}</div>` : "";

    const url = device.configuration_url;
    const link = url ? `<a class="open" href="${esc(url)}" target="_blank" rel="noopener noreferrer" title="Open the unit's own page" aria-label="Open the unit's own page"><ha-icon icon="mdi:open-in-new"></ha-icon></a>` : "";

    return `
      <div class="head">${BADGE}<div class="titles"><div class="name">${esc(config.title || deviceName(device))}</div>${type}</div>${offline ? `<span class="pill">Offline</span>` : ""}${link}</div>
      <div class="row dials ${offline ? "dim" : ""}">${DIALS.map(
        ([title, supply, ret, heating, cooling]) => `<div class="dial"><div class="l">${title}</div>
          ${dial(hass, state(supply), state(ret), mode, heating, cooling)}
          <div class="pair">${degrees(supply, "Supply")}${degrees(ret, "Return")}</div></div>`,
      ).join("")}</div>
      <div class="row three ${offline || noBoard ? "dim" : ""}"><div class="wrap">${call}</div>${BLOWER.map(value).join("")}</div>
      ${noBoard ? `<div class="note">No control board data</div>` : ""}
      ${offline ? `<div class="note">The unit did not answer Home Assistant's last poll.</div>` : ""}
      ${extras.length ? `<div class="row grid ${offline ? "dim" : ""}">${extras.map((id) => tile(extraName(hass, hass.states[id] || { entity_id: id, attributes: {} }, device), display(hass, hass.states[id]), id)).join("")}</div>` : ""}
    `;
  }
}

const PANEL_STYLE = `
  :host { display: block; min-height: 100vh; background: var(--lovelace-background, var(--primary-background-color)); color: var(--primary-text-color); }
  header { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 4px; height: var(--header-height, 56px); padding: 0 12px; box-sizing: border-box;
    background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); border-bottom: var(--app-header-border-bottom, none); }
  h1 { margin: 0 0 0 8px; font-size: 20px; font-weight: 400; line-height: 1; }
  main { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 330px), 1fr)); gap: 12px; max-width: 1500px; margin: 0 auto; padding: 12px; box-sizing: border-box; }
  .empty { grid-column: 1 / -1; max-width: 460px; margin: 12vh auto 0; text-align: center; color: var(--secondary-text-color); line-height: 1.5; }
  .empty .badge { width: 56px; height: 56px; }
  .empty b { display: block; margin: 12px 0 4px; font-size: 18px; font-weight: 500; color: var(--primary-text-color); }
  .empty a { color: var(--primary-color); }
`;

class AirMasterPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>${PANEL_STYLE}</style><header><ha-menu-button></ha-menu-button><h1>AirMaster</h1></header><main></main>`;
    this._menu = this.shadowRoot.querySelector("ha-menu-button");
    this._main = this.shadowRoot.querySelector("main");
    this._cards = new Map();
    this._main.addEventListener("click", (event) => {
      const link = event.target.closest("a[data-path]");
      if (!link) return;
      event.preventDefault();
      history.pushState(null, "", link.dataset.path);
      window.dispatchEvent(new CustomEvent("location-changed"));
    });
  }

  set narrow(narrow) {
    this._menu.narrow = narrow;
  }

  set hass(hass) {
    this._menu.hass = hass;
    const ids = units(hass).map((device) => device.id);
    const order = ids.join();
    if (order !== this._order) {
      this._order = order;
      for (const id of [...this._cards.keys()]) if (!ids.includes(id)) this._cards.delete(id);
      for (const id of ids) {
        if (this._cards.has(id)) continue;
        const card = document.createElement("airmaster-card");
        card.setConfig({ type: "custom:airmaster-card", device_id: id });
        this._cards.set(id, card);
      }
      if (ids.length) this._main.replaceChildren(...ids.map((id) => this._cards.get(id)));
      else
        this._main.innerHTML = `<div class="empty">${BADGE}<b>No AirMaster units are set up</b>A unit on the same network as Home Assistant is found automatically.
          Add it under <a href="/config/integrations/integration/${DOMAIN}" data-path="/config/integrations/integration/${DOMAIN}">Settings &gt; Devices &amp; services</a>.</div>`;
    }
    for (const card of this._cards.values()) card.hass = hass;
  }
}

// The icons need no element, so they register before the wait below.
registerIcons();

// Home Assistant swaps window.customElements for its scoped registry as it starts, and this module can run first.
// An element defined before the swap is lost to the dashboard, so wait for Home Assistant's own root element.
await window.customElements.whenDefined("home-assistant");

if (!customElements.get("airmaster-card")) customElements.define("airmaster-card", AirMasterCard);
if (!customElements.get("airmaster-panel")) customElements.define("airmaster-panel", AirMasterPanel);

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === "airmaster-card")) {
  window.customCards.push({
    type: "airmaster-card",
    name: "AirMaster",
    description: "One AirMaster air-handler unit: a dial each for the coil water and the air, the thermostat call, airflow and blower speed.",
    preview: true,
    documentationURL: "https://github.com/dglcinc/ha-airmaster#the-card-and-the-panel",
  });
}
