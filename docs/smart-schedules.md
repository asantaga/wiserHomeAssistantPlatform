# Smart schedules: first implementation and device testing

The schedules panel has a separate **Smart schedules** toolbar button in the
matching `wiser-schedule-card` branch. It displays the plan reported by the hub,
linked plugs/chargers, upcoming commands, validity and reported device mode.
The regular Schedules and Overview views keep their existing editable schedules.

Smart plans use the shared schedule tile component. Opening a tile reuses the
normal schedule slot renderer and time bar in read-only mode, with actual dates
and gaps for unreported periods instead of repeating a generated plan weekly.
The tile list groups plans into Smart plugs and EV chargers, using the normal
schedule ID summary. Mixed or unlinked plans appear under
Other rather than being duplicated across device types.

## What the view means

- **Automatic control** (`selfManagement`): Wiser may manage the load. This does
  not guarantee that the plug is on or the car is charging.
- **Consumption forced off** (`consumptionForceOff`): the planned action prevents
  consumption.
- **Last reported plan state** is the plan's state, not measured power or the
  current physical output. Expired plans remain visible with a warning.

The view does not edit generated plan times or select a charging/optimisation
mode. Configure those modes in Wiser Home until a supported hub write contract
is available. The diagnostic on issue #834 reports these two control states but
does not establish a write API for modes such as Reduce My Bill or Green.

## Local branches and installation

The integration and schedule-card changes are developed against their dev
branches. Install both together to test the Smart schedules panel.

1. Deploy this integration branch to a test Home Assistant instance using your
   normal local development process.
2. Build the matching `wiser-schedule-card` branch with `npm run build:dev`. Use its
   `dist/wiser-schedule-card.js` as the test installation's bundled schedule card
   at `custom_components/wiser/frontend/wiser-schedule-card.js`. This is a local
   deployment step; do not commit the generated bundle to the integration repo.
   Reload/restart and refresh the browser. Confirm the resource loaded by the
   browser is this development build; a newer cached card may take precedence.
3. Use the `aioWiserHeatAPI` version pinned in the
   [integration manifest](../custom_components/wiser/manifest.json). Home
   Assistant installs that dependency when it sets up the integration.

## Checklist for the original author

### Physical-device checks

1. Open Schedules → Smart schedules. Verify each plan's linked device name and
   overview ID against the Wiser Home app and diagnostic. IDs can overlap with
   ordinary weekly schedules and application-instance IDs.
2. Compare the reported current state, expiration and command times against
   Wiser Home. Confirm the timezone matches the hub, including across midnight.
3. Verify both ordinary physical plugs and an equipment-only/cloud EVSE, if
   available. Confirm each plan links to the correct equipment.
4. Use the existing Home Assistant switch controls and verify normal behaviour.
   For EVSE, On allows self-management rather than promising immediate charging.
   Confirm subsequent hub refreshes update the plan independently.
5. Verify plans update after changes in Wiser Home. A plan that expires without
   a replacement should show an expired warning, not imply a valid current plan.
6. Check no-plan hubs, missing/null views, unknown state values, hub switching,
   a disconnected hub and Retry. Normal schedules must continue to work.
7. Check mobile layout and non-admin/display-only use. The Smart view must not
   offer Add, Save, Delete, Copy or Assign for generated plans.

Capture a redacted before/after diagnostic and any discrepancy with Wiser Home.
In particular, establish the meaning of any additional command state before
adding a friendly label or a write control for it.

## API contract

`wiser/schedules/smart` accepts an optional `hub` and returns `available`,
`time_zone` and `schedules`. Each plan includes `id`, `read_only`, `current_state`,
`expiration_date` (raw), `expires_at` (with timezone), `expired`, `commands`,
`devices` and the detached original `overview`. Dictionary and list Smart
payloads and both rolling-view spellings are accepted. Equipment identity is
used to find the linked plug or charger before looking up its Home Assistant
switch. Both read endpoints use the hub time zone for offset-free expiry times,
falling back to the Home Assistant time zone when the hub zone is unavailable.

`wiser/schedule/id` accepts `schedule_type: Smart` for explicit reads and returns
the same plan shape. Smart is deliberately absent from the regular editable
schedule list/type selector. All six regular schedule mutation endpoints reject
Smart requests with a structured error. Hub reads keep the existing read-permission
check; device actions continue through Home Assistant's existing entity controls.
