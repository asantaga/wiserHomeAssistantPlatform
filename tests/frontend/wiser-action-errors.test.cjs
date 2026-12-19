const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {resolve} = require("node:path");
const vm = require("node:vm");
const {test} = require("node:test");
const translations = require("./catalogue-test-helpers.cjs");
const base = resolve(__dirname, "../../custom_components/wiser/frontend");

for (const file of ["wiser-climate-controls.js", "wiser-hot-water-control.js"]) {
  const source = readFileSync(resolve(base,file),"utf8");
  const start = source.indexOf("const actionErrorMessage =");
  const end = source.indexOf("\n};",start)+3;
  const context = vm.createContext({localize:(hass,key,fallback,values)=>hass.localize(key,values)||fallback});
  vm.runInContext(source.slice(start,end)+"globalThis.message=actionErrorMessage;",context);

  test(`${file}: backend action metadata loads user-language messages in every catalogue`,async()=>{
    for (const language of translations.languages) {
      const hass={language,localize:()=>"",loadBackendTranslation:async(category,integrations)=>{
        assert.equal(category,"exceptions");
        assert.deepEqual(Array.from(integrations),["wiser"]);
        return translations.localizer(language);
      }};
      const error={message:"Server fallback",translation_domain:"wiser",translation_key:"card_install_failed",translation_placeholders:{error:"HTTP 404"}};
      const expected=translations.catalogue(language).exceptions.card_install_failed.message.replace("{error}","HTTP 404");
      assert.equal(await context.message(hass,error,"update.install"),expected);
      // UI translation must not overwrite the original diagnostic or API details.
      assert.equal(error.message,"Server fallback");
      assert.equal(error.translation_placeholders.error,"HTTP 404");
    }
  });

  test(`${file}: native HA errors stay native and failures preserve the server diagnostic`,async()=>{
    const key="component.select.exceptions.not_valid_option.message";
    const values={option:"invalid",entity_id:"select.light",options:"auto, manual"};
    const error={message:"Server diagnostic",translation_domain:"select",translation_key:"not_valid_option",translation_placeholders:values};
    const hass={loadBackendTranslation:async(category,integrations)=>{
      assert.equal(category,"exceptions"); assert.deepEqual(Array.from(integrations),["select"]);
      return (requested,placeholders)=>{assert.equal(requested,key);assert.deepEqual(placeholders,values);return "Native HA translation";};
    }};
    assert.equal(await context.message(hass,error,"select.select_option"),"Native HA translation");
    hass.loadBackendTranslation=async()=>{throw new Error("offline");};
    assert.equal(await context.message(hass,error,"select.select_option"),"Server diagnostic");
    assert.equal(await context.message({localize:translations.legacyLocalizer("fr")},{},"climate.set_temperature"),
      translations.nativeLabel("ui.notification_toast.action_failed"));
  });
}

const source=readFileSync(resolve(base,"wiser-climate-controls.js"),"utf8");
const countdownStart=source.indexOf("const addBoostCountdownOption =");
const countdownEnd=source.indexOf("const syncBoostCountdown =",countdownStart);
const context=vm.createContext({wiserClimateControlsEnabled:state=>state.attributes.enabled,
  boostMinutesRemaining:state=>state.attributes.minutes});
vm.runInContext(source.slice(countdownStart,countdownEnd)+"globalThis.countdown=addBoostCountdownOption;",context);
test("countdown uses translated preset labels and locale minute units without changing values",()=>{
  for (const language of translations.languages) {
    const hass={locale:{language}};
    const formatter=new Intl.NumberFormat(language,{style:"unit",unit:"minute",unitDisplay:"short",maximumFractionDigits:0});
    const options=[{value:"boost_30m",label:`${language}: native boost`,icon:"mdi:timer"},{value:"none",label:"None"}];
    const state={attributes:{enabled:true,minutes:12,preset_mode:"boost_30m"}};
    const result=context.countdown(state,options,"full",hass);
    assert.equal(result[0].label,`${options[0].label} · ${formatter.format(12)}`);
    assert.equal(result[0].ariaLabel,result[0].label);
    assert.equal(result[0].value,"boost_30m");
    assert.equal(result[0].icon,"mdi:timer");
    assert.equal(context.countdown(state,options,"compact",hass)[0].label,formatter.format(12));
    assert.equal(context.countdown(state,options,"icon",hass),options);
    state.attributes.minutes=0;
    assert.equal(context.countdown(state,options,"compact",hass)[0].label,`<${formatter.format(1)}`);
    state.attributes.preset_mode="My preset";
    const custom=context.countdown(state,[{value:"My preset",label:"My preset"}],"full",hass)[0];
    assert.equal(custom.value,"My preset"); assert.ok(custom.label.startsWith("My preset · "));
    delete state.attributes.preset_mode;
    assert.equal(context.countdown(state,options,"full",hass),options);
  }
});

