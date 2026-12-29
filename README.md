# Wiser Home for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Default-orange.svg?style=for-the-badge)](https://github.com/hacs/integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

Wiser Home brings devices connected to compatible Drayton and Schneider Electric Wiser hubs into Home Assistant. The integration communicates with your hub over your local network.

Depending on your hub and connected devices, you can manage heating and hot water, lights and dimmers, blinds and shutters, smart plugs, and EV charging. Home Assistant can also track energy use from supported devices such as PowerTag meters.

Install **Wiser Home** through Home Assistant Marketplace or HACS. To try beta releases, enable prereleases in the repository's store listing. For a manual installation from the `dev` branch, follow the instructions in the wiki.

**This integration requires Home Assistant 2026.7 or newer.**

Detailed information about this integration has now been moved to our [Wiki pages](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki)

[Get your hub’s certificate fingerprint and set up verified HTTPS](docs/verified-https.md).

For more information checkout the AMAZING community thread available on
[https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965)

## What's New in 2027.01.0?

These changes are included in `2027.01.0b0`, the first beta of the next release after `4.1.2`. This release introduces the **Wiser Home** name and starts calendar versioning.

- **Tariffs and energy monitoring.** See current and daily average electricity prices, today's tariff intervals, and forecast prices where available. Supported three-phase PowerTags expose more per-phase readings, and voltage and current support long-term statistics. [Tariff setup](docs/tariffs.md)
- **Smart schedules for plugs and EV chargers.** View the charging and plug schedules your Wiser hub generates. The panel shows when the hub is unavailable and refreshes when it reconnects. Charging switches are available on chargers that report both supported control states. [Smart schedules](docs/smart-schedules.md)
- **Seasonal comfort for shutters.** Supported second-generation and newer hubs offer a hub-wide Seasonal comfort mode and per-shutter controls. The integration also exposes the target lift, reference room, covering type, facade, and current and forecast outdoor temperatures where supported.
- **Heating and Passive Mode.** Advance Schedule uses the selected slot's Passive Mode limits, including sunrise and sunset slots. Cancel Overrides handles pending updates more reliably, and automations can use the new `schedule_advanced` climate attribute to detect an active schedule advance.
- **Thermostat controls and translations.** Native Thermostat cards can show room humidity and let you adjust the heating glow. Wiser uses Home Assistant translations across entity states, presets, diagnostics, and panels.
- **Hub connections.** Configure verified HTTPS per hub. If a configured hub changes IP address, the integration can reconnect when it rediscovers the hub. [Verified HTTPS setup](docs/verified-https.md)

### Upgrading from 4.1.2

