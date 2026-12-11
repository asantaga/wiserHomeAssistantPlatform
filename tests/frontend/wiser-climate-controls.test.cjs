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
  assert.equal(context.status(normal,hass),"HA demand · 42%");
  const passive={state:"auto",attributes:{is_passive:true,passive_control_type:"limiter",percentage_demand:12}};
  assert.equal(context.status(passive,hass),"HA passive type · 12%");
  const water={state:"heat",attributes:{wiser_hot_water:true,is_heating:true}};
  assert.equal(context.status(water,hass),"HA heating");
  water.attributes.is_heating=false;
  assert.equal(context.status(water,hass),"HA idle");
  water.state="off";
  assert.equal(context.status(water,hass),"HA off");
  assert.ok(calls.every(call=>[normal,passive,water].includes(call[1])));
});

const iconCatalogue=JSON.parse(fs.readFileSync(resolve(__dirname,'../../custom_components/wiser/icons.json'),'utf8'));

test('heating preset icons reference registered custom paths',async()=>{
  const icons=vm.createContext({window:{}});
  vm.runInContext(fs.readFileSync(resolve(__dirname,'../../custom_components/wiser/frontend/wiser-icons.js'),'utf8'),icons);
  const provider=icons.window.customIcons.wiser;
  const listed=await provider.getIconList();
  const states=iconCatalogue.entity.climate.heating.state_attributes.preset_mode.state;
  for(const [preset,expected] of Object.entries(states)) {
    if(expected.startsWith('wiser:')) {
      const name=expected.slice(6);
      assert.ok((await provider.getIcon(name)).path);
      assert.ok(listed.some(icon=>icon.name===name));
    }
  }

});

test('more-info preset menu delegates every preset icon to HA attribute metadata',()=>{
  const menuContext=vm.createContext({
    clearTimeout(){},PRESET_MODE:16,
    document:{createElement:tagName=>({tagName})},
    localize:(_hass,_key,fallback)=>fallback,
    addBoostCountdownOption:(_state,options)=>[{value:'Boost 57m',label:'Boost · 57m'},...options],
  });
  const method=source.slice(source.indexOf('  _syncPresetSelect() {'),source.indexOf('  async _applyClimateStyle()'));
  const iconMethod=source.slice(source.indexOf('  _presetIcon(value) {'),source.indexOf('  _showLoadError('));
  vm.runInContext(`globalThis.Menu=class {${method}${iconMethod}};`,menuContext);
  const menu=new menuContext.Menu();
  menu._stateObj={state:'auto',attributes:{supported_features:16,preset_modes:['advance_schedule','boost_30m','boost_1h','boost_2h','boost_3h']}};
  menu._presetSelect={};
  menu._formatAttributeName=(_attr,fallback)=>fallback;
  menu._formatPreset=value=>`Translated ${value}`;
  menu._hass={entities:{}};
  menu._syncPresetSelect();
  const options=menu._presetSelect.options;
  assert.equal(options[0].value,'Boost 57m');
  assert.equal(options[0].label,'Boost · 57m');
  for(const option of options) {
    const icon=menu._presetSelect.renderIcon(option.value);
    assert.equal(icon.tagName,'ha-attribute-icon');
    assert.equal(icon.hass,menu._hass);
    assert.equal(icon.stateObj,menu._stateObj);
    assert.equal(icon.attribute,'preset_mode');
    assert.equal(icon.attributeValue,option.value);
    assert.equal(option.icon,undefined);
  }
  for(const hours of [1,2,3]) {
    assert.equal(options.find(option=>option.value===`boost_${hours}h`).label,`Translated boost_${hours}h`);
  }
  assert.equal(menu._presetSelect.hidden,false);
  assert.equal(menu._presetSelect.disabled,false);
});
