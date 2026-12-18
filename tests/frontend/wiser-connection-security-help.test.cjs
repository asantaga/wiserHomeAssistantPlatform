const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(
  path.resolve(__dirname, "../../custom_components/wiser/frontend/wiser-connection-security-help.js"),
  "utf8"
);
const generalHelp = "https://github.com/asantaga/wiserHomeAssistantPlatform/blob/master/README.md";
const guide = "https://github.com/asantaga/wiserHomeAssistantPlatform/blob/dev/docs/verified-https.md";

test("only Connection Security retargets the native help link", async () => {
  class FlowDialog {
    constructor() {
      this.href = generalHelp;
      this.link = {
        getAttribute: () => this.href,
        setAttribute: (_, value) => { this.href = value; },
      };
      this.shadowRoot = {querySelector: () => this.link};
      this.nativeUpdates = 0;
    }
    updated() { ++this.nativeUpdates; }
  }
  const context = vm.createContext({
    customElements: {
      whenDefined: async () => {},
      get: () => FlowDialog,
    },
  });
  vm.runInContext(source, context);
  vm.runInContext(source, context);
  await new Promise(resolve => setImmediate(resolve));

  const dialog = new FlowDialog();
  dialog._params = {domain: "wiser"};
  dialog._step = {
    step_id: "connection_security",
    description_placeholders: {documentation_url: guide},
  };
  dialog.updated();
  assert.equal(dialog.href, guide);
  assert.equal(dialog.nativeUpdates, 1);
  dialog.updated();
  assert.equal(dialog.href, guide);

  dialog._step = {step_id: "main_params"};
  dialog.updated();
  assert.equal(dialog.href, generalHelp);

  dialog._params = {domain: "other"};
  dialog._step = {
    step_id: "connection_security",
    description_placeholders: {documentation_url: guide},
  };
  dialog.updated();
  assert.equal(dialog.href, generalHelp);
});
