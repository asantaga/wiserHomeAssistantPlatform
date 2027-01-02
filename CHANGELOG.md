# Changelog

All notable changes to the Wiser Home Assistant integration, newest release first.

For releases before v3.3.5, see the [Full Change Log](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log) on our wiki.

## v2027.01.1b0

### Fixed

- Use IPv4 for Wiser hub discovery, keep a saved IPv4 address while the hub advertises it, and recover entries that were switched to IPv6. [#891](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/891)

## v2027.01.0b0

### Changed

- Rename the integration to Wiser Home and start calendar versioning.

### Fixed

- Keep the Wiser limiter upper bound in sync with the external valve cutoff when a user edits it after Advance Schedule.
- Match Passive Mode settings to the exact slot when advancing a schedule, including sunrise and sunset slots.
- Keep Advance Schedule from applying a later slot's lower or upper temperature limit when the next slot has no saved limit.
- Ignore expired Passive Mode temperature overrides as soon as the hub advances to the next slot, so the old bounds cannot overwrite its scheduled heating target.
- Keep local Passive Mode overrides until Wiser confirms cancellation or a fresh hub read shows that the room override is gone.
- Verify Cancel Overrides without running heating automation, so checking an empty response cannot recreate the override.
- Prevent a poll already in progress from applying a pending Passive Mode change during Cancel Overrides.
- Report hub unavailability in the Smart schedules panel after a failed refresh.
- Refresh an open Smart Schedules view when the hub goes offline or reconnects.
- Reuse time zones resolved off the Home Assistant event loop when reading Smart schedules.
- Show Smart plan expiry as unknown when the hub reports a local time that does not exist during the spring clock change.
- Point the Smart schedule testing guide to the API version pinned in the integration manifest.

### Added

- Add a `schedule_advanced` attribute to heating climate entities so automations can distinguish an active schedule advance from a manual temperature override.

## v4.2.0b7

### Added

- Expose Wiser-generated Smart plans for plugs and EV chargers through a read-only API and switch attributes. Both Smart read endpoints interpret expiry in the hub time zone, falling back to Home Assistant's time zone, and link switches by equipment ID. [#834](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/834)

### Changed

- Update `aioWiserHeatAPI` to 1.8.0, which includes Smart plan lookup and support for the hub's `Rolling24hView` spelling.

## v4.2.0b6

### Fixed

- Keep thermostat editor controls in place during live updates, preserving hover and keyboard focus instead of restarting button animations.
- Reconnect to configured Wiser hubs when Zeroconf advertises a changed address or port, preserving credentials and options. [#664](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/664).

### Changed

- With Wiser climate controls enabled, show the active Passive Mode strategy as **Limiter** or **Modulation** in native climate summaries. This changes only the displayed label: `preset_mode` remains `passive`, preserving automations, and the strategy selector retains its full labels.

### Added

- Add optional phase A power and phase B/C voltage, current and power sensors for three-phase PowerTags; enable long-term voltage/current statistics. [#879](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/879).
- Add per-card **Show heating background glow** (Off, Low or High) and **Show humidity** options to the native Thermostat card editor when Wiser climate controls are enabled. Control the existing thermostat glow without adding another layer; default to Low and humidity shown when available.
- Show the room's current humidity in the top-left corner of native Thermostat cards when Wiser climate controls are enabled. Use Home Assistant's localized value formatting and hide the reading when humidity is unavailable.

## v4.2.0b5

### Breaking changes

- Wiser now requires Home Assistant 2026.7 or newer.

### Added

- Add optional Gen 1 HeatHub sensors for network checks, Wi-Fi, TCP and restarts. See [#873](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/873).
- Add optional Gen 1 HeatHub free-heap memory sensors. See [#873](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/873).
- Add per-hub verified HTTPS under Connection Security. For a hub with a self-signed certificate, enter its trusted SHA-256 fingerprint.
- Enable Wiser climate controls by default for hubs without a saved preference. Each hub can still turn them off under **UI options**.

### Fixed

- Require a reported PCM version and each sensor's own boolean field before enabling PCM online, PCM device limit reached and Can activate PCM. Recheck previously saved PCM support so unsupported entities are disabled while preserving their IDs and history.

## v4.2.0b4

### Breaking changes

- Schedule file import and export now require administrator access for user calls and use `<config>/wiser/schedules`. Both `wiser` and `wiser/schedules` must be real directories. Move existing schedule files there and update automations with explicit filenames. A relative filename is resolved within the new directory. See [#865](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/865).
- User calls that modify shared schedules or set OpenTherm parameters now require administrator access. The device-mode and stored-hot-water boost actions check permissions for their targets.
- Normal users can continue viewing Wiser cards and panels without administrator access. Hub-wide views and shared sidebar settings require unrestricted entity-read access, so accounts without that permission are denied access. Editing shared panel and notification settings requires administrator access.
- **Climate `preset_mode` values now use stable translation keys.** For heating and the optional stored-hot-water climate entity, update templates and conditions comparing `Away Mode` → `away`, `Boost` / `Boost 42m` → `boost`, `Comfort` → `comfort`, `EcoIQ` → `eco`, `Away Boost` → `away_boost`, `Away Override` → `away_override`, `Override` → `override`, and `Passive` → `passive`. The empty preset value becomes `none`. Read `boost_time_remaining` for the remaining duration; this existing climate attribute remains **in minutes**. HVAC states and entity IDs are unchanged.
- **Stored-hot-water climate preset actions use lowercase keys.** Update comparisons against its `preset_modes` list and saved preset selections: `Advance Schedule` → `advance_schedule`, `Cancel Overrides` → `cancel_overrides`, and `Boost 30m` / `Boost 1h` / `Boost 2h` / `Boost 3h` → `boost_30m` / `boost_1h` / `boost_2h` / `boost_3h`. Existing service calls using the legacy English action names remain accepted.

### Fixed

- Use consistent demand labels in the Wiser thermostat card and More Info. Move the demand percentage below the label when they cannot fit side by side.
- Skip unregistered Wiser actions during hub unload to avoid warnings on systems without stored hot water.
- Keep OpenTherm hot-water temperature and mode controls available to users with permission to control the water-heater entity.
- Redact Wiser labels and registry identifiers from downloaded diagnostics without modifying live hub data.
- Verify a published SHA-256 digest before installing or packaging downloaded Wiser cards.
- Use native Home Assistant translations for hot-water operation-mode and preset feature names in native tile and Controls editors, with an OpenTherm prefix to distinguish them from built-in features.
- Translate every supported heating and stored-hot-water control source in native entity details across all supported languages, retaining existing raw values and older hub aliases.
- Let native Home Assistant cards translate finite climate preset states, keeping only Wiser-specific status translations in the integration. Restore schedule resume controls with normalized preset actions while retaining compatibility with older integration versions and HA 2026.7.
- Preserve translated errors through Wiser WebSocket responses and consuming panels. Use native Home Assistant labels for tab renaming and locale-aware formatting for hot-water preset temperatures and durations; keep diagnostic messages in English.
- Translate remaining climate/hot-water control errors, schedule and card update failures, and hub command rejections in all supported languages. Reuse native Home Assistant select/number validation messages and locale-aware boost countdown units, retaining HA 2026.7 compatibility and preset IDs.
- Translate boost calculation help, failure notification settings, preset validation and panel import/restore messages in every supported language. Reuse existing Wiser option labels and native Home Assistant UI and validation translations. - related to issue [#816](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/816).

### Added

- Add a per-hub command retry setting at the top of the OpenTherm options list. Choose zero to five retries for commands with setpoint feedback.

## v4.2.0b3

- Restore schedules for device-free Wiser rooms - issue [#863](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/863).

## v4.2.0b2

### Fixed

- Remember confirmed tariff and PCM/RMB sensor support across integration reloads and Home Assistant restarts. Missing readings leave supported entities enabled but unavailable; user disablements and other hubs remain unchanged.
- Preserve remembered sensor and OpenTherm capabilities when saving the main integration options.
- Show matching Wiser boost duration icons in native preset controls and the More Info preset dropdown when **Use Wiser climate controls** is enabled. Retain standard Home Assistant icons when disabled and MDI-only metadata for stock hassfest validation.
- Prevent unwanted manual overrides at Passive Mode schedule transitions by keeping local limits, strategy and enablement aligned with the hub's reported schedule period - issue [#849](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/849).

## v4.2.0b1

### Fixed

- Add official Schneider Charge artwork for EVSE devices in the shared device image catalogue - issue [#856](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/856).
- Keep equipment-only EV chargers separate from unrelated Zigbee devices and expose charging switches only when the hub advertises both supported control states (requires the accompanying API discovery fix) - issue [#856](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/856).

## v4.2.0b0

### Breaking changes

- Built-in OpenTherm boosts publish `boost_15m`, `boost_30m` and `boost_45m` as their operating states instead of `Boost 15 Mins`, `Boost 30 Mins` and `Boost 45 Mins`. Update state comparisons and triggers. Existing service calls using the English names remain accepted. Configured preset names and settings remain unchanged.
- **Text-sensor states and OpenTherm hot-water modes use lowercase keys.** Update state triggers, conditions and templates comparing `VeryGood` → `very_good`, `Connected` → `connected`, `Normal` → `normal`, `Away Mode` → `away_mode`, or OpenTherm `Manual` / `Auto` → `manual` / `auto`. Legacy OpenTherm service inputs `Manual` and `Auto` remain accepted.
- **The hot-water operation sensor no longer publishes composite state strings.** Replace comparisons such as `Auto - Boost 30m` with the finite states `manual`, `auto`, `boost`, `override`, or `away_mode`. Read the new `boost_time_remaining` attribute for remaining boost time **in seconds**; the duration is no longer embedded in the state.
- **Mixed-case attribute names are now lowercase.** Update attribute references: `device_reception_RSSI` / `device_reception_LQI` → `device_reception_rssi` / `device_reception_lqi`, `controller_reception_RSSI` / `controller_reception_LQI` → `controller_reception_rssi` / `controller_reception_lqi`, `wifi_IP` / `wifi_SSID` → `wifi_ip` / `wifi_ssid`, `equipment_UUID` → `equipment_uuid`, and `grid_limit_Uom` → `grid_limit_uom`.
- **Wiser enum attributes use stable lowercase keys.** Update comparisons for values such as `Closed` → `closed`, `Stopped` → `stopped`, `Radiator` → `radiator`, `Window` → `window`, `East` → `east`, `FromSeasonalComfort` → `from_seasonal_comfort`, `FaultSignalLost` → `fault_signal_lost`, `NoChange` → `no_change`, and `selfManagement` → `self_management`. This also applies to enum lists such as `available_control_states`. `passive_control_type` changes from `Modulation` / `Limiter` to `modulating` / `temperature_limiter`. Light/actuator attributes match their select keys: `LastOnBrightness` → `last_brightness`, `LevelPercent` → `specified_brightness`, `FilPilote` → `pilot_wire`, and `OffAfter2s` → `off_after_2s`.
- **On/off mirror attributes now contain booleans.** Replace string comparisons against `On` / `Off` with boolean checks for `manual_state`, `current_state`, `target_state`, `output_state`, `scheduled_state`, `control_output_state`, and on/off values in `next_schedule_state`, `current_schedule_temp`, and `next_schedule_temp`. Numeric temperatures/positions remain numeric; shutter state words such as `Open` / `Closed` become `open` / `closed`, not booleans. Missing heating-output readings use `null`.
- **Missing diagnostic attribute readings use `null`.** Update comparisons against the strings `Unknown` / `Unavailable`; an unassigned `room` attribute also changes from `Unassigned` to `null`. In templates, `state_attr(...)` returns `None` for these readings. User-assigned names, including a room or schedule literally named `Unknown`, remain unchanged.
- **Schedule-day and seasonal-override attributes use date strings.** Every `next_day_change` now holds an ISO date such as `2026-12-06` instead of `Sunday`; update weekday comparisons to parse that date. Controls still displays a localized weekday. Positive `seasonal_derogation_utc_timestamp` readings now hold ISO UTC timestamps instead of epoch seconds/milliseconds; update timestamp calculations to parse the string. False/zero no-override readings remain unchanged.
- **Heating-channel attribute keys no longer contain the channel name.** Replace keys such as `percentage_demand_Channel 1`, `room_ids_Channel 1`, and `is_smartvalve_preventing_demand_Channel 1` with `percentage_demand`, `room_ids`, and `is_smartvalve_preventing_demand`. The new `heating_channel_name` attribute retains the original channel name.
- Rename the shutter switches to **Summer comfort mode** and **Seasonal comfort mode**, matching **Comfort mode**, in every integration language. Recognised old entity ID suffixes `summer_comfort_enabled` / `summer_comfort` and `seasonal_comfort_enabled` / `seasonal_comfort` migrate to `summer_comfort_mode` and `seasonal_comfort_mode` on integration reload. Update references in automations, scripts, templates and dashboards. Internal unique IDs remain unchanged; IDs without the historical suffixes are retained, and occupied target IDs are never overwritten. [PR #829](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/829)

The translation changes preserve entity IDs and unique IDs; the separate shutter-switch ID migration in this section still applies. Recorder history is not rewritten, so older history can retain previous raw state labels such as `VeryGood`.

### Changed

- Register unsupported tariff metrics as disabled and enable each automatically when valid data is first reported. Preserve entity identities, user disablements and existing entries belonging to other hubs.
- Disable hub shutter-comfort switches, temperature thresholds and status entities when no shutters are installed or the relevant property is unsupported. Supported Off states remain usable, and manual disablements and registry identities are preserved. Heating Comfort mode remains separate.
- Keep unsupported energy-management entities registered but disabled, preserving unique IDs and manual disablements. Actual reported fields determine support; API default-false values do not prove support. Later successful updates enable newly supported entities automatically, and missing readings become unavailable.
- Disable existing unsupported V1 diagnostics instead of deleting their registry entries.
- Add shared registry handling for optional Wiser entities. It sets their default enabled state, disables unsupported entries without deleting them, and reverses only integration-owned disablement when support appears. Other hubs' entries, internal unique IDs and user disablements are preserved. [PR #848](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/848)

### Added

- Add `--build-frontend` to rebuild every registered local card and panel through the shared build command, matching the selected dev or stable channel before packaging.
- Expose Wiser energy tariff current price, daily average, their ×100 values, and current-day and forecast intervals. Schedule sensors use interval counts with their prices and times retained in attributes. [PR #831](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/831)
- Use Home Assistant's configured currency by default, with an optional per-hub override under **Configure → Tariffs**. The override labels existing prices without currency conversion.
- Supply authenticated, read-only tariff schedule data for the existing Schedules UI. Normalize interval timestamps using the hub timezone and retain valid zero and negative prices.
- Add the **Seasonal comfort mode** hub switch and per-shutter **Respect seasonal comfort** controls on supported second-generation and later hubs.
- Expose each shutter's reference temperature room, covering type, facade, seasonal target lift and manual derogation time.
- Add current weather temperature and the next day's 2 pm weather temperature sensors. Only the current reading contributes measurement statistics.
- Add **PCM online**, **Can activate PCM** and **RMB follow smart** hub binary sensors, with translated names in every integration language. [PR #819](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/819)
- Include PCM online, WEC version, WES status availability and RMB follow-smart attributes in hub signal diagnostics.

### Fixed

- Keep stock OpenTherm boosts distinct from custom presets named `boost_15m`, `boost_30m` or `boost_45m`, preserving their individual temperatures, durations and displayed names. [Issue #816](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/816)
- Preserve in-progress sidebar tab renames when Home Assistant state or translation updates arrive. [Issue #816](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/816)
- Resolve tariff timezones in Home Assistant’s executor before publishing hub updates, preventing blocking zoneinfo file reads during sensor setup and websocket requests. Cache invalid hub identifiers such as `Unknown` and use Home Assistant’s timezone as the fallback.
- Give light capability sensors their correct translated names instead of labelling LED indicator, output mode and power-on behaviour support as dimmable. Preserve their existing entity identities and include distinct labels for multi-channel lights.
- Give default OpenTherm hot-water boosts matching arrow icons with 15, 30 and 45 minute labels, including existing numbered defaults. Preserve custom preset icons.
- Translate default OpenTherm boost names in the integration preset settings list, edit headers and reorder tooltips using the same HA metadata as native controls. Keep stored names editable and unchanged.
- Localize all three default OpenTherm timed boosts in every supported language, including state displays, preset lists and tooltips; preserve configured preset names and service IDs. Use “Marche forcée” for French boost wording.
- Preserve saved OpenTherm boost selections when their legacy names become translated state IDs. Keep the Controls icon row, preset editor and boost menu compatible with both representations.
- Translate the built-in OpenTherm boost labels and tooltips through HA entity-state metadata, including native cards and the preset dropdown. Keep user-named presets unchanged and format countdown minutes using the user’s locale.
- Translate the reported PCM grid-unavailable fault in native signal and PCM diagnostic attribute views.
- Restore OpenTherm hot-water entity registration after attribute normalization by importing its shared formatting helper.
- Translate every emitted Wiser attribute in native HA cards, including signal/PCM diagnostics, boiler diagnostics, equipment telemetry, room capabilities, light/plug schedules and hot-water details. Reuse native attribute definitions where available and supply integration metadata only for the remaining fields and Wiser enum values. Attribute-only metadata preserves native default entity names. Add source-derived coverage checks across all platforms and supported languages.
- Reuse existing HA entity-name translations in Controls device detail cards, preserving explicitly renamed entities. Provide integration metadata for room state and schedule attributes so the same labels work in native HA attribute rows.
- Translate only the Wiser-specific shutter schedule, control-source and position attributes, seasonal-comfort attributes on their source switches, plus room demand and Passive Mode strategy. Use native Home Assistant state, position, date and default tab formatting.
- Translate default sidebar tab titles using the user's language, and stop the Closed shutter sensor from displaying the inverted Open state.
- Use native Home Assistant On/Off sensor translations and signal-strength names. Use native Home Assistant device naming for lights and translate Wiser-specific channel labels on Away Mode and dimmable capability entities, preserving existing unique IDs.
- Load native Home Assistant Settings and Lovelace translation fragments before displaying Wiser panels, so tab labels do not depend on visiting another page first. Hub default entity labels reuse existing HA translation keys for the user’s language while preserving renamed entities.
- Use native Home Assistant labels for Wiser panel tooltips, temperature ranges and hot-water operating modes/activity. Refresh default tab titles when translations finish loading, preserving custom titles and preset names.
- Mark current-day and forecast sensors unavailable when their own intervals are missing, empty or invalid, even if another tariff price remains valid. Keep already supported sensors enabled and restore their readings when data returns.

## v4.1.2

### Fixed

- Use active room Away Mode temperatures for Passive Mode, with frost protection as the modulation lower bound, and add a Passive Mode option to suspend it while Away Mode controls a room - issue [#621](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/621).
- Restore room HVAC action and heating history on explicitly relay-controlled hubs that misleadingly report OpenTherm as connected. Clear false remembered OpenTherm detection and use relay circuit feedback for circuit sensors - issue [#845](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/845).
- Keep Heating channel text sensors and Heating channel active binary sensors on throughout partial-demand calls when a relay-controlled BoilerInterface keeps its physical relay on while its reported TPI output cycles off. Infer activity from valid channel demand only for explicitly relay-controlled BoilerInterface channels without relay feedback; explicit relay feedback still takes priority and OpenTherm activity reporting is unchanged - issue [#846](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/846).
- Recognise explicitly configured OpenTherm hubs during startup outages, keeping their entities visible with unavailable circuit state until connectivity returns - issue [#846](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/846).
- Allow prerelease API pins in dev packages and skip API pin validation when using `--use-installed-api`.

### Changed

- Require `aioWiserHeatAPI` 1.7.13 for corrected relay/OpenTherm detection and Passive Mode behaviour during Away Mode.

## v4.1.1

### Added

- Added **Load dashboard cards** under **UI options** (enabled by default). Disable it on all Wiser hubs to remove automatic dashboard resources while retaining sidebar panels - issue [#841](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/841).
- Room climates now identify their assigned external temperature feedback source and its availability. Eligible rooms also get an Temperature delta diagnostic sensor (external measurement minus Wiser room measurement), with history, stale-reading handling and stable identity across source reassignment - issue [#839](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/839).

### Fixed

- Ignore discovery-only, disabled and unloaded Wiser entries when checking dashboard loading, image pre-caching and multi-hub UI descriptions, so ignored duplicate discoveries cannot override a hub’s preferences - issue [#841](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/841).

### Changed

- Load Wiser sidebar panel bundles and create their views only when their tabs are first opened, preserving visited panel state and allowing retries without blocking other tabs - issue [#841](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/841).
- Serve shared card device artwork from `wiser/frontend/images` and add **Pre-cache resource images** under **UI options** (disabled by default); artwork loads only when needed unless pre-caching is explicitly enabled - issue [#841](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/841).


## v4.1.0

### Upgrade notes

- Light configuration selectors now report translation keys such as `auto`, `manual`, `last_brightness` and `specified_brightness`. Update automations that compare their states; service calls using the previous API option values remain accepted - issue [#790](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/790).
- Smart-plug Mode selectors now report `auto` and `manual` states. Update automations that compare their states; service calls using `Auto` and `Manual` remain accepted - issue [#795](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/795).
- Existing native Passive Mode enablement, temperature increment, lower schedules and active lower overrides migrate automatically. Set up legacy experimental External Passive Mode again after upgrading. Obsolete external control switches are removed automatically. [PR #766](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/766)
- This diagnostic beta does not modify the entity registry. It adds read-only information needed to investigate duplicate and unavailable entities after upgrading to v4.

### Added

- Added Heating active (one per heating channel) and Hot water active binary sensors with the running device class, so circuit state shows as an on/off timeline in history. They share their logic with the existing Heating and Hot water text sensors, which are retained for compatibility - issue [#822](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/822).
- Downloaded diagnostics now include entity naming inputs and device names to help investigate entity ID regeneration - [PR #817](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/817).
- Added per-channel dimmable-light output-mode and power-on brightness controls where supported, and exposed target, manual and scheduled brightness attributes on all lights with API support - issue [#790](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/790).
- Added translated smart-plug LED indicator controls on compatible hubs and APIs, plus next scheduled start and end dates on plug switches where available - issue [#795](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/795).
- Added a translated output-type selector for compatible heating actuators, supporting Relay and Pilot wire where the hub and API provide control - issue [#797](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/797).
- Added optional **Wiser climate controls** under **UI options** on Home Assistant 2026.7 and later. Native Thermostat cards and More Info show Wiser room demand, Passive Mode colours, and boost countdowns.
- Added **Bottom** and responsive **Inline** control layouts to the native Thermostat card editor for Wiser rooms.
- OpenTherm hot water reports localized heating activity and the next scheduled temperature in Home Assistant’s display units.
- Enabling OpenTherm hot water control saves editable 15-, 30- and 45-minute presets when no timed presets are configured. Existing enabled setups without timed presets receive the defaults automatically.
- The OpenTherm preset selector shows the remaining time during an active timed boost.
- Stored hot water switches report when a boost is active and when it ends.
- Administrators can export Wiser panel settings to one JSON file and selectively restore individual panels, tab order, and titles. Import and export are available from the desktop panel menu.
- Added a **Notifications** tab for native Wiser power, device, and automation notifications. With compatible hub and API support, administrators can manage notification settings and view, enable, disable, or delete Wiser automations.
- Optional Equipment sensors now include standalone equipment reported by the hub, such as EV chargers, and expose additional control, schedule, and rated power data where available.
- Added External Room Control for compatible Home Assistant heating climates, with one Wiser room per climate across all hubs. [PR #766](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/766)
- Added optional temperature sensor feedback for rooms with a Wiser TRV and no native Wiser temperature sensor. A fresh reading below the scheduled target can trigger a configurable fixed or proportional timed boost in Auto. [#619](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/619)
- Added per-room Modulating and Temperature limiter strategies, plus per-period Passive Mode settings and paired schedule limits. [PR #766](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/766)

### Fixed

- Advance Schedule applies the next period's Passive Mode enablement, strategy and paired limits across refreshes, until the next schedule transition or Cancel Overrides.
- Normalize legacy smart-plug, light and heating-actuator select service values before Home Assistant validates the translated options, retaining existing automation calls.
- Allow existing OpenTherm preset lists expanded by automatic timed defaults through options-form validation while retaining the normal ten-preset limit.
- Preserve remembered OpenTherm connection and hot-water capabilities when the optional boiler endpoint returns no data; clear them only when the hub explicitly reports OpenTherm disabled.
- On OpenTherm hubs, the Heating text sensor and Heating active binary sensor now follow the boiler's central-heating-active status instead of relay/demand output. Missing status stays unknown, and disconnected OpenTherm circuits become unavailable. Relay hubs retain their channel output logic - issue [#822](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/822).
- Circuit text and binary sensors handle missing heating channels and hot water without reading stale states or raising missing-object errors - issue [#822](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/822).
- Added disabled-by-default diagnostic Signal strength (dBm) and Link quality sensors for every Zigbee device, sourced from the hub's controller reception RSSI and LQI, Wi-Fi signal strength sensor (dBm) for the HeatHub, supporting long-term statistics alongside the existing text Signal sensor - issue [#820](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/820).
- Failed hub refreshes now mark entities unavailable and propagate cancellation correctly.
- Room climate entities preserve unknown heating readings instead of reporting idle or an off control output when the API cannot determine OpenTherm heating activity.
- Restored compatibility with Home Assistant 2025.5 for custom selector schemas and hub device naming while preserving newer Home Assistant APIs.
- Entity ID regeneration now uses the updated hub name after renaming a Wiser hub - [PR #817](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/817).
- Fixed Passive Mode Temperature limiter control overwriting temperature changes made on the Wiser hub or app. These changes now update the lower-limit override until the next scheduled period.
- Preserved channel labels in translated light configuration controls so multi-gang devices remain distinguishable - issue [#790](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/790).
- Preserved Temperature limiter hysteresis across reloads and restarts, and removed cooling-mode restrictions on target updates and restoration for assigned heating-capable TRVs.
- The OpenTherm preset editor blocks saving temperatures outside the boiler's reported minimum and maximum while keeping numeric input.
- If the hub is unreachable when an OpenTherm boost expires, the integration retries the return to Manual after the hub recovers. A delayed boiler rejection also triggers one more attempt without restoring the expired preset.
- Stored hot water boost actions refresh the selected hub and reject a hub that is no longer loaded.

### Changed

- Passive Mode demand now shows **Modulation** or **Limiter**. OpenTherm and relay-controlled rooms continue to show a demand percentage.
- The Thermostat card editor preview uses dashboard card sizing so the controls wrap as they do on the dashboard.
- Updated hot water More Info controls and added a heating glow when hot water is active.
- Schedule copies carry Passive Mode metadata, and panel and service calls share limiter assignment validation. Advance Schedule applies both limiter thresholds from the next slot, and scheduled mode changes preserve manual boosts. [PR #766](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/766)
- Local builds produce an unpacked integration alongside the ZIP. A build replaces an existing unpacked directory only when it matches the previous ZIP. [PR #766](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/766)
- Updated the `aioWiserHeatAPI` dependency from v1.7.8 to v1.7.9.
- Light mode, power-on behaviour, LED indicator and output-mode selectors show translated option descriptions instead of raw API values - issue [#790](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/790).
- Smart-plug Mode options now use translated descriptions while preserving their API command values - issue [#795](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/795).
- Expanded downloaded Wiser diagnostics with entity-registry metadata, including entity IDs, unique IDs, associated device records and creation times - issue [#792](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/792).


## v4.0.2

### Upgrade notes

- The room climate `preset_modes` list now uses translation keys such as `boost_1h` and `advance_schedule`. Update templates and custom cards that compare entries in this list to the old English labels. Existing preset service calls using the old labels still work.

### Added

- Added battery sensors for Wiser wireless button panels when the hub reports usable battery information, including combined dimmer/button-panel devices - issue [#691](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/691), PR [#743](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/743).
- Added missing entity names across supported languages.

### Changed

- Updated the `aioWiserHeatAPI` dependency from v1.7.3 to v1.7.7, using its native room heat-demand and button-panel battery support. Dev builds prefer a published API prerelease and fall back to the released API pin; local builds can explicitly use a manually installed API, while final integration releases always use the released pin - PR [#754](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/754).

### Fixed

- Fixed room climate and target-temperature entities displaying Wiser's internal `-20 °C` off sentinel when Away Mode is configured to turn heating off - issue [#783](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/783).
- Fixed logical room devices being inconsistently identified as `Controller` and retaining the HeatHub firmware version after upgrading. Room entities now report consistent `Room` metadata, and existing device-registry records are repaired during setup - issue [#782](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/782).
- Fixed shared Wiser services and Lovelace resources remaining registered after the final hub was removed, and ensured multi-hub service handlers are rebound to a loaded hub after another hub unloads.
- Removed use of the deprecated config-flow connection-class constant ahead of its removal in Home Assistant 2027.5; the integration's local-polling classification remains declared in its manifest - issue [#772](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/772).
- Updated climate and water-heater temperature properties for Home Assistant 2026.11 while retaining compatibility with older supported Home Assistant releases - issue [#770](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/770).
- Fixed numeric discovery suffixes causing an already-configured Wiser hub to be offered as a new integration - Issue [#692](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/692).
- Fixed preset-mode icons not appearing for Wiser room climate entities in Home Assistant thermostat cards - issue [#767](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/767).
- Fixed rooms without heating capability incorrectly creating climate entities - issue [#762](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/762).
- Fixed the integration failing to load when Home Assistant temporarily has mixed `aiofiles` package files during dependency installation, and removed the schedule export service's reliance on the API importing `aiofiles.os` - issue [#763](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/763).
- Fixed **Advance Schedule** failing when the next heating period is off - issue [#657](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/657).
- Fixed 3.x upgrades hashing room entity unique IDs before they could be matched to their stable room IDs. Existing room temperature, target-temperature, heating-demand, window-detection, **Include in Summer Comfort** and passive-mode entities are now retained, and affected 4.0.x registries are repaired on setup. Inactive `NothingAssigned` rooms left behind by retired devices are now excluded consistently so they cannot recreate duplicate room entities after migration - issue [#759](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/759).
- Fixed battery sensors raising an error during hub refresh when a battery-powered device temporarily disappears.
- Fixed the Zigbee network failing to load when multi-function or multi-gang devices expose several logical endpoints with the same physical Zigbee node ID - PR [#750](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/750).

## v4.0.1

### Fixed

- Fixed device switches, such as **Identify**, breaking the hub refresh when the hub briefly stops reporting their device. The switch now shows as unavailable until the device returns - PR [#752](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/752).

## v4.0.0

### Breaking changes

- The device registry is restructured. The separate virtual controller device is merged into the physical hub device, and Wiser room devices move to stable identifiers. In both cases the old device is removed and its entities are reassigned to the surviving device. Entity IDs and history are preserved, but anything that targets a Wiser *device* rather than an entity - device-based automations and scripts, or dashboard cards pointing at a device - needs repointing - PR [#693](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/693), issue [#733](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/733), PR [#734](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/734).
- Entity unique IDs migrate to deterministic UUIDv5. The migration runs automatically on upgrade and renames registry entries in place, including light capability entities, so entity IDs, history, and customisations are preserved. Every target is checked before any change is applied, so it cannot partially apply, but it aborts if it finds a unique ID collision - take a backup before upgrading - PR [#693](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/693), PR [#723](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/723).
- Downgrading is not supported. Because unique IDs and device identifiers change, returning to a 3.x release means restoring the backup taken before upgrading, not just reinstalling the older version.
- The detailed **Equipment** diagnostic sensor is now optional and off by default for compatible Gen 2 devices, including existing installations. Normal power, energy, current and voltage entities remain enabled. To restore the additional entity and its telemetry attributes, enable **Equipment sensors** in the integration options; the option appears only when the hub reports compatible equipment - issue [#758](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/758), PR [#726](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/726).
- Room climate entities only report the `demand_type` attribute when OpenTherm is enabled. On systems without OpenTherm it is no longer present, so update any templates or automations that use it. `percentage_demand` is still reported on all systems - PR [#724](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/724).
- The Heating, Heating channel and Hot Water circuit state sensors now report the standard Home Assistant states `on` and `off` instead of `On` and `Off`, and show as unknown when the hub reports neither. The displayed state is unchanged, but templates and automations that compare against `On` or `Off` must use the lowercase values - issue [#711](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/711), PR [#721](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/721).

### Added

- Added Schneider Mureva EV Link charger entities - issue [#689](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/689), PR [#749](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/749).
- Added smoke alarm operating states and a report count sensor - PR [#744](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/744).
- Added scheduled setpoint sensors, showing the current schedule temperature for Wiser rooms without climate control. Rooms are chosen under **Additional sensors** in the automation options - issue [#738](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/738), PR [#746](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/746).
- Added optional Wiser-only OpenTherm domestic-hot-water control with a Home Assistant water-heater entity, configurable temperature and presets, an optional external current-temperature sensor, icon mode controls, and an integration-owned weekly schedule managed from the Wiser Schedules panel. Non-timed presets can be used in schedule periods; temporary boost presets remain manual actions - PR [#745](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/745).
- Added configurable OpenTherm monitoring and controls, including relative modulation, a Delta-T sensor, daily flame runtime statistics counted from local midnight, boiler capacity and estimated boiler output sensors, expanded telemetry, and categorized diagnostics. OpenTherm options and entities only appear on systems with an OpenTherm boiler - PR [#697](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/697), PR [#701](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/701), PR [#715](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/715), issue [#735](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/735), PR [#729](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/729).
- Added an `is_calling_for_heat` attribute to room climate entities on OpenTherm systems - PR [#724](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/724).
- Added PowerTag Control equipment sensors - PR [#726](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/726).
- Added a single **Wiser** sidebar panel with a custom sidebar icon and tabs for Schedules, Zigbee, Controls and Hub. It is shown by default and can be hidden with **Show Wiser in sidebar** in the integration's UI options - PR [#708](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/708), PR [#719](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/719).
- Added the **Wiser Controls card**, a dashboard card for heating, stored and OpenTherm hot water, shutters, lights, dimmers and smart plugs, with room controls, schedule information and bulk actions. It is also available as the Controls tab of the Wiser panel - PR [#719](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/719).
- Added the **Wiser Hub panel**, a Wiser panel tab giving an overview, live controls, diagnostics and recent history charts for each hub - PR [#719](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/719).
- Added an integration-managed frontend registry (`cards.json`), so the Schedule, Zigbee and Controls cards and the Wiser panel tabs install and update independently through Home Assistant update entities, with offline caching and a shared panel-settings API - PR [#709](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/709), PR [#719](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/719).
- Added a Hot Water on/off switch entity, attached to the hub device - issue [#626](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/626), PR [#682](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/682), PR [#704](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/704).
- Added a UFH controller measured-temperature sensor - issue [#628](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/628).
- Added optimistic light state for instant UI feedback on toggles, kept stable across rapid repeated toggles - PR [#684](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/684).
- Added British English translations and corrected the German, French, and English integration translations - PR [#708](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/708).
- Added Danish, Spanish, Finnish, Hungarian, Norwegian, Dutch, Portuguese, and Swedish translations - PR [#747](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/747).

### Changed

- Entity naming now follows Home Assistant conventions, using `has_entity_name` so Home Assistant composes each displayed name from the device name plus the entity name. Existing entity IDs are not renamed. A new **Legacy naming** option controls whether Wiser room names are included in device names; it is switched on automatically for existing installations, so your device names stay as they are unless you turn it off. New installations on Home Assistant 2026.8 and later default it to off. Light and dual-relay channels are named from the physical device, and single-channel lights do not repeat a channel name - PR [#693](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/693), PR [#700](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/700), issue [#666](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/666).
- Wiser devices are now placed in Home Assistant areas matching their Wiser room, creating the area if it does not exist. This applies only to devices that have no area yet, so any area you assigned manually is left untouched - PR [#693](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/693), PR [#700](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/700).
- Card and panel bundles are no longer stored in the source repository. Release packages include them, and each card or panel updates from its own repository through a Home Assistant update entity - PR [#716](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/716).
- Card versions are now detected from the installed card bundles instead of being pinned in the integration, so card updates no longer need an integration release - PR [#708](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/708).
- OpenTherm hot-water temperature changes made in Auto mode now act as temporary overrides and are replaced by the next scheduled period - PR [#745](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/745).

### Fixed

- Fixed Wiser room renames and removals creating duplicate or orphaned devices and entities. Physical devices and logical rooms now use stable identifiers, existing registry records are migrated while retaining entity IDs and history, integration-managed area assignments follow room renames, user-selected areas remain unchanged, and deleted rooms are removed after confirmation - issue [#732](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/732).
- Fixed passive mode for underfloor heating rooms - issue [#641](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/641), PR [#742](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/742).
- Improved light and smart plug responsiveness: commands are no longer blocked by a hub refresh, stale confirmations are retried, obsolete ones are cancelled, and smart plug state updates immediately after a command - issue [#666](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/666), PR [#725](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/725).
- Fixed Hub V1 installations creating unsupported Hub V2 system sensors - PR [#731](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/731).
- Fixed system binary sensors not updating - issue [#736](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/736), PR [#737](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/737).
- Reintroduced the previous Power and Energy entities, corrected equipment data naming on v2 hubs, and added an active state for the window/door sensor - issue [#677](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/677), PR [#690](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/690).
- Fixed multi-gang dimmer lights breaking select, binary_sensor, switch, and sensor entities - issue [#681](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/681), PR [#683](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/683).
- Preserved light entities across the multi-gang unique_id migration - issue [#681](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/681), PR [#683](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/683).
- Fixed the device signal sensor to emit once per physical device instead of once per light channel on multi-gang dimmers - issue [#681](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/681), PR [#683](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/683).
- Fixed the room **Window Detection Active** binary sensor being presented as a physical window sensor. It carried a `window` device class, so Home Assistant displayed it as Open/Closed as though it reported a real window, when it actually reports whether the room's window-detection feature is switched on. It now shows a plain on/off state. The underlying state values are unchanged, so automations that test for `on`/`off` keep working - only the displayed wording and icon change - PR [#703](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/703).
- Fixed away mode and frost protection reporting distinct target temperatures, and the frost protection target now honours the configured value - PR [#693](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/693).
- Fixed room stat and iTRV battery values not always being reported correctly - issue [#662](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/662), PR [#680](https://github.com/asantaga/wiserHomeAssistantPlatform/pull/680).

## v3.4.20

- Added equipment data to smart plugs, heating actuators, and PowerTag E devices.
- Added LED-indicator support for on/off and dimmable lights.
- Added seasonal-comfort controls, including the target lift for shutters.
- Added an option to hide the hot-water schedule in the Wiser Schedule Card.
- Fixed the controller signal sensor to use the HeatHub name - issue [#639](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/639).
- Fixed schedule deletion and schedule-name inputs on current Home Assistant releases - issue [#461](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/461).

## v3.4.19

- Fixed: Breaking change in HA 2026.2 causes integration not to load - issue [#643](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/643)
- Fixed: V2 hubs with firmware lower than 4.42.23 cannot connect on https

## v3.4.18

- Fixed no long term stats for temp/humidity sensors issue [#598](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/598)
- Fixed deprecated ZeroconfServiceInfo - issue [#612](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/612)
- Fixed error 500 when selecting integration config - issue [#613](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/613)
- Fixed unable to create new schedule card - issue [#616](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/616)
- Fixed schedule card badges are misaligned - issue [#615](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/615)
- Changed: Communication to v2 hub now uses https over internal network
- Bumped schedule card to v1.5.0
- Bumped api to v1.7.0

## v3.4.17

- Fixed hot water climate does not respect away mode - issue [#579](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/579)
- Fixed deprecation error sets option flow config_entry explicitly - issue [#595](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/595)
- Fixed schedule card unable to edit - issue [#607](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/607)

## v3.4.16

- Fix incorrect identifer on hub device
- Fix deprecation warning for access to lovelace resource parameters
- Fix error on unloading services for hubs without hot water control
- Fix deprecation warning for ZeroconfServiceInfo
- Bump api to v1.6.6 to support SSL for future firmware

## v3.4.15

- Added experimental hw climate mode to operate differently. See wiki for details
- Changed min/max hw climate temp range from 40-80C to 10-80C - issue [#545](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/545)
- Fixed issue whereby hw climate errors if temp sensor not available after HA start - issue [#541](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/541)
- Fixed issue whereby hw climate config requires some entry in the temp sensor select option, even if not enabled - issue [#544](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/544)
- Fixed issue whereby hw min does not change when setting both via service call if temps are 1C or less different - issue [#547](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/547)

## v3.4.14

- Fixed issue causing integration not to load in some circumstances due to failed config entry migration - issue #539
- Added binary sensor active state sensor

## v3.4.13

- Added support for PowerTag C - issue #528
- BREAKING CHANGE - refactored HW climate automation - issues #481, #490. See wiki for updated instructions
- Added illuminance, humidity and temp sensors to devices with threshold sensors - issue #531
- Added support for 2 gang light switch - issue #529
- Added interacts with room climate switch to supported devices
- Fixed support for Binary sensors with threshold sensors - issue #530
- Fixed incompatibility with Python3.13 and HA2024.12 - issue #535
- Fixed events not correctly firing for climate changes - issue #526
- Fixed error when saving schedule with an off slot - issue #536
- Changed all hot water related sensors to now belong to a hot water device
- Bumped aiowiserheatapi to v1.6.3

## v3.4.12

- Fixed issue assigning schedules with non ascii characters in name - issue #509
- Fixed error when using HotWater climate automation - issue #517
- Fixed wiser http path not registering - issue #521
- Fixed issue causing integration to fail loading with BoilerInterface - issue #523
- Added support for ButtonPanel (Wiser Odace) - issue #524
- Bump api to v1.5.19 to resolve issues #509, #523, #524

## v3.4.11

- Bump api to v1.5.18 to reduce Payload not completed errors
- Fix typo in dimable light color mode - issue #518

## v3.4.10

- Fixed error loading sensors - issue #513

## v3.4.9 (Pulled)

- Fixed smoke alarm naming issue - issue #496
- Set humidity to Unavailable if no value - issue #503
- Add support for BoilerInterface - issue #499
- Add support for WindowDoorSensor for v2 hub
- Add support for CFMT device for v2 hub - issue #507

## v3.4.8

- Fix deprecation warning no waiting on setups - [#485](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/485)
- Fix color mode issue - [#479](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/479)
- Added smoke alarm sensors - [#457](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/457)
- Fixed missing save layout button in zigbee card - [#488](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/488)

## v3.4.7

- Bump api to v1.5.14 to improve handling of hub connection errors
- Fix - improve handling of hub update failures - [#434](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/434)
- Fix - set entity values to unknown if not provided in the hub update - [#471](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/471)
- Fix - removed use of async_add_job - [#463](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/463)
- Fix - add color modes to lights - [#458](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/458)
- Fix - use default boost temp with presets - [#467](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/467)
- Add ability to unassign a schedule via the assign schedule service - [#470](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/470)

## v3.4.6

- Bump api to v1.5.13 to improve retry handling to include hub conneciton error
- Prevent entities going unavailable if hub update failed
- Fix issue with floor temp offset slider not loading
- Fix hass.components.websocket_api deprecation warning in HA 2024.3 (issue [#455](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/455))
- Fix unique ids not unique error when changing configuration options
- Add new automation to control hot water with a climate entity and an external temperature sensor on your water tank by @markchalloner. See wiki for more info.

## v3.4.5

- Bump api to v1.5.12 to improve performance of improved retry handling
- Fixed issue caused by v3.4.4 that heating actuators and power tags error on load (issue [#449](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/449), [#450](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/450))
- Fixed error setting up integration in config flow caused by session parameter being passed when no longer required (issue [#446](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/446))
- Fixed issue on 3 channel hubs with Heating sensor names
- Fixed issue with signal sensor showing unknown on startup until first refresh
- Changed preset icon to HA standard

## v3.4.4

- Bump api to v1.5.11
- Improved api retry handling for inconsitant errors coming from the hub causing errors in the log and entities to go unavailable (issues [#434](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/434), #436, #439)
- Fixed Validation of translation placeholders error for German language (issue [#434](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/434)
- Fixed diagnostic download failure (issue [#444](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/444))
- Fixed error with wall plugs not providing power data (issue [#446](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/446))
- Set state of target temp sensors to Unavailable when the climate HVAC mode is off (issue [#447](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/447), #378)
- Added ability to set a different IP port for hub - PR#430 - thanks @simick
- Enabled statistics on batteries - PR#445 - thanks @msalway
- Added number_of_trvs, number_of_trvs_locked and is_roomstat_locked attributes to climate entities (issue [#374](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/374))

## v3.4.3

- Fixed Warning error in logs caused by new HA2024.2 requirement to explicity support Turn On/Off for climate entities (issue [#435](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/435))
- Bump api to v1.5.7 to fix issue setting lower target temp when in passive mode

## v3.4.2

- Reverted to using aiohttp for communication and resolved issues caused by HA2023.12
- Bumped api to v1.5.5
- Fixed issue where hub communication would error due to command characters in payload (issue [#418](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/418))
- Updated schedule card to allow hiding of hot water schedule (issue [#415](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/415))
- Included version in card resources to improve updating of new versions
- Added more v2 hub features and attributes
- Improved error handling/logging when hub offline and command is issued

## v3.4.1

- Corrected error deleting schedule
- Handle space at end of secret key and prevent error (issue [#409](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/409))
- Updated schedule card to v1.3.2 - fixed some UI bugs, added ability to hide info and assignments via config (issue [#404](https://github.com/asantaga/wiserHomeAssistantPlatform/issues/404))

## v3.4.0beta

- Fixed issue in HA 2023.12 with errors reading hub
- Add PowerTagE support (v2 hub)
- Add tilt functions for shutters (v2 hub)
- Fixed issue whereby non ASCII chars are removed in device/room names - issues #396

## v3.3.11

- Add check for overrides to prevent turning off away modewhen selecting cancel overrides when none exist (Wiser hub bug)
- Correct sensor device class and native values to fix history not displaying issue in HA 2023.11

## v3.3.10

- bump api to v1.3.8 to fix passive mode error if room trv/roomstat goes offline
- make battery sensor unavailable if no battery info provided by hub (previously showed 0%)
- add uptime and last reset reason to Hub signal sensor
- make LTS sensors normal sensors instead of diagnostic sensors so they show in Area card - issue #381
- save schedule service will now create directory for file if it doesn't exist
- correct relative modulation level magnitude

## v3.3.9

- bump api to v1.3.5 to fix warning regarding async not awaited on extra config

## v3.3.8

- Fix extra key issue preventing loading on HA 2023.8.0 and above

## v3.3.7

- Fix issue with zigbee card unable to save layout in stack card
- Updated libraries for schedule card to fix security vulnerabilities
- Fix colours missing on on/off schedule in schedule card
- Minor UI improvements in schedule card

## v3.3.6

- Improved Zigbee network card

## v3.3.5

- Fix for eroneous current temp if lost signal with TRV - issue #369
- Reduced log error level for failed update form hub to warning
