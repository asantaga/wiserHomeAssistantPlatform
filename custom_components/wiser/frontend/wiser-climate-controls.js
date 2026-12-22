/*! WISER-CARD-VERSION wiser-climate-controls 1.7.3-dev.14 */

// The structure and behaviour in this control deliberately follow Home
// Assistant's native MoreInfoClimate and HaStateControlClimateTemperature:
// https://github.com/home-assistant/frontend/blob/dev/src/dialogs/more-info/controls/more-info-climate.ts
// https://github.com/home-assistant/frontend/blob/dev/src/state-control/climate/ha-state-control-climate-temperature.ts
// Reviewed 2026-10-27. Home Assistant frontend is licensed under Apache-2.0.
// We reuse HA's registered temperature control instead of replacing its
// temperature/service behaviour. The Wiser presentation is applied to that
// same native control in both More Info and native Thermostat cards.

const WISER_MORE_INFO_TYPE = "wiser-climate-more-info";
const NATIVE_TEMPERATURE_CONTROL = "ha-state-control-climate-temperature";
const NATIVE_THERMOSTAT_CARD = "hui-thermostat-card";
const NATIVE_THERMOSTAT_EDITOR = "hui-thermostat-card-editor";
const NATIVE_PRESET_FEATURE = "hui-climate-preset-modes-card-feature";
const NATIVE_CLIMATE_STATE = "ha-climate-state";
const THERMOSTAT_FEATURE_ROW_ATTRIBUTE = "data-wiser-feature-row";
const THERMOSTAT_FEATURE_STYLE_ATTRIBUTE = "data-wiser-feature-layout";
const THERMOSTAT_FEATURE_SLOT_ATTRIBUTE = "data-wiser-feature-slot";
const WISER_THERMOSTAT_CONFIG_KEYS = ["features_position", "show_heating_glow", "show_humidity"];
const TARGET_TEMPERATURE = 1;
const TARGET_TEMPERATURE_RANGE = 2;
const PRESET_MODE = 16;

const MODE_ICONS = {
  auto: "mdi:calendar-clock",
  heat: "mdi:fire",
  off: "mdi:power",
};

const localize = (hass, key, fallback, values) => hass?.localize?.(key, values) || fallback;

// HA exception keys select the user-language message; retain raw diagnostics as a fallback.
const actionErrorMessage = async (hass, error, service) => {
  if (error?.translation_domain && error?.translation_key) {
    const key = `component.${error.translation_domain}.exceptions.${error.translation_key}.message`;
    try {
      const loaded = await hass?.loadBackendTranslation?.("exceptions", [error.translation_domain]);
      const translated = (typeof loaded === "function" ? loaded : hass?.localize)?.(key, error.translation_placeholders || {});
      if (translated && translated !== key) return translated;
    } catch (_error) {
      // Preserve the server's message if its translation cannot be loaded.
    }
  }
  return error?.message || localize(hass, "ui.notification_toast.action_failed", "", {service});
};

