# Adding Wiser frontend cards and panels

Wiser cards and panels are developed and released from their own repositories. The integration keeps only their definitions in `custom_components/wiser/frontend/cards.json`; compiled JavaScript bundles must not be committed to this repository.

Adding a new definition requires an integration pull request and release. After that initial registration, new versions of the card or panel are released and updated independently through its Home Assistant update entity.

## Choose the frontend type

The registry supports three types of frontend bundle:

| Type | `component` | `panel` | `card` |
| --- | --- | --- | --- |
| Lovelace card only | Card custom element | `null` | Omit or `true` |
| Sidebar panel only | Panel custom element | Panel custom element | `false` |
| Card and sidebar panel | Card custom element | Panel custom element | Omit or `true` |

A panel-only bundle is not added to the Lovelace resources list. The integration loads it only for its Wiser sidebar tab.

## Prepare the frontend repository

The repository must publish a GitHub release containing one compiled JavaScript asset whose name exactly matches the registry `filename`. The asset must:

- Be at least 100 bytes and contain JavaScript rather than an HTML error page.
- Define the custom element named by `component`.
- Define the custom element named by `panel` when one is configured.
- Use the shared `wiser/panel/configure` API instead of a panel-specific settings endpoint.
- Begin with a version marker matching the asset filename and release version.

For `wiser-energy-card.js` version `1.0.0`, the marker is:

```js
/*! WISER-CARD-VERSION wiser-energy-card 1.0.0 */
```

Use semantic release tags such as `v1.0.0` or `v1.1.0-beta.1`. Stable update checks ignore prereleases. When the HACS **Pre-release** switch is enabled for the integration, update checks consider stable and prerelease versions.

## Add the registry definition

Add an entry to the `cards` array in `custom_components/wiser/frontend/cards.json`:

```json
{
  "id": "energy",
  "name": "Wiser Energy Card",
  "filename": "wiser-energy-card.js",
  "repository": "andyblac/wiser-energy-card",
  "component": "wiser-energy-card",
  "panel": "wiser-energy-panel"
}
```

The fields are:

| Field | Purpose |
| --- | --- |
| `id` | Stable internal identifier used for settings and the update entity. |
| `name` | Name displayed by the Home Assistant update entity. |
| `filename` | Exact JavaScript filename attached to every GitHub release. |
| `repository` | GitHub repository in `owner/repository` form. |
| `component` | Custom element defined by the JavaScript bundle. |
| `panel` | Sidebar panel custom element, or `null` for a card without a panel. |
| `card` | Set to `false` for a panel-only bundle; otherwise omit it. |
| `legacy_filenames` | Previous filenames retained only when migrating a renamed card. |

A card without a sidebar panel uses `"panel": null`. A panel-only definition uses the panel custom element for both `component` and `panel`:

```json
{
  "id": "hub",
  "name": "Wiser Hub Panel",
  "filename": "wiser-hub-panel.js",
  "repository": "andyblac/wiser-hub-panel",
  "component": "wiser-hub-panel",
  "panel": "wiser-hub-panel",
  "card": false
}
```

IDs, filenames, component names and non-null panel names must be unique. Treat them as permanent identities after release. Renaming one requires an explicit migration so existing resources, settings and entity history are preserved. The versioned registry document supports up to 100 definitions:

```json
{
  "schema_version": 1,
  "cards": []
}
```

## Test registration locally

For the normal development layout, place the frontend repository beside this integration repository and build its `dist/<filename>` output. A development integration build automatically prefers that local bundle:

```text
GitHub/
├── wiserHomeAssistantPlatform/
└── wiser-energy-card/
    └── dist/
        └── wiser-energy-card.js
```

```sh
python3 scripts/build.py --channel dev
```

To rebuild all registered local cards and panels before packaging, add
`--build-frontend`:

```sh
python3 scripts/build.py --channel dev --build-frontend
python3 scripts/build.py --channel stable --build-frontend
```

Every card and panel uses `node scripts/build.mjs --dev` or
`node scripts/build.mjs --release`. The integration builder calls that same
entry point, matching the selected dev or stable channel. Existing Node dependencies
must already be installed in each checkout. `--local-root` selects the parent
directory of the frontend repositories. All registered repositories and build
scripts must exist; a failed build stops packaging and preserves the previous
integration package. Each successful frontend build updates its version metadata
according to its own build script. This option cannot be combined with
`--release` (which packages published assets) or `--without-frontend`.

This normal dev build selects a published API prerelease when one is available,
falling back to the released API pin. To use an API wheel installed manually in
Home Assistant instead, build with `--use-installed-api`; this deliberately
omits the API requirement from the packaged manifest:

```sh
python3 scripts/build.py --channel dev --use-installed-api
```

To test installation through Home Assistant instead, edit the installed `custom_components/wiser/frontend/cards.json` and run **Check for updates** on any Wiser frontend update entity. The shared coordinator reloads and validates the file, creates an update entity for the new definition, and offers it as installed version `0.0.0`. This does not require an integration rebuild or Home Assistant restart.

To build a package containing the definitions but none of the JavaScript bundles, run:

```sh
python3 scripts/build.py --channel dev --without-frontend
```

This is useful for testing initial installation through all frontend update entities. The build does not contact any card or panel repository.

You can override a repository during development without changing the registry:

```sh
python3 scripts/build.py --channel dev \
  --repository energy=example/wiser-energy-card
```

