"""Shared heating-channel and hot-water circuit state logic.

Used by both the circuit text sensors and the circuit binary sensors so the
two always agree. Kept free of Home Assistant imports.
"""

from __future__ import annotations

from math import isfinite

from aioWiserHeatAPI.const import TEXT_OFF, TEXT_ON, TEXT_UNKNOWN


def heating_channel_context(data) -> dict:
    """Return current boiler data and scoped BoilerInterface demand readings."""
    system = getattr(data.wiserhub, "system", None)
    entry = getattr(data, "config_entry", None)
    # This persisted flag also identifies OpenTherm during a startup outage.
    detected = bool(
        entry and entry.data.get("opentherm_ever_connected", False)
    )
    opentherm = getattr(system, "opentherm", None)
    boiler_interface_demands = {}
    if getattr(opentherm, "is_relay_controlled", False):
        # Use the public raw snapshot: channel objects do not expose DeviceId,
        # and percentage_demand defaults to zero when the reading is missing.
        raw = getattr(data.wiserhub, "raw_hub_data", None)
        domain = raw.get("Domain", {}) if isinstance(raw, dict) else {}
        device_ids = {
            interface.get("DeviceId")
            for interface in domain.get("BoilerInterface", [])
            if interface.get("DeviceId")
        }
        boiler_interface_demands = {
            channel["id"]: channel.get("PercentageDemand")
            for channel in domain.get("HeatingChannel", [])
            if "id" in channel and channel.get("DeviceId") in device_ids
        }
    return {
        "opentherm": opentherm,
        "opentherm_detected": detected,
        "boiler_interface_demands": boiler_interface_demands,
    }


def _uses_opentherm(opentherm, detected) -> bool:
    if getattr(opentherm, "is_relay_controlled", False):
        return False
    # This identifies OpenTherm at hub level, not the control source of each
    # channel. If Wiser adds supported multi-channel OpenTherm or mixed
    # OpenTherm/relay configurations, replace this assumption with explicit
    # per-channel mapping for both availability and state, and add tests for
    # independent channel activity and connection loss. Do not assume CH1 is
    # OpenTherm or apply the same boiler CH flag to every channel in that setup.
    return bool(
        detected
        or (
            opentherm is not None
            and (
                getattr(opentherm, "enabled", False)
                or getattr(opentherm, "connection_status", None) == "Connected"
                or getattr(opentherm, "is_configured", False)
            )
        )
    )


def heating_channel_is_available(
    channel, opentherm=None, *, opentherm_detected=False,
    boiler_interface_demands=None,
) -> bool:
    """Require live boiler connectivity on a known OpenTherm installation."""
    if channel is None:
        return False
    if _uses_opentherm(opentherm, opentherm_detected):
        return bool(
            opentherm is not None
            and getattr(opentherm, "enabled", False)
            and getattr(opentherm, "connection_status", None) == "Connected"
        )
    return True


def heating_channel_output_state(
    channel, opentherm=None, *, opentherm_detected=False,
    boiler_interface_demands=None,
) -> str:
    """Return boiler CH activity for OpenTherm, or channel output for relays.

    Read SlaveStatus directly so missing values remain unknown with API 1.7.9
    as well as newer versions. Boiler activity needs no room-demand gate.
    """
    if not heating_channel_is_available(
        channel, opentherm, opentherm_detected=opentherm_detected
    ):
        return TEXT_UNKNOWN
    if _uses_opentherm(opentherm, opentherm_detected):
        operational_data = getattr(opentherm, "operational_data", None)
        status = getattr(operational_data, "slave_status", None)
        if isinstance(status, bool) or not isinstance(status, int):
            return TEXT_UNKNOWN
        return TEXT_ON if status & (1 << 1) else TEXT_OFF
    if channel.heating_relay_status != TEXT_UNKNOWN:
        return channel.heating_relay_status
    if (
        getattr(opentherm, "is_relay_controlled", False)
        and boiler_interface_demands is not None
        and channel.id in boiler_interface_demands
    ):
        # On relay BoilerInterfaces without relay feedback, the reported TPI
        # output can cycle while the physical relay stays closed (#846).
        # Channel demand matched the relay in the observed partial-demand test.
        demand = boiler_interface_demands[channel.id]
        if (
            isinstance(demand, bool)
            or not isinstance(demand, (int, float))
            or not isfinite(demand)
            or not 0 <= demand <= 100
        ):
            return TEXT_UNKNOWN
        return TEXT_ON if demand > 0 else TEXT_OFF
    return channel.demand_on_off_output


def hot_water_output_state(hotwater) -> str:
    """Return the raw on/off state of the hot water circuit."""
    if hotwater is None:
        return TEXT_UNKNOWN
    return hotwater.current_state


def output_state_is_on(raw_state: str | None) -> bool | None:
    """Map a raw API on/off state to a boolean, or None when not on or off."""
    if raw_state == TEXT_ON:
        return True
    if raw_state == TEXT_OFF:
        return False
    return None
