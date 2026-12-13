const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const {resolve}=require("node:path");
const {test}=require("node:test");
const source=fs.readFileSync(resolve(__dirname,"../../custom_components/wiser/frontend/wiser-hot-water-control.js"),"utf8");
const registry=new Map();
const context=vm.createContext({
  HTMLElement:class{},window:{},document:{},
  customElements:{get:key=>registry.get(key),define:(key,value)=>registry.set(key,value),whenDefined:()=>new Promise(()=>{})},
});
vm.runInContext(source+'\nglobalThis.activity=hotWaterActivityForState;globalThis.modeLabel=hotWaterModeLabel;',context);

test('native and Controls feature pickers use HA names in every language and after profile changes',()=>{
  const {languages}=require('./catalogue-test-helpers.cjs');
  const types={
    'opentherm-hot-water-control-modes-feature':'ui.panel.lovelace.editor.features.types.water-heater-operation-modes.label',
    'opentherm-hot-water-control-presets-feature':'ui.panel.lovelace.editor.features.types.climate-preset-modes.preset_modes',
  };
  for(const language of languages){
    const hass={locale:{language},states:{'water_heater.test':{attributes:{operation_list:['off','manual','auto']}}},
      localize:key=>Object.values(types).includes(key)?`${language}: ${key}`:undefined,
    };
    // HA retains the registration objects and asks isSupported before reading name.
    for(const feature of context.window.customCardFeatures){
      if(!types[feature.type])continue;
      assert.equal(feature.isSupported(hass,{entity_id:'water_heater.test'}),true);
      assert.equal(feature.name,`OpenTherm · ${language}: ${types[feature.type]}`);
      assert.notEqual(feature.name,hass.localize(types[feature.type]),'Custom features must be distinguishable from HA built-ins.');
      assert.equal(feature.isSupported(hass,{entity_id:'climate.test'}),false);
    }
  }
  const feature=context.window.customCardFeatures.find(entry=>types[entry.type]);
  feature.isSupported({locale:{language:'fr'},states:{},localize:()=>''},{});
  assert.equal(feature.name,'','A cold context must not retain the preceding language.');
  feature.isSupported({locale:{language:'fr'},states:{},localize:key=>`FR: ${key}`},{});
  for(const entry of context.window.customCardFeatures){
    if(types[entry.type])assert.equal(entry.name,`OpenTherm · FR: ${types[entry.type]}`);
  }
});
const french={
  "state.default.unknown":"Inconnu",
  "ui.common.auto":"Auto",
  "ui.panel.lovelace.editor.card.generic.manual":"Manuel",
  "component.water_heater.entity_component._.state.off":"Éteint",
  "component.climate.entity_component._.state_attributes.hvac_action.state.heating":"Chauffe",
  "component.climate.entity_component._.state_attributes.hvac_action.state.idle":"Inactif",
};
const hass={language:"fr",localize:key=>french[key]||"",formatEntityState:state=>({unavailable:"Indisponible",unknown:"Inconnu",off:"Éteint"})[state.state]};

test("water-heater activity uses native HVAC action labels",()=>{
  const state={entity_id:"water_heater.wiser",state:"auto",attributes:{is_heating:true}};
  assert.equal(context.activity(state,hass).label,"Chauffe");
  state.attributes.is_heating=false;
  assert.equal(context.activity(state,hass).label,"Inactif");
  for(const raw of ["unknown","unavailable","off"]){state.state=raw;assert.equal(context.activity(state,hass).label,hass.formatEntityState(state));}
});

test("built-in modes use HA labels while configured preset names stay unchanged",()=>{
  const state={entity_id:"water_heater.wiser",state:"auto",attributes:{}};
  for(const mode of ["manual","Manual"])assert.equal(context.modeLabel(hass,state,mode),"Manuel");
  assert.equal(context.modeLabel(hass,state,"auto"),"Auto");
  assert.equal(context.modeLabel(hass,state,"off"),"Éteint");
  assert.equal(context.modeLabel(hass,state,"Hand Wash"),"Hand Wash");
  const german={...hass,localize:key=>key==="ui.panel.lovelace.editor.card.generic.manual"?"Manuell":""};
  assert.equal(context.modeLabel(german,state,"manual"),"Manuell");
});

