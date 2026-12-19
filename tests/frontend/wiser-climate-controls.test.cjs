const assert=require("node:assert/strict");
const fs=require("node:fs");
const {resolve}=require("node:path");
const vm=require("node:vm");
const {test}=require("node:test");
const source=fs.readFileSync(resolve(__dirname,"../../custom_components/wiser/frontend/wiser-climate-controls.js"),"utf8");
const start=source.indexOf("const demandForState =");
const end=source.indexOf("const setWiserModeColor =",start);
const context=vm.createContext({});
vm.runInContext(source.slice(start,end)+"globalThis.status=climateStatusForState;",context);

test("native thermostat status uses HA attribute and state translations",()=>{
  const calls=[];
  const hass={
    formatEntityState:state=>{calls.push(["state",state]);return "HA off";},
    formatEntityAttributeName:(state,key)=>{calls.push(["name",state,key]);return "HA demand";},
    formatEntityAttributeValue:(state,key,value)=>{calls.push(["value",state,key,value]);return key==="hvac_action"?`HA ${value}`:"HA passive type";},
  };
  const normal={state:"auto",attributes:{percentage_demand:42}};
  assert.equal(context.status(normal,hass).label,"HA demand");
  assert.equal(context.status(normal,hass).value,"42%");
  assert.equal(context.status(normal,hass).separator,false);
  const passive={state:"auto",attributes:{is_passive:true,passive_control_type:"limiter",percentage_demand:12}};
  assert.equal(context.status(passive,hass).label,"HA passive type");
  assert.equal(context.status(passive,hass).value,"12%");
  assert.equal(context.status(passive,hass).separator,true);
  const water={state:"heat",attributes:{wiser_hot_water:true,is_heating:true}};
  assert.equal(context.status(water,hass).value,"HA heating");
  water.attributes.is_heating=false;
  assert.equal(context.status(water,hass).value,"HA idle");
  water.state="off";
  assert.equal(context.status(water,hass).value,"HA off");
  assert.ok(calls.every(call=>[normal,passive,water].includes(call[1])));
});

test("heating demand has no separator when its label is unavailable", () => {
  const room = { state: "auto", attributes: { percentage_demand: 0 } };
  const hass = {
    formatEntityAttributeName: () => "",
    formatEntityAttributeValue: () => " ",
  };
  assert.deepEqual({ ...context.status(room, hass) }, {
    label: "", value: "0%", separator: false,
  });
  room.attributes.is_passive = true;
  assert.equal(context.status(room, hass).label, "");
  assert.equal(context.status(room).value, "0%");
});

const enabledState = () => ({entity_id: "climate.wiser", state: "auto", attributes: {
  custom_ui_more_info: "wiser-climate-more-info", supported_features: 16,
  preset_modes: ["advance_schedule", "boost_30m", "boost_1h", "boost_2h", "boost_3h"],
}});

async function setupPassiveSummary() {
  const template = (strings, values) => Object.freeze({
    _$litType$: 1, strings: Object.freeze(strings), values: Object.freeze(values),
  });
  class NativeSummary {
    render() {
      this.nativeTemplate = template(["<div>", "</div>"], [
        template(["<span>", " - ", "</span>", ""], [
          "Idle (Auto)",
          template(["", ""], [this._formatters.formatEntityAttributeValue(this.stateObj, "preset_mode")]),
          "19 °C–22 °C; currently 19.1 °C / 57%",
        ]),
      ]);
      return this.nativeTemplate;
    }
  }
  const registry = new Map([["ha-climate-state", NativeSummary]]);
  const context = vm.createContext({
    HTMLElement: class {}, window: {},
    document: {querySelectorAll: () => []},
    customElements: {
      get: name => registry.get(name), define: (name, value) => registry.set(name, value),
      whenDefined: name => registry.has(name) ? Promise.resolve() : new Promise(() => {}),
    },
  });
  vm.runInContext(source + "globalThis.installSummary = installPassiveSummaryLabel;", context);
  await context.installSummary();
  const installedRender = NativeSummary.prototype.render;
  await context.installSummary();
  assert.equal(NativeSummary.prototype.render, installedRender);
  const summary = new NativeSummary();
  summary.stateObj = Object.freeze({...enabledState(), attributes: Object.freeze({
    ...enabledState().attributes, preset_mode: "passive", is_passive: true,
    passive_control_type: "temperature_limiter",
  })});
  summary.labels = {passive: "Passive mode", temperature_limiter: "Limiter", modulating: "Modulation"};
  summary._formatters = Object.freeze({
    formatEntityAttributeValue: (state, attribute, value = state.attributes[attribute]) => summary.labels[value] || value,
  });
  return summary;
}

