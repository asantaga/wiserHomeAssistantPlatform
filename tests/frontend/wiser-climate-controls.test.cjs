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
