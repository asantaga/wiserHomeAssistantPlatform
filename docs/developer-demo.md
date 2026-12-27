# Wiser developer demo hub

The demo creates a separate **Wiser HeatHub (DEMO)** integration entry using synthetic
hub data. The regular Wiser API and integration communicate with a simulator
inside Home Assistant. Its server binds to an ephemeral loopback port with a
per-run secret. Adding a demo does not require a hub address, a separate app,
or a background process.

## Enable demo setup

1. Create an empty file named `.wiser-enable-demo` in the Home Assistant
   configuration directory (usually `/config`). This file is checked when the
   setup flow opens, so no Home Assistant restart is needed.
2. As an administrator, add the **Drayton Wiser Integration for Home Assistant**
   integration and select **Advanced developer setup**.
3. Choose a hardware profile and explicitly confirm **Enable the simulated
   hub**. Without the marker file the regular add-hub form opens directly.

Home Assistant retired the profile-level Advanced Mode switch in 2026.6.
The separate advanced setup step and confirmation provide the additional
opt-in on supported Home Assistant versions.

## Switch profiles or remove the demo

Open **Settings → Devices & services → Wiser HeatHub (DEMO) → Configure** to change the
hardware profile. This reloads the same entry and resets the simulated hub
state and schedules. Device identities common to the profiles stay stable.
All profiles include the Wiser rooms **Demo Lounge**, **Demo Kitchen**, and
**Demo Workshop**. Home Assistant assigns devices with a Wiser room to the
matching area unless the device already has an area assignment.
Demo entity IDs start with `wiser_heathub_demo_`.

**Remove demo hub** in the same menu, or **Delete** on the demo entry,
stops its listener and lets Home Assistant remove the entry's devices and
entities. Integration-owned demo files and unchanged demo-created areas used
only by the demo are removed as well. A native HA
**Disable** unloads the entry and stops the simulator but keeps the saved
entry and its registry records for re-enabling. Use **Remove demo hub** for
cleanup. Removing the marker hides setup for new demos.

## Coverage

The three profiles share sample rooms, a thermostat, radiator valve, plug,
cloud EV charger, dimmer, shutter, three-phase PowerTag, binary and environmental
sensors, and other device fixtures. They provide standard schedules, rolling
Smart plans, sample tariffs, a Zigbee topology and notification examples.

- **Relay heating and stored hot water** exercises classic heating and
  hot-water controls.
- **OpenTherm heating and hot water** provides writable boiler parameters and
  sample telemetry.
- **OpenTherm boiler fault** adds a fault and low pressure to the OpenTherm
  profile.

Use the demo to check entity setup, panels, commands and simulated state changes.
Tariff history builds up normally in Home Assistant. Pairing and radio behaviour,
firmware and HTTPS compatibility, and actual heat or energy delivery need
physical hardware. External Room Control targeting real entities and shared
card updates are excluded from demo setup.