const titleCase = (value) =>
  String(value || "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());

const climateStyleGenerations = new WeakMap();
const originalClimateModeColors = new WeakMap();

const visitShadowDom = (root, visitor) => {
  for (const element of root.querySelectorAll?.("*") || []) {
    visitor(element);
    if (element.shadowRoot) visitShadowDom(element.shadowRoot, visitor);
  }
};

const refreshExistingElements = (localName, refresh) => {
  visitShadowDom(document, (element) => {
    if (element.localName === localName) refresh(element);
  });
};

const demandForState = (stateObj) => {
  const demand = Number(stateObj?.attributes?.percentage_demand);
  return Number.isFinite(demand) ? demand : 0;
};

const nativeWaterHeaterStateColor = (state) =>
  state === "off"
    ? "var(--state-water_heater-off-color, var(--state-water_heater-inactive-color, var(--state-inactive-color)))"
    : `var(--state-water_heater-${state}-color, var(--state-water_heater-active-color, var(--state-active-color)))`;

const climateStatusForState = (stateObj, hass) => {
  const attributes = stateObj?.attributes;
  if (attributes?.wiser_hot_water) {
    if (stateObj.state === "off") {
      return { value: hass?.formatEntityState?.(stateObj) || stateObj.state };
    }
    return { value: hass?.formatEntityAttributeValue?.(
      stateObj, "hvac_action", attributes.is_heating ? "heating" : "idle"
    ) || "" };
  }
  const label = attributes?.is_passive
    ? hass?.formatEntityAttributeValue?.(stateObj, "passive_control_type")
    : hass?.formatEntityAttributeName?.(stateObj, "percentage_demand");
  return {
    label: label?.trim(),
    value: `${demandForState(stateObj)}%`,
    separator: Boolean(attributes?.is_passive),
  };
};

const wiserClimateControlsEnabled = (stateObj) =>
  stateObj?.attributes?.custom_ui_more_info === WISER_MORE_INFO_TYPE;

// Replace one translated text value in Lit's nested template output. Entity data,
// native formatters and the original template are never modified.
const replacePassivePresetLabel = (template, presetLabel, strategyLabel) => {
  if (template === presetLabel) return strategyLabel;
  if (Array.isArray(template)) {
    return template.map(value => replacePassivePresetLabel(value, presetLabel, strategyLabel));
  }
  if (!template?.strings || !Array.isArray(template.values)) return template;
  return {
    ...template,
    values: template.values.map(value => replacePassivePresetLabel(value, presetLabel, strategyLabel)),
  };
};

const installPassiveSummaryLabel = async () => {
  await customElements.whenDefined(NATIVE_CLIMATE_STATE);
  const prototype = customElements.get(NATIVE_CLIMATE_STATE)?.prototype;
  if (!prototype || prototype.__wiserPassiveSummaryInstalled || typeof prototype.render !== "function") return;
  const originalRender = prototype.render;
  prototype.render = function (...args) {
    const template = originalRender.apply(this, args);
    const stateObj = this.stateObj;
    const attributes = stateObj?.attributes;
    const strategy = attributes?.passive_control_type;
    if (!wiserClimateControlsEnabled(stateObj)
      || !attributes.is_passive || attributes.preset_mode !== "passive"
      || !["modulating", "temperature_limiter"].includes(strategy)
      || ["unknown", "unavailable"].includes(stateObj.state)
      || typeof this._formatters?.formatEntityAttributeValue !== "function") return template;

    // Explicit values select compact translated display labels; the actual
    // preset remains passive and the strategy attribute keeps its full label.
    const presetLabel = this._formatters.formatEntityAttributeValue(stateObj, "preset_mode");
    const strategyLabel = this._formatters.formatEntityAttributeValue(stateObj, "preset_mode", strategy);
    if (!presetLabel || !strategyLabel || strategyLabel === strategy) return template;
    return replacePassivePresetLabel(template, presetLabel, strategyLabel);
  };
  prototype.__wiserPassiveSummaryInstalled = true;
  refreshExistingElements(NATIVE_CLIMATE_STATE, element => element.requestUpdate());
};

const HEATING_PRESET_ICONS = {
  boost_30m: "wiser:boost-30",
  boost_1h: "wiser:boost-1h",
  boost_2h: "wiser:boost-2h",
  boost_3h: "wiser:boost-3h",
};

const wiserPresetIcon = (stateObj, value) =>
  wiserClimateControlsEnabled(stateObj) && Object.hasOwn(HEATING_PRESET_ICONS, value)
    ? HEATING_PRESET_ICONS[value] : undefined;

const createWiserPresetIcon = (stateObj, value) => {
  const name = wiserPresetIcon(stateObj, value);
  if (!name) return undefined;
  const icon = document.createElement("ha-icon");
  icon.setAttribute("icon", name);
  return icon;
};

const setWiserModeColor = (control, property, color) => {
  const original = originalClimateModeColors.get(control);
  if (original && original.property !== property) {
    if (original.value) {
      control.style.setProperty(
        original.property, original.value, original.priority
      );
    } else {
      control.style.removeProperty(original.property);
    }
    originalClimateModeColors.delete(control);
  }
  if (!property) return;
  if (original?.property !== property) {
    originalClimateModeColors.set(control, {
      property,
      value: control.style.getPropertyValue(property),
      priority: control.style.getPropertyPriority(property),
    });
  }
  control.style.setProperty(property, color);
};

const clearWiserClimateStyle = (control) => {
  const injectedStyle = control.shadowRoot?.querySelector(
    "style[data-wiser-theme]"
  );
  control.shadowRoot?.querySelector("wiser-climate-status")?.remove();
  if (
    !climateStyleGenerations.has(control) &&
    !injectedStyle &&
    !control.style.getPropertyValue("--wiser-slider-color")
  ) {
    return;
  }

  climateStyleGenerations.set(
    control,
    (climateStyleGenerations.get(control) || 0) + 1
  );
  for (const property of [
    "--wiser-slider-color",
    "--wiser-slider-opacity",
    "--wiser-label-color",
  ]) {
    control.style.removeProperty(property);
  }
  setWiserModeColor(control);
  injectedStyle?.remove();
  control.shadowRoot
    ?.querySelector("ha-control-circular-slider")
    ?.shadowRoot?.querySelector("style[data-wiser-theme]")
    ?.remove();
};

const applyWiserClimateStyle = async (
  control, stateObj, hass = control?._formatters ?? control?.hass ?? control?._hass
) => {
  if (!control || !wiserClimateControlsEnabled(stateObj)) {
    if (control) clearWiserClimateStyle(control);
    return;
  }

  const generation = (climateStyleGenerations.get(control) || 0) + 1;
  climateStyleGenerations.set(control, generation);
  await control.updateComplete;
  if (generation !== climateStyleGenerations.get(control) || !control.shadowRoot) return;

  const demand = demandForState(stateObj);
  const passive = Boolean(stateObj.attributes.is_passive);
  const hotWater = Boolean(stateObj.attributes.wiser_hot_water);
  const heatingWater = hotWater && Boolean(stateObj.attributes.is_heating);
  const state = stateObj.state;
  const passiveMode = passive && (state === "auto" || state === "heat");
  const sliderColor = hotWater
    ? heatingWater
      ? "var(--state-climate-heat-color, var(--deep-orange-color))"
      : nativeWaterHeaterStateColor(state)
    : passiveMode
      ? state === "auto"
        ? "var(--passive-auto-color, var(--light-green-color))"
        : "var(--passive-heat-color, var(--amber-color))"
      : "var(--slider-color, var(--disabled-color))";
  const modeColor = hotWater
    ? sliderColor
    : passiveMode
      ? sliderColor
      : state === "auto"
        ? "var(--climate-auto-color, var(--green-color))"
        : "var(--climate-heat-color, var(--deep-orange-color))";
  const sliderOpacity = hotWater && state !== "off"
    ? "var(--slider-hot-water-opacity, 1)"
    : passiveMode
      ? "var(--slider-passive-range-opacity, 1)"
      : "var(--slider-opacity, var(--slider-theme-opacity, .3))";
  const highlighted = hotWater ? heatingWater : demand > 0;
  const labelColor = highlighted
    ? hotWater
      ? "var(--state-climate-heat-color, var(--deep-orange-color))"
      : "var(--label-text-highlight-color, var(--deep-orange-color, inherit))"
    : "var(--thermostat-primary-text-color, var(--primary-text-color))";

  control.style.setProperty("--wiser-slider-color", sliderColor);
  control.style.setProperty("--wiser-slider-opacity", sliderOpacity);
  control.style.setProperty("--wiser-label-color", labelColor);
  // Heating hot water in Heat mode already reads the theme's heat colour.
  const modeProperty = heatingWater && state === "heat"
    ? undefined
    : `--state-climate-${state}-color`;
  setWiserModeColor(control, modeProperty, modeColor);
  let style = control.shadowRoot.querySelector("style[data-wiser-theme]");
  if (!style) {
    style = document.createElement("style");
    style.dataset.wiserTheme = "";
    control.shadowRoot.append(style);
  }
  style.textContent = `
    .buttons { visibility: var(--button-visibility, visible) !important; }
    .label, .info, .info > p {
      color: var(--thermostat-primary-text-color, var(--primary-text-color)) !important;
    }
    .container:not(.xs) .info { translate: 0 -1em; }
    .info > wiser-climate-status {
      position: relative;
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      align-items: flex-start;
      column-gap: .3em;
      color: var(--extra-info-text-color, var(--action-color));
      font-weight: var(--ha-font-weight-medium, 500);
      line-height: 1.25;
      margin-top: var(--extra-info-margin-top, -6px);
      max-inline-size: 72%;
      overflow-wrap: anywhere;
      text-align: center;
      text-wrap: balance;
    }
    .info > wiser-climate-status[data-wrapped] {
      margin-bottom: -1lh;
    }
    .info > wiser-climate-status[data-separator] { column-gap: .8em; }
    .info > wiser-climate-status > span {
      position: relative;
      flex: 0 0 auto;
      max-inline-size: 100%;
      pointer-events: none;
    }
    .info > wiser-climate-status { pointer-events: none; }
    wiser-climate-status[data-separator]:not([data-wrapped]) > span:last-child::before {
      content: "·";
      position: absolute;
      inset-inline-end: 100%;
      inline-size: .8em;
      text-align: center;
    }
    .container.xs .info > wiser-climate-status { display: none; }
    ha-control-circular-slider::after {
      opacity: var(--wiser-heating-glow-opacity, 0.15) !important;
    }
    .container .label { color: var(--wiser-label-color) !important; }
    ${
      highlighted
        ? hotWater
          ? ".container { --action-color: var(--state-climate-heat-color, var(--deep-orange-color)) !important; }"
          : ".container { --action-color: var(--radial-glow-color, var(--deep-orange-color)) !important; }"
        : ""
    }
    ha-control-circular-slider {
      --control-circular-slider-high-color: ${hotWater
        ? "var(--wiser-slider-color)"
        : "var(--custom-theme-control-circular-slider-high-color, var(--disabled-color))"} !important;
      --control-circular-slider-low-color: var(--wiser-slider-color) !important;
      --control-circular-slider-background: var(--wiser-slider-color) !important;
      --control-circular-slider-background-opacity: var(--wiser-slider-opacity) !important;
    }
  `;

  const info = control.shadowRoot.querySelector(".info");
  if (info) {
    let status = info.querySelector("wiser-climate-status");
    if (!status) {
      status = document.createElement("wiser-climate-status");
      info.append(status);
    }
    status.setStatus(climateStatusForState(stateObj, hass));
  }

  const slider = control.shadowRoot.querySelector("ha-control-circular-slider");
  if (!slider) return;
  await slider.updateComplete;
  if (generation !== climateStyleGenerations.get(control) || !slider.shadowRoot) return;

  let sliderStyle = slider.shadowRoot.querySelector("style[data-wiser-theme]");
  if (!sliderStyle) {
    sliderStyle = document.createElement("style");
    sliderStyle.dataset.wiserTheme = "";
    slider.shadowRoot.append(sliderStyle);
  }
  sliderStyle.textContent = `
    .arc.arc-clear {
      stroke-width: var(--custom-theme-slider-high-stroke-width, 25px);
    }
    path.arc.arc-colored.high {
      opacity: ${hotWater
        ? "1"
        : "var(--custom-theme-control-circular-slider-high-color-opacity, var(--slider-theme-opacity, .3))"} !important;
      ${hotWater ? "stroke: var(--wiser-slider-color) !important;" : ""}
      stroke-width: 25px;
    }
    .current {
      stroke: color-mix(in srgb, var(--wiser-slider-color), #000 50%) !important;
    }
    .arc-current {
      opacity: .5 !important;
      stroke: var(--primary-text-color) !important;
    }
    .arc.arc-active.high { opacity: ${hotWater ? "1" : "0"} !important; }
    .target-border.high, .target-border.low {
      opacity: 1 !important;
      stroke: var(--wiser-slider-color) !important;
    }
  `;
};

class WiserClimateStatus extends HTMLElement {
  connectedCallback() {
    this._resizeObserver = new ResizeObserver(() => this._updateSeparator());
    this._resizeObserver.observe(this);
  }

  disconnectedCallback() {
    this._resizeObserver?.disconnect();
  }

  setStatus({ label, value, separator }) {
    if (!this._label) {
      this._label = document.createElement("span");
      this._value = document.createElement("span");
      this.append(this._label, this._value);
    }
    this._label.hidden = !label;
    this._label.textContent = label || "";
    this._value.textContent = value;
    this.toggleAttribute("data-separator", Boolean(label && separator));
    this._updateSeparator();
  }

  _updateSeparator() {
    this.toggleAttribute("data-wrapped", this._value?.offsetTop > this._label?.offsetTop);
  }
}

if (!customElements.get("wiser-climate-status")) {
  customElements.define("wiser-climate-status", WiserClimateStatus);
}

class WiserClimateMoreInfo extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  set hass(hass) {
    this._hass = hass;
    frontendTranslationHass(this, hass, () => this._render());
    this._render();
  }

  get hass() {
    return this._hass;
  }

  set stateObj(stateObj) {
    this._stateObj = stateObj;
    this._render();
  }

  get stateObj() {
    return this._stateObj;
  }

  connectedCallback() {
    this._render();
  }

  disconnectedCallback() {
    clearTimeout(this._boostCountdownTimer);
  }

  async _ensureNativeTemperatureControl() {
    if (customElements.get(NATIVE_TEMPERATURE_CONTROL)) {
      return;
    }

    if (!this._nativeControlPromise) {
      this._nativeControlPromise = (async () => {
        // This is the public custom-card helper route used by HA custom cards.
        // Constructing a thermostat card asks HA to load its native climate
        // state control without relying on private chunk URLs.
        if (window.loadCardHelpers && this._stateObj) {
          const helpers = await window.loadCardHelpers();
          const loader = helpers.createCardElement({
            type: "thermostat",
            entity: this._stateObj.entity_id,
          });
          loader.hass = this._hass;
        }
        await customElements.whenDefined(NATIVE_TEMPERATURE_CONTROL);
      })();
    }

    await this._nativeControlPromise;
    this._render();
  }

  _formatAttribute(attribute) {
    if (this._hass?.formatEntityAttributeValue) {
      return this._hass.formatEntityAttributeValue(this._stateObj, attribute);
    }
    const value = this._stateObj?.attributes?.[attribute];
    return value == null ? "" : String(value);
  }

  _formatAttributeName(attribute, fallback) {
    return (
      this._hass?.formatEntityAttributeName?.(this._stateObj, attribute) ||
      fallback
    );
  }

  _formatState(value) {
    if (this._hass?.formatEntityState) {
      return this._hass.formatEntityState(this._stateObj, value);
    }
    return titleCase(value);
  }

  _formatPreset(value) {
    if (this._hass?.formatEntityAttributeValue) {
      return this._hass.formatEntityAttributeValue(
        this._stateObj,
        "preset_mode",
        value
      );
    }
    return titleCase(value);
  }

  _createModeIcon(mode) {
    const icon = document.createElement("ha-icon");
    icon.setAttribute("icon", MODE_ICONS[mode] || "mdi:radiator");
    return icon;
  }

  _presetIcon(value) {
    const icon = document.createElement("ha-attribute-icon");
    icon.hass = this._hass;
    icon.stateObj = this._stateObj;
    icon.attribute = "preset_mode";
    icon.attributeValue = value;
    icon.icon = wiserPresetIcon(this._stateObj, value);
    return icon;
  }

  _commonText(key) {
    return localize(frontendTranslationHass(this, this._hass, () => this._render()),
      `component.wiser.common.${key}`, "");
  }

  _showLoadError(message) {
    const error = document.createElement("p");
    error.className = "load-error";
    error.style.color = "var(--error-color)";
    error.style.textAlign = "center";
    error.textContent = message;
    this.shadowRoot.replaceChildren(error);
  }

  async _setHvacMode(event) {
    event.stopPropagation();
    const value = event.detail?.item?.value ?? event.detail?.value;
    if (!value || value === this._stateObj?.state) return;
    await this._callService("set_hvac_mode", { hvac_mode: value });
  }

  async _setPresetMode(event) {
    event.stopPropagation();
    const value = event.detail?.item?.value ?? event.detail?.value;
    if (!value || value === this._stateObj?.attributes?.preset_mode) return;
    await this._callService("set_preset_mode", { preset_mode: value });
  }

  async _callService(service, data) {
    try {
      await this._hass.callService("climate", service, {
        entity_id: this._stateObj.entity_id,
        ...data,
      });
    } catch (error) {
      this.dispatchEvent(
        new CustomEvent("hass-notification", {
          bubbles: true,
          composed: true,
          detail: {
            message: await actionErrorMessage(this._hass, error, `climate.${service}`),
            duration: 10000,
          },
        })
      );
    }
  }

  _build() {
    const style = document.createElement("style");
    style.textContent = `
      :host {
        color: var(--primary-text-color);
        display: flex;
        flex: 1;
        flex-direction: column;
        justify-content: space-between;
      }
      .current {
        display: flex;
        flex-direction: row;
        align-items: center;
        justify-content: center;
        margin-bottom: var(--ha-space-10, 40px);
        text-align: center;
      }
      .current > div {
        display: flex;
        flex: 1;
        flex-direction: column;
        align-items: center;
      }
      .current p { margin: 0; color: var(--primary-text-color); }
      .current .label {
        font-size: var(--ha-font-size-m, 14px);
        line-height: var(--ha-line-height-condensed, 1.2);
        letter-spacing: .4px;
        margin-bottom: var(--ha-space-1, 4px);
        opacity: .8;
      }
      .current .value {
        direction: ltr;
        font-size: var(--ha-font-size-xl, 24px);
        font-weight: var(--ha-font-weight-medium, 500);
        line-height: var(--ha-line-height-condensed, 1.2);
      }
      .controls {
        display: flex;
        flex: 1;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        margin-bottom: var(--ha-space-6, 24px);
      }
      .selects {
        display: flex;
        flex-flow: row wrap;
        gap: var(--ha-space-3, 12px);
        justify-content: center;
        margin-inline: auto;
        max-width: 450px;
        width: 100%;
      }
      .selects > * {
        flex: 0 1 160px;
        min-width: 120px;
      }
      ha-circular-progress { display: block; margin: 40px auto; }
      .load-error { color: var(--error-color); text-align: center; }
    `;

    const current = document.createElement("div");
    current.className = "current";
    const currentColumn = document.createElement("div");
    const currentLabel = document.createElement("p");
    currentLabel.className = "label";
    const currentValue = document.createElement("p");
    currentValue.className = "value";
    currentColumn.append(currentLabel, currentValue);
    const humidityColumn = document.createElement("div");
    const humidityLabel = document.createElement("p");
    humidityLabel.className = "label";
    const humidityValue = document.createElement("p");
    humidityValue.className = "value";
    humidityColumn.append(humidityLabel, humidityValue);
    current.append(currentColumn, humidityColumn);

    const controls = document.createElement("div");
    controls.className = "controls";
    const temperatureControl = document.createElement(
      NATIVE_TEMPERATURE_CONTROL
    );
    temperatureControl.preventInteractionOnScroll = true;
    controls.append(temperatureControl);

    const selects = document.createElement("div");
    selects.className = "selects";
    const modeSelect = document.createElement("ha-control-select-menu");
    const modeIcon = document.createElement("ha-icon");
    modeIcon.setAttribute("slot", "icon");
    modeSelect.append(modeIcon);
    modeSelect.addEventListener("wa-select", (event) =>
      void this._setHvacMode(event)
    );
    selects.append(modeSelect);

    const presetSelect = document.createElement("ha-control-select-menu");
    const presetIcon = document.createElement("ha-icon");
    presetIcon.setAttribute("slot", "icon");
    presetIcon.setAttribute("icon", "mdi:tune-variant");
    presetSelect.append(presetIcon);
    presetSelect.addEventListener("wa-select", (event) =>
      void this._setPresetMode(event)
    );
    selects.append(presetSelect);

    this.shadowRoot.replaceChildren(style, current, controls, selects);
    this._current = current;
    this._currentLabel = currentLabel;
    this._currentValue = currentValue;
    this._humidityColumn = humidityColumn;
    this._humidityLabel = humidityLabel;
    this._humidityValue = humidityValue;
    this._temperatureControl = temperatureControl;
    this._modeSelect = modeSelect;
    this._modeIconElement = modeIcon;
    this._presetSelect = presetSelect;
  }

  _sync() {
    const stateObj = this._stateObj;
    const currentTemperature = stateObj.attributes.current_temperature;
    this._current.hidden = currentTemperature == null;
    this._currentLabel.textContent = this._formatAttributeName(
      "current_temperature",
      "Current temperature"
    );
    this._currentValue.textContent = this._formatAttribute(
      "current_temperature"
    );
    const currentHumidity = stateObj.attributes.current_humidity;
    this._humidityColumn.hidden = currentHumidity == null;
    this._humidityLabel.textContent = this._formatAttributeName(
      "current_humidity",
      "Current humidity"
    );
    this._humidityValue.textContent = this._formatAttribute(
      "current_humidity"
    );

    this._temperatureControl.stateObj = stateObj;
    this._temperatureControl.preventInteractionOnScroll = true;

    const modes = Array.isArray(stateObj.attributes.hvac_modes)
      ? stateObj.attributes.hvac_modes
      : [];
    this._modeSelect.label = localize(
      this._hass,
      "ui.card.climate.mode",
      "Mode"
    );
    this._modeSelect.value = stateObj.state;
    this._modeSelect.disabled = stateObj.state === "unavailable";
    this._modeSelect.options = modes.map((mode) => ({
      value: mode,
      label: this._formatState(mode),
    }));
    this._modeSelect.renderIcon = (value) => this._createModeIcon(value);
    this._modeIconElement.setAttribute(
      "icon",
      MODE_ICONS[stateObj.state] || "mdi:radiator"
    );

    this._syncPresetSelect();
    void this._applyClimateStyle();
  }

  _syncPresetSelect() {
    clearTimeout(this._boostCountdownTimer);
    const stateObj = this._stateObj;
    const presets = Array.isArray(stateObj.attributes.preset_modes)
      ? stateObj.attributes.preset_modes
      : [];
    const supportedFeatures = Number(stateObj.attributes.supported_features || 0);
    const supportsPresets =
      (supportedFeatures & PRESET_MODE) !== 0 && presets.length > 0;
    this._presetSelect.hidden = !supportsPresets;
    this._presetSelect.label = this._formatAttributeName(
      "preset_mode",
      localize(this._hass, "ui.card.climate.preset", "Preset")
    );
    this._presetSelect.value = stateObj.attributes.preset_mode;
    this._presetSelect.disabled = stateObj.state === "unavailable";
    const options = presets.map((preset) => ({
      value: preset,
      label: this._formatPreset(preset),
    }));
    this._presetSelect.options = addBoostCountdownOption(stateObj, options, "full", this._hass);
    this._presetSelect.renderIcon = (value) => this._presetIcon(value);

    if (this.isConnected && supportsPresets && stateObj.attributes.is_boosted) {
      this._boostCountdownTimer = setTimeout(
        () => this._syncPresetSelect(), boostCountdownUpdateDelay(stateObj)
      );
    }
  }

  async _applyClimateStyle() {
    await applyWiserClimateStyle(this._temperatureControl, this._stateObj, this._hass);
  }

  _render() {
    if (!this.shadowRoot || !this._hass || !this._stateObj) return;

    const supportedFeatures = Number(
      this._stateObj.attributes.supported_features || 0
    );
    if (
      (supportedFeatures &
        (TARGET_TEMPERATURE | TARGET_TEMPERATURE_RANGE)) ===
      0
    ) {
      this._showLoadError(
        this._commonText("climate_target_temperature_missing") // This room does not expose a target temperature.
      );
      return;
    }

    if (!customElements.get(NATIVE_TEMPERATURE_CONTROL)) {
      const loading = document.createElement("ha-circular-progress");
      loading.setAttribute("active", "");
      this.shadowRoot.replaceChildren(loading);
      void this._ensureNativeTemperatureControl().catch((error) => {
        console.error("Unable to load Wiser climate control", error);
        // Unable to load the climate control: show translated text and log details above.
        this._showLoadError(this._commonText("climate_control_load_failed"));
      });
      return;
    }

    if (!this._temperatureControl) this._build();
    this._sync();
  }
}