test("native passive summary changes only display text and follows strategy and language changes", async () => {
  const summary = await setupPassiveSummary();
  const state = summary.stateObj;
  const formatters = summary._formatters;
  const label = rendered => rendered.values[0].values[1].values[0];
  let rendered = summary.render();
  assert.equal(label(rendered), "Limiter");
  assert.equal(label(summary.nativeTemplate), "Passive mode");
  assert.equal(rendered.values[0].values[0], "Idle (Auto)");
  assert.equal(rendered.values[0].values[2], "19 °C–22 °C; currently 19.1 °C / 57%");
  assert.equal(summary.stateObj, state);
  assert.equal(summary._formatters, formatters);
  assert.equal(state.attributes.preset_mode, "passive");
  assert.equal(state.attributes.passive_control_type, "temperature_limiter");
  assert.deepEqual(state.attributes.preset_modes, enabledState().attributes.preset_modes);

  summary.stateObj = {...state, attributes: {...state.attributes, passive_control_type: "modulating"}};
  assert.equal(label(summary.render()), "Modulation");
  summary.labels = {passive: "Mode passif", temperature_limiter: "Limiteur", modulating: "Modulation"};
  summary.stateObj = state;
  assert.equal(label(summary.render()), "Limiteur");
  assert.equal(label(summary.nativeTemplate), "Mode passif");
});

test("native summary leaves unrelated presets, disabled controls and missing strategy translations alone", async () => {
  const summary = await setupPassiveSummary();
  const state = summary.stateObj;
  for (const patch of [
    {custom_ui_more_info: undefined}, {is_passive: false}, {preset_mode: "boost"},
    {passive_control_type: undefined}, {passive_control_type: "future_strategy"},
  ]) {
    summary.stateObj = {...state, attributes: {...state.attributes, ...patch}};
    assert.equal(summary.render(), summary.nativeTemplate);
  }
  for (const value of ["unknown", "unavailable"]) {
    summary.stateObj = {...state, state: value};
    assert.equal(summary.render(), summary.nativeTemplate);
  }
  summary.stateObj = state;
  summary.labels = {passive: "Passive mode"};
  assert.equal(summary.render(), summary.nativeTemplate);
});

async function setupIcons() {
  class NativeFeature {
    constructor() {this._renderMenuIcon = value => ({nativeMenu: value});}
    _renderOptionIcon(option) {return {nativeOption: option.value};}
    willUpdate(changes) {this.nativeChanges = changes;}
    _getOptions() {return [];}
  }
  const registry = new Map([["hui-climate-preset-modes-card-feature", NativeFeature]]);
  const context = vm.createContext({
    HTMLElement: class {
      attributes = new Map();
      append(...children) { this.children = children; }
      toggleAttribute(key, enabled) {
        if (enabled) this.attributes.set(key, "");
        else this.attributes.delete(key);
      }
    },
    ResizeObserver: class {
      constructor(callback) { this.notify = callback; }
      observe() {}
      disconnect() {}
    },
    window: {}, clearTimeout() {},
    document: {
      querySelectorAll: () => [],
      createElement(tagName) {
        if (tagName === "wiser-climate-status") return new (registry.get(tagName))();
        return {tagName, offsetTop: 0, attributes: {}, setAttribute(key, value) {this.attributes[key] = value;}};
      },
    },
    customElements: {
      get: name => registry.get(name), define: (name, value) => registry.set(name, value),
      whenDefined: name => registry.has(name) ? Promise.resolve() : new Promise(() => {}),
    },
  });
  vm.runInContext(source + `
    globalThis.installPresetIcons = installBoostPresetEnhancement;
    globalThis.presetIcon = wiserPresetIcon;
    globalThis.applyClimateStyle = applyWiserClimateStyle;
  `, context);
  await context.installPresetIcons();
  return {context, NativeFeature, MoreInfo: registry.get("wiser-climate-more-info")};
}

