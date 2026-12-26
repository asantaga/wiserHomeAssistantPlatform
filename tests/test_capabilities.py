"""Behavioral coverage for per-hub capability discovery and persistence."""

import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


SOURCE = Path(__file__).parents[1] / "custom_components/wiser/capabilities.py"


class CapabilityTrackerTest(unittest.TestCase):
    def setUp(self):
        constants = ModuleType("capability_test.const")
        constants.CONF_KNOWN_CAPABILITIES = "known_capabilities"
        constants.CONF_OPTIONAL_ENTITY_SUPPORT = "optional_entity_support"
        spec = importlib.util.spec_from_file_location("capability_test.tracker", SOURCE)
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"capability_test.const": constants}):
            spec.loader.exec_module(self.module)
        self.entry = SimpleNamespace(
            entry_id="first", data={"host": "wiser.local"}, async_on_unload=Mock(),
        )
        self.update = Mock(side_effect=lambda entry, *, data: setattr(entry, "data", data))
        self.hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=self.update))
        self.listeners = []
        self.unsubscribe = Mock()
        self.coordinator = SimpleNamespace(
            last_update_success=True,
            async_add_listener=Mock(side_effect=lambda callback: (
                self.listeners.append(callback) or self.unsubscribe
            )),
        )
        self.tracker = self.module.get_capability_tracker(self.hass, self.entry, self.coordinator)

    def test_one_listener_batches_platform_discovery_and_preserves_known_support(self):
        tariff, pcm = set(), set()
        tariff_changed, pcm_changed = Mock(), Mock()
        self.tracker.register("tariff", lambda: tariff, tariff_changed, {})
        self.tracker.register("pcm", lambda: pcm, pcm_changed, {})
        self.coordinator.async_add_listener.assert_called_once()
        self.entry.async_on_unload.assert_called_once_with(self.unsubscribe)
        self.update.assert_not_called()
        tariff_changed.reset_mock()
        pcm_changed.reset_mock()

        tariff.add("tariff.current_price")
        pcm.add("pcm.online")
        self.listeners[0]()
        self.assertEqual(self.entry.data, {
            "host": "wiser.local", "known_capabilities": ["pcm.online", "tariff.current_price"],
        })
        self.update.assert_called_once()
        tariff_changed.assert_called_once_with()
        pcm_changed.assert_called_once_with()
        self.listeners[0]()
        tariff.clear()
        pcm.clear()
        self.listeners[0]()
        self.assertTrue(self.tracker.supports("pcm.online"))
        self.assertTrue(self.tracker.supports("tariff.current_price"))
        self.update.assert_called_once()
        tariff_changed.assert_called_once()
        pcm_changed.assert_called_once()

        self.entry.async_on_unload.call_args.args[0]()
        self.unsubscribe.assert_called_once_with()

    def test_failed_refresh_cannot_discover_support_from_stale_data(self):
        reported, changed = set(), Mock()
        self.tracker.register("tariff", lambda: reported, changed, {})
        changed.reset_mock()
        reported.add("tariff.current_price")
        self.coordinator.last_update_success = False
        self.listeners[0]()
        self.assertFalse(self.tracker.supports("tariff.current_price"))
        self.update.assert_not_called()
        changed.assert_not_called()
        self.coordinator.last_update_success = True
        self.listeners[0]()
        self.assertTrue(self.tracker.supports("tariff.current_price"))
        changed.assert_called_once_with()

    def test_saved_names_survive_a_fresh_tracker_and_are_hub_scoped(self):
        self.tracker.register("tariff", lambda: {"tariff.current_price"}, Mock(), {})
        fresh_entry = SimpleNamespace(data=dict(self.entry.data), async_on_unload=Mock())
        fresh = self.module.WiserCapabilityTracker(self.hass, fresh_entry, self.coordinator)
        fresh.register("tariff", set, Mock(), {})
        self.assertTrue(fresh.supports("tariff.current_price"))
        other = SimpleNamespace(data={}, async_on_unload=Mock())
        isolated = self.module.WiserCapabilityTracker(self.hass, other, self.coordinator)
        self.assertFalse(isolated.supports("tariff.current_price"))
        self.assertIs(
            self.module.get_capability_tracker(self.hass, self.entry, self.coordinator),
            self.tracker,
        )

    def test_legacy_entity_records_migrate_as_each_platform_registers(self):
        self.entry.data["optional_entity_support"] = ["sensor:old-price-id", "binary_sensor:old-pcm-id"]
        tracker = self.module.WiserCapabilityTracker(self.hass, self.entry, self.coordinator)
        tracker.register("tariff", set, Mock(), {"sensor:old-price-id": "tariff.current_price"})
        self.assertEqual(self.entry.data["optional_entity_support"], ["binary_sensor:old-pcm-id"])
        tracker.register("pcm", set, Mock(), {"binary_sensor:old-pcm-id": "pcm.online"})
        self.assertNotIn("optional_entity_support", self.entry.data)
        self.assertEqual(self.entry.data["known_capabilities"], ["pcm.online", "tariff.current_price"])

    def test_all_consumers_of_a_new_capability_are_notified(self):
        reported = set()
        first, second = Mock(), Mock()
        self.tracker.register("first", lambda: reported, first, {})
        self.tracker.register("second", lambda: reported, second, {})
        first.reset_mock()
        second.reset_mock()
        reported.add("pcm.online")
        self.listeners[0]()
        first.assert_called_once_with()
        second.assert_called_once_with()
        self.update.assert_called_once()

    def test_malformed_persisted_metadata_is_not_evidence_of_support(self):
        for value in (None, "pcm.online", {"pcm.online": True}, [None, 1]):
            with self.subTest(value=value):
                self.entry.data["known_capabilities"] = value
                tracker = self.module.WiserCapabilityTracker(self.hass, self.entry, self.coordinator)
                self.assertFalse(tracker.supports("pcm.online"))