if (!customElements.get(WISER_MORE_INFO_TYPE)) {
  customElements.define(WISER_MORE_INFO_TYPE, WiserClimateMoreInfo);
}

const installNativeTemperatureControlStyling = async () => {
  await customElements.whenDefined(NATIVE_TEMPERATURE_CONTROL);
  const controlClass = customElements.get(NATIVE_TEMPERATURE_CONTROL);
  if (!controlClass || controlClass.prototype.__wiserClimateStyleInstalled) return;

  const originalUpdated = controlClass.prototype.updated;
  controlClass.prototype.updated = function (...args) {
    const result = originalUpdated?.apply(this, args);
    if (wiserClimateControlsEnabled(this.stateObj)) {
      void applyWiserClimateStyle(this, this.stateObj);
    } else {
      clearWiserClimateStyle(this);
    }
    return result;
  };
  controlClass.prototype.__wiserClimateStyleInstalled = true;

  refreshExistingElements(NATIVE_TEMPERATURE_CONTROL, (element) => {
    if (wiserClimateControlsEnabled(element.stateObj)) {
      void applyWiserClimateStyle(element, element.stateObj);
    }
  });
};

void installNativeTemperatureControlStyling();

const climateStateForCard = (element) =>
  element?._config?.entity
    ? element.hass?.states?.[element._config.entity]
    : undefined;