test("thermostat humidity uses its own room reading, updates in place and removes stale displays", () => {
  class Element {
    constructor(tagName) { this.tagName = tagName; this.attributes = {}; this.children = []; }
    setAttribute(key, value) { this.attributes[key] = value; }
    append(...children) { for (const child of children) { child.parent = this; this.children.push(child); } }
    remove() { this.parent.children = this.parent.children.filter(child => child !== this); }
    querySelector(selector) {
      const match = element => selector.startsWith("[")
        ? Object.hasOwn(element.attributes, selector.slice(1, -1))
        : selector.startsWith("style[")
          ? element.tagName === "style" && Object.hasOwn(element.attributes, selector.slice(6, -1))
          : element.tagName === selector;
      for (const child of this.children) {
        if (match(child)) return child;
        const nested = child.querySelector(selector);
        if (nested) return nested;
      }
      return null;
    }
  }
  const start = source.indexOf("const climateStateForCard =");
  const end = source.indexOf("const nativeFeatureDisplays =", start);
  const context = vm.createContext({
    document: {createElement: tag => new Element(tag)},
    wiserClimateControlsEnabled: state => state?.attributes?.custom_ui_more_info === "wiser-climate-more-info",
  });
  vm.runInContext(source.slice(start, end) + "globalThis.renderHumidity = renderThermostatHumidity;", context);
  const root = new Element("shadow-root");
  root.append(new Element("ha-card"));
  const room = {...enabledState(), attributes: {...enabledState().attributes, current_humidity: 57}};
  const card = {
    _config: {entity: "climate.wiser"}, shadowRoot: root,
    hass: {states: {"climate.wiser": room, "sensor.other_room_humidity": {state: "99"}}},
    _formatters: {
      formatEntityAttributeValue(state, attribute) {
        assert.equal(state, room);
        assert.equal(attribute, "current_humidity");
        return `${state.attributes[attribute]} %`;
      },
      formatEntityAttributeName: () => "Humidité actuelle",
    },
  };
  context.renderHumidity(card);
  const reading = root.querySelector("[data-wiser-humidity]");
  assert.equal(reading.querySelector("span").textContent, "57 %");
  assert.equal(reading.attributes["aria-label"], "Humidité actuelle: 57 %");
  assert.equal(reading.querySelector("ha-icon").attributes["aria-hidden"], "true");
  for (const humidity of [0, 48.5, 100]) {
    room.attributes.current_humidity = humidity;
    context.renderHumidity(card);
    assert.equal(root.querySelector("[data-wiser-humidity]"), reading);
    assert.equal(reading.querySelector("span").textContent, `${humidity} %`);
  }
  for (const humidity of [null, undefined, NaN, Infinity, -1, 101, "unknown"]) {
    room.attributes.current_humidity = humidity;
    context.renderHumidity(card);
    assert.equal(root.querySelector("[data-wiser-humidity]"), null);
    assert.equal(root.querySelector("style[data-wiser-humidity-style]"), null);
  }
  room.attributes.current_humidity = 57;
  for (const patch of [
    {custom_ui_more_info: undefined}, {wiser_hot_water: true},
  ]) {
    const original = {...room.attributes};
    context.renderHumidity(card);
    Object.assign(room.attributes, patch);
    context.renderHumidity(card);
    assert.equal(root.querySelector("[data-wiser-humidity]"), null);
    room.attributes = original;
  }
  for (const state of ["unknown", "unavailable"]) {
    context.renderHumidity(card);
    room.state = state;
    context.renderHumidity(card);
    assert.equal(root.querySelector("[data-wiser-humidity]"), null);
    room.state = "auto";
  }
  context.renderHumidity(card);
  card._config.entity = "climate.missing";
  context.renderHumidity(card);
  assert.equal(root.querySelector("[data-wiser-humidity]"), null);
});

