"""Diagnostics support for Wiser"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntry
from aioWiserHeatAPI.cli import anonymise_data

from .const import DOMAIN

_PRIVATE_HUB_FIELDS = {
    "access_token",
    "accesstoken",
    "automationname",
    "devicename",
    "email",
    "equipmentname",
    "friendlyname",
    "hubsecret",
    "location",
    "name",
    "password",
    "roomname",
    "schedulename",
    "secret",
    "token",
}


def _redact_hub_fields(data):
    """Redact user labels and credentials from the copied hub payload."""
    if isinstance(data, dict):
        return {
            key: (
                "**REDACTED**"
                if key.casefold() in _PRIVATE_HUB_FIELDS
                else _redact_hub_fields(value)
            )
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [_redact_hub_fields(value) for value in data]
    return data


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    return _async_get_diagnostics(hass, entry)


@callback
def _async_get_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
    device: DeviceEntry | None = None,
) -> dict[str, Any]:
    data = hass.data[DOMAIN][entry.entry_id]["data"]
    entity_registry = er.async_get(hass)
    entity_entries = er.async_entries_for_config_entry(
        entity_registry, entry.entry_id
    )
    device_registry = dr.async_get(hass)
    device_entries = dr.async_entries_for_config_entry(
        device_registry, entry.entry_id
    )
    device_numbers = {
        device_id: index
        for index, device_id in enumerate(
            sorted(
                {device_entry.id for device_entry in device_entries}
                | {entity.device_id for entity in entity_entries if entity.device_id}
            ),
            start=1,
        )
    }

    return {
        "diagnostics_version": 4,
        "hub": _redact_hub_fields(anonymise_data(deepcopy(data.wiserhub.raw_hub_data))),
        # Keep entity/device relationships and naming flags without exposing labels.
        "entity_registry": [
            {
                "device": device_numbers.get(registry_entry.device_id),
                "domain": registry_entry.domain,
                "platform": registry_entry.platform,
                "has_custom_name": bool(getattr(registry_entry, "name", None)),
                "has_entity_name": getattr(registry_entry, "has_entity_name", None),
                "disabled_by": getattr(
                    registry_entry.disabled_by, "value", registry_entry.disabled_by
                ),
            }
            for registry_entry in sorted(
                entity_entries, key=lambda item: item.entity_id
            )
        ],
        "device_registry": [
            {
                "device": device_numbers[device_entry.id],
                "has_custom_name": bool(device_entry.name_by_user),
            }
            for device_entry in sorted(device_entries, key=lambda item: item.id)
        ],
    }