const renderThermostatHumidity = (card) => {
  const root = card.shadowRoot;
  const container = root?.querySelector("ha-card");
  const stateObj = climateStateForCard(card);
  const humidity = stateObj?.attributes?.current_humidity;
  const formatters = card._formatters ?? card.hass;
  let reading = root?.querySelector("[data-wiser-humidity]");
  let style = root?.querySelector("style[data-wiser-humidity-style]");
  if (!container || !wiserClimateControlsEnabled(stateObj) || card._config?.show_humidity === false
    || stateObj.attributes.wiser_hot_water
    || ["unknown", "unavailable"].includes(stateObj.state)
    || typeof humidity !== "number" || !Number.isFinite(humidity)
    || humidity < 0 || humidity > 100
    || typeof formatters?.formatEntityAttributeValue !== "function") {
    reading?.remove();
    style?.remove();
    return;
  }
  if (!style) {
    style = document.createElement("style");
    style.setAttribute("data-wiser-humidity-style", "");
    style.textContent = `
      [data-wiser-humidity] {
        position: absolute;
        top: 12px;
        left: 12px;
        display: inline-flex;
        align-items: center;
        gap: 4px;
        color: var(--secondary-text-color);
        font-size: var(--ha-font-size-l, 18px);
        line-height: 28px;
        white-space: nowrap;
        pointer-events: none;
      }
      [data-wiser-humidity] ha-icon { --mdc-icon-size: 24px; }
      ha-card:has([data-wiser-humidity]) > .title { padding-inline: 100px; }
    `;
    root.append(style);
  }
  if (!reading) {
    reading = document.createElement("div");
    reading.setAttribute("data-wiser-humidity", "");
    const icon = document.createElement("ha-icon");
    icon.setAttribute("icon", "mdi:water-percent");
    icon.setAttribute("aria-hidden", "true");
    reading.append(icon, document.createElement("span"));
    container.append(reading);
  }
  const value = formatters.formatEntityAttributeValue(stateObj, "current_humidity");
  const label = formatters.formatEntityAttributeName?.(stateObj, "current_humidity");
  reading.querySelector("span").textContent = value;
  reading.setAttribute("aria-label", label ? `${label}: ${value}` : value);
};

