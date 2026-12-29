"""Tests for Wiser room-migration orchestration."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from test_ui_options import load_functions


COMPONENT_PATH = Path(__file__).parents[1] / "custom_components/wiser"


def _module(name: str, **attributes: object) -> ModuleType:
    module = ModuleType(name)
    module.__dict__.update(attributes)
    sys.modules[name] = module
    return module


def _load_wiser_init() -> ModuleType:
    """Load the integration module with lightweight dependency stubs."""
    _module("homeassistant")
    _module("homeassistant.config_entries", ConfigEntry=object)
    _module("homeassistant.const", CONF_NAME="name", EVENT_HOMEASSISTANT_STOP="homeassistant_stop")
    _module(
        "homeassistant.core",
        HomeAssistant=object,
        callback=lambda function: function,
    )
    _module("homeassistant.exceptions", ConfigEntryNotReady=RuntimeError)

    area_registry = _module("homeassistant.helpers.area_registry")
    device_registry = _module(
        "homeassistant.helpers.device_registry",
        CONNECTION_NETWORK_MAC="mac",
    )
    entity_registry = _module("homeassistant.helpers.entity_registry")
    _module(
        "homeassistant.helpers",
        area_registry=area_registry,
        device_registry=device_registry,
        entity_registry=entity_registry,
    )
    _module("homeassistant.helpers.storage", Store=object)

    package = _module("wiser_init_test")
    package.__path__ = [str(COMPONENT_PATH)]
    constants = {
        name: name.lower()
        for name in (
            "CONF_AUTOMATIONS_HW_AUTO_MODE",
            "CONF_AUTOMATIONS_HW_CLIMATE",
            "CONF_AUTOMATIONS_HW_HEAT_MODE",
            "CONF_AUTOMATIONS_HW_SENSOR_ENTITY_ID",
            "CONF_AUTOMATIONS_PASSIVE",
            "CONF_AUTOMATIONS_EXTERNAL_PASSIVE",
            "CONF_AUTOMATIONS_EXTERNAL_ROOM_CONTROL",
            "CONF_AUTOMATIONS_PASSIVE_TYPE",
            "CONF_CONTROL_STRATEGY",
            "CONF_EXTERNAL_ROOM_CONTROL_ASSIGNMENTS",
            "CONF_LEGACY_PASSIVE_TEMP_INCREMENT",
            "CONF_TEMPERATURE_INCREMENT",
            "CONF_DEPRECATED_HW_TARGET_TEMP",
            "CONF_LEGACY_NAMING",
            "CONF_OPENTHERM_EVER_CONNECTED",
            "CONF_OPENTHERM_HOT_WATER_CAPABLE",
            "CONF_OPENTHERM_HOT_WATER_CONTROL",
            "CONF_OPENTHERM_HOT_WATER_MANUAL_TEMP",
            "CONF_OPENTHERM_HOT_WATER_PRESETS",
            "CONF_PASSIVE_ROOM_STRATEGIES",
            "CONF_WISER_ROOM_NAMES",
            "DATA",
            "OPENTHERM_HOT_WATER_SCHEDULE",
            "UPDATE_LISTENER",
        )
    }
    constants.update(
        DOMAIN="wiser",
        ENTITY_PREFIX="Wiser",
        MANUFACTURER="Drayton Wiser",
        ROOM="Room",
        DEFAULT_OPENTHERM_HOT_WATER_MANUAL_TEMP=45.0,
        DEFAULT_PASSIVE_CONTROL_STRATEGY="modulating",
        DEFAULT_PASSIVE_TYPE="internal",
        PASSIVE_TYPE_EXTERNAL="external",
        CONTROL_STRATEGY_TEMPERATURE_LIMITER="temperature_limiter",
        WISER_PLATFORMS=[],
        WISER_SERVICES={},
        HWCycleModes=SimpleNamespace(CONTINUOUS="continuous", ONCE="once"),
    )
    _module("wiser_init_test.const", **constants)
    _module("wiser_init_test.coordinator", WiserUpdateCoordinator=object)

    device_helpers = {
        name: Mock(name=name)
        for name in (
            "assign_device_area_if_unset",
            "confirmed_deleted_room_ids",
            "find_physical_device_candidates",
            "known_wiser_room_area_name",
            "merge_legacy_hub_device",
            "migrate_entity_unique_id_duplicates",
            "migrate_physical_device",
            "migrate_room_entities",
            "migrate_room_device",
            "move_devices_from_managed_area",
            "register_hub_device",
            "register_room_assigned_device",
            "remove_room_devices",
            "room_names_with_pending_deletions",
        )
    }
    _module("wiser_init_test.device", **device_helpers)
    _module(
        "wiser_init_test.entity_migration",
        migrate_entity_unique_ids=Mock(),
        repair_card_update_unique_ids=Mock(return_value=0),
    )
    _module("wiser_init_test.frontend", JSModuleRegistration=object)
    _module(
        "wiser_init_test.frontend.entry_updates",
        async_handle_entry_update=Mock(),
        integration_reload_settings=Mock(return_value={}),
    )
    _module(
        "wiser_init_test.frontend.wiser_sidebar",
        async_update_wiser_panel=Mock(),
    )
    helper_names = (
        "build_light_unique_id_migration",
        "build_physical_entity_unique_id_migration",
        "get_device_name",
        "get_hub_device_name",
        "get_hub_entity_object_id",
        "get_hub_via_device_info",
        "get_identifier",
        "get_instance_count",
        "get_legacy_device_identifier",
        "get_legacy_room_identifier",
        "get_legacy_unique_id",
        "get_physical_entity_unique_id",
        "get_room_entity_unique_id",
        "get_unique_id",
        "get_uuid_unique_id",
    )
    helper_stubs = {name: Mock(name=name) for name in helper_names}
    room_helpers = load_functions(
        "helpers.py",
        {"active_wiser_rooms", "schedule_setpoint_room_ids"},
        {
            "CONF_ADDITIONAL_SENSORS": "additional_sensors",
            "CONF_SCHEDULE_SETPOINT_ROOMS": "schedule_setpoint_rooms",
        },
    )
    helper_stubs["active_wiser_rooms"] = room_helpers.active_wiser_rooms
    helper_stubs["schedule_setpoint_room_ids"] = room_helpers.schedule_setpoint_room_ids
    helper_stubs["get_hub_via_device_info"] = Mock(
        return_value={"via_device_id": "hub-device"}
    )
    _module("wiser_init_test.helpers", **helper_stubs)
    _module(
        "wiser_init_test.opentherm_detection",
        ensure_opentherm_timed_presets=Mock(),
        opentherm_entity_unique_ids=Mock(return_value=set()),
        opentherm_hot_water_control_is_supported=Mock(return_value=False),
        opentherm_hot_water_limits=Mock(return_value=(35.0, 55.0)),
        opentherm_is_detected=Mock(return_value=False),
    )
    _module(
        "wiser_init_test.local_schedule",
        OpenThermHotWaterSchedule=Mock(),
    )
    _module("wiser_init_test.services", async_setup_services=Mock())
    _module("wiser_init_test.update", async_unload_card_updates=Mock())
    _module("wiser_init_test.websockets", async_register_websockets=Mock())

    spec = importlib.util.spec_from_file_location(
        "wiser_init_test.__init__", COMPONENT_PATH / "__init__.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class FakeStore:
    """Record delayed Home Assistant storage writes."""

    def __init__(self) -> None:
        self.saved = []

    def async_delay_save(self, data, delay) -> None:
        self.saved.append((data(), delay))


class RoomMigrationOrchestrationTest(unittest.TestCase):
    """Test composition of the room-migration helpers."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.wiser = _load_wiser_init()

    def setUp(self) -> None:
        self.entry = SimpleNamespace(entry_id="entry-id", options={})
        self.room = SimpleNamespace(id=7, name="Lounge")
        self.coordinator = SimpleNamespace(
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(name="WiserHeat123456"),
                rooms=SimpleNamespace(all=[self.room]),
                devices=SimpleNamespace(all=[]),
            )
        )
        self.store = FakeStore()
        self.hass = SimpleNamespace(
            data={
                "wiser": {
                    "entry-id": {
                        "data": self.coordinator,
                        "conf_wiser_room_names": {"7": "Living Room"},
                        "room_names_store": self.store,
                        "missing_room_counts": {},
                    }
                }
            },
            config_entries=SimpleNamespace(
                async_update_entry=Mock(
                    side_effect=AssertionError("must not update config entry")
                )
            ),
        )

    def test_invalid_storage_falls_back_to_config_entry_room_names(self) -> None:
        previous, runtime = self.wiser._initial_room_names(
            ["invalid-storage"],
            {"7": "Living Room"},
        )

        self.assertEqual(previous, {"7": "Living Room"})
        self.assertEqual(runtime, {"7": "Living Room"})

    def test_invalid_storage_without_fallback_starts_uninitialised(self) -> None:
        previous, runtime = self.wiser._initial_room_names(
            ["invalid-storage"],
            None,
        )

        self.assertEqual(previous, {})
        self.assertIsNone(runtime)

    def test_current_room_names_retain_opted_in_schedule_only_rooms(self) -> None:
        inactive = {"Invalid": "NothingAssigned"}
        self.coordinator.wiserhub.rooms.all.extend(
            [
                SimpleNamespace(id=8, name="Schedule Room", devices=[], _data=inactive),
                SimpleNamespace(id=9, name="Unused Room", devices=[], _data=inactive),
            ]
        )
        self.entry.options["additional_sensors"] = {
            "schedule_setpoint_rooms": ["8"]
        }

        self.assertEqual(
            self.wiser._current_wiser_room_names(self.coordinator, self.entry),
            {"7": "Lounge", "8": "Schedule Room"},
        )

    def test_deselecting_schedule_sensor_removes_device_free_ha_room(self) -> None:
        """A device-free room exists in HA only while its sensor is selected."""
        schedule_room = SimpleNamespace(
            id=8,
            name="Schedule Room",
            devices=[],
            _data={"Invalid": "NothingAssigned"},
        )
        hub_rooms = self.coordinator.wiserhub.rooms.all
        hub_rooms.append(schedule_room)
        self.entry.options["additional_sensors"] = {"schedule_setpoint_rooms": ["8"]}
        entry_data = self.hass.data["wiser"][self.entry.entry_id]
        previous = self.wiser._current_wiser_room_names(self.coordinator, self.entry)
        entry_data["conf_wiser_room_names"] = previous

        room_device = SimpleNamespace(id="schedule-room-device")
        schedule_sensor = "sensor.schedule_room_scheduled_setpoint"
        device_registry = SimpleNamespace(
            async_get_device_by_identifier=Mock(
                side_effect=lambda identifier, _: (
                    room_device if identifier == ("wiser", "room-8") else None
                )
            ),
            async_remove_device=Mock(),
        )
        entity_registry = SimpleNamespace(
            entities={
                schedule_sensor: SimpleNamespace(
                    device_id=room_device.id, entity_id=schedule_sensor
                )
            },
            async_remove=Mock(),
        )
        device_helpers = load_functions(
            "device.py",
            {
                "confirmed_deleted_room_ids",
                "remove_room_devices",
                "room_names_with_pending_deletions",
            },
            {},
        )

        self.entry.options["additional_sensors"]["schedule_setpoint_rooms"] = []
        with patch.multiple(
            self.wiser,
            confirmed_deleted_room_ids=device_helpers.confirmed_deleted_room_ids,
            remove_room_devices=device_helpers.remove_room_devices,
            room_names_with_pending_deletions=(
                device_helpers.room_names_with_pending_deletions
            ),
            dr=SimpleNamespace(async_get=lambda _: device_registry),
            er=SimpleNamespace(async_get=lambda _: entity_registry),
            get_identifier=lambda _data, room_id, _kind: f"room-{room_id}",
            sync_wiser_room_areas=Mock(),
        ):
            current = self.wiser._current_wiser_room_names(
                self.coordinator, self.entry
            )
            # Setup after reload records the first observation. The next poll confirms it.
            self.assertEqual(
                self.wiser._confirmed_deleted_room_ids(
                    self.hass, self.entry, previous, current
                ),
                set(),
            )
            self.wiser._sync_wiser_room_names(
                self.hass, self.entry, self.coordinator
            )

        device_registry.async_remove_device.assert_called_once_with(room_device.id)
        entity_registry.async_remove.assert_called_once_with(schedule_sensor)
        self.assertIn(schedule_room, hub_rooms)
        self.assertEqual(self.store.saved, [({"7": "Lounge"}, 1)])

    def test_legacy_room_entity_types_include_raw_and_uuid_ids(self) -> None:
        legacy_id = self.wiser.get_legacy_unique_id
        uuid_id = self.wiser.get_uuid_unique_id
        legacy_id.side_effect = lambda _data, *parts: "-".join(
            str(part) for part in parts
        )
        uuid_id.side_effect = lambda value: f"uuid:{value}"
        try:
            mapping = self.wiser._legacy_room_entity_types(
                self.coordinator,
                self.room,
                "Living Room",
            )
        finally:
            legacy_id.reset_mock(side_effect=True)
            uuid_id.reset_mock(side_effect=True)

        expected = {
            "sensor-LTS Temperature Lounge-7": "current_temp",
            "sensor-LTS Target Temperature Lounge-7": "current_target_temp",
            "sensor-LTS Heating Demand Living Room-7": "heating_demand",
            "room-switch-Wiser Lounge Window Detection": (
                "switch_window_detection"
            ),
            "passive-mode-switch-Wiser Living Room Passive Mode-7": (
                "switch_passive_mode"
            ),
            "WiserHeat123456-WiserRoom-7-Wiser Lounge": "climate",
        }
        for unique_id, entity_type in expected.items():
            self.assertEqual(mapping[unique_id.casefold()], entity_type)
            self.assertEqual(mapping[f"uuid:{unique_id}".casefold()], entity_type)

    def test_room_migration_precedes_catch_all_uuid_conversion(self) -> None:
        """Protect the 3.x upgrade order that v4.0.1 accidentally reversed."""
        tree = ast.parse(
            (COMPONENT_PATH / "__init__.py").read_text(encoding="utf-8")
        )
        functions = {
            node.name: node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }

        def call_names(statement):
            return {
                node.func.id
                for node in ast.walk(statement)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
            }

        setup = functions["_async_setup_hub"]
        positions = {
            call_name: index
            for index, statement in enumerate(setup.body)
            for call_name in call_names(statement)
            if call_name
            in {"migrate_room_device_registry", "migrate_entity_unique_ids"}
        }

        self.assertLess(
            positions["migrate_room_device_registry"],
            positions["migrate_entity_unique_ids"],
        )
        migrate_entry_calls = {
            call_name
            for statement in functions["async_migrate_entry"].body
            for call_name in call_names(statement)
        }
        self.assertNotIn("migrate_entity_unique_ids", migrate_entry_calls)

    def test_refresh_moves_areas_and_saves_names_without_config_reload(self) -> None:
        self.wiser._confirmed_deleted_room_ids = Mock(return_value=set())
        self.wiser.remove_deleted_room_devices = Mock()
        self.wiser.sync_wiser_room_areas = Mock()
        self.wiser.room_names_with_pending_deletions = Mock(
            return_value={"7": "Lounge"}
        )

        self.wiser._sync_wiser_room_names(
            self.hass, self.entry, self.coordinator
        )

        self.wiser.remove_deleted_room_devices.assert_called_once_with(
            self.hass,
            self.entry,
            {"7": "Living Room"},
            set(),
        )
        self.wiser.sync_wiser_room_areas.assert_called_once_with(
            self.hass,
            self.entry,
            {"7": "Living Room"},
        )
        self.assertEqual(self.store.saved, [({"7": "Lounge"}, 1)])
        self.assertEqual(
            self.hass.data["wiser"]["entry-id"]["conf_wiser_room_names"],
            {"7": "Lounge"},
        )

    def test_confirmed_room_removal_passes_only_deleted_room_identifiers(self) -> None:
        self.wiser.get_identifier = Mock(
            return_value="WiserHeat123456 room 7"
        )
        self.wiser.remove_room_devices = Mock(return_value=1)
        self.wiser.dr.async_get = Mock(return_value="device-registry")
        self.wiser.er.async_get = Mock(return_value="entity-registry")

        removed = self.wiser.remove_deleted_room_devices(
            self.hass,
            self.entry,
            {"7": "Living Room", "8": "Kitchen"},
            {"7"},
        )

        self.assertEqual(removed, 1)
        self.wiser.remove_room_devices.assert_called_once_with(
            "device-registry",
            "entity-registry",
            "entry-id",
            [
                ("wiser", "WiserHeat123456 room 7"),
                ("wiser", "WiserHeat123456 Wiser Living Room"),
            ],
        )

    def test_physical_migration_composes_power_and_energy_migrations(self) -> None:
        device = SimpleNamespace(
            id=42,
            product_type="HeatingActuator",
            firmware_version="1.0",
            floor_temperature_sensor=None,
        )
        physical_device = SimpleNamespace(
            id="physical-device",
            identifiers={
                (
                    "wiser",
                    "WiserHeat123456 Wiser HeatingActuator Living Room",
                )
            },
        )
        power = SimpleNamespace(
            entity_id="sensor.power",
            unique_id="old-power",
            device_id="physical-device",
            domain="sensor",
            platform="wiser",
        )
        energy = SimpleNamespace(
            entity_id="sensor.energy",
            unique_id="old-energy",
            device_id="physical-device",
            domain="sensor",
            platform="wiser",
        )
        device_registry = SimpleNamespace()
        entity_registry = SimpleNamespace(entities={})
        self.coordinator.wiserhub.devices.all = [device]
        self.coordinator.wiserhub.rooms.get_by_device_id = Mock(
            return_value=self.room
        )
        self.wiser.dr.async_get = Mock(return_value=device_registry)
        self.wiser.dr.async_entries_for_config_entry = Mock(
            return_value=[physical_device]
        )
        self.wiser.er.async_get = Mock(return_value=entity_registry)
        self.wiser.er.async_entries_for_config_entry = Mock(
            return_value=[power, energy]
        )
        self.wiser.ar.async_get = Mock(return_value="area-registry")
        self.wiser.get_identifier = Mock(return_value="stable-device")
        self.wiser.get_legacy_device_identifier = Mock(
            return_value="legacy-device"
        )
        self.wiser.get_unique_id = Mock(
            side_effect=lambda _data, _domain, entity_type, _device_id: (
                f"base-{entity_type}"
            )
        )
        self.wiser.get_physical_entity_unique_id = Mock(
            side_effect=lambda _data, _domain, device_id, entity_type: (
                f"stable-{entity_type}-{device_id}"
            )
        )
        self.wiser.build_physical_entity_unique_id_migration = Mock(
            return_value={
                "old-power": "stable-power-42",
                "old-energy": "stable-energy-42",
            }
        )
        self.wiser.find_physical_device_candidates = Mock(
            return_value=[physical_device]
        )
        self.wiser.migrate_entity_unique_id_duplicates = Mock()
        self.wiser.migrate_physical_device = Mock(
            return_value=physical_device
        )
        self.wiser.get_device_name = Mock(return_value="Wiser HeatingActuator")
        self.wiser.assign_device_area_if_unset = Mock()

        self.wiser.migrate_physical_device_registry(
            self.hass,
            self.entry,
            "hub-device",
            {"7": "Living Room"},
        )

        migrations = {
            call.args[2]: {entry.entity_id for entry in call.args[1]}
            for call in self.wiser.migrate_entity_unique_id_duplicates.call_args_list
        }
        self.assertEqual(
            migrations,
            {
                "stable-power-42": {"sensor.power"},
                "stable-energy-42": {"sensor.energy"},
            },
        )
        self.assertTrue(
            any(
                call.args[2]
                == {
                    42: {
                        "Wiser HeatingActuator Living Room",
                    }
                }
                and call.args[3] == {42}
                for call in self.wiser.build_physical_entity_unique_id_migration.call_args_list
                if len(call.args) == 4
            )
        )
        self.wiser.migrate_physical_device.assert_called_once()

    def test_area_sync_composes_room_and_physical_devices(self) -> None:
        room_device = SimpleNamespace(id="room-device", area_id="old-area")
        physical_device = SimpleNamespace(id="physical-device", area_id="old-area")
        physical = SimpleNamespace(id=31)
        self.coordinator.wiserhub.devices.all = [physical]
        self.coordinator.wiserhub.rooms.get_by_device_id = Mock(
            return_value=self.room
        )
        self.wiser.dr.async_get = Mock(return_value="device-registry")
        self.wiser.ar.async_get = Mock(return_value="area-registry")
        self.wiser.get_identifier = Mock(
            side_effect=lambda _data, item_id, device_type="device": (
                f"room-{item_id}"
                if device_type == "room"
                else f"device-{item_id}"
            )
        )
        self.wiser._device_by_identifier = Mock(
            side_effect=[room_device, physical_device]
        )
        self.wiser.move_devices_from_managed_area = Mock(return_value=2)

        moved = self.wiser.sync_wiser_room_areas(
            self.hass,
            self.entry,
            {"7": "Living Room"},
        )

        self.assertEqual(moved, 2)
        self.wiser.move_devices_from_managed_area.assert_called_once_with(
            "device-registry",
            "area-registry",
            [room_device, physical_device],
            "Living Room",
            "Lounge",
        )


if __name__ == "__main__":
    unittest.main()
