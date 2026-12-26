"""Tests for Wiser diagnostics."""

from __future__ import annotations

from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


COMPONENT_PATH = Path(__file__).parents[1] / "custom_components/wiser"


def _module(name: str, **attributes: object) -> ModuleType:
    module = ModuleType(name)
    module.__dict__.update(attributes)
    return module


def _load_diagnostics(entity_entries, device_entries=()):
    def anonymise(data):
        data["Network"]["SSID"] = "ANON_SSID"
        return data

    entity_registry = _module(
        "homeassistant.helpers.entity_registry",
        async_get=Mock(return_value="entity-registry"),
        async_entries_for_config_entry=Mock(return_value=entity_entries),
    )
    device_registry = _module(
        "homeassistant.helpers.device_registry",
        DeviceEntry=object,
        async_get=Mock(return_value="device-registry"),
        async_entries_for_config_entry=Mock(return_value=device_entries),
    )
    helpers = _module(
        "homeassistant.helpers",
        entity_registry=entity_registry,
        device_registry=device_registry,
    )
    package = _module("wiser_diagnostics_test")
    package.__path__ = []
    modules = {
        "homeassistant": _module("homeassistant"),
        "homeassistant.config_entries": _module(
            "homeassistant.config_entries", ConfigEntry=object
        ),
        "homeassistant.core": _module(
            "homeassistant.core",
            HomeAssistant=object,
            callback=lambda function: function,
        ),
        "homeassistant.helpers": helpers,
        "homeassistant.helpers.device_registry": device_registry,
        "homeassistant.helpers.entity_registry": entity_registry,
        "aioWiserHeatAPI": _module("aioWiserHeatAPI"),
        "aioWiserHeatAPI.cli": _module(
            "aioWiserHeatAPI.cli",
            anonymise_data=anonymise,
        ),
        "wiser_diagnostics_test": package,
        "wiser_diagnostics_test.const": _module(
            "wiser_diagnostics_test.const", DOMAIN="wiser"
        ),
    }
    with patch.dict(sys.modules, modules):
        spec = importlib.util.spec_from_file_location(
            "wiser_diagnostics_test.diagnostics",
            COMPONENT_PATH / "diagnostics.py",
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    return module, entity_registry


class DiagnosticsTest(unittest.TestCase):
    """Validate entity-registry diagnostics."""

    def test_includes_only_config_entry_registry_metadata(self) -> None:
        created_at = datetime(2026, 11, 3, tzinfo=timezone.utc)
        registry_entry = SimpleNamespace(
            entity_id="sensor.wiser_itrv_kitchen_battery_4",
            unique_id="stable-battery-id",
            device_id="device-row-four",
            domain="sensor",
            platform="wiser",
            original_name="Battery",
            name="Custom battery",
            has_entity_name=True,
            object_id_base="battery",
            suggested_object_id=None,
            disabled_by=None,
            created_at=created_at,
        )
        device_entry = SimpleNamespace(
            id="device-row-four",
            name="Wiser iTRV",
            name_by_user="Kitchen radiator",
        )
        diagnostics, entity_registry = _load_diagnostics(
            [registry_entry], [device_entry]
        )
        hub_data = {
            "Room": [{"Name": "Kitchen", "id": 12}],
            "Network": {"SSID": "Home"},
            "SECRET": "hub-secret",
        }
        hass = SimpleNamespace(
            data={
                "wiser": {
                    "entry-id": {
                        "data": SimpleNamespace(
                            wiserhub=SimpleNamespace(
                                raw_hub_data=hub_data
                            )
                        )
                    }
                }
            }
        )
        entry = SimpleNamespace(entry_id="entry-id")

        result = diagnostics._async_get_diagnostics(hass, entry)

        self.assertEqual(
            result,
            {
                "diagnostics_version": 4,
                "hub": {
                    "Room": [{"Name": "**REDACTED**", "id": 12}],
                    "Network": {"SSID": "ANON_SSID"},
                    "SECRET": "**REDACTED**",
                },
                "entity_registry": [
                    {
                        "device": 1,
                        "domain": "sensor",
                        "platform": "wiser",
                        "has_custom_name": True,
                        "has_entity_name": True,
                        "disabled_by": None,
                    }
                ],
                "device_registry": [
                    {
                        "device": 1,
                        "has_custom_name": True,
                    }
                ],
            },
        )
        entity_registry.async_entries_for_config_entry.assert_called_once_with(
            "entity-registry", "entry-id"
        )
        diagnostics.dr.async_entries_for_config_entry.assert_called_once_with(
            "device-registry", "entry-id"
        )
        self.assertEqual(hub_data["Network"]["SSID"], "Home")
        self.assertEqual(hub_data["Room"][0]["Name"], "Kitchen")

        device_entry.name_by_user = None
        result = diagnostics._async_get_diagnostics(hass, entry)
        self.assertFalse(result["device_registry"][0]["has_custom_name"])


if __name__ == "__main__":
    unittest.main()