const thermostatHeatingGlow = config =>
  ["off", "low", "high"].includes(config?.show_heating_glow)
    ? config.show_heating_glow : "low";

const renderThermostatHeatingGlow = (card) => {
  const root = card.shadowRoot;
  const stateObj = climateStateForCard(card);
  let style = root?.querySelector("style[data-wiser-heating-glow-style]");
  if (!root || !wiserClimateControlsEnabled(stateObj) || stateObj.attributes.wiser_hot_water) {
    style?.remove();
    return;
  }
  const intensity = thermostatHeatingGlow(card._config);
  const opacity = {off: "0", low: "0.15", high: "0.3"}[intensity];
  if (!style) {
    style = document.createElement("style");
    style.setAttribute("data-wiser-heating-glow-style", "");
    root.append(style);
  }
  // Adjust HA's existing slider glow only within this card. Keep its existing
  // colour and demand/activity behaviour, without creating another glow layer.
  const cssText = `ha-state-control-climate-temperature { --wiser-heating-glow-opacity: ${opacity}; }`;
  if (style.textContent !== cssText) style.textContent = cssText;
};

const nativeFeatureDisplays = new WeakMap();

const restoreNativeThermostatFeatures = (card) => {
  const root = card.shadowRoot;
  if (!root) return;
  root
    .querySelector(`[${THERMOSTAT_FEATURE_ROW_ATTRIBUTE}]`)
    ?.remove();
  root
    .querySelector(`style[${THERMOSTAT_FEATURE_STYLE_ATTRIBUTE}]`)
    ?.remove();
  const bottom = root.querySelector("ha-card > hui-card-features");
  const display = bottom && nativeFeatureDisplays.get(bottom);
  if (display) {
    if (display.value) {
      bottom.style.setProperty("display", display.value, display.priority);
    } else {
      bottom.style.removeProperty("display");
    }
    nativeFeatureDisplays.delete(bottom);
  }
};

const THERMOSTAT_MODE_FEATURES = {
  "climate-hvac-modes": "hvac_modes",
  "climate-preset-modes": "preset_modes",
  "climate-fan-modes": "fan_modes",
  "climate-swing-modes": "swing_modes",
  "climate-swing-horizontal-modes": "swing_horizontal_modes",
};

const calculateFeatureLayout = (feature, stateObj) => {
  const attribute = THERMOSTAT_MODE_FEATURES[feature?.type];
  if (!attribute) return { units: 1, minimum: 60 };
  if (feature.style === "dropdown") return { units: 2, minimum: 120 };
  const configuredModes = feature?.[attribute];
  const entityModes = stateObj?.attributes?.[attribute];
  const visibleModes = Array.isArray(configuredModes)
    ? Array.isArray(entityModes)
      ? configuredModes.filter((mode) => entityModes.includes(mode))
      : configuredModes
    : entityModes;
  const buttons = Array.isArray(visibleModes)
    ? Math.max(visibleModes.length, 1)
    : 1;
  return { units: buttons, minimum: Math.max(buttons * 50, 60) };
};

const isThermostatEditorPreview = (element) =>
  element?.preview === true || element?.editMode === true;

