"""Registry behavior shared by independently supported optional entities."""

import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


SOURCE = Path(__file__).parents[1] / "custom_components/wiser/optional_entities.py"


class OptionalEntitiesTest(unittest.TestCase):
    def setUp(self):
        const = ModuleType("optional_test.const")
        const.DOMAIN = "wiser"
        const.CONF_OPTIONAL_ENTITY_SUPPORT = "optional_entity_support"
        spec = importlib.util.spec_from_file_location("optional_test.entities", SOURCE)
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"optional_test.const": const}):
            spec.loader.exec_module(self.module)

        self.registry = Mock()
        self.registry.async_get_entity_id.return_value = None
        self.er = ModuleType("homeassistant.helpers.entity_registry")
        self.er.async_get = lambda _hass: self.registry
        self.er.RegistryEntryDisabler = SimpleNamespace(INTEGRATION="integration")
        helpers = ModuleType("homeassistant.helpers")
        helpers.entity_registry = self.er
        self.modules = {
            "homeassistant": ModuleType("homeassistant"),
            "homeassistant.helpers": helpers,
            "homeassistant.helpers.entity_registry": self.er,
        }
        self.entity = SimpleNamespace(unique_id="original-id")
        self.entry = SimpleNamespace(entry_id="hub-a", data={"host": "wiser.local"})
        self.hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=Mock(
            side_effect=lambda entry, *, data: setattr(entry, "data", data)
        )))

    def sync(self, supported, domain="sensor", *, remember_support=False):
        with patch.dict(sys.modules, self.modules):
            self.module.sync_optional_entities(
                self.hass, self.entry, [self.entity], domain, lambda _: supported,
                remember_support=remember_support,
            )

    def existing(self, disabled_by=None, owner="hub-a"):
        self.registry.async_get_entity_id.return_value = "sensor.original"
        self.registry.async_get.return_value = SimpleNamespace(
            config_entry_id=owner, disabled_by=disabled_by
        )

    def test_new_entity_defaults_follow_capability_without_creating_entries(self):
        for supported in (False, True):
            self.sync(supported)
            self.assertIs(self.entity._attr_entity_registry_enabled_default, supported)
        self.registry.async_update_entity.assert_not_called()

    def test_existing_unsupported_entity_is_disabled_without_losing_identity(self):
        self.existing()
        self.sync(False)
        self.registry.async_update_entity.assert_called_once_with(
            "sensor.original", disabled_by="integration"
        )
        self.assertEqual(self.entity.unique_id, "original-id")
        self.registry.async_remove.assert_not_called()

    def test_supported_entity_reverses_integration_disablement(self):
        self.existing(disabled_by="integration")
        self.sync(True)
        self.registry.async_update_entity.assert_called_once_with(
            "sensor.original", disabled_by=None
        )

    def test_user_and_other_disablements_are_preserved(self):
        for disabled_by in ("user", "device", "config_entry"):
            for supported in (False, True):
                with self.subTest(disabled_by=disabled_by, supported=supported):
                    self.existing(disabled_by=disabled_by)
                    self.sync(supported)
        self.registry.async_update_entity.assert_not_called()

    def test_other_hub_registry_entries_are_never_changed(self):
        for supported, disabled_by in ((False, None), (True, "integration")):
            self.existing(disabled_by=disabled_by, owner="hub-b")
            self.sync(supported)
        self.registry.async_update_entity.assert_not_called()

    def test_registry_lookup_uses_actual_domain_and_unique_id(self):
        for domain in ("sensor", "binary_sensor", "switch", "number"):
            self.sync(False, domain)
            self.registry.async_get_entity_id.assert_called_with(
                domain, "wiser", "original-id"
            )

    def test_unchanged_registry_status_does_not_trigger_updates(self):
        for supported, disabled_by in ((True, None), (False, "integration")):
            self.existing(disabled_by=disabled_by)
            self.sync(supported)
        self.registry.async_update_entity.assert_not_called()

    def test_confirmed_support_survives_a_fresh_entry_without_repeated_writes(self):
        self.existing()
        self.sync(True, remember_support=True)
        saved = dict(self.entry.data)
        self.assertEqual(saved, {
            "host": "wiser.local", "optional_entity_support": ["sensor:original-id"],
        })
        self.sync(True, remember_support=True)
        self.hass.config_entries.async_update_entry.assert_called_once()

        self.entry = SimpleNamespace(entry_id="hub-a", data=saved)
        self.sync(False, remember_support=True)
        self.assertTrue(self.entity._attr_entity_registry_enabled_default)
        self.registry.async_update_entity.assert_not_called()
        self.hass.config_entries.async_update_entry.assert_called_once()

    def test_remembered_support_keeps_user_disablement_and_is_hub_scoped(self):
        self.existing(disabled_by="user")
        self.sync(True, remember_support=True)
        self.sync(False, remember_support=True)
        self.registry.async_update_entity.assert_not_called()
        self.entry = SimpleNamespace(entry_id="hub-b", data={})
        self.existing(owner="hub-b")
        self.sync(False, remember_support=True)
        self.assertFalse(self.entity._attr_entity_registry_enabled_default)
        self.registry.async_update_entity.assert_called_once_with(
            "sensor.original", disabled_by="integration"
        )

    def test_remembered_support_restores_integration_disablement_only(self):
        self.entry.data["optional_entity_support"] = ["sensor:original-id"]
        self.existing(disabled_by="integration")
        self.sync(False, remember_support=True)
        self.registry.async_update_entity.assert_called_once_with("sensor.original", disabled_by=None)

    def test_remembering_does_not_apply_to_other_domains_or_nonpersistent_capabilities(self):
        self.entry.data["optional_entity_support"] = ["sensor:original-id"]
        self.existing()
        self.sync(False, domain="binary_sensor", remember_support=True)
        self.assertFalse(self.entity._attr_entity_registry_enabled_default)
        self.sync(False)
        self.assertFalse(self.entity._attr_entity_registry_enabled_default)


if __name__ == "__main__":
    unittest.main()
