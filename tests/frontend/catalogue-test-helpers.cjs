const {readFileSync, readdirSync} = require("node:fs");
const {resolve} = require("node:path");
const directory = resolve(__dirname, "../../custom_components/wiser/translations");
const languages = readdirSync(directory).filter(file => file.endsWith(".json")).map(file => file.slice(0, -5));
const catalogue = language => JSON.parse(readFileSync(resolve(directory, `${language}.json`), "utf8"));
const nativeMetadata = JSON.parse(readFileSync(resolve(__dirname, "../fixtures/native_frontend_keys.json"), "utf8"));
const nativeKeys = new Set(nativeMetadata.keys);
const legacyMissing = new Set(nativeMetadata.compatibility.missing_keys);
const nativeLabel = key => {
  if (!nativeKeys.has(key)) throw new Error(`Unknown native frontend key: ${key}`);
  return `HA: ${key}`;
};
const localizer = (language, legacy = false) => {
  const data = catalogue(language);
  return (key, values = {}) => {
    if (key.startsWith("ui.")) return legacy && legacyMissing.has(key) ? "" : nativeLabel(key);
    if (!key.startsWith("component.wiser.")) return "";
    const value = key.slice("component.wiser.".length).split(".").reduce((node, part) => node?.[part], data);
    if (typeof value !== "string") return "";
    return value.replace(/\{(\w+)\}/g, (_, name) => {
      if (!Object.hasOwn(values, name)) throw new Error(`Missing ${name} for ${key}`);
      return String(values[name]);
    });
  };
};
const legacyLocalizer = language => localizer(language, true);
module.exports = {languages, catalogue, nativeLabel, localizer, legacyLocalizer};