test("mode selection supports legacy and canonical entities without changing service values",()=>{
  const proto=registry.get("opentherm-hot-water-control-modes-feature").prototype;
  for(const modes of [["off","Manual","Auto","Shower"],["off","manual","auto","Shower"]]){
    const state={attributes:{operation_list:modes,opentherm_presets:[{name:"Shower"}]}};
    const host=Object.create(proto);
    assert.deepEqual(Array.from(host._availableModes(state)),modes.slice(0,3));
  }
});


test("activity follows HVACAction and preserves unknown feedback",()=>{
  const state={state:"auto",attributes:{current_action:"heating",is_heating:false}};
  assert.equal(context.activity(state,hass).label,"Chauffe");
  state.attributes.current_action=null;
  assert.equal(context.activity(state,hass).label,"Inconnu");
});


test("stock boost dropdown labels and tooltips use HA state translations and keep service IDs",async()=>{
  const proto=registry.get("opentherm-hot-water-control-presets-feature").prototype;
  const host=Object.create(proto);
  const state={entity_id:"water_heater.wiser",state:"auto",attributes:{
    operation_list:["off","manual","auto","boost_15m","Hand Wash"],
    opentherm_presets:[
      {name:"Boost 15 Mins",mode:"boost_15m",duration_minutes:15,icon:"mdi:timer-15"},
      {name:"Hand Wash",mode:"Hand Wash",duration_minutes:0,icon:"mdi:hand-wash"},
    ],
  }};
  const calls=[];
  host._hass={language:"fr",states:{[state.entity_id]:state},
    formatEntityState:(_,value)=>JSON.parse(fs.readFileSync(resolve(__dirname,"../../custom_components/wiser/translations/fr.json"),"utf8")).entity.water_heater.opentherm_hot_water.state[value] || value,
    callService:async(...args)=>calls.push(args)};
  host._context={entity_id:state.entity_id};host._config={preset_modes:["Boost 15 Mins","Hand Wash"]};
  const modes=host._availableModes(state);
  assert.deepEqual(Array.from(modes),["boost_15m","Hand Wash"]);
  const options=host._options(modes,undefined,undefined,state);
  assert.equal(options[0].value,"boost_15m");
  assert.equal(options[0].label,"Marche forcée 15 min");
  assert.equal(options[0].ariaLabel,"Marche forcée 15 min");
  assert.equal(options[1].label,"Hand Wash");
  assert.match(host._options(modes,"boost_15m",3,state)[0].label,/3\s*min/);
    for (const language of ["de","es","pt","nl","da","sv","nb","fi","hu"]) {
    const labels=JSON.parse(fs.readFileSync(resolve(__dirname,`../../custom_components/wiser/translations/${language}.json`),"utf8")).entity.water_heater.opentherm_hot_water.state;
    host._hass={...host._hass,language,formatEntityState:(_,value)=>labels[value] || value};
    assert.equal(host._options(modes,undefined,undefined,state)[0].label,labels.boost_15m);
    assert.equal(host._options(modes,undefined,undefined,state)[0].ariaLabel,labels.boost_15m);
    assert.equal(host._options(modes,undefined,undefined,state)[1].label,"Hand Wash");
  }
  await host._valueChanged({stopPropagation(){},detail:{value:"boost_15m"}});
  assert.equal(calls[0][0],"water_heater");
  assert.equal(calls[0][1],"set_operation_mode");
  assert.equal(calls[0][2].operation_mode,"boost_15m");
});

class SettingsNode {
  constructor(tag) { this.tag=tag;this.children=[];this.attributes={};this.events={}; }
  setAttribute(key,value) { this.attributes[key]=value; }
  addEventListener(key,handler) { this.events[key]=handler; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children=nodes; }
}
const descendants=node=>[node,...node.children.flatMap(descendants)];