- **Home Assistant 2026.7 or newer is required.**
- **Review automations, templates, and dashboards that use raw Wiser values.** Several states, preset IDs, and attributes now use lowercase keys, some on/off attributes are booleans, and some date and diagnostic attributes changed format. Update references to the migrated Summer comfort and Seasonal comfort shutter switch IDs if you used the old IDs. [State and attribute changes](CHANGELOG.md#v420b0) · [Climate preset changes](CHANGELOG.md#v420b4)
- **Move schedule files to `<config>/wiser/schedules`** and update automations that specify filenames. Schedule file imports and exports, shared schedule edits, and OpenTherm parameter changes require administrator access when called by a user. [Schedule and permission changes](CHANGELOG.md#v420b4)

See the [changelog](CHANGELOG.md#v2027010b0) for the full list of changes since `4.1.2`.

## What's New in 4.1.2?

- **Restored heating activity on relay systems:** Fix missing room heating history and unavailable heating-channel sensors on relay-controlled hubs that incorrectly report an OpenTherm connection. Boiler control settings now take priority, restoring room heating activity and allowing channel sensors to use relay feedback or the demand on/off output - issues [#845](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/845) and [#846](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/846).
- **OpenTherm startup reliability:** Explicitly configured OpenTherm systems remain recognised when the boiler connection is unavailable at startup. Their entities remain visible, with heating activity unknown and circuit sensors unavailable until connectivity returns. Hubs without a recognised boiler control setting retain the existing detection behaviour.
- **Passive Mode during Away Mode:** Rooms now use away temperatures while Away Mode actively controls their setpoint. Modulation uses frost protection (5°C) as the lower bound and the Away Mode temperature as the upper bound. Temperature limiter uses the Away Mode temperature as the lower bound and keeps its configured upper bound, raised to the away temperature if necessary - issue [#621](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/621).
- **Optional standard away control:** Enable **Disable Passive Mode while Away Mode is active** under the **Passive Mode** section of the integration's automation options to let affected rooms follow standard Wiser away-temperature control. Their saved Passive Mode settings automatically resume when Away Mode stops controlling them. This option is disabled by default.
- Updated to `aioWiserHeatAPI` 1.7.13b0.

Away Mode must actively control a room's setpoint for either behaviour to apply. Merely enabling Away Mode, while it is suppressed or not controlling that room, leaves its Passive Mode behaviour unchanged.

## What's New in 4.1.1?

- Load Wiser sidebar panel bundles and create their views only when their tabs are first opened, preserving visited panel state and allowing retries without blocking other tabs - issue [#841](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/841).
- Serve shared card device artwork from `wiser/frontend/images` and add **Pre-cache resource images** under **UI options** (disabled by default); artwork loads only when needed unless pre-caching is explicitly enabled - issue [#841](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/841).
- Rooms configured with an eligible **external temperature sensor** also get an **Temperature delta** diagnostic sensor on their room device. Its value is **external measured temperature minus Wiser measured room temperature**: a positive value means the external sensor reads warmer. It compares measurements, never the target or boosted setpoint, and supports History and long-term statistics. It becomes unavailable when either measurement is invalid, the external reading exceeds the configured stale timeout, or the hub is unavailable. Readings and freshness follow the same rules used by external temperature feedback; stale values expire within 30 seconds of that timeout. Modern Home Assistant versions convert the temperature difference correctly between °C and °F; versions without the temperature-delta device class retain °C.


## What's New in 4.1.0?

This release expands room control, improves the Wiser interface and adds more controls for supported devices.

- **External Room Control and Passive Mode:** Compatible Home Assistant heating devices can follow Wiser rooms, with external temperature sensor feedback, modulating or temperature-limiter strategies, and scheduled lower and upper limits.
- **Improved heating and hot water controls:** Wiser climate controls are on by default and show room demand, Passive Mode colours and boost countdowns in native Thermostat cards and More Info. You can turn them off under **UI options**. OpenTherm hot water gains editable timed presets and clearer boost information.
- **More panel features:** Export and restore Wiser panel settings, and use the new Notifications tab to manage supported Wiser notifications and automations.
- **Expanded device controls:** More light configuration options, smart-plug LED controls, heating-actuator output types and equipment information, with translated option labels.
- **Circuit activity and signal sensors:** New **Heating active** and **Hot water active** binary sensors provide on/off history alongside the existing circuit text sensors. Heating activity follows the boiler's central-heating status on OpenTherm systems. Optional Zigbee signal strength (dBm), link quality and hub Wi-Fi signal strength (dBm) diagnostic sensors are disabled by default and can be enabled in Home Assistant.
- **Reliability and diagnostics:** Improved Passive limiter overrides, entity ID regeneration after hub renaming, and downloaded diagnostics to help investigate naming and upgrade issues. Updated to `aioWiserHeatAPI` 1.7.10.

**Upgrade notes:** Existing native Passive Mode settings migrate automatically; legacy experimental External Passive Mode needs setting up again. Light and smart-plug selectors now report translation keys such as `auto` and `manual`, so update automations that compare their states. Service calls using the previous API option values remain supported.

In **Temperature limiter** mode, the lower bound sets Wiser's target for calling for heat. The upper bound closes the assigned external valves; they reopen below the upper bound minus the configured temperature increment. **Advance Schedule** applies the next period's Passive Mode enablement, strategy and paired limits until the next scheduled transition or **Cancel Overrides**.

See the [change log](CHANGELOG.md) for full release details.

## Installing

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Change log

See [CHANGELOG.md](CHANGELOG.md) for the full release history.

Releases before v3.3.5 are listed on our wiki [here](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log).

## Building

See [Building a package](CONTRIBUTING.md#building-a-package) in the contributing guide.

## Contributing

We welcome and greatly appreciate all issues, pull requests, and bug fixes. Please base your PR on the `dev` branch — all development happens there.

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to report a bug, set up a development environment, run the tests, and get a pull request merged.

Wiser Home Integration Team
