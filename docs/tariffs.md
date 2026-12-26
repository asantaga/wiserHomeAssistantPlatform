# Tariff schedules

Tariff prices come from the Wiser hub. They are not editable schedules and cannot be created, assigned, copied, or saved through the schedule editor.

With a compatible Wiser Schedule Card build, the existing schedules card and schedules panel show a **Tariffs** navigation button when the selected hub reports tariff data. The read-only view contains **Today** and **Forecast** tabs, daily timelines, interval start/end times and prices, and a highlight for the current interval. It refreshes with the hub. No additional dashboard card configuration is required.

Times use Home Assistant's timezone. Offset-aware hub timestamps retain their offsets; timestamps without offsets are interpreted using the hub's IANA timezone, falling back to Home Assistant's timezone. Days crossing daylight-saving changes retain their actual duration. Repeated local times display their timezone offset. Invalid intervals are omitted; zero and negative prices are retained.

## Currency

By default, price units follow **Home Assistant → Settings → System → General → Currency**. To label a hub reporting a different currency, open that Wiser integration entry's **Configure → Tariffs** options and enter a three-letter currency override such as `GBP` or `EUR`. Clear the override to follow Home Assistant again. Each hub has its own override.

The override changes labels only. It does not convert prices or exchange currencies. Prices in the timeline use the original per-kWh values, including up to six decimal places. The existing ×100 sensors retain the hub's ×100 values; GBP, EUR and USD use pence/cents labels. Other currencies use an explicit `CODE/100 kWh` label without assuming their minor-unit scale.

## Sensors and read-only API

All tariff sensors are registered with stable IDs. Each metric stays disabled until the hub reports a valid price or valid intervals for it; empty API placeholder objects do not prove tariff support. Later hub updates automatically enable newly supported metrics without creating replacement entities. Once support is detected, it is remembered per hub across integration reloads and Home Assistant restarts. Missing data or connection failures make the sensor unavailable until readings return. Zero and negative prices remain valid. User-disabled sensors stay disabled, and existing IDs and history are preserved.

The four price sensors retain their original unique IDs. The Current day and Forecast sensors also retain their IDs, expose an interval count as their state, and provide the normalized intervals, currency and price unit in attributes. This avoids putting a potentially long schedule into a sensor state.

The authenticated WebSocket command `wiser/tariffs` accepts an optional `hub` name, resolved in the same way as other Wiser read commands. Its result includes `available`, `hub`, `currency`, `unit`, `time_zone`, `current_price`, `current_price_100_multiplier`, `daily_average`, `daily_average_100_multiplier`, `current_day` and `forecast`. Each interval contains `from`, `to` (ISO 8601 UTC timestamps), `price`, and an optional `id`. Missing summaries are `null`; missing interval collections are empty lists. `available` is false when the coordinator is unavailable or no valid tariff values are present. There are no tariff write commands.

Capability discovery is shared with the PCM/RMB sensors through one tracker per hub. It persists capability names such as `tariff.current_price` and `pcm.online_reporting` independently of entity unique IDs. One coordinator listener observes all registered detectors. Older entity-based support records migrate when their platform registers. PCM discovery requires a reported PCM version and the sensor's own flag, so earlier PCM support records are verified again. Sensor availability depends on current readings, and shutter capabilities follow installed devices.

The frontend lives in `andyblac/wiser-schedule-card` and must be built with tariff-view support. Older builds continue to work with this integration; newer cards hide the tariff button when connected to an integration without this endpoint.