test("preset settings translate stock names and reorder tooltips without changing saved names",()=>{
  context.document.createElement=tag=>new SettingsNode(tag);
  const proto=registry.get("opentherm-presets-dialog-v2").prototype;
  for(const language of ["en","en-GB","fr","de","es","pt","nl","da","sv","nb","fi","hu"]){
    const labels=JSON.parse(fs.readFileSync(resolve(__dirname,`../../custom_components/wiser/translations/${language}.json`),"utf8")).entity.water_heater.opentherm_hot_water.state;
    const host=Object.create(proto);
    host._hass={language,localize:key=>key==="ui.panel.config.areas.picker.reorder"?"↕":labels[key.split(".").at(-1)] || ""};
    host._params={label:"Presets",saveCallback:presets=>{host.saved=presets;}};
    host.closeDialog=()=>{};
    host._dialog=new SettingsNode("ha-dialog");
    host._presets=[...[15,30,45].map((minutes,index)=>({name:`Boost ${minutes} Mins`,duration_minutes:minutes,temperature:55,icon:`mdi:numeric-${index+1}`})),{name:"Hand Wash",duration_minutes:0,temperature:47,icon:"mdi:hand-wash"}];
    const original=JSON.stringify(host._presets);
    host._renderList();
    const nodes=descendants(host._dialog);
    const expected=[labels.boost_15m,labels.boost_30m,labels.boost_45m,"Hand Wash"];
    assert.deepEqual(nodes.filter(node=>node.className==="preset-name").map(node=>node.textContent),expected);
    assert.deepEqual(nodes.filter(node=>node.className==="drag-handle").map(node=>node.attributes.title),expected.map(name=>`↕: ${name}`));
    assert.deepEqual(nodes.filter(node=>node.tag==="ha-icon" && node.attributes.icon!=="mdi:drag-horizontal-variant").map(node=>node.attributes.icon),["wiser:boost-15","wiser:boost-30","wiser:boost-45","mdi:hand-wash"]);
    nodes.find(node=>node.attributes.variant==="brand" && node.textContent==="Apply").events.click({preventDefault(){},stopPropagation(){}});
    assert.equal(JSON.stringify(host.saved),original);
  }
});

test("preset settings load HA metadata once per language and refresh late labels",async()=>{
  const proto=registry.get("ha-selector-opentherm_presets_v2").prototype;
  const host=Object.create(proto),loads=[];
  let renders=0;
  host._render=()=>renders++;
  const loaded=key=>key.endsWith("boost_30m")?"Marche forcée 30 min":"";
  const frenchHass={language:"fr",loadBackendTranslation:async(...args)=>{loads.push(args);return loaded;}};
  host.hass=frenchHass;
  await host._presetLabelPromise;
  assert.deepEqual(JSON.parse(JSON.stringify(loads)),[["entity_component",["climate"]],["options",["wiser"]],["common",["wiser"]],["entity",["wiser"]]]);
  assert.equal(host._presetLabelLocalize,loaded);
  assert.equal(renders,2);
  host.hass=frenchHass;
  await host._presetLabelPromise;
  assert.equal(loads.length,4);
  host.hass={...frenchHass,language:"de"};
  await host._presetLabelPromise;
  assert.equal(loads.length,8);
});

test("global OpenTherm boost icons register arrow paths and minute counts for native HA icons",async()=>{
  const iconWindow={};
  vm.runInNewContext(fs.readFileSync(resolve(__dirname,"../../custom_components/wiser/frontend/wiser-icons.js"),"utf8"),{window:iconWindow});
  const icons=iconWindow.customIcons.wiser;
  const paths=[];
  for(const minutes of [15,30,45]){
    const icon=await icons.getIcon(`boost-${minutes}`);
    assert.equal(icon.viewBox,"0 0 24 24");
    assert.match(icon.path,/^M3 10A10/);
    assert.doesNotMatch(icon.path,/NaN|undefined/);
    assert.ok((await icons.getIconList()).some(item=>item.name===`boost-${minutes}`));
    paths.push(icon.path);
  }
  assert.equal(new Set(paths).size,3);
});