## Submit the integration pull request

The pull request for a new card or panel should contain:

- Its entry in `custom_components/wiser/frontend/cards.json`.
- Any integration backend, WebSocket or shared-shell changes it requires.
- Tests for new integration behavior.
- A changelog entry when required by the integration contribution guidelines.

Publish a usable frontend release before the integration release is built. If the frontend repository or release asset is unavailable during packaging, the integration build continues and omits that bundle. Its definition remains in `cards.json`, so Home Assistant can install it later through the update entity.

After the definition has shipped, normal frontend releases require no further integration pull request. Publish the correctly named and versioned JavaScript asset in the frontend repository; Home Assistant will offer it through the existing update entity.

## Sidebar panel contract

The shared shell imports and creates only the selected panel. Other panels load
when their tabs are first opened, and visited panel instances are retained when
switching tabs. Only the visible panel receives ongoing `hass` updates. Settings
for unopened panels remain available for export and import. Dashboard resource
registration is independent: disable **Load dashboard cards** on all hubs to
avoid those bundles being loaded globally by Lovelace.

Each registered panel receives `hass` and `panel.config`. The configuration includes `panel_id`, `hubs`, `hub_ids`, per-hub `card_configs`, and `card_url`. Use the supplied `panel_id` when saving settings.

Panel preferences use the administrator-only shared WebSocket command:

```js
await hass.callWS({
  type: "wiser/panel/configure",
  panel_id: this._config.panel_id,
  configs: {
    [hubName]: { columns: 3 }
  }
});
```

The integration stores this example under `wiser_panel_config.energy` in each selected hub's options and refreshes the panel without reloading the hub. Tab ordering and custom titles continue to use `wiser/panel/configure_tabs`.

The shared shell exports all current registry panels to one versioned JSON file.
It treats each panel's settings as opaque JSON keyed by the stable registry
`id`, so newly registered panels participate without export-specific code. On
import, administrators can restore all or selected installed panels and can
independently restore tab order and titles. The generic
`wiser/panel/import` command validates the complete selection before updating
any config entry; settings for panels that are not currently installed remain
visible in the import preview but cannot be selected.

The shared panel shell and backend APIs ship with the integration. A panel that needs new backend commands, hub data or shared-shell behavior must include those changes in its integration pull request.

## Shared device artwork

Device artwork ships with the integration in `frontend/images/`, served at
`/wiser/images/`. The model-to-URL contract is in `images/manifest.json`.
Cards should use those exact URLs so all cards and panels share the browser's
HTTP cache. PNG filenames include a content hash; changed artwork gets a new
filename so existing browser caches cannot serve an older image. Preserve old
filenames for independently released cards that still reference them.
`images/SOURCES.json` records the original product catalogue sources.

Do not embed product PNGs in JavaScript bundles. Keep the small URL mapping in
the card source, and load artwork only when the card needs it. For SVG filters
that wrap product artwork, fetch the PNG and convert it to a data URI at runtime;
browsers cannot load an external image nested inside an SVG image. Cache that
conversion across card instances.

**UI options → Pre-cache resource images** downloads the shared artwork in
advance when enabled and defaults to disabled. With multiple active hubs, any
hub enabling it enables the shared pre-cache loader. Disable it on every active
hub to load images only when needed, then reload the browser. This setting
controls image downloads independently of dashboard card loading.

Publish an integration release containing new artwork before publishing cards
that depend on its URLs. The image catalogue is part of the integration package,
including builds made with `--without-frontend`.


## Optional dashboard resource loading

**UI options → Load dashboard cards** defaults to enabled and controls automatic
Lovelace resource registration. The dashboard-loading and image-pre-cache
descriptions show multi-hub guidance only when more than one Wiser hub is active.
Ignored discoveries, disabled entries and hubs without runtime data do not count.
Disable it on every active Wiser hub to remove existing Wiser card resources,
including legacy names and independently updated cached
bundles. They remain disabled after restarts and card updates. Re-enable it on
any hub to restore the shared resources. Reload the browser after changing it.

Sidebar panels and their bundles remain available independently. Static image
serving and image pre-caching are also independent settings. When Lovelace uses
YAML resources, manage those resource entries in YAML; this option changes only
automatically managed storage resources.


## Preparing shared artwork

The integration owns the artwork preparation tool in
`scripts/prepare-device-images.py`. It preserves existing transparency and
removes only border-connected near-white backgrounds from opaque catalogue
images. White areas enclosed inside the product are preserved. Output uses a
transparent 640px canvas with a maximum 560px product area.

Use a Python environment with Pillow installed, and supply downloaded catalogue
originals named as listed in the script's `SOURCE_FILES` mapping:

```sh
python scripts/prepare-device-images.py /path/to/catalogue-originals
```

The tool writes content-addressed PNG filenames and updates both the model URL
catalogue and source metadata under `custom_components/wiser/frontend/images`.
Previously published PNGs are retained for cards still using their URLs. To
inspect output before changing the integration assets, add
`--output /tmp/wiser-artwork-preview`.

Original source URLs and product references are recorded in `images/SOURCES.json`.
Artwork belongs to Schneider Electric and Drayton Wiser; no redistribution
licence is asserted. Images represent product categories and may depict a newer
hardware generation. Cards keep only the URL mappings they use; update those
mappings when adopting new artwork, and publish the integration assets first.
