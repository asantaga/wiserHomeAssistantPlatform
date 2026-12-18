// Home Assistant uses the integration manifest for every flow's help URL.
// Retarget the native help link only for Wiser's Connection Security step.
(() => {
  const originalLinks = new WeakMap();
  const patchKey = Symbol.for("wiser.connectionSecurityHelp");

  function updateHelpLink(dialog) {
    const link = dialog.shadowRoot?.querySelector("a.help[href]");
    if (!link) return;

    const domain = dialog._params?.domain ?? dialog._params?.manifest?.domain;
    const step = dialog._step;
    const guide = domain === "wiser" && step?.step_id === "connection_security"
      ? step.description_placeholders?.documentation_url
      : undefined;
    const href = link.getAttribute("href");
    const previous = originalLinks.get(link);

    if (guide) {
      if (href !== guide) {
        originalLinks.set(link, {original: href, guide});
        link.setAttribute("href", guide);
      }
    } else if (previous) {
      if (href === previous.guide) link.setAttribute("href", previous.original);
      originalLinks.delete(link);
    }
  }

  customElements.whenDefined("dialog-data-entry-flow").then(() => {
    const prototype = customElements.get("dialog-data-entry-flow")?.prototype;
    if (!prototype?.updated || prototype[patchKey]) return;
    prototype[patchKey] = true;
    const updated = prototype.updated;
    prototype.updated = function(...args) {
      updated.apply(this, args);
      updateHelpLink(this);
    };
  });
})();