const calculateInlineFeatureRows = (card, features, stateObj) => {
  const renderedWidth =
    card.shadowRoot?.querySelector("ha-card")?.clientWidth ||
    card.clientWidth ||
    600;
  const width = isThermostatEditorPreview(card)
    ? Math.min(renderedWidth, 360)
    : renderedWidth;
  const availableWidth = Math.max(width - 24, 1);
  const gap = 12;
  let rows = 1;
  let used = 0;
  for (const feature of features) {
    const { minimum } = calculateFeatureLayout(feature, stateObj);
    const required = used ? minimum + gap : minimum;
    if (used && used + required > availableWidth) {
      rows += 1;
      used = minimum;
    } else {
      used += required;
    }
  }
  return rows;
};

const boostMinutesRemaining = (stateObj) => {
  if (!stateObj?.attributes?.is_boosted) return undefined;
  const end = new Date(stateObj.attributes.boost_end).getTime();
  if (Number.isFinite(end)) {
    return Math.max(0, Math.ceil((end - Date.now()) / 60000));
  }
  const reported = Number(stateObj.attributes.boost_time_remaining);
  return Number.isFinite(reported) ? Math.max(0, Math.ceil(reported)) : undefined;
};

const boostCountdownUpdateDelay = (stateObj) => {
  const end = new Date(stateObj.attributes.boost_end).getTime();
  const untilNextMinute = Number.isFinite(end)
    ? ((end - Date.now()) % 60000 + 60000) % 60000
    : 60000;
  return Math.max(untilNextMinute + 50, 1000);
};

const renderInlineThermostatFeatures = (card) => {
  const config = card._config;
  const features = Array.isArray(config?.features) ? config.features : [];
  const stateObj = climateStateForCard(card);
  const root = card.shadowRoot;
  const bottom = root?.querySelector("ha-card > hui-card-features");
  if (
    !root ||
    !bottom ||
    !wiserClimateControlsEnabled(stateObj) ||
    config.features_position !== "inline" ||
    features.length === 0
  ) {
    restoreNativeThermostatFeatures(card);
    return;
  }

  let style = root.querySelector(
    `style[${THERMOSTAT_FEATURE_STYLE_ATTRIBUTE}]`
  );
  if (!style) {
    style = document.createElement("style");
    style.setAttribute(THERMOSTAT_FEATURE_STYLE_ATTRIBUTE, "");
    style.textContent = `
      [${THERMOSTAT_FEATURE_ROW_ATTRIBUTE}] {
        display: flex;
        flex-wrap: wrap;
        gap: var(--ha-card-feature-gap, 12px);
        width: 100%;
        padding: 0 12px 12px;
        box-sizing: border-box;
      }
      [${THERMOSTAT_FEATURE_ROW_ATTRIBUTE}][data-editor-preview] {
        max-width: 360px;
        margin-inline: auto;
      }
      [${THERMOSTAT_FEATURE_ROW_ATTRIBUTE}] > [${THERMOSTAT_FEATURE_SLOT_ATTRIBUTE}] {
        min-width: 60px;
      }
      [${THERMOSTAT_FEATURE_SLOT_ATTRIBUTE}] > hui-card-features {
        width: 100%;
        padding: 0;
      }
    `;
    root.append(style);
  }

  let row = root.querySelector(`[${THERMOSTAT_FEATURE_ROW_ATTRIBUTE}]`);
  if (!row) {
    row = document.createElement("div");
    row.setAttribute(THERMOSTAT_FEATURE_ROW_ATTRIBUTE, "");
    bottom.after(row);
  }
  row.toggleAttribute("data-editor-preview", isThermostatEditorPreview(card));

  const slots = [
    ...row.querySelectorAll(`:scope > [${THERMOSTAT_FEATURE_SLOT_ATTRIBUTE}]`),
  ];
  features.forEach((feature, index) => {
    let slot = slots[index];
    if (!slot) {
      slot = document.createElement("div");
      slot.setAttribute(THERMOSTAT_FEATURE_SLOT_ATTRIBUTE, "");
      slot.append(document.createElement("hui-card-features"));
      row.append(slot);
    }
    const host = slot.querySelector("hui-card-features");
    const layout = calculateFeatureLayout(feature, stateObj);
    slot.style.flex = `${layout.units} 1 ${layout.minimum}px`;
    host.hass = card.hass;
    host.context = bottom.context || card._featureContext;
    host.color = bottom.color;
    host.position = bottom.position;
    host.columns = 1;
    host.features = [feature];
    const featureColor = bottom.style.getPropertyValue("--feature-color");
    if (featureColor) {
      host.style.setProperty("--feature-color", featureColor);
    } else {
      host.style.removeProperty("--feature-color");
    }
  });
  slots.slice(features.length).forEach((slot) => slot.remove());
  if (!nativeFeatureDisplays.has(bottom)) {
    nativeFeatureDisplays.set(bottom, {
      value: bottom.style.getPropertyValue("display"),
      priority: bottom.style.getPropertyPriority("display"),
    });
  }
  bottom.style.setProperty("display", "none");
};

const climateStateForPresetFeature = (feature) =>
  feature?._stateObj || feature?.stateObj;

const getBoostPresetDisplayMode = (width) =>
  width >= 180 ? "full" : width >= 105 ? "compact" : "icon";

const addBoostCountdownOption = (stateObj, options, widthMode = "full", hass) => {
  const minutes = boostMinutesRemaining(stateObj);
  if (!wiserClimateControlsEnabled(stateObj) || minutes === undefined || widthMode === "icon") {
    return options;
  }

  const presetValue = stateObj.attributes.preset_mode;
  if (!presetValue) return options;
  // Keep the translated preset name and format remaining minutes in the user's locale.
  const formatter = new Intl.NumberFormat(hass?.locale?.language || hass?.language || "en", {
    style: "unit", unit: "minute", unitDisplay: "short", maximumFractionDigits: 0,
  });
  const remaining = minutes > 0 ? formatter.format(minutes) : `<${formatter.format(1)}`;
  const active = options.find(option => option.value === presetValue);
  const presetName = active?.label
    || hass?.formatEntityAttributeValue?.(stateObj, "preset_mode", presetValue) || presetValue;
  const label = widthMode === "full" ? `${presetName} · ${remaining}` : remaining;
  return [
    { ...active, value: presetValue, label, ariaLabel: label },
    ...options.filter((option) => option.value !== presetValue),
  ];
};

const syncBoostCountdown = (feature) => {
  clearTimeout(feature.__wiserBoostCountdownTimer);
  feature.__wiserBoostCountdownTimer = undefined;

  const stateObj = climateStateForPresetFeature(feature);
  if (!wiserClimateControlsEnabled(stateObj) || !stateObj.attributes.is_boosted) {
    feature.__wiserBoostCountdownResizeObserver?.disconnect();
    feature.__wiserBoostCountdownResizeObserver = undefined;
    feature.__wiserBoostCountdownWidth = undefined;
    return;
  }

  const width = feature.getBoundingClientRect().width;
  const previousMode = getBoostPresetDisplayMode(
    feature.__wiserBoostCountdownWidth || 0
  );
  feature.__wiserBoostCountdownWidth = width;
  if (getBoostPresetDisplayMode(width) !== previousMode) feature.requestUpdate();

  if (!feature.__wiserBoostCountdownResizeObserver) {
    feature.__wiserBoostCountdownResizeObserver = new ResizeObserver((entries) => {
      const nextWidth = entries[0]?.contentRect?.width || feature.clientWidth;
      const oldMode = getBoostPresetDisplayMode(
        feature.__wiserBoostCountdownWidth || 0
      );
      feature.__wiserBoostCountdownWidth = nextWidth;
      if (getBoostPresetDisplayMode(nextWidth) !== oldMode) feature.requestUpdate();
    });
    feature.__wiserBoostCountdownResizeObserver.observe(feature);
  }

  feature.__wiserBoostCountdownTimer = setTimeout(() => {
    feature.__wiserBoostCountdownTimer = undefined;
    if (feature.isConnected) feature.requestUpdate();
  }, boostCountdownUpdateDelay(stateObj));
};

