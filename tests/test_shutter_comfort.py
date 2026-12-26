"""Registry and capability coverage for hub shutter-comfort entities."""

import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch


SOURCE = Path(__file__).parents[1] / "custom_components/wiser/shutter_comfort.py"


class ShutterComfortTest(unittest.TestCase):
    def setUp(self):
        const = ModuleType("comfort_test.const")
        const.DOMAIN = "wiser"
        const.CONF_OPTIONAL_ENTITY_SUPPORT = "optional_entity_support"
        spec = importlib.util.spec_from_file_location("comfort_test.shutter_comfort", SOURCE)
        self.module = importlib.util.module_from_spec(spec)
        package = ModuleType("comfort_test")
        package.__path__ = [str(SOURCE.parent)]
        with patch.dict(sys.modules, {"comfort_test": package, "comfort_test.const": const}):
            spec.loader.exec_module(self.module)
        self.system = SimpleNamespace(**{
            key: False for key in self.module.SHUTTER_COMFORT_KEYS
        })
        self.system.indoor_discomfort_temperature = 25
        self.system.outdoor_discomfort_temperature = 27
        self.data = SimpleNamespace(
            hub_version=2,
            wiserhub=SimpleNamespace(
                system=self.system,
                devices=SimpleNamespace(shutters=SimpleNamespace(all=[object()])),
            ),
        )
        self.registry = Mock()
        self.registry.async_get_entity_id.side_effect = lambda domain, platform, uid: f"{domain}.{uid}"
        self.registry.async_get.return_value = None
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
        self.entry = SimpleNamespace(entry_id="test-entry")

    def sync(self, entities, domain="switch"):
        with patch.dict(sys.modules, self.modules):
            self.module.sync_shutter_comfort_entities(
                object(), self.entry, self.data, entities, domain
            )

    def entity(self, key="seasonal_comfort_enabled"):
        return SimpleNamespace(_attr_translation_key=key, unique_id=key)

    def test_false_flags_and_thresholds_are_supported(self):
        for generation in (2, 3):
            self.data.hub_version = generation
            for key in self.module.SHUTTER_COMFORT_KEYS:
                with self.subTest(generation=generation, key=key):
                    self.assertTrue(self.module.shutter_comfort_supported(self.data, key))

    def test_missing_properties_disable_all_six_new_entities(self):
        for key in self.module.SHUTTER_COMFORT_KEYS:
            setattr(self.system, key, None)
        entities = [self.entity(key) for key in self.module.SHUTTER_COMFORT_KEYS]
        self.sync(entities)
        self.assertEqual(len(entities), 6)
        self.assertTrue(all(not e._attr_entity_registry_enabled_default for e in entities))
        self.registry.async_remove.assert_not_called()

    def test_no_shutters_disables_entities_even_with_reported_properties(self):
        self.data.wiserhub.devices.shutters.all = []
        entities = [self.entity(key) for key in self.module.SHUTTER_COMFORT_KEYS]
        self.sync(entities)
        self.assertTrue(all(not e._attr_entity_registry_enabled_default for e in entities))

    def test_no_shutters_disables_all_six_existing_entities_without_deletion(self):
        self.data.wiserhub.devices.shutters.all = []
        self.registry.async_get.return_value = SimpleNamespace(
            config_entry_id="test-entry", disabled_by=None
        )
        for key in self.module.SHUTTER_COMFORT_KEYS:
            domain = (
                "switch" if key.endswith("_enabled") else
                "number" if key.endswith("_temperature") else "binary_sensor"
            )
            self.sync([self.entity(key)], domain)
        self.assertEqual(self.registry.async_update_entity.call_count, 6)
        for update in self.registry.async_update_entity.call_args_list:
            self.assertEqual(update.kwargs, {"disabled_by": "integration"})
        self.registry.async_remove.assert_not_called()

    def test_missing_property_or_old_hub_is_unsupported(self):
        self.system.seasonal_comfort_enabled = None
        self.assertFalse(self.module.shutter_comfort_supported(self.data, "seasonal_comfort_enabled"))
        self.data.hub_version = 1
        self.assertFalse(self.module.shutter_comfort_supported(self.data, "indoor_discomfort_temperature"))

    def test_existing_entity_is_disabled_without_changing_identity(self):
        self.system.seasonal_comfort_enabled = None
        self.registry.async_get.return_value = SimpleNamespace(
            config_entry_id="test-entry", disabled_by=None
        )
        self.sync([self.entity()])
        self.registry.async_update_entity.assert_called_once_with(
            "switch.seasonal_comfort_enabled", disabled_by="integration"
        )
        self.registry.async_remove.assert_not_called()

    def test_support_restores_only_integration_disabled_entries(self):
        for disabled_by in (None, "user", "config_entry", "integration"):
            with self.subTest(disabled_by=disabled_by):
                self.registry.reset_mock()
                self.registry.async_get.return_value = SimpleNamespace(
                    config_entry_id="test-entry", disabled_by=disabled_by
                )
                self.sync([self.entity()])
                if disabled_by == "integration":
                    self.registry.async_update_entity.assert_called_once_with(
                        "switch.seasonal_comfort_enabled", disabled_by=None
                    )
                else:
                    self.registry.async_update_entity.assert_not_called()

    def test_other_entries_and_user_disablement_are_preserved(self):
        self.system.seasonal_comfort_enabled = None
        for owner, disabled in (("other-entry", None), ("test-entry", "user")):
            self.registry.async_get.return_value = SimpleNamespace(
                config_entry_id=owner, disabled_by=disabled
            )
            self.sync([self.entity()])
        self.registry.async_update_entity.assert_not_called()

    def test_heating_comfort_is_untouched(self):
        entity = self.entity("comfort_mode")
        self.sync([entity])
        self.assertFalse(hasattr(entity, "_attr_entity_registry_enabled_default"))
        self.registry.async_get_entity_id.assert_not_called()


if __name__ == "__main__":
    unittest.main()
