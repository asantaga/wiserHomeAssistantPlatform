"""Regression tests for PCM and RMB system binary sensors."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_sensor import _load_binary_sensor_module


BINARY_SENSOR_SOURCE = (
    Path(__file__).parents[1] / "custom_components/wiser/binary_sensor.py"
)


class SystemFeatureBinarySensorTest(unittest.TestCase):
    """Check system feature detection and entity setup wiring."""

    @classmethod
    def setUpClass(cls) -> None:
        source = BINARY_SENSOR_SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source)
        wanted = {
            "_supports_v2_system_property",
            "_supports_rmb_follow_smart",
            "_supports_pcm_binary_sensor",
            "_supports_energy_management_property",
        }
        functions = [
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name in wanted
        ]
        namespace = {"TEXT_UNKNOWN": "Unknown"}
        exec(
            compile(
                ast.Module(body=functions, type_ignores=[]),
                str(BINARY_SENSOR_SOURCE),
                "exec",
            ),
            namespace,
        )
        cls.supports_property = staticmethod(
            namespace["_supports_v2_system_property"]
        )
        cls.supports_rmb = staticmethod(namespace["_supports_rmb_follow_smart"])
        cls.supports_energy = staticmethod(namespace["_supports_energy_management_property"])
        cls.tree = tree

    def test_pcm_properties_support_false_as_a_present_value(self) -> None:
        data = SimpleNamespace(
            hub_version=2,
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(pcm_online=False, can_activate_pcm=False)
            ),
        )

        self.assertTrue(self.supports_property(data, "pcm_online"))
        self.assertTrue(self.supports_property(data, "can_activate_pcm"))

    def test_pcm_properties_are_not_supported_when_missing_or_on_v1(self) -> None:
        data = SimpleNamespace(
            hub_version=2, wiserhub=SimpleNamespace(system=SimpleNamespace())
        )
        self.assertFalse(self.supports_property(data, "pcm_online"))
        self.assertFalse(self.supports_property(data, "can_activate_pcm"))

        data.hub_version = 1
        data.wiserhub.system.pcm_online = True
        self.assertFalse(self.supports_property(data, "pcm_online"))

    def test_rmb_detection_uses_api_property_casing(self) -> None:
        data = SimpleNamespace(
            hub_version=2,
            wiserhub=SimpleNamespace(system=SimpleNamespace(rmb_follow_smart=False)),
        )
        self.assertTrue(self.supports_rmb(data))

        data.wiserhub.system = SimpleNamespace(RMB_follow_smart=True)
        self.assertFalse(self.supports_rmb(data))

    def test_reported_false_is_supported_but_missing_default_false_is_not(self):
        data = SimpleNamespace(hub_version=2, wiserhub=SimpleNamespace(
            raw_hub_data={"Domain": {"System": {}}},
            system=SimpleNamespace(
                pcm_version="1.2.3", pcm_online=False,
                can_activate_pcm=False, rmb_follow_smart=False,
            ),
        ))
        for key, raw_key in (
            ("pcm_online", "PCMOnline"),
            ("pcm_device_limit_reached", "PCMDeviceLimitReached"),
            ("can_activate_pcm", "CanActivatePCM"),
            ("rmb_follow_smart", "RMBFollowSmart"),
        ):
            with self.subTest(key=key):
                raw = data.wiserhub.raw_hub_data["Domain"]["System"]
                self.assertFalse(self.supports_energy(data, key))
                raw[raw_key] = False
                self.assertTrue(self.supports_energy(data, key))
                raw[raw_key] = None
                self.assertFalse(self.supports_energy(data, key))
                raw[raw_key] = "false"
                self.assertFalse(self.supports_energy(data, key))
                raw.pop(raw_key)

    def test_v1_and_incomplete_raw_snapshots_remain_unsupported(self):
        for generation, raw in (
            (1, {"Domain": {"System": {"PCMOnline": True}}}),
            (2, {}), (2, {"Domain": None}), (2, {"Domain": {"System": None}}),
        ):
            with self.subTest(generation=generation, raw=raw):
                data = SimpleNamespace(
                    hub_version=generation,
                    wiserhub=SimpleNamespace(
                        raw_hub_data=raw, system=SimpleNamespace(pcm_version="1.2.3")
                    ),
                )
                self.assertFalse(self.supports_energy(data, "pcm_online"))

    def test_translation_catalogues_have_no_duplicate_keys(self) -> None:
        def unique_object(pairs):
            result = {}
            for key, value in pairs:
                self.assertNotIn(key, result, f"Duplicate translation key: {key}")
                result[key] = value
            return result

        root = BINARY_SENSOR_SOURCE.parent
        paths = [root / "strings.json", root / "icons.json"]
        paths.extend(sorted((root / "translations").glob("*.json")))
        for path in paths:
            with self.subTest(path=path.name):
                json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)

    def test_entity_translations_exist(self) -> None:
        strings_path = BINARY_SENSOR_SOURCE.parents[0] / "strings.json"
        translation_paths = sorted(
            (BINARY_SENSOR_SOURCE.parent / "translations").glob("*.json")
        )
        english = json.loads(strings_path.read_text(encoding="utf-8"))[
            "entity"
        ]["binary_sensor"]
        for path in (strings_path, *translation_paths):
            with self.subTest(path=path.name):
                translations = json.loads(path.read_text(encoding="utf-8"))[
                    "entity"
                ]["binary_sensor"]
                self.assertIn("pcm_online", translations)
                self.assertIn("can_activate_pcm", translations)
                self.assertIn("rmb_follow_smart", translations)
                for key in ("pcm_online", "can_activate_pcm", "rmb_follow_smart"):
                    self.assertTrue(translations[key]["name"].strip())
                if path.stem not in ("strings", "en", "en-GB"):
                    for key in ("can_activate_pcm", "rmb_follow_smart"):
                        self.assertNotEqual(
                            translations[key]["name"], english[key]["name"]
                        )


class EnergyManagementDisablementTest(unittest.TestCase):
    def setUp(self):
        self.module = _load_binary_sensor_module()
        self.raw = {}
        self.data = SimpleNamespace(
            hub_version=2, last_update_success=True,
            wiserhub=SimpleNamespace(
                raw_hub_data={"Domain": {"System": self.raw}},
                system=SimpleNamespace(name="WiserHeat123456", pcm_version="1.2.3", pcm_online=False,
                    pcm_device_limit_reached=False, can_activate_pcm=False, rmb_follow_smart=False),
            ),
        )
        self.listeners = []
        self.unsubscribe = Mock()
        self.data.async_add_listener = Mock(side_effect=lambda callback: (
            self.listeners.append(callback) or self.unsubscribe
        ))
        self.entry = SimpleNamespace(entry_id="entry", data={}, async_on_unload=Mock())
        self.hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=Mock(
            side_effect=lambda entry, *, data: setattr(entry, "data", data)
        )))
        self.registry = Mock()
        self.registry.async_get_entity_id.side_effect = lambda domain, platform, uid: f"{domain}.{uid}"
        self.entries = {}
        self.registry.async_get.side_effect = lambda entity_id: self.entries.setdefault(
            entity_id, SimpleNamespace(config_entry_id="entry", disabled_by=None)
        )
        def update(entity_id, **changes):
            for key, value in changes.items():
                setattr(self.entries[entity_id], key, value)
        self.registry.async_update_entity.side_effect = update
        self.registry_patch = patch.object(self.module.er, "async_get", return_value=self.registry)
        self.registry_patch.start()
        self.addCleanup(self.registry_patch.stop)
        id_patch = patch.object(self.module, "get_unique_id", side_effect=lambda data, domain, key, legacy: key.lower().replace(" ", "_"))
        id_patch.start()
        self.addCleanup(id_patch.stop)

    def setup_entities(self):
        return self.module._energy_management_binary_sensors(self.hass, self.entry, self.data)

    def test_unsupported_existing_entities_are_disabled_without_deletion(self):
        entities = self.setup_entities()
        self.assertEqual(len(entities), 4)
        self.assertTrue(all(not entity._attr_entity_registry_enabled_default for entity in entities))
        self.assertTrue(all(entry.disabled_by == "integration" for entry in self.entries.values()))
        self.registry.async_remove.assert_not_called()

    def test_pcm_flags_without_a_version_disable_previously_enabled_sensors(self):
        pcm_sensors = ("pcm_device_limit_reached", "pcm_online", "can_activate_pcm")
        self.entry.data = {
            "known_capabilities": [
                "pcm.device_limit_reached", "pcm.online", "pcm.can_activate",
            ],
            "optional_entity_support": [f"binary_sensor:{key}" for key in pcm_sensors],
        }
        self.raw.update(
            PCMDeviceLimitReached=False, PCMOnline=False, CanActivatePCM=False,
            RMBFollowSmart=False,
        )
        self.data.wiserhub.system.pcm_version = "Unknown"
        entities = {
            entity._attr_translation_key: entity for entity in self.setup_entities()
        }

        for key in pcm_sensors:
            with self.subTest(sensor=key):
                self.assertFalse(entities[key]._attr_entity_registry_enabled_default)
                self.assertFalse(entities[key].available)
                self.assertEqual(self.entries[f"binary_sensor.{key}"].disabled_by, "integration")
        self.assertTrue(entities["rmb_follow_smart"].available)
        self.assertIsNone(self.entries["binary_sensor.rmb_follow_smart"].disabled_by)

        self.data.wiserhub.system.pcm_version = "1.2.3"
        self.listeners[0]()
        for key in pcm_sensors:
            with self.subTest(sensor=key):
                self.assertTrue(entities[key]._attr_entity_registry_enabled_default)
                self.assertTrue(entities[key].available)
                self.assertFalse(entities[key].is_on)
                self.assertIsNone(self.entries[f"binary_sensor.{key}"].disabled_by)

    def test_reported_false_enables_only_its_entity_and_outage_preserves_support(self):
        entities = self.setup_entities()
        self.raw["PCMOnline"] = False
        self.listeners[0]()
        entity = next(entity for entity in entities if entity._attr_translation_key == "pcm_online")
        self.assertIsNone(self.entries["binary_sensor.pcm_online"].disabled_by)
        self.assertTrue(entity._attr_entity_registry_enabled_default)
        self.assertEqual(sum(entry.disabled_by is None for entry in self.entries.values()), 1)
        self.registry.reset_mock()
        self.raw.clear()
        self.assertFalse(entity.available)
        self.data.last_update_success = False
        self.listeners[0]()
        self.assertTrue(entity._attr_entity_registry_enabled_default)
        self.assertFalse(entity.available)
        self.registry.async_update_entity.assert_not_called()

    def test_user_disablement_and_other_hubs_are_preserved(self):
        self.entries["binary_sensor.pcm_online"] = SimpleNamespace(config_entry_id="entry", disabled_by="user")
        self.entries["binary_sensor.rmb_follow_smart"] = SimpleNamespace(config_entry_id="other", disabled_by=None)
        self.setup_entities()
        self.raw.update(PCMOnline=False, RMBFollowSmart=False)
        self.listeners[0]()
        self.assertEqual(self.entries["binary_sensor.pcm_online"].disabled_by, "user")
        self.assertIsNone(self.entries["binary_sensor.rmb_follow_smart"].disabled_by)

    def test_reload_with_missing_pcm_and_rmb_fields_keeps_confirmed_entities(self):
        self.raw.update(PCMOnline=False, RMBFollowSmart=False)
        self.setup_entities()
        saved = dict(self.entry.data)
        self.entry = SimpleNamespace(entry_id="entry", data=saved, async_on_unload=Mock())
        self.listeners.clear()
        del self.data.optional_capabilities
        self.raw.clear()
        self.data.wiserhub.system.pcm_version = "Unknown"
        self.registry.reset_mock()
        self.hass.config_entries.async_update_entry.reset_mock()
        entities = self.setup_entities()
        for entity in entities:
            expected = entity._attr_translation_key in {"pcm_online", "rmb_follow_smart"}
            self.assertIs(entity._attr_entity_registry_enabled_default, expected)
            self.assertFalse(entity.available)
        self.assertIsNone(self.entries["binary_sensor.pcm_online"].disabled_by)
        self.assertIsNone(self.entries["binary_sensor.rmb_follow_smart"].disabled_by)
        self.registry.async_update_entity.assert_not_called()
        self.hass.config_entries.async_update_entry.assert_not_called()

        self.data.wiserhub.system.pcm_version = "1.2.3"
        self.raw.update(PCMOnline=False, RMBFollowSmart=False)
        self.listeners[0]()
        for entity in entities:
            if entity._attr_translation_key in {"pcm_online", "rmb_follow_smart"}:
                self.assertTrue(entity.available)
        self.registry.async_update_entity.assert_not_called()

    def test_listener_is_removed_on_unload(self):
        self.setup_entities()
        self.entry.async_on_unload.assert_called_once_with(self.unsubscribe)


if __name__ == "__main__":
    unittest.main()