const installBoostPresetEnhancement = async () => {
  await customElements.whenDefined(NATIVE_PRESET_FEATURE);
  const featureClass = customElements.get(NATIVE_PRESET_FEATURE);
  if (!featureClass) return;

  const prototype = featureClass.prototype;
  if (!prototype.__wiserPresetIconsInstalled) {
    const originalRenderOptionIcon = prototype._renderOptionIcon;
    if (typeof originalRenderOptionIcon === "function") {
      prototype._renderOptionIcon = function (option) {
        const icon = createWiserPresetIcon(climateStateForPresetFeature(this), option.value);
        if (!icon) return originalRenderOptionIcon.call(this, option);
        icon.setAttribute("slot", "graphic");
        return icon;
      };
    }
    // HA's menu renderer is an instance callback, assigned by its constructor.
    // Install its wrapper before rendering, alongside our existing enhancement.
    const originalWillUpdate = prototype.willUpdate;
    prototype.willUpdate = function (...args) {
      if (!this.__wiserPresetMenuIconInstalled && typeof this._renderMenuIcon === "function") {
        const originalRenderMenuIcon = this._renderMenuIcon;
        this._renderMenuIcon = (value) =>
          createWiserPresetIcon(climateStateForPresetFeature(this), value)
          || originalRenderMenuIcon.call(this, value);
        this.__wiserPresetMenuIconInstalled = true;
      }
      return originalWillUpdate?.apply(this, args);
    };
    prototype.__wiserPresetIconsInstalled = true;
  }
  if (!prototype.__wiserBoostCountdownInstalled) {
    const originalGetOptions = prototype._getOptions;
    prototype._getOptions = function (...args) {
      const options = originalGetOptions.apply(this, args);
      return this.__wiserAddBoostCountdownOption?.(options) || options;
    };

    const originalUpdated = prototype.updated;
    prototype.updated = function (...args) {
      const result = originalUpdated?.apply(this, args);
      this.__wiserSyncBoostCountdown?.();
      return result;
    };

    const originalDisconnected = prototype.disconnectedCallback;
    prototype.disconnectedCallback = function (...args) {
      clearTimeout(this.__wiserBoostCountdownTimer);
      this.__wiserBoostCountdownTimer = undefined;
      this.__wiserBoostCountdownResizeObserver?.disconnect();
      this.__wiserBoostCountdownResizeObserver = undefined;
      return originalDisconnected?.apply(this, args);
    };
    prototype.__wiserBoostCountdownInstalled = true;
  }
  prototype.__wiserAddBoostCountdownOption = function (options) {
    const width = this.__wiserBoostCountdownWidth || this.clientWidth || 0;
    return addBoostCountdownOption(
      climateStateForPresetFeature(this), options, getBoostPresetDisplayMode(width), this.hass || this._hass
    );
  };
  prototype.__wiserSyncBoostCountdown = function () {
    syncBoostCountdown(this);
  };

  refreshExistingElements(NATIVE_PRESET_FEATURE, (element) =>
    element.requestUpdate()
  );
};

const installThermostatCardEnhancements = async () => {
  await customElements.whenDefined(NATIVE_THERMOSTAT_CARD);
  const cardClass = customElements.get(NATIVE_THERMOSTAT_CARD);
  if (!cardClass) return;

  const prototype = cardClass.prototype;
  if (!prototype.__wiserInlineLayoutUpdateInstalled) {
    const previousUpdated = prototype.updated;
    prototype.updated = function (...args) {
      const result = previousUpdated?.apply(this, args);
      Promise.resolve(this.updateComplete).then(() => {
        this.__wiserRenderInlineFeatures?.();
        renderThermostatHumidity(this);
        renderThermostatHeatingGlow(this);
      });
      return result;
    };
    prototype.__wiserInlineLayoutUpdateInstalled = true;
  }
  prototype.__wiserRenderInlineFeatures = function () {
    renderInlineThermostatFeatures(this);
  };

  if (!prototype.__wiserInlineGridSizingInstalled) {
    const originalGridOptions = prototype.getGridOptions;
    prototype.getGridOptions = function (...args) {
      const options = originalGridOptions.apply(this, args);
      const features = this._config?.features || [];
      if (
        wiserClimateControlsEnabled(climateStateForCard(this)) &&
        this._config?.features_position === "inline" &&
        features.length
      ) {
        const nativeRows = Math.ceil((features.length * 2) / 3);
        const inlineRows = calculateInlineFeatureRows(
          this,
          features,
          climateStateForCard(this)
        );
        options.rows += inlineRows - nativeRows;
        options.min_rows += inlineRows - nativeRows;
      }
      return options;
    };
    prototype.__wiserInlineGridSizingInstalled = true;
  }

  refreshExistingElements(
    NATIVE_THERMOSTAT_CARD,
    element => {
      renderInlineThermostatFeatures(element);
      renderThermostatHumidity(element);
      renderThermostatHeatingGlow(element);
    }
  );
};

function frontendTranslationHass(editor, hass, refresh) {
  if (!hass) return hass;
  const language = hass.locale?.language || hass.language;
  if (typeof hass.loadBackendTranslation === "function"
      && (editor.__wiserTranslationLanguage !== language || !editor.__wiserTranslationPromise)) {
    editor.__wiserTranslationLanguage = language;
    editor.__wiserLocalize = undefined;
    editor.__wiserTranslationPromise = Promise.resolve().then(async () => {
      const loaded = await hass.loadBackendTranslation("common", ["wiser"]);
      if (editor.__wiserTranslationLanguage !== language) return;
      if (typeof loaded === "function") editor.__wiserLocalize = loaded;
      refresh();
    }).catch(() => {
      if (editor.__wiserTranslationLanguage === language) editor.__wiserTranslationPromise = undefined;
    });
  }
  return editor.__wiserLocalize
    ? {...hass, localize:(key, values) => editor.__wiserLocalize(key, values) || hass.localize(key, values)}
    : hass;
}

const thermostatEditorHass = editor => frontendTranslationHass(
  editor, editor.hass, () => renderThermostatSettingsEditor(editor)
);

const createFeaturePositionSchema = (hass) => ({
  name: "features_position",
  required: true,
  label:
    hass.localize("ui.panel.lovelace.editor.card.tile.features_position") ||
    "Features position",
  selector: {
    select: {
      mode: "box",
      options: ["bottom", "inline"].map((value) => ({
        label:
          hass.localize(
            `ui.panel.lovelace.editor.card.tile.features_position_options.${value}`
          ) || titleCase(value),
        description: hass.localize(value === "inline"
          ? "component.wiser.common.climate_inline_layout_description"
          : "ui.panel.lovelace.editor.card.tile.features_position_options.bottom_description"),
        value,
        image: {
          src: `/static/images/form/tile_features_position_${value}.svg`,
          src_dark: `/static/images/form/tile_features_position_${value}_dark.svg`,
          flip_rtl: true,
        },
      })),
    },
  },
});