test("climate error text refreshes after translation loading and language changes",async()=>{
  const start=source.indexOf("function frontendTranslationHass");
  const end=source.indexOf("const thermostatEditorHass =",start);
  const context=vm.createContext({});
  vm.runInContext(source.slice(start,end)+"globalThis.translatedHass=frontendTranslationHass;",context);
  const owner={};
  let renders=0;
  for (const language of translations.languages) {
    const hass={language,localize:()=>"",loadBackendTranslation:async(category)=>{
      assert.equal(category,"common"); return translations.localizer(language);
    }};
    context.translatedHass(owner,hass,()=>renders++);
    await owner.__wiserTranslationPromise;
    const loaded=context.translatedHass(owner,hass,()=>renders++);
    for(const key of ["climate_target_temperature_missing","climate_control_load_failed"])
      assert.equal(loaded.localize(`component.wiser.common.${key}`),translations.catalogue(language).common[key]);
  }
  assert.equal(renders,translations.languages.length);
});

test("climate action failure dispatches HA notification with the correct service",async()=>{
  const start=source.indexOf("  async _callService(service, data) {");
  const end=source.indexOf("\n  _build()",start);
  const context=vm.createContext({CustomEvent:class{constructor(type,init){this.type=type;Object.assign(this,init);}},
    actionErrorMessage:async(hass,error,service)=>{
      assert.equal(service,"climate.set_temperature"); return "HA translated failure";
    }});
  vm.runInContext(`class Control {${source.slice(start,end)}} globalThis.Control=Control;`,context);
  const control=new context.Control();
  control._hass={callService:async(domain,service,data)=>{
    assert.equal(domain,"climate");assert.equal(service,"set_temperature");
    assert.equal(data.entity_id,"climate.room");assert.equal(data.temperature,21);
    throw {};
  }};
  control._stateObj={entity_id:"climate.room"};
  control.dispatchEvent=event=>{
    assert.equal(event.type,"hass-notification");
    assert.equal(event.detail.message,"HA translated failure");
  };
  await control._callService("set_temperature",{temperature:21});
});

test("hot-water mode failure dispatches translated action text",async()=>{
  const source=readFileSync(resolve(base,"wiser-hot-water-control.js"),"utf8");
  const start=source.indexOf("const showActionError =");
  const end=source.indexOf("\n};",start)+3;
  const context=vm.createContext({CustomEvent:class{constructor(type,init){this.type=type;Object.assign(this,init);}},
    actionErrorMessage:async(hass,error,service)=>{
      assert.equal(service,"water_heater.set_operation_mode");return "HA translated mode failure";
    }});
  vm.runInContext(source.slice(start,end)+"globalThis.showError=showActionError;",context);
  let event;
  await context.showError({_hass:{},dispatchEvent:value=>event=value},{},"water_heater.set_operation_mode");
  assert.equal(event.type,"hass-notification");
  assert.equal(event.detail.message,"HA translated mode failure");
});

test("preset details format decimal temperatures and minute units in every locale",()=>{
  const source=readFileSync(resolve(base,"wiser-hot-water-control.js"),"utf8");
  const start=source.indexOf("const presetSettingsDetails =");
  const end=source.indexOf("const presetSettingsName =",start);
  const context=vm.createContext({Intl});
  vm.runInContext(source.slice(start,end)+"globalThis.details=presetSettingsDetails;",context);
  const preset={name:"User name",temperature:49.5,duration_minutes:15};
  for (const language of translations.languages) {
    const temperature=new Intl.NumberFormat(language,{style:"unit",unit:"celsius",maximumFractionDigits:1}).format(49.5);
    const duration=new Intl.NumberFormat(language,{style:"unit",unit:"minute",unitDisplay:"short"}).format(15);
    assert.equal(context.details({locale:{language}},preset),`${temperature} · ${duration}`);
    assert.equal(context.details({locale:{language}},{...preset,duration_minutes:0}),temperature);
    assert.deepEqual(preset,{name:"User name",temperature:49.5,duration_minutes:15});
  }
});
