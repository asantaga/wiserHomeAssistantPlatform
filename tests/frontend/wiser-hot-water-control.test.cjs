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
  assert.deepEqual(JSON.parse(JSON.stringify(loads)),[["entity_component",["climate"]],["entity",["wiser"]]]);
  assert.equal(host._presetLabelLocalize,loaded);
  assert.equal(renders,2);
  host.hass=frenchHass;
  await host._presetLabelPromise;
  assert.equal(loads.length,2);
  host.hass={...frenchHass,language:"de"};
  await host._presetLabelPromise;
  assert.equal(loads.length,4);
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