const createThermostatAppearanceSchema = (hass, stateObj) => [
  {
    name: "show_heating_glow",
    label: hass.localize("component.wiser.common.climate_show_heating_glow"),
    selector: {button_toggle: {options: [
      {value: "off", label: hass.formatEntityState?.(stateObj, "off") || "Off"},
      {value: "low", label: hass.localize("component.wiser.common.climate_glow_low")},
      {value: "high", label: hass.localize("component.wiser.common.climate_glow_high")},
    ]}},
  },
  {
    name: "show_humidity",
    label: hass.localize("component.wiser.common.climate_show_humidity"),
    selector: {boolean: {}},
  },
];

const createThermostatSettingsForm = (editor, attribute) => {
  const form = document.createElement("ha-form");
  form.setAttribute(attribute, "");
  form.setAttribute("style", attribute === "data-wiser-appearance"
    ? "display:block;margin-block:0;"
    : "display:block;margin-block:24px 0;");
  form.computeLabel = schema => schema.label;
  form.addEventListener("value-changed", event => {
    event.stopPropagation();
    const config = {...editor._config, ...event.detail.value};
    editor._config = config;
    editor.dispatchEvent(new CustomEvent("config-changed", {
      bubbles: true, composed: true, detail: {config},
    }));
  });
  return form;
};

const updateThermostatSettingsForm = (form, hass, data, schema) => {
  form.hass = hass;
  // Keep selector instances and their hover/focus state through ordinary hass
  // updates. Labels still refresh when the language or loaded translations change.
  if (JSON.stringify(form.data) !== JSON.stringify(data)) form.data = data;
  const schemaKey = JSON.stringify(schema);
  if (form.__wiserSchemaKey !== schemaKey) {
    form.schema = schema;
    form.__wiserSchemaKey = schemaKey;
  }
};

const renderThermostatSettingsEditor = async (editor) => {
  const root = editor.shadowRoot;
  const generation = (editor.__wiserSettingsGeneration || 0) + 1;
  editor.__wiserSettingsGeneration = generation;
  let appearance = editor.__wiserAppearanceForm;
  let position = editor.__wiserPositionForm
    || root?.querySelector("ha-form[data-wiser-features-position]");
  const stateObj = climateStateForCard(editor);
  if (!root || !wiserClimateControlsEnabled(stateObj)) {
    appearance?.remove();
    position?.remove();
    root?.querySelector("style[data-wiser-editor-spacing]")?.remove();
    return;
  }

  // Older editors expose the panel directly. Newer editors render it inside
  // the native ha-form and ha-form-expandable shadow roots.
  const nativeForm = root.querySelector("ha-form:not([data-wiser-features-position]):not([data-wiser-appearance])");
  await nativeForm?.updateComplete;
  const featuresField = nativeForm?.shadowRoot?.querySelector("ha-form-expandable");
  await featuresField?.updateComplete;
  if (generation !== editor.__wiserSettingsGeneration) return;
  const panel = root.querySelector("ha-expansion-panel") || featuresField;
  const content = root.querySelector("ha-expansion-panel .content")
    || featuresField?.shadowRoot?.querySelector(".content");
  const hass = thermostatEditorHass(editor);

  if (!root.querySelector("style[data-wiser-editor-spacing]")) {
    const style = document.createElement("style");
    style.setAttribute("data-wiser-editor-spacing", "");
    // The legacy native form has its own bottom margin. Avoid adding that
    // margin to the spacing already supplied by the appearance form's rows.
    style.textContent = "ha-form:has(+ ha-form[data-wiser-appearance]) { margin-bottom: 0; }";
    root.append(style);
  }

  if (!appearance) {
    appearance = createThermostatSettingsForm(editor, "data-wiser-appearance");
    editor.__wiserAppearanceForm = appearance;
  }
  const appearanceData = {
    show_heating_glow: thermostatHeatingGlow(editor._config),
    show_humidity: editor._config.show_humidity !== false,
  };
  updateThermostatSettingsForm(appearance, editor.hass, appearanceData,
    createThermostatAppearanceSchema(hass, stateObj));
  if (panel) {
    if (appearance.parentNode !== panel.parentNode || appearance.nextSibling !== panel) panel.before(appearance);
  } else if (appearance.parentNode !== root) root.append(appearance);

  if (!content || !editor._config?.features?.length) {
    position?.remove();
    return;
  }
  if (!position) {
    position = createThermostatSettingsForm(editor, "data-wiser-features-position");
  }
  editor.__wiserPositionForm = position;
  updateThermostatSettingsForm(position, editor.hass,
    {features_position: editor._config.features_position || "bottom"},
    [createFeaturePositionSchema(hass)]);
  if (position.parentNode !== content) content.append(position);
};

const installThermostatEditorEnhancements = async () => {
  await customElements.whenDefined(NATIVE_THERMOSTAT_EDITOR);
  const editorClass = customElements.get(NATIVE_THERMOSTAT_EDITOR);
  if (
    !editorClass ||
    editorClass.prototype.__wiserFeaturePositionEditorInstalled
  ) {
    return;
  }

  const originalSetConfig = editorClass.prototype.setConfig;
  editorClass.prototype.setConfig = function (config) {
    const nativeConfig = { ...config };
    const wiserConfig = {};
    for (const key of WISER_THERMOSTAT_CONFIG_KEYS) {
      if (Object.hasOwn(config, key)) wiserConfig[key] = config[key];
      delete nativeConfig[key];
    }
    const result = originalSetConfig.call(this, nativeConfig);
    this._config = {
      ...this._config,
      ...wiserConfig,
    };
    return result;
  };

  const originalValueChanged = editorClass.prototype._valueChanged;
  editorClass.prototype._valueChanged = function (event) {
    if (event.detail?.value) {
      const wiserConfig = {};
      for (const key of WISER_THERMOSTAT_CONFIG_KEYS) {
        if (Object.hasOwn(this._config || {}, key)) wiserConfig[key] = this._config[key];
      }
      event.detail.value = {...wiserConfig, ...event.detail.value};
    }
    return originalValueChanged.call(this, event);
  };

  const originalUpdated = editorClass.prototype.updated;
  editorClass.prototype.updated = function (...args) {
    const result = originalUpdated?.apply(this, args);
    Promise.resolve(this.updateComplete).then(() =>
      renderThermostatSettingsEditor(this)
    );
    return result;
  };
  editorClass.prototype.__wiserFeaturePositionEditorInstalled = true;

  refreshExistingElements(
    NATIVE_THERMOSTAT_EDITOR,
    renderThermostatSettingsEditor
  );
};

void installThermostatCardEnhancements();
void installThermostatEditorEnhancements();
void installBoostPresetEnhancement();
void installPassiveSummaryLabel();