test("colliding custom boost names keep distinct labels and service targets", async () => {
  const proto = registry.get("opentherm-hot-water-control-presets-feature").prototype;
  for (const minutes of [15, 30, 45]) {
    const stockName = `Boost ${minutes} Mins`, customName = `boost_${minutes}m`;
    const stockLabel = `Marche forcée ${minutes} min`;
    const state = {entity_id: "water_heater.wiser", state: "auto", attributes: {
      operation_list: ["off", "manual", "auto", stockName, customName],
      opentherm_presets: [
        {name: stockName, mode: stockName, duration_minutes: minutes, temperature: 45},
        {name: customName, mode: customName, duration_minutes: 60, temperature: 55},
      ],
    }};
    const calls = [], host = Object.create(proto);
    host._hass = {
      language: "fr", states: {[state.entity_id]: state},
      formatEntityState: (_, value) => value === customName ? stockLabel : value,
      callService: async (...args) => calls.push(args),
    };
    host._context = {entity_id: state.entity_id};
    host._config = {preset_modes: [stockName, customName]};
    const modes = host._availableModes(state);
    assert.deepEqual(Array.from(modes), [stockName, customName]);
    const options = host._options(modes, undefined, undefined, state);
    assert.equal(options[0].label, stockLabel);
    assert.equal(options[1].label, customName);
    for (const value of modes) {
      await host._valueChanged({stopPropagation() {}, detail: {value}});
    }
    assert.deepEqual(calls.map(call => call[2].operation_mode), [stockName, customName]);
  }
});

const translations = require("./catalogue-test-helpers.cjs");

test("boost calculation reuses translated options labels and Wiser help in every language", () => {
  const proto = registry.get("ha-selector-external_temperature_calculation_v1").prototype;
  for (const language of translations.languages) {
    const host = Object.create(proto);
    host._hass = {language, localize:translations.localizer(language)};
    host._form = {};
    host._value = {mode:"proportional", fixed_boost:1, proportional_multiplier:1.5, maximum_boost:5};
    host._update();
    const options = translations.catalogue(language).options.step.external_temperature_sensors.data;
    const common = translations.catalogue(language).common;
    const fields = {mode:"boost_mode", fixed_boost:"fixed_boost", proportional_multiplier:"proportional_multiplier", maximum_boost:"max_boost"};
    for (const [field, suffix] of Object.entries(fields)) {
      assert.equal(host._form.computeLabel({name:field}), options[`external_temperature_${suffix}`]);
    }
    for (const field of Object.keys(fields)) {
      assert.equal(host._form.computeHelper({name:field}), common[`boost_${field}_help`]);
    }
    const choices = host._form.schema[0].selector.select.options;
    assert.equal(choices[0].label, common.boost_proportional);
    assert.equal(choices[1].label, options.external_temperature_fixed_boost);
    assert.deepEqual(Array.from(choices, option => option.value), ["proportional", "fixed"]);
    host._value.mode = "fixed";
    host._update();
    assert.deepEqual(Array.from(host._form.schema, item => item.name), ["mode", "fixed_boost"]);
  }
});

test("failure notifications use native and Wiser labels in every language", () => {
  const proto = registry.get("ha-selector-opentherm_failure_notifications").prototype;
  for (const language of translations.languages) {
    const host = Object.create(proto);
    host._hass = {language, localize:translations.localizer(language)};
    for (const name of ["heading", "persistentLabel", "mobileLabel", "persistentSwitch", "mobileSwitch", "picker"]) host[`_${name}`] = {};
    host._value = {persistent:true, mobile:true, mobile_service:"notify.mobile_app_phone"};
    host._selector = {mobile_services:["notify.mobile_app_phone"]};
    host._update();
    const common = translations.catalogue(language).common;
    assert.equal(host._heading.textContent, common.failure_notifications);
    assert.equal(host._mobileLabel.textContent, common.mobile_notification);
    assert.equal(host._persistentLabel.textContent, translations.nativeLabel("ui.panel.config.automation.editor.triggers.type.persistent_notification.label"));
    assert.equal(host._picker.label, translations.nativeLabel("ui.components.selectors.selector.types.device"));
    assert.equal(host._picker.value, "notify.mobile_app_phone");
  }
});

