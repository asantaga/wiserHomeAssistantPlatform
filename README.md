# Wiser Home for Home Assistant

**English** · [Dansk](README.da.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Suomi](README.fi.md) · [Français](README.fr.md) · [Magyar](README.hu.md) · [Norsk bokmål](README.nb.md) · [Nederlands](README.nl.md) · [Português](README.pt.md) · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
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

Version `2027.01.0` introduces the **Wiser Home** name and starts calendar versioning. These are the highlights since `4.1.2`.

- **Tariffs and energy monitoring.** See current and daily average electricity prices, today's tariff intervals, and forecast prices where available. Supported three-phase PowerTags expose more per-phase readings, and voltage and current support long-term statistics. [Tariff setup](docs/tariffs.md)
- **Smart schedules for plugs and EV chargers.** View the charging and plug schedules your Wiser hub generates. The panel shows when the hub is unavailable and refreshes when it reconnects. Charging switches are available on chargers that report both supported control states. [Smart schedules](docs/smart-schedules.md)
- **Seasonal comfort for shutters.** Supported second-generation and newer hubs offer a hub-wide Seasonal comfort mode and per-shutter controls. The integration also exposes the target lift, reference room, covering type, facade, and current and forecast outdoor temperatures where supported.
- **Heating and Passive Mode.** Advance Schedule uses the selected slot's Passive Mode limits, including sunrise and sunset slots. Use the calendar button in the Wiser Controls card to start or cancel a schedule advance. Cancel Overrides handles pending updates more reliably, and automations can use the new `schedule_advanced` climate attribute to detect an active schedule advance.
- **Thermostat controls and translations.** Native Thermostat cards can show room humidity and let you adjust the heating glow. Wiser uses Home Assistant translations across entity states, presets, diagnostics, and panels.
- **Hub connections.** Configure verified HTTPS per hub. If a configured hub changes IP address, the integration can reconnect when it rediscovers the hub. [Verified HTTPS setup](docs/verified-https.md)

### Upgrading from 4.1.2

- **Home Assistant 2026.7 or newer is required.**
- **Review automations, templates, and dashboards that use raw Wiser values.** Several states, preset IDs, and attributes now use lowercase keys, some on/off attributes are booleans, and some date and diagnostic attributes changed format. Update references to the migrated Summer comfort and Seasonal comfort shutter switch IDs if you used the old IDs. [State and attribute changes](CHANGELOG.md#v420b0) · [Climate preset changes](CHANGELOG.md#v420b4)
- **Move schedule files to `<config>/wiser/schedules`** and update automations that specify filenames. Schedule file imports and exports, shared schedule edits, and OpenTherm parameter changes require administrator access when called by a user. [Schedule and permission changes](CHANGELOG.md#v420b4)

See the [changelog](CHANGELOG.md#v2027010) for the full list of changes since `4.1.2`.

## Installing

Wiser hub discovery uses IPv4. Keep IPv4 enabled on the hub's network for full Wiser functionality, including software updates. [Wiser system requirements](https://productinfo.se.com/wiser_home/wiser-home-sug-uk/English/System%20User%20Guide_Wiser_Home_UK%20%28Bookmap%29_DD00620149.xml/%24/SUG_Home_Mounting-Requirements-FCAB22D4)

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
