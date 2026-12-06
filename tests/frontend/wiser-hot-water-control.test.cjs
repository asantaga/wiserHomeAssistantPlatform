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