test("preset validation uses translated errors without changing reserved names in any language", () => {
  const proto = registry.get("opentherm-presets-dialog-v2").prototype;
  for (const language of translations.languages) {
    const host = Object.create(proto);
    host._hass = {language, localize:translations.localizer(language)};
    host._presets = [{name:"My preset"}];
    host._editingIndex = -1;
    host._forms = [];
    host._minimum = 35;
    host._maximum = 55;
    host._alert = {};
    // Exercise the actual save validation, preserving user-entered names.
    for (const [name, expected] of [
      ["", translations.nativeLabel("ui.panel.config.areas.editor.name_required")],
      ["My preset", translations.catalogue(language).common.preset_name_duplicate],
      ["Auto", translations.catalogue(language).common.preset_name_reserved],
    ]) {
      host._draft = {name, temperature:45, duration_minutes:15};
      host._saveDraft();
      assert.equal(host._alert.textContent, expected);
      assert.equal(host._draft.name, name);
      assert.equal(host._presets.length, 1);
    }
  }
});

test("preset temperature validation reuses HA range wording with localized limits", () => {
  const proto = registry.get("opentherm-presets-dialog-v2").prototype;
  for (const language of translations.languages) {
    const host = Object.create(proto);
    let captured;
    host._hass = {language, localize:(key,values)=>{captured=values;return translations.nativeLabel(key);}};
    host._minimum = 35.5;
    host._maximum = 55.5;
    host._draft = {temperature:100};
    host._alert = {};
    assert.equal(host._validateDraftTemperature(),undefined);
    assert.equal(host._alert.textContent,translations.nativeLabel("ui.panel.config.zwave_js.node_config.error_not_in_range"));
    const numbers = new Intl.NumberFormat(language);
    assert.equal(captured.min,`${numbers.format(35.5)} °C`);
    assert.equal(captured.max,`${numbers.format(55.5)} °C`);
  }
});

test("selector labels refresh after backend loading and a user language change", async () => {
  const proto = registry.get("ha-selector-external_temperature_calculation_v1").prototype;
  const host = Object.create(proto);
  host._form = {};
  host._value = {mode:"proportional",fixed_boost:1,proportional_multiplier:1.5,maximum_boost:5};
  const original = JSON.stringify(host._value);
  for (const language of ["fr","de"]) {
    host.hass = {language,loadBackendTranslation:async()=>translations.localizer(language)};
    assert.equal(host._form.computeLabel({name:"fixed_boost"}),"");
    await host._presetLabelPromise;
    assert.equal(host._form.computeLabel({name:"fixed_boost"}),
      translations.catalogue(language).options.step.external_temperature_sensors.data.external_temperature_fixed_boost);
  }
  assert.equal(JSON.stringify(host._value),original);
});

test("HA 2026.7 native keys and Wiser settings labels resolve in every language", async () => {
  const proto = registry.get("ha-selector-external_temperature_calculation_v1").prototype;
  const water = {entity_id:"water_heater.wiser",state:"auto",attributes:{}};
  for (const language of translations.languages) {
    const native = translations.legacyLocalizer(language);
    assert.equal(context.modeLabel({language,localize:native}, water, "auto"),
      translations.nativeLabel("ui.common.auto"));
    const host = Object.create(proto);
    host._form = {};
    host._value = {mode:"fixed",fixed_boost:1};
    host.hass = {language,localize:native,
      loadBackendTranslation:async()=>translations.legacyLocalizer(language)};
    await host._presetLabelPromise;
    assert.equal(host._form.computeLabel({name:"fixed_boost"}),
      translations.catalogue(language).options.step.external_temperature_sensors.data.external_temperature_fixed_boost);
  }
});
