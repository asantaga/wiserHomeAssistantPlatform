"""Read generated Smart plans separately from editable weekly schedules."""

from copy import deepcopy
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def overview_schedule_id(device):
    """Return the equipment link, tolerating older API attribute spellings."""
    equipment = getattr(device, "equipment", None)
    for attribute in ("overview_schedule_id", "overviewschedule_id", "overviewScheduleId"):
        value = getattr(equipment, attribute, None)
        if value is not None:
            return value
    return None


def smart_overviews(wiserhub):
    """Return detached raw entries, including dictionary/list hub formats.

    Use the raw data so this also works with released APIs that do not yet
    recognise the hub's lowercase-h Rolling24hView spelling.
    """
    raw = getattr(wiserhub, "raw_hub_data", {})
    schedules = raw.get("Schedule", {}) if isinstance(raw, dict) else {}
    smart = schedules.get("Smart", {}) if isinstance(schedules, dict) else {}
    groups = smart if isinstance(smart, list) else [smart]
    entries = {}
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("Overview"), list):
            continue
        for overview in group["Overview"]:
            if isinstance(overview, dict) and overview.get("id") is not None:
                entries[str(overview["id"])] = deepcopy(overview)
    return list(entries.values())


def overview_schedule_attributes(wiserhub, device):
    """Expose a device's generated plan without changing the hub payload."""
    schedule_id = overview_schedule_id(device)
    overview = next(
        (entry for entry in smart_overviews(wiserhub)
         if str(entry["id"]) == str(schedule_id)),
        None,
    ) if schedule_id is not None else None
    return {"overview_schedule_id": schedule_id, "overview_schedule": overview}


def smart_schedule_panel_data(wiserhub, resolve_entity=None, *, time_zone="UTC", now=None):
    """Build read-only plans and their linked equipment for the schedules UI."""
    equipments = getattr(getattr(wiserhub, "devices", None), "equipments", None)
    hub_zone = getattr(getattr(wiserhub, "system", None), "timezone_identifier", None)
    for candidate in (hub_zone, time_zone, "UTC"):
        try:
            zone = ZoneInfo(candidate) if isinstance(candidate, str) else None
        except (ZoneInfoNotFoundError, ValueError):
            zone = None
        if zone is not None:
            break
    now = now or datetime.now(timezone.utc)
    plans = []
    for overview in smart_overviews(wiserhub):
        view = next(
            (overview[key] for key in ("Rolling24hView", "Rolling24HView")
             if isinstance(overview.get(key), dict)),
            {},
        )
        devices = []
        seen = set()
        for equipment in getattr(equipments, "all", []):
            if str(getattr(equipment, "device_type", "")).casefold() not in {"smartplug", "evse"}:
                continue
            if str(getattr(equipment, "overview_schedule_id", None)) != str(overview["id"]):
                continue
            # Equipment IDs remain distinct when a cloud EVSE has no physical
            # Device record or shares an application instance ID with a plug.
            equipment_id = equipment.id
            if equipment_id in seen:
                continue
            seen.add(equipment_id)
            devices.append({
                "equipment_id": equipment_id,
                "name": getattr(equipment, "equipment_name", None) or str(equipment_id),
                "type": equipment.device_type,
                "control_mode": getattr(equipment, "current_control_mode", None),
                "entity_id": resolve_entity(equipment) if resolve_entity else None,
            })
        commands = view.get("commands")
        expiration = view.get("expirationDate")
        try:
            end = datetime.fromisoformat(expiration)
            if end.tzinfo is None:
                end = end.replace(tzinfo=zone)
            expired = end <= now
        except (TypeError, ValueError):
            end = None
            expired = None
        plans.append({
            "id": overview["id"],
            "read_only": True,
            "current_state": view.get("currentState"),
            "expiration_date": expiration,
            "expires_at": end.isoformat() if end is not None else None,
            "expired": expired,
            "commands": [deepcopy(command) for command in commands if isinstance(command, dict)]
            if isinstance(commands, list) else [],
            "devices": devices,
            "overview": overview,
        })
    return {"available": bool(plans), "time_zone": str(zone), "schedules": plans}