test("thermostat card and More Info render the same idle demand labels", async () => {
  const { context } = await setupIcons();
  const room = enabledState();
  room.attributes.percentage_demand = 0;
  const formatters = {
    formatEntityAttributeName: () => "Heating demand",
    formatEntityAttributeValue: () => "Temperature limiter",
  };
  const makeControl = (properties) => {
    const info = {
      append(status) { this.status = status; status.connectedCallback(); },
      querySelector: () => info.status,
    };
    return {
      ...properties,
      info,
      style: {
        setProperty(key, value) { this[key] = value; },
        getPropertyValue() { return ""; },
        getPropertyPriority() { return ""; },
      },
      shadowRoot: {
        querySelector: (selector) => {
          if (selector === "style[data-wiser-theme]") return {};
          if (selector === ".info") return info;
          return null;
        },
      },
    };
  };
  const thermostat = makeControl({ _formatters: formatters });
  const moreInfo = makeControl({});
  for (const [passive, label] of [[false, "Heating demand"], [true, "Temperature limiter"]]) {
    room.attributes.is_passive = passive;
    await context.applyClimateStyle(thermostat, room);
    await context.applyClimateStyle(moreInfo, room, formatters);
    for (const view of [thermostat, moreInfo]) {
      const status = view.info.status;
      assert.equal(status.children[0].textContent, label);
      assert.equal(status.children[1].textContent, "0%");
      assert.equal(status.attributes.has("data-separator"), passive);
      assert.equal(status.attributes.has("data-wrapped"), false);
    }
  }
  const status = thermostat.info.status;
  status.children[1].offsetTop = 20;
  status._resizeObserver.notify();
  assert.equal(status.attributes.has("data-wrapped"), true);
  status.children[1].offsetTop = 0;
  status._resizeObserver.notify();
  assert.equal(status.attributes.has("data-wrapped"), false);
});

test("icon metadata retains MDI fallbacks accepted by stock hassfest", () => {
  const catalogue = JSON.parse(fs.readFileSync(resolve(__dirname, "../../custom_components/wiser/icons.json"), "utf8"));
  const check = value => {
    if (typeof value === "object") for (const child of Object.values(value)) check(child);
    else assert.match(value, /^mdi:/);
  };
  check(catalogue);
});

test("enabled Wiser preset icons reference registered custom artwork", async () => {
  const {context} = await setupIcons();
  const icons = {window: {}};
  vm.runInNewContext(fs.readFileSync(resolve(__dirname, "../../custom_components/wiser/frontend/wiser-icons.js"), "utf8"), icons);
  const provider = icons.window.customIcons.wiser;
  const listed = await provider.getIconList();
  for (const [mode, expected] of Object.entries({boost_30m: "boost-30", boost_1h: "boost-1h", boost_2h: "boost-2h", boost_3h: "boost-3h"})) {
    assert.equal(context.presetIcon(enabledState(), mode), `wiser:${expected}`);
    assert.ok((await provider.getIcon(expected)).path);
    assert.ok(listed.some(icon => icon.name === expected));
  }
});

test("native icon rows and dropdowns follow the Wiser control option on each render", async () => {
  const {context, NativeFeature} = await setupIcons();
  const feature = new NativeFeature();
  feature._stateObj = enabledState();
  const changes = new Map();
  feature.willUpdate(changes);
  assert.equal(feature.nativeChanges, changes);
  const menuRenderer = feature._renderMenuIcon;
  await context.installPresetIcons();
  feature.willUpdate(new Map());
  assert.equal(feature._renderMenuIcon, menuRenderer);
  for (const mode of feature._stateObj.attributes.preset_modes) {
    const expected = context.presetIcon(feature._stateObj, mode);
    if (expected) {
      const rowIcon = feature._renderOptionIcon({value: mode});
      assert.equal(rowIcon.tagName, "ha-icon");
      assert.equal(rowIcon.attributes.icon, expected);
      assert.equal(rowIcon.attributes.slot, "graphic");
      assert.equal(feature._renderMenuIcon(mode).attributes.icon, expected);
    } else {
      assert.equal(feature._renderOptionIcon({value: mode}).nativeOption, mode);
      assert.equal(feature._renderMenuIcon(mode).nativeMenu, mode);
    }
  }
  for (const attributes of [{}, {custom_ui_more_info: "another-integration"}]) {
    feature._stateObj = {...feature._stateObj, attributes};
    assert.equal(feature._renderOptionIcon({value: "boost_1h"}).nativeOption, "boost_1h");
    assert.equal(feature._renderMenuIcon("boost_1h").nativeMenu, "boost_1h");
  }
  assert.equal(context.presetIcon(enabledState(), "constructor"), undefined);
  assert.equal(context.presetIcon(enabledState(), "Boost 57m"), undefined);
});

test("more-info presets keep native attribute labels and use custom icons only when enabled", async () => {
  const {context, MoreInfo} = await setupIcons();
  const menu = Object.create(MoreInfo.prototype);
  menu._stateObj = enabledState();
  menu._hass = {entities: {}};
  menu._presetSelect = {};
  menu._formatAttributeName = (_attr, fallback) => fallback;
  menu._formatPreset = value => `Translated ${value}`;
  menu._syncPresetSelect();
  for (const option of menu._presetSelect.options) {
    assert.equal(option.label, `Translated ${option.value}`);
    const icon = menu._presetSelect.renderIcon(option.value);
    assert.equal(icon.tagName, "ha-attribute-icon");
    assert.equal(icon.hass, menu._hass);
    assert.equal(icon.stateObj, menu._stateObj);
    assert.equal(icon.attribute, "preset_mode");
    assert.equal(icon.attributeValue, option.value);
    assert.equal(icon.icon, context.presetIcon(menu._stateObj, option.value));
  }
  delete menu._stateObj.attributes.custom_ui_more_info;
  assert.equal(menu._presetIcon("boost_1h").icon, undefined);
  assert.equal(menu._presetSelect.hidden, false);
  assert.equal(menu._presetSelect.disabled, false);
});

test("feature-position help uses HA for the standard layout and Wiser wording for dynamic wrapping", () => {
  const start = source.indexOf("const createFeaturePositionSchema =");
  const end = source.indexOf("const renderThermostatFeaturePositionEditor =", start);
  const context = vm.createContext({});
  vm.runInContext(source.slice(start, end) + "globalThis.featureSchema=createFeaturePositionSchema;", context);
  const translations = require("./catalogue-test-helpers.cjs");
  for (const language of translations.languages) {
    const schema = context.featureSchema({localize:translations.localizer(language)});
    const [bottom, inline] = schema.selector.select.options;
    assert.equal(bottom.description, translations.nativeLabel("ui.panel.lovelace.editor.card.tile.features_position_options.bottom_description"));
    assert.equal(inline.description, translations.catalogue(language).common.climate_inline_layout_description);
  }
});

test("feature editor loads Wiser help before refreshing and tracks language changes", async () => {
  const start = source.indexOf("function frontendTranslationHass");
  const end = source.indexOf("const renderThermostatFeaturePositionEditor =", start);
  let updates = 0;
  const context = vm.createContext({renderThermostatFeaturePositionEditor:()=>updates++});
  vm.runInContext(source.slice(start, end) + "globalThis.editorHass=featureEditorHass;", context);
  const translations = require("./catalogue-test-helpers.cjs");
  const editor = {};
  let loads = 0;
  for (const language of ["fr", "de"]) {
    editor.hass = {language, localize:()=>"", loadBackendTranslation:async(category, integrations)=>{
      loads++;
      assert.equal(category,"common");
      assert.deepEqual(Array.from(integrations),["wiser"]);
      return translations.localizer(language);
    }};
    assert.equal(context.editorHass(editor).localize("component.wiser.common.climate_inline_layout_description"),"");
    await editor.__wiserTranslationPromise;
    assert.equal(context.editorHass(editor).localize("component.wiser.common.climate_inline_layout_description"),
      translations.catalogue(language).common.climate_inline_layout_description);
  }
  assert.equal(loads,2);
  assert.equal(updates,2);
});
