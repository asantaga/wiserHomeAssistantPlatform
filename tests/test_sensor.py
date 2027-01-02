"""Regression tests for Wiser sensor names without Home Assistant runtime deps."""

from __future__ import annotations

import ast
from attribute_test_helpers import load_attribute_helpers
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import UUID, uuid5

from test_ui_options import load_functions


SOURCE_PATH = Path(__file__).parents[1] / "custom_components/wiser/sensor.py"
BINARY_SENSOR_SOURCE_PATH = (
    Path(__file__).parents[1] / "custom_components/wiser/binary_sensor.py"
)


def _module(name: str, **attributes: object) -> ModuleType:
    """Create and register a lightweight module stub."""
    module = ModuleType(name)
    module.__dict__.update(attributes)
    sys.modules[name] = module
    return module


def _load_sensor_module() -> ModuleType:
    """Load the sensor module with only the imports needed by this test."""
    room_helpers = load_functions(
        "helpers.py",
        {"active_wiser_rooms", "schedule_setpoint_room_ids"},
        {
            "CONF_ADDITIONAL_SENSORS": "additional_sensors",
            "CONF_SCHEDULE_SETPOINT_ROOMS": "schedule_setpoint_rooms",
        },
    )
    _module("aioWiserHeatAPI")
    _module(
        "aioWiserHeatAPI.const", TEXT_OFF="Off", TEXT_ON="On", TEXT_UNKNOWN="Unknown"
    )
    _module("aioWiserHeatAPI.wiserhub", TEMP_MINIMUM=5, TEMP_OFF="Off")

    _module("homeassistant")
    _module("homeassistant.components")

    class SensorEntity:
        """Stub HA's unit conversion in SensorEntity.state."""

        @property
        def state(self):
            value = self.native_value
            native = getattr(self, "_attr_native_unit_of_measurement", None)
            unit = getattr(
                self, "_attr_suggested_unit_of_measurement", native
            )
            divisor = {("s", "h"): 3600, ("B", "KiB"): 1024}.get((native, unit))
            return value / divisor if divisor and value is not None else value

    _module(
        "homeassistant.components.sensor",
        SensorDeviceClass=SimpleNamespace(
            TEMPERATURE="temperature",
            TEMPERATURE_DELTA="temperature_delta",
            PRESSURE="pressure",
            POWER="power",
            VOLTAGE="voltage",
            CURRENT="current",
            VOLUME_FLOW_RATE="volume_flow_rate",
            DATA_SIZE="data_size",
            DURATION="duration",
            SIGNAL_STRENGTH="signal_strength",
        ),
        SensorStateClass=SimpleNamespace(
            MEASUREMENT="measurement", TOTAL_INCREASING="total_increasing"
        ),
        SensorEntity=SensorEntity,
    )
    _module(
        "homeassistant.const",
        ATTR_BATTERY_LEVEL="battery_level",
        EntityStateAttribute=SimpleNamespace(RESTORED="restored"),
        LIGHT_LUX="lx",
        STATE_UNAVAILABLE="unavailable",
        STATE_UNKNOWN="unknown",
        STATE_OFF="off",
        STATE_ON="on",
        EntityCategory=SimpleNamespace(DIAGNOSTIC="diagnostic"),
        UnitOfTemperature=SimpleNamespace(CELSIUS="°C"),
        UnitOfInformation=SimpleNamespace(BYTES="B"),
        UnitOfTime=SimpleNamespace(HOURS="h", SECONDS="s"),
        UnitOfElectricCurrent=SimpleNamespace(AMPERE="A"),
        UnitOfElectricPotential=SimpleNamespace(VOLT="V"),
        PERCENTAGE="%",
        SIGNAL_STRENGTH_DECIBELS_MILLIWATT="dBm",
        UnitOfPower=SimpleNamespace(KILO_WATT="kW", WATT="W"),
        UnitOfEnergy=SimpleNamespace(),
        UnitOfPressure=SimpleNamespace(BAR="bar"),
        UnitOfVolumeFlowRate=SimpleNamespace(LITERS_PER_MINUTE="L/min"),
    )
    _module("homeassistant.core", HomeAssistant=object, callback=lambda func: func)
    entity_registry = _module(
        "homeassistant.helpers.entity_registry",
        async_get=lambda _hass: SimpleNamespace(async_get_entity_id=lambda *_args: None),
        RegistryEntryDisabler=SimpleNamespace(INTEGRATION="integration"),
        async_entries_for_config_entry=lambda _reg, _entry_id: [],
    )
    _module("homeassistant.helpers", entity_registry=entity_registry)

    class CoordinatorEntity:
        def __init__(self, coordinator, *args: object) -> None:
            self.coordinator = coordinator

        @property
        def available(self):
            return self.coordinator.last_update_success

    _module(
        "homeassistant.helpers.update_coordinator", CoordinatorEntity=CoordinatorEntity
    )

    package = _module("wiser")
    package.__path__ = [str(SOURCE_PATH.parent)]
    _module(
        "wiser.const",
        DATA="data",
        CONF_ADDITIONAL_SENSORS="additional_sensors",
        CONF_SCHEDULE_SETPOINT_ROOMS="schedule_setpoint_rooms",
        CONF_DIAGNOSTIC_SENSORS="diagnostic_sensors",
        CONF_EQUIPMENT_SENSORS="equipment_sensors",
        CONF_OPENTHERM_SENSORS="opentherm_sensors",
        DOMAIN="wiser",
        CONF_OPTIONAL_ENTITY_SUPPORT="optional_entity_support",
        CONF_KNOWN_CAPABILITIES="known_capabilities",
        ENTITY_PREFIX="Wiser",
        HOT_WATER="hot_water",
        MANUFACTURER="Drayton",
        MANUFACTURER_SCHNEIDER="Schneider Electric",
        ROOM="Room",
        SIGNAL_STRENGTH_ICONS={},
        VERSION="test",
    )
    _module(
        "wiser.helpers",
        **load_attribute_helpers(),
        active_wiser_rooms=room_helpers.active_wiser_rooms,
        schedule_setpoint_room_ids=room_helpers.schedule_setpoint_room_ids,
        get_device_area_info=lambda _data, _device_id: {},
        get_device_name=lambda _data, device_id, device_type="device": (
            "Wiser HeatHub"
            if device_type == "HeatHub"
            else "Wiser iTRV Kitchen" if device_id else "Wiser HeatHub"
        ),
        get_identifier=lambda *_args: "identifier",
        get_hub_device_info=lambda _data: {"identifiers": {("wiser", "hub")}},
        get_hub_via_device_info=lambda _data: {},
        get_legacy_unique_id=lambda *_args: "legacy-unique-id",
        get_light_binary_sensor_unique_id=lambda *_args: "light-binary-sensor-id",
        get_light_translation_context=lambda _data, _light, key: (key, {}),
        get_physical_entity_unique_id=lambda _data, domain, device_id, entity_type: (
            f"physical-{domain}-{device_id}-{entity_type}"
        ),
        get_room_entity_unique_id=lambda *_args: "room-entity-id",
        get_unique_id=lambda *_args: "unique-id",
        get_uuid_unique_id=lambda unique_id: f"uuid-{unique_id}",
        room_has_climate=lambda room: bool(room.devices),
    )
    class WiserEntityMixin:
        pass

    _module("wiser.entity", WiserEntityMixin=WiserEntityMixin)
    _module(
        "wiser.opentherm_detection",
        opentherm_is_detected=lambda *_args: True,
    )
    def relative_modulation_level(opentherm):
        raw = opentherm.operational_data.json_data.get("RelativeModulationLevel")
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None
        if not 0 <= raw <= 1000:
            return None
        return raw / 10

    def opentherm_sensor_value(opentherm, key):
        if key == "delta_t":
            return round(
                opentherm.operational_data.ch_flow_temperature
                - opentherm.operational_data.ch_return_temperature,
                1,
            )
        if key == "relative_modulation_level":
            return relative_modulation_level(opentherm)
        if key == "estimated_boiler_output":
            data = opentherm.operational_data.json_data
            if not data["SlaveStatus"] & 8:
                return 0
            minimum = data["MinimumModulationLevel"]
            modulation = relative_modulation_level(opentherm)
            effective = minimum + modulation * (100 - minimum) / 100
            return round(data["MaximumCapacityKw"] * effective / 100, 2)
        if key == "coprocessor_version":
            return opentherm.json_data.get("CoprocessorVersion")
        if key == "coprocessor_update_status":
            return opentherm.json_data.get("CoprocessorUpdateStatus")
        if hasattr(opentherm, key):
            return getattr(opentherm, key)
        return getattr(opentherm.operational_data, key)

    _module(
        "wiser.opentherm",
        DEFAULT_OPENTHERM_SENSOR_KEYS=frozenset(
            {"ch_flow_temperature", "ch_return_temperature"}
        ),
        OPENTHERM_BINARY_SENSOR_KEYS=frozenset(
            {
                "ch1_flow_enabled",
                "ch2_flow_enabled",
                "hw_enabled",
                "boiler_ch_max_setpoint_read_write",
                "boiler_ch_max_setpoint_transfer_enable",
                "boiler_hw_setpoint_read_write",
                "boiler_hw_setpoint_transfer_enable",
            }
        ),
        OPENTHERM_DERIVED_SENSOR_KEYS=frozenset(
            {"delta_t", "estimated_boiler_output", "flame_statistics"}
        ),
        OPENTHERM_DIAGNOSTIC_SENSOR_KEYS=frozenset(
            {
                "boiler_ch_max_setpoint_read_write",
                "boiler_ch_max_setpoint_transfer_enable",
                "boiler_fault",
                "boiler_hw_setpoint_read_write",
                "boiler_hw_setpoint_transfer_enable",
                "connection_status",
                "coprocessor_update_status",
                "coprocessor_version",
                "diagnostic_event",
                "operating_mode",
                "slave_status",
                "tracked_room_id",
            }
        ),
        OPENTHERM_SENSOR_DEPENDENCIES={
            "estimated_boiler_output": frozenset(
                {
                    "flame_active",
                    "maximum_capacity_kw",
                    "minimum_modulation_level",
                    "relative_modulation_level",
                }
            )
        },
        OPENTHERM_SENSOR_NAMES={
            "ch1_flow_enabled": "CH1 flow enabled",
            "ch_pressure_bar": "CH pressure",
            "connection_status": "Connection status",
            "delta_t": "Delta-T",
            "estimated_boiler_output": "Estimated boiler output",
            "boiler_exhaust_temperature": "Boiler exhaust temperature",
            "maximum_capacity_kw": "Maximum boiler capacity",
            "minimum_modulation_level": "Minimum modulation level",
            "relative_modulation_level": "Relative modulation level",
            "coprocessor_version": "OpenTherm coprocessor version",
            "coprocessor_update_status": "OpenTherm coprocessor update status",
        },
        OPENTHERM_SENSOR_PATHS={
            "ch1_flow_enabled": ("ch1_flow_enabled",),
            "ch_pressure_bar": ("operational_data", "ch_pressure_bar"),
            "connection_status": ("connection_status",),
            "flame_statistics": ("operational_data", "slave_status"),
            "relative_modulation_level": (
                "operational_data",
                "relative_modulation_level",
            ),
        },
        OPENTHERM_SLAVE_STATUS_BITS={
            "boiler_fault": 0,
            "central_heating_active": 1,
            "hot_water_active": 2,
            "flame_active": 3,
            "cooling_active": 4,
            "central_heating_2_active": 5,
            "diagnostic_event": 6,
        },
        detected_opentherm_sensor_keys=lambda _opentherm: [],
        opentherm_sensor_value=opentherm_sensor_value,
        opentherm_sensor_is_enabled=lambda configured, key: (
            key in {"ch_flow_temperature", "ch_return_temperature"}
            if configured is None
            else (
                configured.get(
                    key, key in {"ch_flow_temperature", "ch_return_temperature"}
                )
                if isinstance(configured, dict)
                else key in configured
            )
        ),
        relative_modulation_level=relative_modulation_level,
    )
    _module(
        "wiser.opentherm_detection",
        opentherm_is_detected=lambda config_entry, opentherm: bool(
            opentherm
            and (
                config_entry.data.get("opentherm_ever_connected", False)
                or getattr(opentherm, "connection_status", None) == "Connected"
            )
        ),
    )
    _module(
        "wiser.temperature",
        room_target_temperature=lambda room, frost_temp, off_temp, min_temp: (
            (min_temp if frost_temp in (None, off_temp) else frost_temp)
            if room.mode == "Off" or room.current_target_temperature == off_temp
            else room.current_target_temperature
        ),
    )

    optional_spec = importlib.util.spec_from_file_location(
        "wiser.optional_entities", SOURCE_PATH.parent / "optional_entities.py"
    )
    optional_entities = importlib.util.module_from_spec(optional_spec)
    sys.modules[optional_spec.name] = optional_entities
    optional_spec.loader.exec_module(optional_entities)

    # Load the real tariff serializer rather than replacing currency/interval logic.
    tariff_spec = importlib.util.spec_from_file_location(
        "wiser.tariffs", SOURCE_PATH.parent / "tariffs.py"
    )
    tariffs = importlib.util.module_from_spec(tariff_spec)
    sys.modules[tariff_spec.name] = tariffs
    tariff_spec.loader.exec_module(tariffs)

    # Load the real shared circuit-state logic so the sensor tests exercise it.
    circuit_spec = importlib.util.spec_from_file_location(
        "wiser.circuit_state", SOURCE_PATH.parent / "circuit_state.py"
    )
    assert circuit_spec and circuit_spec.loader
    circuit_state = importlib.util.module_from_spec(circuit_spec)
    sys.modules[circuit_spec.name] = circuit_state
    circuit_spec.loader.exec_module(circuit_state)

    spec = importlib.util.spec_from_file_location("wiser.sensor", SOURCE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _load_binary_sensor_module() -> ModuleType:
    """Load the binary sensor module using the shared HA stubs."""
    _load_sensor_module()

    class BinarySensorEntity:
        pass

    _module(
        "homeassistant.components.binary_sensor",
        BinarySensorDeviceClass=SimpleNamespace(
            SMOKE="smoke",
            HEAT="heat",
            TAMPER="tamper",
            PROBLEM="problem",
            POWER="power",
            OPENING="opening",
            WINDOW="window",
            DOOR="door",
            CONNECTIVITY="connectivity",
            RUNNING="running",
        ),
        BinarySensorEntity=BinarySensorEntity,
    )

    spec = importlib.util.spec_from_file_location(
        "wiser.binary_sensor", BINARY_SENSOR_SOURCE_PATH
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    # The classes exercised here precede WiserStateActive, whose structural
    # pattern matching requires a newer Python than the lightweight local test
    # runtime. Home Assistant itself runs a supported newer Python version.
    source = BINARY_SENSOR_SOURCE_PATH.read_text(encoding="utf-8").split(
        "class WiserStateActive", 1
    )[0]
    exec(compile(source, BINARY_SENSOR_SOURCE_PATH, "exec"), module.__dict__)
    return module


class WiserSummerComfortSetupTest(unittest.TestCase):
    """Tests for second-generation hub system sensor setup."""

    @classmethod
    def setUpClass(cls) -> None:
        setup_source = BINARY_SENSOR_SOURCE_PATH.read_text().split(
            "class BaseBinarySensor", 1
        )[0]
        cls.tree = ast.parse(setup_source)
        tested_functions = [
            node
            for node in cls.tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name
            in {
                "_supports_v2_system_property",
                "_supports_summer_discomfort_prevention",
                "_supports_summer_comfort_available",
                "_supports_pcm_binary_sensor",
                "_requires_v2_entity_cleanup",
                "_disable_unsupported_v2_entities",
            }
        ]
        cls.registry = Mock()
        cls.get_legacy_unique_id = Mock(return_value="legacy-unique-id")
        cls.get_uuid_unique_id = Mock(return_value="uuid-unique-id")
        namespace = {
            "DOMAIN": "wiser",
            "HomeAssistant": object,
            "TEXT_UNKNOWN": "Unknown",
            "er": SimpleNamespace(async_get=lambda _hass: cls.registry, RegistryEntryDisabler=SimpleNamespace(INTEGRATION="integration")),
            "get_legacy_unique_id": cls.get_legacy_unique_id,
            "get_uuid_unique_id": cls.get_uuid_unique_id,
        }
        exec(
            compile(
                ast.Module(body=tested_functions, type_ignores=[]),
                BINARY_SENSOR_SOURCE_PATH.name,
                "exec",
            ),
            namespace,
        )
        cls.supports_summer_discomfort = staticmethod(
            namespace["_supports_summer_discomfort_prevention"]
        )
        cls.supports_summer_comfort = staticmethod(
            namespace["_supports_summer_comfort_available"]
        )
        cls.supports_pcm = staticmethod(namespace["_supports_pcm_binary_sensor"])
        cls.requires_cleanup = staticmethod(
            namespace["_requires_v2_entity_cleanup"]
        )
        cls.remove_unsupported_entities = staticmethod(
            namespace["_disable_unsupported_v2_entities"]
        )

    def setUp(self) -> None:
        self.registry.reset_mock()
        self.get_legacy_unique_id.reset_mock()
        self.get_uuid_unique_id.reset_mock()
        self.get_legacy_unique_id.return_value = "legacy-unique-id"
        self.get_uuid_unique_id.return_value = "uuid-unique-id"

    def test_v1_does_not_support_v2_system_sensors(self) -> None:
        data = SimpleNamespace(hub_version=1)
        self.assertFalse(self.supports_summer_discomfort(data))
        self.assertFalse(self.supports_summer_comfort(data))
        self.assertFalse(self.supports_pcm(data))

    def test_v2_without_summer_comfort_data_is_not_supported(self) -> None:
        data = SimpleNamespace(
            hub_version=2,
            wiserhub=SimpleNamespace(system=SimpleNamespace()),
        )
        self.assertFalse(self.supports_summer_discomfort(data))
        self.assertFalse(self.supports_summer_comfort(data))

    def test_v2_summer_properties_are_detected_independently(self) -> None:
        data = SimpleNamespace(
            hub_version=2,
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(summer_comfort_available=False)
            ),
        )
        self.assertTrue(self.supports_summer_comfort(data))
        self.assertFalse(self.supports_summer_discomfort(data))

        data.wiserhub.system = SimpleNamespace(
            summer_discomfort_prevention=False
        )
        self.assertTrue(self.supports_summer_discomfort(data))
        self.assertFalse(self.supports_summer_comfort(data))

    def test_v2_without_pcm_data_is_not_supported(self) -> None:
        data = SimpleNamespace(
            hub_version=2,
            wiserhub=SimpleNamespace(system=SimpleNamespace()),
        )
        self.assertFalse(self.supports_pcm(data))

    def test_v2_with_pcm_data_is_supported(self) -> None:
        data = SimpleNamespace(
            hub_version=2,
            wiserhub=SimpleNamespace(system=SimpleNamespace(pcm_version="1.0")),
        )
        self.assertTrue(self.supports_pcm(data))

    def test_future_hub_versions_can_support_v2_system_sensors(self) -> None:
        data = SimpleNamespace(
            hub_version=3,
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(
                    summer_comfort_available=False,
                    summer_discomfort_prevention=False,
                    pcm_version="1.0",
                )
            ),
        )
        self.assertTrue(self.supports_summer_discomfort(data))
        self.assertTrue(self.supports_summer_comfort(data))
        self.assertTrue(self.supports_pcm(data))

    def test_cleanup_is_limited_to_v1_hubs(self) -> None:
        self.assertTrue(self.requires_cleanup(SimpleNamespace(hub_version=1)))
        self.assertFalse(self.requires_cleanup(SimpleNamespace(hub_version=2)))
        self.assertFalse(self.requires_cleanup(SimpleNamespace(hub_version=3)))

    def test_cleanup_disables_owned_migrated_entity(self) -> None:
        self.registry.async_get_entity_id.return_value = "binary_sensor.pcm_limit"
        self.registry.async_get.return_value = SimpleNamespace(
            config_entry_id="entry-id", disabled_by=None
        )
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(system=SimpleNamespace(name="WiserHeat123456"))
        )

        self.remove_unsupported_entities(
            object(), "entry-id", data, ("PCM Device Limit Reached",)
        )

        self.get_legacy_unique_id.assert_called_once_with(
            data,
            "sensor",
            "PCM Device Limit Reached",
            "HeatHub123456 PCM Device Limit Reached",
        )
        self.get_uuid_unique_id.assert_called_once_with("legacy-unique-id")
        self.registry.async_get_entity_id.assert_called_once_with(
            "binary_sensor", "wiser", "uuid-unique-id"
        )
        self.registry.async_update_entity.assert_called_once_with(
            "binary_sensor.pcm_limit", disabled_by="integration"
        )
        self.registry.async_remove.assert_not_called()

    def test_cleanup_keeps_entity_owned_by_another_entry(self) -> None:
        self.registry.async_get_entity_id.return_value = "binary_sensor.pcm_limit"
        self.registry.async_get.return_value = SimpleNamespace(
            config_entry_id="other-entry"
        )
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(system=SimpleNamespace(name="WiserHeat123456"))
        )

        self.remove_unsupported_entities(
            object(), "entry-id", data, ("PCM Device Limit Reached",)
        )

        self.registry.async_remove.assert_not_called()

    def test_summer_comfort_sensors_use_capability_guard(self) -> None:
        setup = next(
            node
            for node in self.tree.body
            if isinstance(node, ast.AsyncFunctionDef)
            and node.name == "async_setup_entry"
        )

        def guard_for(function_name: str) -> ast.If:
            return next(
                node
                for node in ast.walk(setup)
                if isinstance(node, ast.If)
                and isinstance(node.test, ast.Call)
                and isinstance(node.test.func, ast.Name)
                and node.test.func.id == function_name
            )

        discomfort_guard = guard_for("_supports_summer_discomfort_prevention")
        discomfort_calls = {
            node.func.id
            for node in ast.walk(discomfort_guard)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn(
            "WiserSummerDiscomfortPrevention",
            discomfort_calls,
        )

        comfort_guard = guard_for("_supports_summer_comfort_available")
        comfort_calls = {
            node.func.id
            for node in ast.walk(comfort_guard)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertIn(
            "WiserSummerComfortAvailable",
            comfort_calls,
        )

        cleanup_call = next(
            node
            for node in ast.walk(setup)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_disable_unsupported_v2_entities"
        )
        self.assertIsNotNone(cleanup_call)


class WiserSystemBinarySensorUpdateTest(unittest.TestCase):
    """Tests for coordinator updates to system binary sensors."""

    @classmethod
    def setUpClass(cls) -> None:
        source = BINARY_SENSOR_SOURCE_PATH.read_text().split(
            "class RoomBinarySensor", 1
        )[0]
        tree = ast.parse(source)
        system_class = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef)
            and node.name == "SystemBinarySensor"
        )
        update_method = next(
            node
            for node in system_class.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "_handle_coordinator_update"
        )
        update_method.decorator_list = []
        namespace = {"_LOGGER": Mock()}
        exec(
            compile(
                ast.Module(body=[update_method], type_ignores=[]),
                BINARY_SENSOR_SOURCE_PATH.name,
                "exec",
            ),
            namespace,
        )
        cls.handle_update = staticmethod(namespace["_handle_coordinator_update"])

    def setUp(self) -> None:
        self.sensor = SimpleNamespace(
            _data=SimpleNamespace(
                wiserhub=SimpleNamespace(
                    system=SimpleNamespace(summer_comfort_available=False)
                )
            ),
            _sensor_type="Summer Comfort Available",
            _state=True,
            async_write_ha_state=Mock(),
        )

    def test_coordinator_update_refreshes_state(self) -> None:
        self.handle_update(self.sensor)

        self.assertFalse(self.sensor._state)
        self.sensor.async_write_ha_state.assert_called_once_with()

    def test_missing_property_sets_unknown_state(self) -> None:
        self.sensor._data.wiserhub.system = SimpleNamespace()

        self.handle_update(self.sensor)

        self.assertIsNone(self.sensor._state)
        self.sensor.async_write_ha_state.assert_called_once_with()


class WiserSystemBinarySensorIdentityTest(unittest.TestCase):
    """Keep registered system sensor identities and cleanup in agreement."""

    @classmethod
    def setUpClass(cls):
        cls.module = _load_binary_sensor_module()
        tree = ast.parse((SOURCE_PATH.parent / "helpers.py").read_text())
        names = {"get_legacy_unique_id", "get_uuid_unique_id", "get_unique_id"}
        nodes = [
            node for node in tree.body
            if (isinstance(node, ast.FunctionDef) and node.name in names)
            or (isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name)
                and target.id == "ENTITY_UNIQUE_ID_NAMESPACE"
                for target in node.targets
            ))
        ]
        namespace = {"UUID": UUID, "uuid5": uuid5}
        exec(
            compile(ast.Module(body=nodes, type_ignores=[]), "helpers.py", "exec"),
            namespace,
        )
        cls.id_helpers = {name: namespace[name] for name in names}

    def setUp(self):
        self.data = SimpleNamespace(wiserhub=SimpleNamespace(
            system=SimpleNamespace(name="WiserHeat123456")
        ))

    def test_existing_system_entities_keep_registered_unique_ids(self):
        historical_ids = {
            "Summer Comfort Available": "ef80e3d2-a08a-58bb-b77e-98d85618827e",
            "Summer Discomfort Prevention": "5161f541-8f7a-512e-9d51-64e9006321b3",
            "PCM Device Limit Reached": "d19df309-d7a4-50e2-a8b0-e43ea9eaa82d",
        }
        with patch.multiple(self.module, **self.id_helpers):
            for sensor_type, expected in historical_ids.items():
                with self.subTest(sensor_type=sensor_type):
                    entity = object.__new__(self.module.SystemBinarySensor)
                    entity._data = self.data
                    entity._sensor_type = sensor_type
                    self.assertEqual(entity.unique_id, expected)

    def test_cleanup_finds_ids_generated_by_all_system_sensor_types(self):
        labels = (
            "Summer Comfort Available", "Summer Discomfort Prevention",
            "PCM Device Limit Reached", "PCM Online", "Can Activate PCM",
            "RMB Follow Smart",
        )
        registry = Mock()
        registry.async_get.return_value = SimpleNamespace(config_entry_id="entry", disabled_by=None)
        with patch.multiple(self.module, **self.id_helpers):
            entries = {}
            for index, label in enumerate(labels):
                entity = object.__new__(self.module.SystemBinarySensor)
                entity._data = self.data
                entity._sensor_type = label
                entries[entity.unique_id] = f"binary_sensor.system_{index}"
            registry.async_get_entity_id.side_effect = (
                lambda domain, platform, unique_id: entries.get(unique_id)
            )
            with patch.object(
                self.module.er, "async_get", return_value=registry, create=True
            ):
                self.module._disable_unsupported_v2_entities(
                    object(), "entry", self.data, labels
                )
        self.assertEqual(
            {item.args[0] for item in registry.async_update_entity.call_args_list},
            set(entries.values()),
        )


class WiserEnergyManagementEntityTest(unittest.IsolatedAsyncioTestCase):
    """Exercise setup and state updates for the energy management entities."""

    @classmethod
    def setUpClass(cls):
        cls.module = _load_binary_sensor_module()

    def setUp(self):
        self.data = SimpleNamespace(
            hub_version=2,
            last_update_success=True, async_add_listener=Mock(return_value=Mock()),
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(
                    name="WiserHeat123456", opentherm=None, pcm_version="1.0",
                    pcm_online=False, can_activate_pcm=False,
                    rmb_follow_smart=False,
                ),
                heating_channels=None, hotwater=None,
                rooms=SimpleNamespace(all=[]),
                devices=SimpleNamespace(
                    all=[], smokealarms=SimpleNamespace(all=[]),
                    lights=SimpleNamespace(all=[]), shutters=SimpleNamespace(all=[]),
                    binary_sensor=SimpleNamespace(all=[]),
                ),
            ),
        )

    async def test_setup_adds_false_values_on_v2_and_future_hubs(self):
        for generation in (2, 3):
            with self.subTest(generation=generation):
                self.data.hub_version = generation
                hass = SimpleNamespace(
                    data={"wiser": {"entry": {"data": self.data}}},
                    config_entries=SimpleNamespace(async_update_entry=Mock(
                        side_effect=lambda entry, *, data: setattr(entry, "data", data)
                    )),
                )
                entry = SimpleNamespace(entry_id="entry", options={}, data={}, async_on_unload=Mock())
                add_entities = Mock()
                await self.module.async_setup_entry(hass, entry, add_entities)
                entities, update = add_entities.call_args.args
                self.assertTrue(update)
                self.assertEqual(
                    {entity._attr_translation_key for entity in entities},
                    {"pcm_device_limit_reached", "pcm_online", "can_activate_pcm", "rmb_follow_smart"},
                )
                self.assertEqual(
                    {entity._attr_translation_key for entity in entities if entity._attr_entity_registry_enabled_default},
                    {"pcm_online", "can_activate_pcm", "rmb_follow_smart"},
                )

    async def test_setup_disables_properties_absent_from_api(self):
        self.data.wiserhub.system = SimpleNamespace(name="WiserHeat123456")
        hass = SimpleNamespace(data={"wiser": {"entry": {"data": self.data}}})
        entry = SimpleNamespace(entry_id="entry", options={}, data={}, async_on_unload=Mock())
        add_entities = Mock()
        await self.module.async_setup_entry(hass, entry, add_entities)
        self.assertEqual(len(add_entities.call_args.args[0]), 4)
        self.assertTrue(all(not entity._attr_entity_registry_enabled_default for entity in add_entities.call_args.args[0]))

    async def test_v1_setup_skips_v2_sensors_and_checks_owned_registry_entries(self):
        self.data.hub_version = 1
        hass = SimpleNamespace(data={"wiser": {"entry": {"data": self.data}}})
        entry = SimpleNamespace(entry_id="entry", options={}, data={}, async_on_unload=Mock())
        add_entities = Mock()
        registry = Mock()
        registry.async_get_entity_id.return_value = None
        with patch.object(self.module.er, "async_get", return_value=registry, create=True):
            await self.module.async_setup_entry(hass, entry, add_entities)
        self.assertEqual(len(add_entities.call_args.args[0]), 4)
        self.assertTrue(all(not entity._attr_entity_registry_enabled_default for entity in add_entities.call_args.args[0]))
        self.assertEqual(registry.async_get_entity_id.call_count, 6)
        registry.async_remove.assert_not_called()

    async def test_new_entities_follow_replaced_system_and_missing_values(self):
        cases = (
            (self.module.WiserPCMOnline, "PCM Online", "pcm_online"),
            (self.module.WiserCanActivatePCM, "Can Activate PCM", "can_activate_pcm"),
            (self.module.WiserRMBFollowSmart, "RMB Follow Smart", "rmb_follow_smart"),
        )
        for entity_type, label, attribute in cases:
            with self.subTest(label=label):
                self.data.wiserhub.system = SimpleNamespace(
                    name="WiserHeat123456", **{attribute: False}
                )
                entity = entity_type(self.data, 0, label)
                self.assertFalse(entity.is_on)
                entity.async_write_ha_state = Mock()
                for value in (True, False, None):
                    self.data.wiserhub.system = SimpleNamespace(
                        name="WiserHeat123456", **{attribute: value}
                    )
                    entity._handle_coordinator_update()
                    self.assertIs(entity.is_on, value)
                self.data.wiserhub.system = SimpleNamespace(name="WiserHeat123456")
                entity._handle_coordinator_update()
                self.assertIsNone(entity.is_on)
                self.assertEqual(entity.async_write_ha_state.call_count, 4)

    async def test_capability_flags_do_not_advertise_power_detection(self):
        for entity_type in (self.module.WiserCanActivatePCM, self.module.WiserRMBFollowSmart):
            self.assertIsNone(getattr(entity_type, "_attr_device_class", None))
        self.assertEqual(self.module.WiserPCMOnline._attr_device_class, "connectivity")
        icons = json.loads((SOURCE_PATH.parent / "icons.json").read_text())
        for key in ("can_activate_pcm", "rmb_follow_smart"):
            self.assertTrue(icons["entity"]["binary_sensor"][key]["default"])


class WiserRoomScheduledSetpointSensorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sensor_module = _load_sensor_module()

    @staticmethod
    def _data(rooms):
        rooms_by_id = {room.id: room for room in rooms}
        return SimpleNamespace(
            wiserhub=SimpleNamespace(
                rooms=SimpleNamespace(
                    all=rooms,
                    get_by_id=rooms_by_id.get,
                    get_by_device_id=lambda _device_id: None,
                ),
                system=SimpleNamespace(name="WiserHeat123456"),
            )
        )

    def test_sensor_reports_room_scheduled_setpoint(self) -> None:
        room = SimpleNamespace(
            id=4,
            name="Kitchen",
            devices=[],
            scheduled_target_temperature=19.5,
        )
        sensor = self.sensor_module.WiserRoomScheduledSetpointSensor(
            self._data([room]), room.id
        )

        self.assertEqual(sensor.native_value, 19.5)
        self.assertEqual(
            sensor._attr_translation_key, "current_schedule_temperature"
        )
        self.assertEqual(sensor.unique_id, "room-entity-id")
        self.assertEqual(sensor.device_info["manufacturer"], "Drayton")
        self.assertEqual(sensor.device_info["model"], "Room")
        self.assertEqual(sensor.device_info["suggested_area"], "Kitchen")

    def test_only_selected_rooms_without_climate_get_sensors(self) -> None:
        empty = SimpleNamespace(
            id=4,
            name="Kitchen",
            devices=[],
            scheduled_target_temperature=19.5,
            _data={"Invalid": "NothingAssigned"},
        )
        occupied = SimpleNamespace(
            id=5,
            name="Lounge",
            devices=[SimpleNamespace(id=10)],
            scheduled_target_temperature=21,
        )
        data = self._data([empty, occupied])

        self.assertEqual(
            self.sensor_module._selected_room_scheduled_setpoint_sensors(data, []),
            [],
        )
        sensors = self.sensor_module._selected_room_scheduled_setpoint_sensors(
            data, [str(empty.id), str(occupied.id)]
        )
        self.assertEqual(len(sensors), 1)
        self.assertEqual(sensors[0]._device_id, empty.id)

    def test_inactive_smartplug_only_room_does_not_get_sensor(self) -> None:
        retired = SimpleNamespace(
            id=6,
            name="Airing Cupboard",
            devices=[SimpleNamespace(id=12, product_type="SmartPlug")],
            scheduled_target_temperature=18,
            _data={"Invalid": "NothingAssigned"},
        )
        data = self._data([retired])

        self.assertEqual(
            self.sensor_module._selected_room_scheduled_setpoint_sensors(
                data, [str(retired.id)]
            ),
            [],
        )


class WiserDeviceSignalSensorNameTest(unittest.TestCase):
    """Tests for controller and device signal sensor names."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.sensor_module = _load_sensor_module()

    def test_hub_signal_uses_entity_only_name(self) -> None:
        sensor = object.__new__(self.sensor_module.WiserDeviceSignalSensor)
        sensor._device_id = 0
        sensor._data = SimpleNamespace(
            wiserhub=SimpleNamespace(system=SimpleNamespace(name="WiserHeat045XXX"))
        )

        self.assertEqual(sensor._attr_translation_key, "signal")

    def test_device_signal_uses_entity_only_name(self) -> None:
        sensor = object.__new__(self.sensor_module.WiserDeviceSignalSensor)
        sensor._device_id = 1
        sensor._data = SimpleNamespace(
            wiserhub=SimpleNamespace(system=SimpleNamespace(name="WiserHeat045XXX"))
        )

        self.assertEqual(sensor._attr_translation_key, "signal")

    def test_sensor_uses_modern_home_assistant_naming(self) -> None:
        self.assertTrue(self.sensor_module.WiserSensor._attr_has_entity_name)

    def test_room_measurements_do_not_expose_lts_implementation_detail(self) -> None:
        room = SimpleNamespace(name="Andys Bedroom")
        roomstat = SimpleNamespace(room_id=1)
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(get_by_id=lambda _device_id: roomstat),
                rooms=SimpleNamespace(
                    get_by_id=lambda _room_id: room,
                    get_by_device_id=lambda _device_id: room,
                ),
                system=SimpleNamespace(name="WiserHeat123456"),
            )
        )

        temperature = self.sensor_module.WiserLTSTempSensor(
            data, 1, sensor_type="current_temp"
        )
        target = self.sensor_module.WiserLTSTempSensor(
            data, 1, sensor_type="current_target_temp"
        )
        humidity = self.sensor_module.WiserLTSHumiditySensor(data, 2)
        demand = self.sensor_module.WiserLTSDemandSensor(data, 1, "room")

        for sensor in (temperature, target, humidity, demand):
            self.assertNotIn("_attr_name", sensor.__dict__)
            self.assertTrue(sensor._sensor_type.startswith("LTS "))
        self.assertIsNone(getattr(temperature, "_attr_translation_key", None))
        self.assertEqual(target._attr_translation_key, "target_temperature")
        self.assertIsNone(getattr(humidity, "_attr_translation_key", None))
        self.assertEqual(demand._attr_translation_key, "heating_demand")

    def test_humidity_uses_physical_device_unique_id(self) -> None:
        room = SimpleNamespace(id=1, name="Kitchen")
        roomstat = SimpleNamespace(id=2, room_id=1)
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(get_by_id=lambda _device_id: roomstat),
                rooms=SimpleNamespace(
                    get_by_id=lambda _room_id: room,
                    get_by_device_id=lambda _device_id: room,
                ),
                system=SimpleNamespace(name="WiserHeat123456"),
            )
        )

        sensor = self.sensor_module.WiserLTSHumiditySensor(data, 2)

        self.assertEqual(sensor.unique_id, "physical-sensor-2-humidity")

    def test_power_sensors_use_physical_device_unique_ids(self) -> None:
        room = SimpleNamespace(id=1, name="Kitchen")
        device = SimpleNamespace(
            id=9,
            room_id=1,
            product_type="HeatingActuator",
        )
        devices = SimpleNamespace(
            get_by_id=lambda _device_id: device,
            smartplugs=SimpleNamespace(get_by_id=lambda _device_id: device),
        )
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                devices=devices,
                rooms=SimpleNamespace(
                    get_by_id=lambda _room_id: room,
                    get_by_device_id=lambda _device_id: room,
                ),
                system=SimpleNamespace(name="WiserHeat123456"),
            )
        )

        smartplug = self.sensor_module.WiserSmartplugPower(
            data, 9, sensor_type="Total Power"
        )
        actuator = self.sensor_module.WiserLTSPowerSensor(
            data, 9, sensor_type="Power"
        )

        self.assertEqual(smartplug.unique_id, "physical-sensor-9-energy")
        self.assertEqual(actuator.unique_id, "physical-sensor-9-power")

    def test_heating_demand_is_not_classified_as_power_factor(self) -> None:
        """A percentage heating demand is not an electrical power factor."""
        demand_class = next(
            node
            for node in ast.parse(SOURCE_PATH.read_text()).body
            if isinstance(node, ast.ClassDef)
            and node.name == "WiserLTSDemandSensor"
        )
        self.assertNotIn(
            "POWER_FACTOR",
            ast.unparse(demand_class),
        )

    def test_controller_signal_belongs_to_physical_hub(self) -> None:
        sensor = object.__new__(self.sensor_module.WiserDeviceSignalSensor)
        sensor._device_id = 0
        sensor._data = object()

        self.assertEqual(sensor.device_info, {"identifiers": {("wiser", "hub")}})

    def test_detailed_equipment_readings_are_opt_in(self) -> None:
        setup_source = SOURCE_PATH.read_text().split("class WiserSensor", 1)[0]
        self.assertIn(
            'config_entry.options.get(\n        CONF_EQUIPMENT_SENSORS, False',
            setup_source,
        )
        self.assertEqual(setup_source.count("WiserEquipmentSensor("), 6)
        self.assertEqual(setup_source.count("if equipment_sensors_enabled"), 6)
        self.assertNotIn("equipment_id > 0", setup_source)
        self.assertIn("power_tags_c", setup_source)
        self.assertNotIn('legacy_name="Equipment Energy Delivered"', setup_source)

    def test_power_display_name_does_not_change_historical_unique_id_input(
        self,
    ) -> None:
        device = SimpleNamespace(id=9, room_id=0, product_type="SmartPlug")
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(get_by_id=lambda _device_id: device),
                rooms=SimpleNamespace(
                    get_by_device_id=lambda _device_id: None,
                ),
                system=SimpleNamespace(name="WiserHeat123456"),
            )
        )

        sensor = self.sensor_module.WiserLTSPowerSensor(
            data,
            9,
            sensor_type="Power",
            name="Power",
            legacy_name="Equipment Power",
        )

        self.assertNotIn("_attr_name", sensor.__dict__)
        self.assertIsNone(getattr(sensor, "_attr_translation_key", None))
        self.assertEqual(sensor._sensor_type, "Equipment Power ")

        energy = self.sensor_module.WiserLTSPowerSensor(
            data,
            9,
            sensor_type="Energy",
            name="Total Energy",
            legacy_name="Equipment Total Energy",
        )
        self.assertEqual(energy._attr_translation_key, "total_energy")
        self.assertEqual(energy._sensor_type, "Equipment Total Energy ")

    def test_equipment_attributes_handle_missing_delivered_energy(self) -> None:
        class OptionalAttributes(SimpleNamespace):
            def __getattr__(self, _name):
                return None

        power = OptionalAttributes(
            active_power=10,
            total_active_power=20,
            current_summation_delivered=None,
        )
        equipment = OptionalAttributes(
            device_type="Other",
            equipment_name="Test equipment",
            power=power,
        )
        sensor = object.__new__(self.sensor_module.WiserEquipmentSensor)
        sensor._device = OptionalAttributes(
            product_identifier="product",
            equipment=equipment,
        )

        attributes = sensor.extra_state_attributes
        self.assertEqual(attributes["equipment_name"], "Test equipment")
        self.assertNotIn("name", attributes)
        self.assertNotIn("energy", attributes)

        power.current_summation_delivered = 0
        self.assertEqual(sensor.extra_state_attributes["energy"], 0)

    def test_new_equipment_attributes_are_exposed(self) -> None:
        class OptionalAttributes(SimpleNamespace):
            def __getattr__(self, _name):
                return None

        power = OptionalAttributes(current_summation_delivered=None)
        equipment = OptionalAttributes(
            available_control_states=["selfManagement", "consumptionForceOff"],
            overview_schedule_id=12,
            stated_power=3600,
            cable_stated_power=7400,
            device_type="SmartPlug",
            power=power,
        )
        sensor = object.__new__(self.sensor_module.WiserEquipmentSensor)
        sensor._device = OptionalAttributes(equipment=equipment)

        attributes = sensor.extra_state_attributes
        self.assertEqual(
            attributes["available_control_states"],
            ["self_management", "consumption_force_off"],
        )
        self.assertEqual(attributes["overview_schedule_id"], 12)
        self.assertEqual(attributes["stated_power"], 3600)
        self.assertNotIn("cable_stated_power", attributes)

        equipment.device_type = "EVSE"
        attributes = sensor.extra_state_attributes
        self.assertEqual(attributes["cable_stated_power"], 7400)
        self.assertNotIn("stated_power", attributes)

    def test_equipment_name_uses_translation_without_changing_unique_id(self) -> None:
        device = SimpleNamespace(id=9)
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(get_by_id=lambda _device_id: device),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
                system=SimpleNamespace(name="WiserHeat123456"),
            )
        )

        sensor = self.sensor_module.WiserEquipmentSensor(data, 9)

        self.assertEqual(sensor._sensor_type, "")
        self.assertEqual(sensor._attr_translation_key, "equipment_power")
        self.assertNotIn("name", self.sensor_module.WiserEquipmentSensor.__dict__)

    def test_equipment_power_uses_native_measurement_metadata(self) -> None:
        device = SimpleNamespace(
            id=9,
            instantaneous_power=45.6,
            equipment=SimpleNamespace(
                power=SimpleNamespace(total_active_power=123.4, active_power=78.9)
            ),
        )
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(get_by_id=lambda _device_id: device),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
                system=SimpleNamespace(name="WiserHeat123456"),
            )
        )

        sensor = self.sensor_module.WiserEquipmentSensor(data, 9)
        sensor.async_write_ha_state = Mock()

        self.assertEqual(sensor.native_value, 123.4)
        self.assertEqual(sensor.state, 123.4)
        self.assertEqual(sensor.native_unit_of_measurement, "W")
        self.assertEqual(sensor._attr_device_class, "power")
        self.assertEqual(sensor._attr_state_class, "measurement")
        self.assertEqual(sensor._attr_entity_category, "diagnostic")
        self.assertNotIn("state", self.sensor_module.WiserEquipmentSensor.__dict__)

        device.equipment.power.total_active_power = None
        sensor._handle_coordinator_update()
        self.assertEqual(sensor.state, 78.9)

        device.equipment.power.active_power = None
        sensor._handle_coordinator_update()
        self.assertEqual(sensor.state, 45.6)

        device.instantaneous_power = 0
        sensor._handle_coordinator_update()
        self.assertEqual(sensor.state, 0)

    def test_equipment_sensor_recovers_from_missing_runtime_data(self) -> None:
        equipment = SimpleNamespace(
            power=SimpleNamespace(total_active_power=123.4)
        )
        device = SimpleNamespace(id=9, equipment=equipment)
        data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(get_by_id=lambda _device_id: device),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
                system=SimpleNamespace(name="WiserHeat123456"),
            ),
        )
        sensor = self.sensor_module.WiserEquipmentSensor(data, 9)

        self.assertTrue(sensor.available)
        self.assertEqual(sensor.native_value, 123.4)

        device.equipment = None
        self.assertFalse(sensor.available)
        self.assertIsNone(sensor.native_value)
        self.assertEqual(sensor.extra_state_attributes, {})

        sensor._device = None
        self.assertFalse(sensor.available)
        self.assertIsNone(sensor.native_value)
        self.assertEqual(sensor.extra_state_attributes, {})

        sensor._device = device
        device.equipment = equipment
        self.assertTrue(sensor.available)
        self.assertEqual(sensor.native_value, 123.4)

    def test_standalone_equipment_sensor_uses_equipment_collection(self) -> None:
        equipment = SimpleNamespace(
            id=21,
            device_id=99,
            device_type="Other",
            equipment_name="Solar inverter",
            product_type="SolarInverter",
            power=SimpleNamespace(total_active_power=2500, active_power=2400),
        )
        collection = SimpleNamespace(
            get_by_id=lambda equipment_id: (
                equipment if equipment_id == equipment.id else None
            )
        )
        data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(
                    get_by_id=lambda _device_id: None,
                    equipments=collection,
                ),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
                system=SimpleNamespace(name="WiserHeat123456"),
            ),
        )

        for device_id in (99, 0):
            with self.subTest(device_id=device_id):
                equipment.device_id = device_id
                sensor = self.sensor_module.WiserEquipmentSensor(
                    data, device_id, equipment_id=equipment.id
                )
                self.assertIsNone(sensor._device)
                self.assertTrue(sensor.available)
                self.assertEqual(sensor.native_value, 2500)
                self.assertEqual(sensor.device_info["name"], "Solar inverter")
                self.assertEqual(sensor.device_info["model"], "SolarInverter")
                self.assertEqual(
                    sensor.device_info["identifiers"],
                    {("wiser", "WiserHeat123456 equipment 21")},
                )

                sensor.async_write_ha_state = Mock()
                sensor._handle_coordinator_update()
                self.assertIsNone(sensor._device)
                self.assertEqual(sensor.device_info["name"], "Solar inverter")

    def test_standalone_powertag_exposes_telemetry_without_a_device(self) -> None:
        equipment = Mock(
            device_type="PTE",
            power=SimpleNamespace(
                active_power=200,
                total_active_power=210,
                current_summation_delivered=2000,
                current_summation_received=1500,
                rms_current=1,
                rms_voltage=230,
            ),
        )
        sensor = object.__new__(self.sensor_module.WiserEquipmentSensor)
        sensor._device = None
        sensor._equipment_id = 21
        sensor._data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(
                    equipments=SimpleNamespace(get_by_id={21: equipment}.get)
                )
            )
        )

        attributes = sensor.extra_state_attributes

        self.assertIsNone(attributes["grid_limit"])
        self.assertIsNone(attributes["grid_limit_uom"])
        self.assertIsNone(attributes["energy_export"])
        self.assertIsNone(attributes["self_consumption"])
        self.assertEqual(attributes["rms_voltage"], 230)
        self.assertEqual(attributes["energy_received"], 1500)
        self.assertEqual(attributes["energy_delivered"], 2000)

    def test_voltage_telemetry_reads_bound_api_method(self) -> None:
        class EquipmentPower(SimpleNamespace):
            def rms_voltage(self):
                return self.voltage

        power = EquipmentPower(
            active_power=306,
            total_active_power=306,
            current_summation_delivered=None,
            current_summation_received=None,
            rms_current=2,
            voltage=234,
        )
        equipment = Mock(device_type="PTE", power=power)
        device = SimpleNamespace(equipment=equipment)
        equipment_sensor = object.__new__(self.sensor_module.WiserEquipmentSensor)
        equipment_sensor._device = device
        voltage_sensor = object.__new__(self.sensor_module.WiserCurrentVoltageSensor)
        voltage_sensor._device = device
        voltage_sensor._sensor_type = "Voltage"

        self.assertEqual(voltage_sensor.state, 234)
        self.assertEqual(
            json.dumps(equipment_sensor.extra_state_attributes["rms_voltage"]), "234"
        )

        equipment.device_type = "EVSE"
        power.voltage = None
        self.assertIsNone(voltage_sensor.state)

    def test_live_equipment_attributes_are_excluded_from_recorder(self) -> None:
        self.assertEqual(
            self.sensor_module.WiserEquipmentSensor._unrecorded_attributes,
            {
                "active_power",
                "energy",
                "energy_delivered",
                "energy_received",
                "rms_current",
                "rms_voltage",
                "total_active_power",
            },
        )


class WiserSystemCircuitStateTest(unittest.TestCase):
    """Tests for normalized heating and hot-water circuit states."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.sensor_module = _load_sensor_module()

    def _sensor(
        self,
        sensor_type: str,
        *,
        heating_state="Off",
        demand_state="Off",
        hot_water_state="Off",
        system=None,
    ):
        heating_channel = SimpleNamespace(
            name="Channel 1",
            percentage_demand=0,
            room_ids=[],
            is_smart_valve_preventing_demand=False,
            heating_relay_status=heating_state,
            demand_on_off_output=demand_state,
        )
        sensor = object.__new__(self.sensor_module.WiserSystemCircuitState)
        sensor._sensor_type = sensor_type
        sensor._device_id = 1
        sensor._data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                heating_channels=SimpleNamespace(
                    get_by_id=lambda _device_id: heating_channel
                ),
                hotwater=SimpleNamespace(current_state=hot_water_state),
                system=system,
            )
        )
        sensor.async_write_ha_state = Mock()
        return sensor

    def test_heating_state_is_normalized(self) -> None:
        sensor = self._sensor("Heating", heating_state="On")

        sensor._handle_coordinator_update()

        self.assertEqual(sensor.native_value, "on")

    def test_unknown_heating_relay_uses_normalized_demand_output(self) -> None:
        sensor = self._sensor(
            "Heating", heating_state="Unknown", demand_state="Off"
        )

        sensor._handle_coordinator_update()

        self.assertEqual(sensor.native_value, "off")

    def test_hot_water_state_is_normalized(self) -> None:
        sensor = self._sensor("Hot Water", hot_water_state="On")

        sensor._handle_coordinator_update()

        self.assertEqual(sensor.native_value, "on")

    def test_unknown_or_unexpected_state_is_not_reported_as_off(self) -> None:
        sensor = self._sensor("Hot Water", hot_water_state="Unknown")

        sensor._handle_coordinator_update()

        self.assertIsNone(sensor.native_value)

    def test_heating_attributes_handle_missing_opentherm_data(self) -> None:
        for system in (
            None,
            SimpleNamespace(opentherm=None),
            SimpleNamespace(
                opentherm=SimpleNamespace(
                    connection_status="Connected",
                    operational_data=None,
                )
            ),
        ):
            with self.subTest(system=system):
                sensor = self._sensor("Heating", system=system)

                self.assertEqual(
                    sensor.extra_state_attributes,
                    {
                        "heating_channel_name": "Channel 1",
                        "percentage_demand": 0,
                        "room_ids": [],
                        "is_smartvalve_preventing_demand": False,
                    },
                )

    def test_circuit_states_use_native_translations(self) -> None:
        files = [
            SOURCE_PATH.parent / "strings.json",
            *(SOURCE_PATH.parent / "translations").glob("*.json"),
        ]

        for path in files:
            with self.subTest(path=path.name):
                sensors = json.loads(path.read_text())["entity"]["sensor"]
                for key in ("heating", "heating_channel", "hot_water"):
                    self.assertNotIn("state", sensors[key])


class WiserBatterySensorAvailabilityTest(unittest.TestCase):
    """Regression tests for battery availability when level text is absent."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.sensor_module = _load_sensor_module()

    def _sensor(
        self,
        *,
        level: str | None,
        voltage: float | None,
        percent: int | None = None,
    ):
        sensor = object.__new__(self.sensor_module.WiserBatterySensor)
        sensor._device = SimpleNamespace(
            battery=SimpleNamespace(
                level=level,
                voltage=voltage,
                percent=percent,
            )
        )
        return sensor

    def test_voltage_keeps_battery_available_when_level_is_unknown(self) -> None:
        sensor = self._sensor(level="Unknown", voltage=3.0)

        self.assertTrue(sensor.available)

    def test_unknown_level_and_voltage_keeps_battery_unavailable(self) -> None:
        sensor = self._sensor(level="Unknown", voltage=None)

        self.assertFalse(sensor.available)

    def test_known_level_keeps_battery_available_without_voltage(self) -> None:
        sensor = self._sensor(level="Normal", voltage=None)

        self.assertTrue(sensor.available)

    def test_missing_level_does_not_break_sensor_setup(self) -> None:
        sensor = self._sensor(level=None, voltage=None)

        self.assertEqual(sensor._get_battery_state(), 0)
        self.assertFalse(sensor.available)

    def test_missing_device_does_not_break_coordinator_refresh(self) -> None:
        sensor = object.__new__(self.sensor_module.WiserBatterySensor)
        sensor._device = None

        self.assertEqual(sensor._get_battery_state(), 0)
        self.assertFalse(sensor.available)

    def test_missing_device_keeps_state_and_registry_properties_safe(self) -> None:
        device = SimpleNamespace(
            product_type="ButtonPanel",
            firmware_version="1.2.3",
            battery=SimpleNamespace(level="Normal", voltage=3.0, percent=100),
        )
        sensor = object.__new__(self.sensor_module.WiserBatterySensor)
        sensor._data = SimpleNamespace()
        sensor._device_id = 7
        sensor._device_product_type = None
        sensor._device_firmware_version = None
        sensor._set_device(device)
        sensor._set_device(None)

        self.assertEqual(sensor.extra_state_attributes, {})
        self.assertEqual(sensor.device_info["model"], "ButtonPanel")
        self.assertEqual(sensor.device_info["sw_version"], "1.2.3")

    def test_battery_lookup_uses_matching_device_type_when_ids_collide(self) -> None:
        light = SimpleNamespace(id=7, product_type="Light")
        button_panel = SimpleNamespace(
            id=7,
            product_type="ButtonPanel",
            battery=SimpleNamespace(level="Normal", voltage=None, percent=100),
        )
        sensor = object.__new__(self.sensor_module.WiserBatterySensor)
        sensor._device_id = 7
        sensor._device_product_type = "ButtonPanel"
        sensor._data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(all=[light, button_panel])
            )
        )

        self.assertIs(sensor._get_battery_device(), button_panel)

    def test_missing_battery_values_are_not_reported(self) -> None:
        device = SimpleNamespace(
            battery=SimpleNamespace(level="Unknown", voltage=None)
        )

        self.assertFalse(self.sensor_module._battery_data_is_reported(device))

    def test_level_or_voltage_reports_battery_data(self) -> None:
        for battery in (
            SimpleNamespace(level="Normal", voltage=None),
            SimpleNamespace(level="Unknown", voltage=3.0),
        ):
            with self.subTest(battery=battery):
                device = SimpleNamespace(battery=battery)
                self.assertTrue(
                    self.sensor_module._battery_data_is_reported(device)
                )

    def test_button_panel_does_not_depend_on_physical_product_type(self) -> None:
        device = SimpleNamespace(
            product_type="DimmableLight",
            number_of_gangs=1,
            events=[],
        )

        self.assertTrue(self.sensor_module._is_button_panel(device))


class WiserUFHMeasuredTemperatureTest(unittest.TestCase):
    """Tests for the UFH controller measured-temperature sensor."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.sensor_module = _load_sensor_module()

    def test_measured_temperature_uses_ufh_device_value(self) -> None:
        sensor = object.__new__(self.sensor_module.WiserLTSTempSensor)
        sensor._lts_sensor_type = "ufh_measured_temp"
        sensor._sensor_type = "UFH Measured Temperature"
        sensor._device_id = 42
        sensor._data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(
                    get_by_id=lambda device_id: SimpleNamespace(
                        current_temperature=21.5
                    )
                )
            )
        )
        sensor.async_write_ha_state = lambda: None

        sensor._handle_coordinator_update()

        self.assertEqual(sensor.native_value, 21.5)


class WiserLTSOpenthermSensorDeviceTest(unittest.TestCase):
    """Tests for OpenTherm LTS sensor device assignment."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.sensor_module = _load_sensor_module()

    def test_opentherm_sensor_belongs_to_physical_hub(self) -> None:
        sensor = object.__new__(self.sensor_module.WiserLTSOpenthermSensor)
        sensor._data = object()

        self.assertEqual(sensor.device_info, {"identifiers": {("wiser", "hub")}})

    def test_flame_statistics_is_not_exposed_as_raw_slave_status(self) -> None:
        sensor = object.__new__(self.sensor_module.WiserLTSOpenthermSensor)
        sensor._lts_sensor_type = "opentherm_flow_temp"
        sensor._data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(
                    opentherm=SimpleNamespace(
                        ch1_flow_enabled=False,
                        connection_status="Connected",
                        operational_data=SimpleNamespace(
                            ch_pressure_bar=1.2,
                            json_data={},
                            slave_status=8,
                        ),
                    )
                )
            )
        )

        attributes = sensor.extra_state_attributes

        self.assertEqual(attributes["ch_pressure_bar"], 1.2)
        self.assertNotIn("flame_statistics", attributes)


class WiserOpenThermModulationTest(unittest.TestCase):
    """Regression tests for the OpenTherm percentage sensor."""

    @classmethod
    def setUpClass(cls):
        cls.sensor_module = _load_sensor_module()

    def setUp(self):
        self.raw = {}
        self.opentherm = SimpleNamespace(
            operational_data=SimpleNamespace(json_data=self.raw),
            enabled=True,
            connection_status="Connected",
        )
        self.data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(name="WiserHeat058A52", opentherm=self.opentherm),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
            ),
        )
        self.sensor = self.sensor_module.WiserOpenThermAttributeSensor(
            self.data, "relative_modulation_level"
        )
        self.sensor.async_write_ha_state = Mock()

    def test_reads_zero_and_fractional_percentages(self):
        for raw, expected in ((0, 0), (1, 0.1), (333, 33.3), (1000, 100)):
            with self.subTest(raw=raw):
                self.raw["RelativeModulationLevel"] = raw
                self.sensor._handle_coordinator_update()
                self.assertEqual(self.sensor.native_value, expected)
                self.assertEqual(self.sensor.state, expected)
        self.assertEqual(self.sensor.async_write_ha_state.call_count, 4)

    def test_absent_or_invalid_readings_are_unknown_not_zero(self):
        self.sensor._handle_coordinator_update()
        self.assertIsNone(self.sensor.native_value)
        for raw in (None, True, "0", -1, 1001, float("nan"), float("inf")):
            with self.subTest(raw=raw):
                self.raw["RelativeModulationLevel"] = raw
                self.sensor._handle_coordinator_update()
                self.assertIsNone(self.sensor.native_value)

    def test_sensor_metadata_and_hub_assignment(self):
        self.assertEqual(self.sensor.native_unit_of_measurement, "%")
        self.assertEqual(self.sensor.state_class, "measurement")
        self.assertEqual(self.sensor.icon, "mdi:fire")
        self.assertIsNone(getattr(self.sensor, "device_class", None))
        self.assertEqual(
            self.sensor._attr_translation_key, "relative_modulation_level"
        )
        self.assertEqual(self.sensor._sensor_type, "relative_modulation_level")
        self.assertNotIn("_attr_name", self.sensor.__dict__)
        self.assertEqual(self.sensor.device_info, {"identifiers": {("wiser", "hub")}})

    def test_unavailable_when_disconnected_disabled_or_coordinator_fails(self):
        self.assertTrue(self.sensor.available)
        self.opentherm.connection_status = "Disconnected"
        self.assertFalse(self.sensor.available)
        self.opentherm.connection_status = "Connected"
        self.opentherm.enabled = False
        self.assertFalse(self.sensor.available)
        self.opentherm.enabled = True
        self.data.last_update_success = False
        self.assertFalse(self.sensor.available)

class WiserOpenThermAttributeSensorTest(unittest.TestCase):
    """Tests for opt-in OpenTherm attribute entities."""

    @classmethod
    def setUpClass(cls):
        cls.sensor_module = _load_sensor_module()

    def setUp(self):
        self.opentherm = SimpleNamespace(
            operational_data=SimpleNamespace(ch_pressure_bar=1.2, json_data={}),
            json_data={},
            enabled=True,
            connection_status="Connected",
        )
        self.data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(name="WiserHeat058A52", opentherm=self.opentherm),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
            ),
        )
        self.sensor = self.sensor_module.WiserOpenThermAttributeSensor(
            self.data, "ch_pressure_bar"
        )
        self.sensor.async_write_ha_state = Mock()

    def test_reads_selected_attribute_with_measurement_metadata(self):
        self.sensor._handle_coordinator_update()

        self.assertEqual(self.sensor.native_value, 1.2)
        self.assertEqual(self.sensor.native_unit_of_measurement, "bar")
        self.assertEqual(self.sensor.device_class, "pressure")
        self.assertEqual(self.sensor.state_class, "measurement")
        self.assertEqual(self.sensor._attr_translation_key, "ch_pressure_bar")
        self.assertEqual(self.sensor._sensor_type, "opentherm_ch_pressure_bar")
        self.assertEqual(self.sensor.device_info, {"identifiers": {("wiser", "hub")}})

    def test_connection_sensor_remains_available_when_disconnected(self):
        sensor = self.sensor_module.WiserOpenThermAttributeSensor(
            self.data, "ch_pressure_bar"
        )
        self.opentherm.connection_status = "Disconnected"
        self.assertFalse(sensor.available)

        connection = self.sensor_module.WiserOpenThermAttributeSensor(
            self.data, "connection_status"
        )
        self.assertTrue(connection.available)
        self.assertEqual(connection._attr_entity_category, "diagnostic")

    def test_delta_t_has_temperature_measurement_metadata(self):
        self.opentherm.operational_data.ch_flow_temperature = 42.4
        self.opentherm.operational_data.ch_return_temperature = 35.1
        delta_t = self.sensor_module.WiserOpenThermAttributeSensor(
            self.data, "delta_t"
        )
        delta_t.async_write_ha_state = Mock()

        delta_t._handle_coordinator_update()

        self.assertEqual(delta_t.native_value, 7.3)
        self.assertEqual(delta_t.native_unit_of_measurement, "°C")
        self.assertEqual(delta_t.device_class, "temperature")
        self.assertEqual(delta_t.state_class, "measurement")
        self.assertEqual(delta_t.icon, "mdi:delta")
        self.assertEqual(delta_t._sensor_type, "opentherm_delta_t")

    def test_additional_boiler_readings_have_native_metadata(self):
        readings = {
            "boiler_exhaust_temperature": (28, "°C", "temperature", "mdi:smoke"),
            "maximum_capacity_kw": (30, "kW", "power", "mdi:gas-burner"),
            "minimum_modulation_level": (27, "%", None, "mdi:percent"),
        }
        for key, (value, unit, device_class, icon) in readings.items():
            with self.subTest(key=key):
                setattr(self.opentherm.operational_data, key, value)
                sensor = self.sensor_module.WiserOpenThermAttributeSensor(
                    self.data, key
                )
                sensor.async_write_ha_state = Mock()

                sensor._handle_coordinator_update()

                self.assertEqual(sensor.native_value, value)
                self.assertEqual(sensor.native_unit_of_measurement, unit)
                self.assertEqual(sensor.device_class, device_class)
                self.assertEqual(sensor.state_class, "measurement")
                self.assertEqual(sensor.icon, icon)

    def test_estimated_boiler_output_uses_capacity_and_modulation(self):
        self.opentherm.operational_data.json_data = {
            "MaximumCapacityKw": 30,
            "MinimumModulationLevel": 27,
            "RelativeModulationLevel": 52,
            "SlaveStatus": 8,
        }
        sensor = self.sensor_module.WiserOpenThermAttributeSensor(
            self.data, "estimated_boiler_output"
        )
        sensor.async_write_ha_state = Mock()

        sensor._handle_coordinator_update()

        self.assertEqual(sensor.native_value, 9.24)
        self.assertEqual(sensor.native_unit_of_measurement, "kW")
        self.assertEqual(sensor.device_class, "power")
        self.assertEqual(sensor.state_class, "measurement")
        self.assertEqual(sensor.icon, "mdi:gas-burner")

        self.opentherm.operational_data.json_data["SlaveStatus"] = 0
        sensor._handle_coordinator_update()
        self.assertEqual(sensor.native_value, 0)

    def test_coprocessor_fields_are_diagnostic_sensors(self):
        self.opentherm.json_data = {
            "CoprocessorVersion": "2.0.31",
            "CoprocessorUpdateStatus": "Success",
        }
        for key, expected, icon in (
            ("coprocessor_version", "2.0.31", "mdi:chip"),
            ("coprocessor_update_status", "success", "mdi:update"),
        ):
            with self.subTest(key=key):
                sensor = self.sensor_module.WiserOpenThermAttributeSensor(
                    self.data, key
                )
                sensor.async_write_ha_state = Mock()
                sensor._handle_coordinator_update()

                self.assertEqual(sensor.native_value, expected)
                self.assertEqual(sensor._attr_entity_category, "diagnostic")
                self.assertIsNone(sensor.state_class)
                self.assertEqual(sensor.icon, icon)

                self.opentherm.connection_status = "Disconnected"
                self.assertTrue(sensor.available)
                self.opentherm.connection_status = "Connected"


class WiserOpenThermFlameStatisticsSensorTest(unittest.TestCase):
    """Tests for the optional daily flame-runtime entity."""

    @classmethod
    def setUpClass(cls):
        cls.sensor_module = _load_sensor_module()

    def test_metadata_identity_and_runtime_conversion(self):
        data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(name="WiserHeat058A52"),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
            ),
        )
        sensor = self.sensor_module.WiserOpenThermFlameStatisticsSensor(data)
        sensor.async_write_ha_state = Mock()
        sensor._history_coordinator = SimpleNamespace(
            last_update_success=True,
            data=SimpleNamespace(seconds_matched=5400),
        )

        sensor._handle_history_update()

        self.assertEqual(sensor.native_value, 1.5)
        self.assertEqual(sensor._attr_native_unit_of_measurement, "h")
        self.assertEqual(sensor._attr_device_class, "duration")
        self.assertEqual(sensor._attr_state_class, "measurement")
        self.assertEqual(sensor._attr_translation_key, "flame_statistics")
        self.assertEqual(sensor._sensor_type, "opentherm_flame_statistics")
        self.assertEqual(sensor.device_info, {"identifiers": {("wiser", "hub")}})
        self.assertTrue(sensor.available)


class WiserOpenThermAttributeBinarySensorTest(unittest.TestCase):
    """Tests for boolean OpenTherm attributes exposed as binary sensors."""

    @classmethod
    def setUpClass(cls):
        cls.binary_sensor_module = _load_binary_sensor_module()

    def setUp(self):
        self.opentherm = SimpleNamespace(
            ch1_flow_enabled=False,
            operational_data=SimpleNamespace(json_data={}),
            enabled=True,
            connection_status="Connected",
        )
        self.data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(
                    name="WiserHeat058A52", opentherm=self.opentherm
                ),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
            ),
        )
        self.sensor = (
            self.binary_sensor_module.WiserOpenThermAttributeBinarySensor(
                self.data, "ch1_flow_enabled"
            )
        )
        self.sensor.async_write_ha_state = Mock()

    def test_reads_boolean_attribute_and_uses_hub_device(self):
        self.assertFalse(self.sensor.is_on)

        self.sensor._handle_coordinator_update()
        self.assertFalse(self.sensor.is_on)

        self.opentherm.ch1_flow_enabled = True
        self.sensor._handle_coordinator_update()
        self.assertTrue(self.sensor.is_on)
        self.assertEqual(self.sensor._attr_translation_key, "ch1_flow_enabled")
        self.assertEqual(
            self.sensor.device_info, {"identifiers": {("wiser", "hub")}}
        )

    def test_unavailable_when_opentherm_disconnects(self):
        self.assertTrue(self.sensor.available)
        self.opentherm.connection_status = "Disconnected"
        self.assertFalse(self.sensor.available)

    def test_slave_status_flag_uses_running_device_class(self):
        self.binary_sensor_module.opentherm_sensor_value = (
            lambda opentherm, _key: bool(opentherm.operational_data.slave_status & 4)
        )
        self.opentherm.operational_data.slave_status = 4
        sensor = self.binary_sensor_module.WiserOpenThermAttributeBinarySensor(
            self.data, "hot_water_active"
        )
        sensor.async_write_ha_state = Mock()

        sensor._handle_coordinator_update()

        self.assertTrue(sensor.is_on)
        self.assertEqual(sensor._attr_device_class, "running")

    def test_capability_flag_is_a_diagnostic_entity(self):
        sensor = self.binary_sensor_module.WiserOpenThermAttributeBinarySensor(
            self.data, "boiler_ch_max_setpoint_read_write"
        )

        self.assertEqual(sensor._attr_entity_category, "diagnostic")


class WiserSmokeAlarmStatusSensorTest(unittest.TestCase):
    """Tests for smoke-alarm status fields exposed by the API."""

    @classmethod
    def setUpClass(cls):
        cls.binary_sensor_module = _load_binary_sensor_module()
        cls.sensor_module = _load_sensor_module()

    def setUp(self):
        self.device = SimpleNamespace(
            ac_mains=True,
            test_mode=False,
            hush_mode=True,
            report_count=42,
            product_type="SmokeAlarmDevice",
            firmware_version="1.0",
        )
        self.data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(get_by_id=lambda _device_id: self.device),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
                system=SimpleNamespace(name="WiserHeat123456"),
            ),
        )

    def test_reads_ac_mains_state(self):
        sensor = self.binary_sensor_module.WiserACMains(
            self.data, 7, "AC Mains"
        )
        sensor.async_write_ha_state = Mock()

        self.assertTrue(sensor.is_on)
        self.assertEqual(sensor._attr_device_class, "power")

        self.device.ac_mains = False
        sensor._handle_coordinator_update()

        self.assertFalse(sensor.is_on)
        sensor.async_write_ha_state.assert_called_once_with()

    def test_reads_test_mode_state(self):
        sensor = self.binary_sensor_module.WiserTestMode(
            self.data, 7, "Test Mode"
        )

        self.assertFalse(sensor.is_on)
        self.assertEqual(sensor._attr_icon, "mdi:test-tube")

    def test_reads_hush_mode_state(self):
        sensor = self.binary_sensor_module.WiserHushMode(
            self.data, 7, "Hush Mode"
        )

        self.assertTrue(sensor.is_on)
        self.assertEqual(sensor._attr_icon, "mdi:volume-off")

    def test_reads_report_count_and_refreshes(self):
        sensor = self.sensor_module.WiserSmokeAlarmReportCountSensor(
            self.data, 7
        )
        sensor.async_write_ha_state = Mock()

        self.assertEqual(sensor.native_value, 42)
        self.assertEqual(sensor._attr_entity_category, "diagnostic")
        self.assertEqual(sensor._attr_icon, "mdi:counter")
        self.assertEqual(sensor.unique_id, "physical-sensor-7-report_count")

        self.device.report_count = 43
        sensor._handle_coordinator_update()

        self.assertEqual(sensor.native_value, 43)
        sensor.async_write_ha_state.assert_called_once_with()


class WiserDeviceReceptionSensorTest(unittest.TestCase):
    """Tests for numeric Zigbee signal strength and link quality sensors."""

    @classmethod
    def setUpClass(cls):
        cls.sensor_module = _load_sensor_module()

    def setUp(self):
        self.device = SimpleNamespace(
            product_type="iTRV",
            firmware_version="1.0",
            signal=SimpleNamespace(
                controller_reception_rssi=-72,
                controller_reception_lqi=148,
            ),
        )
        self.data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(get_by_id=lambda _device_id: self.device),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
                system=SimpleNamespace(name="WiserHeat123456"),
            ),
        )

    def test_signal_strength_reports_rssi_in_dbm(self):
        sensor = self.sensor_module.WiserDeviceReceptionSensor(
            self.data, 7, "signal_strength"
        )

        self.assertEqual(sensor.native_value, -72)
        self.assertNotIn("_attr_translation_key", sensor.__dict__)
        self.assertNotIn("_attr_name", sensor.__dict__)
        self.assertEqual(sensor._attr_device_class, "signal_strength")
        self.assertEqual(sensor._attr_native_unit_of_measurement, "dBm")
        self.assertEqual(sensor._attr_state_class, "measurement")
        self.assertEqual(sensor._attr_entity_category, "diagnostic")
        self.assertFalse(sensor._attr_entity_registry_enabled_default)
        self.assertEqual(sensor.unique_id, "physical-sensor-7-signal_strength")

    def test_link_quality_reports_lqi_without_unit(self):
        sensor = self.sensor_module.WiserDeviceReceptionSensor(
            self.data, 7, "link_quality"
        )

        self.assertEqual(sensor.native_value, 148)
        self.assertEqual(sensor._attr_translation_key, "link_quality")
        self.assertFalse(hasattr(sensor, "_attr_device_class"))
        self.assertFalse(hasattr(sensor, "_attr_native_unit_of_measurement"))
        self.assertEqual(sensor._attr_state_class, "measurement")
        self.assertEqual(sensor._attr_entity_category, "diagnostic")
        self.assertFalse(sensor._attr_entity_registry_enabled_default)
        self.assertEqual(sensor.unique_id, "physical-sensor-7-link_quality")

    def test_values_refresh_on_coordinator_update(self):
        sensors = [
            self.sensor_module.WiserDeviceReceptionSensor(self.data, 7, key)
            for key in self.sensor_module.DEVICE_RECEPTION_SENSOR_TYPES
        ]
        for sensor in sensors:
            sensor.async_write_ha_state = Mock()

        self.device.signal.controller_reception_rssi = -60
        self.device.signal.controller_reception_lqi = 200
        for sensor in sensors:
            sensor._handle_coordinator_update()
            sensor.async_write_ha_state.assert_called_once_with()

        self.assertEqual([s.native_value for s in sensors], [-60, 200])

    def test_missing_reception_data_is_unknown(self):
        # aioWiserHeatAPI falls back to 0 for both values when the hub has no
        # ReceptionOfController block, and to None when a field is missing.
        for rssi, lqi in ((0, 0), (None, None)):
            self.device.signal.controller_reception_rssi = rssi
            self.device.signal.controller_reception_lqi = lqi
            for key in self.sensor_module.DEVICE_RECEPTION_SENSOR_TYPES:
                with self.subTest(rssi=rssi, key=key):
                    sensor = self.sensor_module.WiserDeviceReceptionSensor(
                        self.data, 7, key
                    )
                    self.assertIsNone(sensor.native_value)
                    self.assertTrue(sensor.available)

    def test_zero_lqi_with_real_rssi_is_reported(self):
        self.device.signal.controller_reception_lqi = 0

        sensor = self.sensor_module.WiserDeviceReceptionSensor(
            self.data, 7, "link_quality"
        )

        self.assertEqual(sensor.native_value, 0)

    def test_removed_device_is_unavailable(self):
        sensor = self.sensor_module.WiserDeviceReceptionSensor(
            self.data, 7, "signal_strength"
        )
        sensor.async_write_ha_state = Mock()
        self.data.wiserhub.devices.get_by_id = lambda _device_id: None

        sensor._handle_coordinator_update()

        self.assertIsNone(sensor.native_value)
        self.assertFalse(sensor.available)

    def test_reception_sensor_names_are_translated(self):
        component = SOURCE_PATH.parent
        for path in [component / "strings.json"] + sorted(
            (component / "translations").glob("*.json")
        ):
            sensors = json.loads(path.read_text(encoding="utf-8"))["entity"][
                "sensor"
            ]
            for key in self.sensor_module.DEVICE_RECEPTION_SENSOR_TYPES:
                with self.subTest(file=path.name, key=key):
                    if key == "signal_strength":
                        self.assertNotIn(key, sensors)
                    else:
                        self.assertTrue(sensors[key]["name"])


class WiserHubDiagnosticSensorTest(unittest.TestCase):
    """Exercise the Gen 1 diagnostic sensors without contacting a hub."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.module = _load_sensor_module()

    def setUp(self) -> None:
        self.health = {}
        self.raw = {
            "Network": {
                "HealthCheckStats": self.health,
                "Station": {"Channel": 11, "SSID": "private"},
                "TcpStats_SinceBoot": {"StackRespawns_Count": 3},
            },
            "Status": {
                "uptime": 106205,
                "freeHeap": 63240,
                "lowestFreeHeap": 65536,
                "lastResetReason": "SOFT_RST",
            },
        }
        self.data = SimpleNamespace(
            hub_version=1,
            last_update_success=True,
            wiserhub=SimpleNamespace(
                raw_hub_data=self.raw,
                system=SimpleNamespace(name="TestHub"),
                rooms=SimpleNamespace(get_by_device_id=lambda _: None),
            ),
        )
        self.entities = {
            e._key: e for e in self.module._hub_diagnostic_sensors(self.data)
        }

    def test_registration(self) -> None:
        """Use opt-in, per-hub diagnostics and skip other generations."""
        self.assertEqual(len(self.entities), 27)
        self.assertEqual(len({e._sensor_type for e in self.entities.values()}), 27)
        for key, sensor in self.entities.items():
            self.assertEqual(sensor._attr_entity_category, "diagnostic")
            self.assertFalse(sensor._attr_entity_registry_enabled_default)
            with patch.object(self.module, "get_unique_id") as unique_id:
                self.assertIs(sensor.unique_id, unique_id.return_value)
                unique_id.assert_called_once_with(
                    self.data, "sensor", f"hub_diagnostic_{key}", 0
                )
        for generation in (0, 2, 3, None):
            self.data.hub_version = generation
            self.assertEqual(self.module._hub_diagnostic_sensors(self.data), [])

    def test_registry_toggle_matches_uuid_unique_ids(self) -> None:
        """Enable/disable existing diagnostics identified by UUID unique ID."""
        module = self.module
        def unique_id(_data, device_type, entity_type, device_id):
            return f"uuid-{device_type}-{entity_type}-{device_id}"

        diagnostic_id = unique_id(
            self.data, "sensor", "hub_diagnostic_uptime", 0
        )
        other_id = unique_id(self.data, "sensor", "hub_wifi_channel", 0)
        for enabled, disabled_by, expected in (
            (True, "integration", None),
            (False, None, "integration"),
            # A user-disabled entity stays disabled when the option turns on.
            (True, "user", "user"),
        ):
            entries = [
                SimpleNamespace(
                    domain="sensor", unique_id=diagnostic_id,
                    entity_id="sensor.diagnostic", disabled_by=disabled_by,
                ),
                SimpleNamespace(
                    domain="sensor", unique_id=other_id,
                    entity_id="sensor.other", disabled_by=disabled_by,
                ),
            ]
            registry = Mock()
            with (
                patch.object(module, "get_unique_id", unique_id),
                patch.object(module.er, "async_get", return_value=registry),
                patch.object(
                    module.er,
                    "async_entries_for_config_entry",
                    return_value=entries,
                ),
            ):
                module._sync_diagnostic_entity_registry(
                    Mock(), SimpleNamespace(entry_id="entry"), self.data, enabled
                )
            if expected == disabled_by:
                registry.async_update_entity.assert_not_called()
            else:
                registry.async_update_entity.assert_called_once_with(
                    "sensor.diagnostic", disabled_by=expected
                )

    def test_independent_check_counters(self) -> None:
        """A failed check must never reduce the successful count."""
        for stem in ("InternalPing", "ExternalPing", "DnsResolutionTest"):
            for passed, failed, expected, total in (
                (1746, 13, 1746, 1759), (1749, 18, 1749, 1767),
                (3, 5, 3, 8), (0, 0, 0, 0), (4, None, 4, None),
                (4, False, 4, None), (True, 2, None, None), (-1, 1, None, None),
            ):
                with self.subTest(stem=stem, passed=passed, failed=failed):
                    self.health[stem + "_Count"] = passed
                    self.health[stem + "Failed_Count"] = failed
                    for suffix, wanted in (("Success_Count", expected), ("_Count", total)):
                        sensor = self.entities[stem + suffix]
                        sensor.async_write_ha_state = Mock()
                        sensor._handle_coordinator_update()
                        sensor.async_write_ha_state.assert_called_once_with()
                        self.assertEqual(sensor.native_value, wanted)
                        self.assertEqual(sensor._attr_state_class, "total_increasing")

    def test_counter_reset_and_recovery(self) -> None:
        """Report a counter dropping after a hub reboot, then recovering."""
        sensor = self.entities["ReconnectionFix_Count"]
        sensor.async_write_ha_state = Mock()
        for value in (325, 2, 3):
            self.health["ReconnectionFix_Count"] = value
            sensor._handle_coordinator_update()
            self.assertEqual(sensor.native_value, value)
            self.assertTrue(sensor.available)
        # A failed poll marks the entity unavailable; the next good
        # poll publishes the fresh counter without stale state.
        self.data.last_update_success = False
        sensor._handle_coordinator_update()
        self.assertFalse(sensor.available)
        self.data.last_update_success = True
        self.health["ReconnectionFix_Count"] = 4
        sensor._handle_coordinator_update()
        self.assertTrue(sensor.available)
        self.assertEqual(sensor.native_value, 4)

    def test_uptime_state_converts_seconds_to_hours(self) -> None:
        """Selecting hours must report 1 h for 3600 s, not 3600 h."""
        sensor = self.entities["uptime"]
        sensor._state = 3600
        self.assertEqual(sensor.state, 3600)
        sensor._attr_suggested_unit_of_measurement = "h"
        self.assertEqual(sensor.state, 1)
        self.assertEqual(sensor.native_value, 3600)

    def test_free_heap_state_converts_bytes_to_kibibytes(self) -> None:
        """Selecting KiB must report 64 KiB for 65536 B, not 65536 KiB."""
        for key in ("freeHeap", "lowestFreeHeap"):
            with self.subTest(key=key):
                sensor = self.entities[key]
                sensor._state = 65536
                self.assertEqual(sensor.state, 65536)
                sensor._attr_suggested_unit_of_measurement = "KiB"
                self.assertEqual(sensor.state, 64)
                self.assertEqual(sensor.native_value, 65536)

    def test_snapshot_and_unavailability(self) -> None:
        """Keep missing diagnostics unknown and propagate coordinator failure."""
        self.assertEqual(self.entities["Channel"].native_value, 11)
        self.assertNotIn("SSID", self.entities)
        self.assertEqual(self.entities["StackRespawns_Count"].native_value, 3)
        self.assertEqual(self.entities["lastResetReason"].native_value, "SOFT_RST")
        self.assertEqual(self.entities["freeHeap"]._attr_native_unit_of_measurement, "B")
        self.assertEqual(self.entities["uptime"]._attr_native_unit_of_measurement, "s")
        for invalid in (0, 15, False, "11"):
            self.raw["Network"]["Station"]["Channel"] = invalid
            self.assertIsNone(self.entities["Channel"]._read_field())
        self.data.wiserhub.raw_hub_data = {"Network": None}
        self.data.last_update_success = False
        for sensor in self.entities.values():
            self.assertIsNone(sensor._read_field())
            self.assertFalse(sensor.available)


class WiserHubWifiSignalSensorTest(unittest.TestCase):
    """Tests for the hub's numeric Wi-Fi diagnostic sensor."""

    @classmethod
    def setUpClass(cls):
        cls.sensor_module = _load_sensor_module()

    def setUp(self):
        self.data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(
                    name="WiserHeat123456",
                    signal=SimpleNamespace(controller_reception_rssi=-55),
                ),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
            ),
        )

    def test_reports_wifi_rssi_with_diagnostic_measurement_metadata(self):
        sensor = self.sensor_module.WiserHubWifiSignalSensor(self.data)

        self.assertEqual(sensor.native_value, -55)
        self.assertNotIn("_attr_translation_key", vars(sensor))
        self.assertNotIn("_attr_name", vars(sensor))
        self.assertEqual(sensor._attr_device_class, "signal_strength")
        self.assertEqual(sensor._attr_native_unit_of_measurement, "dBm")
        self.assertEqual(sensor._attr_state_class, "measurement")
        self.assertEqual(sensor._attr_entity_category, "diagnostic")
        self.assertFalse(sensor._attr_entity_registry_enabled_default)
        self.assertEqual(sensor.device_info, {"identifiers": {("wiser", "hub")}})
        with patch.object(self.sensor_module, "get_unique_id") as unique_id:
            self.assertIs(sensor.unique_id, unique_id.return_value)
            unique_id.assert_called_once_with(
                self.data, "sensor", "wifi_signal_strength", 0
            )

    def test_missing_wifi_data_is_unknown(self):
        for signal in (
            None,
            SimpleNamespace(),
            SimpleNamespace(controller_reception_rssi=None),
            SimpleNamespace(controller_reception_rssi=0),
        ):
            with self.subTest(signal=signal):
                self.data.wiserhub.system.signal = signal
                sensor = self.sensor_module.WiserHubWifiSignalSensor(self.data)
                self.assertIsNone(sensor.native_value)
                self.assertTrue(sensor.available)

    def test_updates_from_replaced_hub_and_recovers_after_missing_reading(self):
        sensor = self.sensor_module.WiserHubWifiSignalSensor(self.data)
        sensor.async_write_ha_state = Mock()

        for rssi, expected in ((-65, -65), (0, None), (-48, -48)):
            with self.subTest(rssi=rssi):
                self.data.wiserhub.system = SimpleNamespace(
                    signal=SimpleNamespace(controller_reception_rssi=rssi)
                )
                sensor.async_write_ha_state.reset_mock()
                sensor._handle_coordinator_update()
                self.assertEqual(sensor.native_value, expected)
                sensor.async_write_ha_state.assert_called_once_with()

    def test_hub_connection_failure_makes_sensor_unavailable_until_recovery(self):
        sensor = self.sensor_module.WiserHubWifiSignalSensor(self.data)

        self.data.last_update_success = False
        self.assertFalse(sensor.available)
        self.data.last_update_success = True
        self.assertTrue(sensor.available)

    def test_wifi_sensor_name_uses_native_device_class(self):
        component = SOURCE_PATH.parent
        for path in [component / "strings.json"] + sorted(
            (component / "translations").glob("*.json")
        ):
            with self.subTest(file=path.name):
                sensors = json.loads(path.read_text(encoding="utf-8"))["entity"]["sensor"]
                self.assertNotIn("wifi_signal_strength", sensors)


class WiserDeviceReceptionSensorSetupTest(unittest.IsolatedAsyncioTestCase):
    """Exercise reception sensor creation through the platform setup entry point."""

    @classmethod
    def setUpClass(cls):
        cls.sensor_module = _load_sensor_module()

    @staticmethod
    def _device(device_id, product_type="iTRV"):
        """Build a physical device or channel view with reception telemetry."""
        return SimpleNamespace(
            id=device_id,
            product_type=product_type,
            firmware_version="1.0",
            signal=SimpleNamespace(
                displayed_signal_strength="Good",
                controller_reception_rssi=-72,
                controller_reception_lqi=148,
            ),
        )

    async def _setup_sensors(self, devices):
        """Run platform setup and return the entities passed to Home Assistant."""
        devices_by_id = {device.id: device for device in devices}
        data = SimpleNamespace(
            last_update_success=True,
            async_add_listener=Mock(return_value=Mock()),
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(
                    all=devices,
                    get_by_id=devices_by_id.get,
                    smartplugs=None,
                    power_tags=None,
                    smokealarms=SimpleNamespace(all=[]),
                    smartvalves=SimpleNamespace(all=[]),
                    heating_actuators=None,
                ),
                rooms=SimpleNamespace(
                    all=[], get_by_device_id=lambda _device_id: None
                ),
                system=SimpleNamespace(
                    name="WiserHeat123456",
                    opentherm=None,
                    signal=SimpleNamespace(
                        displayed_signal_strength="Good",
                        controller_reception_rssi=-55,
                    ),
                ),
                heating_channels=None,
                hotwater=None,
            ),
        )
        hass = SimpleNamespace(data={"wiser": {"entry-id": {"data": data}}})
        config_entry = SimpleNamespace(
            entry_id="entry-id", options={}, async_on_unload=Mock()
        )
        add_entities = Mock()

        with patch.object(
            self.sensor_module, "opentherm_is_detected", return_value=False
        ):
            await self.sensor_module.async_setup_entry(
                hass, config_entry, add_entities
            )

        add_entities.assert_called_once()
        entities, update_before_add = add_entities.call_args.args
        self.assertTrue(update_before_add)
        return entities

    async def test_creates_both_reception_sensors_for_each_physical_device(self):
        entities = await self._setup_sensors(
            [self._device(7), self._device(8, "RoomStat")]
        )
        reception_sensors = [
            entity for entity in entities
            if isinstance(entity, self.sensor_module.WiserDeviceReceptionSensor)
        ]

        self.assertCountEqual(
            [(sensor._device_id, sensor._sensor_type) for sensor in reception_sensors],
            [(7, "signal_strength"), (7, "link_quality"),
             (8, "signal_strength"), (8, "link_quality")],
        )
        self.assertEqual(len({sensor.unique_id for sensor in reception_sensors}), 4)
        wifi_sensors = [
            entity for entity in entities
            if isinstance(entity, self.sensor_module.WiserHubWifiSignalSensor)
        ]
        self.assertEqual(len(wifi_sensors), 1)
        self.assertEqual(wifi_sensors[0].native_value, -55)

    async def test_multi_gang_device_gets_one_pair_and_one_text_signal_sensor(self):
        entities = await self._setup_sensors(
            [self._device(7, "DimmableLight"), self._device(7, "DimmableLight")]
        )
        reception_sensors = [
            entity for entity in entities
            if isinstance(entity, self.sensor_module.WiserDeviceReceptionSensor)
        ]
        text_sensors = [
            entity for entity in entities
            if isinstance(entity, self.sensor_module.WiserDeviceSignalSensor)
        ]

        self.assertCountEqual(
            [(sensor._device_id, sensor._sensor_type) for sensor in reception_sensors],
            [(7, "signal_strength"), (7, "link_quality")],
        )
        self.assertCountEqual([sensor._device_id for sensor in text_sensors], [0, 7])

    async def test_hub_without_zigbee_devices_gets_wifi_and_text_signal_sensors(self):
        entities = await self._setup_sensors([])

        self.assertFalse(any(
            isinstance(entity, self.sensor_module.WiserDeviceReceptionSensor)
            for entity in entities
        ))
        text_sensors = [
            entity for entity in entities
            if isinstance(entity, self.sensor_module.WiserDeviceSignalSensor)
        ]
        self.assertEqual([sensor._device_id for sensor in text_sensors], [0])
        wifi_sensors = [
            entity for entity in entities
            if isinstance(entity, self.sensor_module.WiserHubWifiSignalSensor)
        ]
        self.assertEqual(len(wifi_sensors), 1)
        self.assertEqual(wifi_sensors[0].native_value, -55)


class WiserEquipmentBinarySensorTest(unittest.TestCase):
    """Tests for binary sensors backed by optional equipment data."""

    @classmethod
    def setUpClass(cls):
        cls.binary_sensor_module = _load_binary_sensor_module()

    def setUp(self):
        self.equipment = SimpleNamespace(controllable=True, pcm_mode=False)
        self.device = SimpleNamespace(
            id=9,
            equipment=self.equipment,
            product_type="SmartPlug",
            firmware_version="1.0",
        )
        self.data = SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(get_by_id=lambda _device_id: self.device),
                rooms=SimpleNamespace(get_by_device_id=lambda _device_id: None),
                system=SimpleNamespace(name="WiserHeat123456"),
            ),
        )
        self.sensor = self.binary_sensor_module.WiserEquipment(
            self.data, 9, "Controllable", "equipment"
        )
        self.sensor.async_write_ha_state = Mock()

    def test_becomes_unavailable_and_recovers_with_equipment_data(self):
        self.assertTrue(self.sensor.available)
        self.assertTrue(self.sensor.is_on)

        self.device.equipment = None
        self.sensor._handle_coordinator_update()
        self.assertFalse(self.sensor.available)
        self.assertIsNone(self.sensor.is_on)

        self.device.equipment = self.equipment
        self.sensor._handle_coordinator_update()
        self.assertTrue(self.sensor.available)
        self.assertTrue(self.sensor.is_on)

    def test_handles_device_temporarily_disappearing(self):
        self.device = None

        self.sensor._handle_coordinator_update()

        self.assertFalse(self.sensor.available)
        self.assertIsNone(self.sensor.is_on)


class WiserCircuitActiveBinarySensorTest(unittest.TestCase):
    """Tests for the running-class heating and hot water binary sensors."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.module = _load_binary_sensor_module()

    def _data(
        self,
        channel_ids=(1,),
        *,
        relay="On",
        demand="Off",
        hot_water_state="On",
        has_hot_water=True,
    ):
        channels = {
            channel_id: SimpleNamespace(
                id=channel_id,
                heating_relay_status=relay,
                demand_on_off_output=demand,
            )
            for channel_id in channel_ids
        }
        return SimpleNamespace(
            last_update_success=True,
            wiserhub=SimpleNamespace(
                heating_channels=SimpleNamespace(
                    all=list(channels.values()),
                    get_by_id=channels.get,
                ),
                hotwater=(
                    SimpleNamespace(id=2, current_state=hot_water_state)
                    if has_hot_water
                    else None
                ),
                system=SimpleNamespace(name="WiserHeat123456"),
            ),
        )

    def _sensor(self, data, circuit, channel_id=0):
        sensor = self.module.WiserCircuitActiveBinarySensor(
            data, circuit, channel_id
        )
        sensor.async_write_ha_state = Mock()
        return sensor

    def _text_sensor(self, data, sensor_type="Heating"):
        text = object.__new__(sys.modules["wiser.sensor"].WiserSystemCircuitState)
        text.coordinator = data
        text._data = data
        text._device_id = 1
        text._sensor_type = sensor_type
        text.async_write_ha_state = Mock()
        text._handle_coordinator_update()
        return text

    def test_opentherm_text_and_binary_follow_boiler_not_relay_or_demand(self):
        for relay in ("On", "Off", "Unknown"):
            for demand in ("On", "Off", "Unknown"):
                for status, expected in (
                    (0, False), (2, True), (4, False), (8, False), (10, True),
                    (None, None), (True, None), ("2", None),
                ):
                    with self.subTest(relay=relay, demand=demand, status=status):
                        data = self._data(relay=relay, demand=demand)
                        data.wiserhub.system.opentherm = SimpleNamespace(
                            enabled=True, connection_status="Connected",
                            operational_data=SimpleNamespace(slave_status=status),
                        )
                        channel = data.wiserhub.heating_channels.get_by_id(1)
                        channel.percentage_demand = 0
                        binary = self._sensor(data, self.module.CIRCUIT_HEATING, 1)
                        text = self._text_sensor(data)
                        self.assertIs(binary.is_on, expected)
                        self.assertEqual(
                            text.native_value,
                            None if expected is None else "on" if expected else "off",
                        )
                        self.assertTrue(binary.available)
                        self.assertTrue(text.available)

    def test_opentherm_loss_and_recovery_refresh_both_sensors(self):
        data = self._data(relay="On", demand="On")
        data.config_entry = SimpleNamespace(
            data={"opentherm_ever_connected": True}
        )
        ot = SimpleNamespace(
            enabled=True, connection_status="Connected",
            operational_data=SimpleNamespace(slave_status=2),
        )
        data.wiserhub.system.opentherm = ot
        binary = self._sensor(data, self.module.CIRCUIT_HEATING, 1)
        text = self._text_sensor(data)
        for boiler, expected, available in (
            (ot, True, True), (None, None, False), (ot, True, True),
        ):
            data.wiserhub.system.opentherm = boiler
            binary._handle_coordinator_update()
            text._handle_coordinator_update()
            self.assertIs(binary.is_on, expected)
            self.assertEqual(text.native_value, "on" if expected else None)
            self.assertIs(binary.available, available)
            self.assertIs(text.available, available)

    def test_disconnected_opentherm_never_falls_back_to_relay(self):
        data = self._data(relay="On", demand="On")
        data.wiserhub.system.opentherm = SimpleNamespace(
            enabled=True, connection_status="Disconnected",
            operational_data=SimpleNamespace(slave_status=2),
        )
        binary = self._sensor(data, self.module.CIRCUIT_HEATING, 1)
        text = self._text_sensor(data)
        self.assertIsNone(binary.is_on)
        self.assertIsNone(text.native_value)
        self.assertFalse(binary.available)
        self.assertFalse(text.available)

    def test_missing_channel_collection_is_safe_for_both_sensors(self):
        data = self._data()
        binary = self._sensor(data, self.module.CIRCUIT_HEATING, 1)
        text = self._text_sensor(data)
        data.wiserhub.heating_channels = None
        binary._handle_coordinator_update()
        text._handle_coordinator_update()
        self.assertIsNone(binary.is_on)
        self.assertIsNone(text.native_value)
        self.assertFalse(binary.available)
        self.assertFalse(text.available)
        self.assertEqual(text.extra_state_attributes, {})

    def test_missing_hot_water_is_safe_for_both_sensors(self):
        data = self._data()
        binary = self._sensor(data, self.module.CIRCUIT_HOT_WATER)
        text = self._text_sensor(data, "Hot Water")
        data.wiserhub.hotwater = None
        binary._handle_coordinator_update()
        text._handle_coordinator_update()
        self.assertIsNone(binary.is_on)
        self.assertIsNone(text.native_value)
        self.assertFalse(binary.available)
        self.assertFalse(text.available)
        self.assertEqual(text.extra_state_attributes, {})

    def test_single_channel_heating_name_and_class(self) -> None:
        data = self._data()
        sensor = self._sensor(data, self.module.CIRCUIT_HEATING, 1)
        get_unique_id = Mock(return_value="unique-id")

        with unittest.mock.patch.object(self.module, "get_unique_id", get_unique_id):
            self.assertEqual(sensor.unique_id, "unique-id")

        self.assertEqual(sensor._attr_translation_key, "heating_active")
        self.assertFalse(hasattr(sensor, "_attr_translation_placeholders"))
        self.assertEqual(sensor._attr_device_class, "running")
        get_unique_id.assert_called_once_with(
            data, "binary_sensor", "heating_active", 1
        )
        self.assertEqual(sensor.device_info, {"identifiers": {("wiser", "hub")}})

    def test_multi_channel_heating_uses_channel_placeholder(self) -> None:
        for channel_ids in ((1, 2), (1, 2, 3)):
            data = self._data(channel_ids)
            unique_id_inputs = set()
            for channel_id in channel_ids:
                with self.subTest(channels=len(channel_ids), channel=channel_id):
                    sensor = self._sensor(
                        data, self.module.CIRCUIT_HEATING, channel_id
                    )
                    get_unique_id = Mock(return_value="unique-id")
                    with unittest.mock.patch.object(
                        self.module, "get_unique_id", get_unique_id
                    ):
                        sensor.unique_id
                    unique_id_inputs.add(get_unique_id.call_args.args[1:])
                    self.assertEqual(
                        sensor._attr_translation_key, "heating_channel_active"
                    )
                    self.assertEqual(
                        sensor._attr_translation_placeholders,
                        {"channel": str(channel_id)},
                    )
                    get_unique_id.assert_called_once_with(
                        data, "binary_sensor", "heating_active", channel_id
                    )
            # get_unique_id is deterministic, so distinct inputs give
            # distinct unique IDs.
            self.assertEqual(len(unique_id_inputs), len(channel_ids))

    def test_heating_state_follows_shared_logic(self) -> None:
        cases = (
            ("On", "Off", True),
            ("Off", "On", False),
            ("Unknown", "Off", False),
            ("Unknown", "On", True),
            ("Unknown", "Unknown", None),
        )
        for relay, demand, expected in cases:
            with self.subTest(relay=relay, demand=demand):
                data = self._data(relay="Off", demand="Off")
                sensor = self._sensor(data, self.module.CIRCUIT_HEATING, 1)
                channel = data.wiserhub.heating_channels.get_by_id(1)
                channel.heating_relay_status = relay
                channel.demand_on_off_output = demand

                sensor._handle_coordinator_update()

                self.assertIs(sensor.is_on, expected)
                sensor.async_write_ha_state.assert_called_once_with()

    def test_state_is_set_before_first_update(self) -> None:
        heating = self._sensor(
            self._data(relay="On"), self.module.CIRCUIT_HEATING, 1
        )
        hot_water = self._sensor(
            self._data(hot_water_state="Off"), self.module.CIRCUIT_HOT_WATER
        )

        self.assertIs(heating.is_on, True)
        self.assertIs(hot_water.is_on, False)

    def test_hot_water_state_name_and_device(self) -> None:
        data = self._data(hot_water_state="On")
        sensor = self._sensor(data, self.module.CIRCUIT_HOT_WATER)
        get_unique_id = Mock(return_value="unique-id")

        with unittest.mock.patch.object(self.module, "get_unique_id", get_unique_id):
            self.assertEqual(sensor.unique_id, "unique-id")

        self.assertEqual(sensor._attr_translation_key, "hot_water_circuit_active")
        self.assertEqual(sensor._attr_device_class, "running")
        self.assertIs(sensor.is_on, True)
        get_unique_id.assert_called_once_with(
            data, "binary_sensor", "hot_water_active", 2
        )
        self.assertEqual(sensor.device_info["model"], self.module.HOT_WATER.title())

        data.wiserhub.hotwater.current_state = "Unknown"
        sensor._handle_coordinator_update()
        self.assertIsNone(sensor.is_on)

    def test_missing_circuit_is_unavailable(self) -> None:
        data = self._data()
        heating = self._sensor(data, self.module.CIRCUIT_HEATING, 1)
        hot_water = self._sensor(data, self.module.CIRCUIT_HOT_WATER)
        self.assertTrue(heating.available)
        self.assertTrue(hot_water.available)

        data.wiserhub.heating_channels.get_by_id = lambda _channel_id: None
        data.wiserhub.hotwater = None
        heating._handle_coordinator_update()
        hot_water._handle_coordinator_update()

        for sensor in (heating, hot_water):
            self.assertFalse(sensor.available)
            self.assertIsNone(sensor.is_on)

    def test_circuit_binary_sensors_have_translations(self) -> None:
        files = [
            SOURCE_PATH.parent / "strings.json",
            *(SOURCE_PATH.parent / "translations").glob("*.json"),
        ]

        for path in files:
            sensors = json.loads(path.read_text(encoding="utf-8"))["entity"][
                "binary_sensor"
            ]
            for key in (
                "heating_active",
                "heating_channel_active",
                "hot_water_circuit_active",
            ):
                with self.subTest(path=path.name, key=key):
                    if key == "signal_strength":
                        self.assertNotIn(key, sensors)
                    else:
                        self.assertTrue(sensors[key]["name"])
            with self.subTest(path=path.name, key="placeholder"):
                self.assertIn("{channel}", sensors["heating_channel_active"]["name"])

    def _run_setup(self, data):
        """Run the real binary_sensor async_setup_entry for a bare hub."""
        import asyncio

        data.hub_version = 2
        data.async_add_listener = Mock(return_value=Mock())
        data.wiserhub.system.opentherm = None
        data.wiserhub.devices = SimpleNamespace(
            all=[],
            smokealarms=SimpleNamespace(all=[]),
            lights=SimpleNamespace(all=[]),
            shutters=SimpleNamespace(all=[]),
            binary_sensor=SimpleNamespace(all=[]),
        )
        hass = SimpleNamespace(data={"wiser": {"entry": {"data": data}}})
        config_entry = SimpleNamespace(entry_id="entry", options={}, async_on_unload=Mock())
        added = []
        patches = {
            "opentherm_is_detected": lambda *_args: False,
            "_supports_summer_discomfort_prevention": lambda _data: False,
            "_supports_summer_comfort_available": lambda _data: False,
            "_supports_pcm_binary_sensor": lambda _data: False,
            "_requires_v2_entity_cleanup": lambda _data: False,
            "active_wiser_rooms": lambda _data: [],
        }
        with unittest.mock.patch.multiple(self.module, **patches):
            asyncio.run(
                self.module.async_setup_entry(
                    hass, config_entry, lambda entities, _update: added.extend(entities)
                )
            )
        return [
            entity
            for entity in added
            if isinstance(entity, self.module.WiserCircuitActiveBinarySensor)
        ]

    def test_setup_without_circuits_creates_no_circuit_sensors(self) -> None:
        data = self._data(has_hot_water=False)
        data.wiserhub.heating_channels = None

        self.assertEqual(self._run_setup(data), [])

    def test_setup_creates_one_sensor_per_channel_and_hot_water(self) -> None:
        sensors = self._run_setup(self._data((1, 2, 3)))

        self.assertEqual(
            [(sensor._circuit_type, sensor._circuit_id) for sensor in sensors],
            [("heating", 1), ("heating", 2), ("heating", 3), ("hot_water", 2)],
        )

    def test_binary_and_text_sensors_agree_for_every_raw_state(self) -> None:
        # Both entities read the same circuit; they must never disagree,
        # including for unknown and unexpected API values.
        text_module = sys.modules["wiser.sensor"]
        text_to_bool = {"on": True, "off": False, None: None}
        raw_states = ("On", "Off", "Unknown", "", "Standby")

        def text_state(data, sensor_type):
            text = object.__new__(text_module.WiserSystemCircuitState)
            text._sensor_type = sensor_type
            text._device_id = 1
            text._data = data
            text.async_write_ha_state = Mock()
            text._handle_coordinator_update()
            return text_to_bool[text.native_value]

        for relay in raw_states:
            for demand in raw_states:
                with self.subTest(relay=relay, demand=demand):
                    data = self._data(relay=relay, demand=demand)
                    binary = self._sensor(data, self.module.CIRCUIT_HEATING, 1)
                    self.assertIs(binary.is_on, text_state(data, "Heating"))
        for hot_water_state in raw_states:
            with self.subTest(hot_water=hot_water_state):
                data = self._data(hot_water_state=hot_water_state)
                binary = self._sensor(data, self.module.CIRCUIT_HOT_WATER)
                self.assertIs(binary.is_on, text_state(data, "Hot Water"))

    def test_unavailable_when_hub_update_fails(self) -> None:
        data = self._data()
        sensors = (
            self._sensor(data, self.module.CIRCUIT_HEATING, 1),
            self._sensor(data, self.module.CIRCUIT_HOT_WATER),
        )

        data.last_update_success = False

        for sensor in sensors:
            with self.subTest(circuit=sensor._circuit_type):
                self.assertFalse(sensor.available)

    def test_unique_id_types_are_not_used_by_other_binary_sensors(self) -> None:
        # The OpenTherm boiler sensors prefix their keys, so its own
        # "hot_water_active" key cannot collide with the circuit sensor.
        data = self._data((1, 2, 3))
        circuit_inputs = set()
        for circuit, channel_id in (
            (self.module.CIRCUIT_HEATING, 1),
            (self.module.CIRCUIT_HEATING, 2),
            (self.module.CIRCUIT_HEATING, 3),
            (self.module.CIRCUIT_HOT_WATER, 0),
        ):
            get_unique_id = Mock(return_value="unique-id")
            with unittest.mock.patch.object(
                self.module, "get_unique_id", get_unique_id
            ):
                self._sensor(data, circuit, channel_id).unique_id
            circuit_inputs.add(get_unique_id.call_args.args[1:])

        # Use the real key list; the test stub only carries a subset.
        import ast

        opentherm_source = ast.parse(
            (SOURCE_PATH.parent / "opentherm.py").read_text(encoding="utf-8")
        )
        real_keys = next(
            ast.literal_eval(node.value.args[0])
            for node in opentherm_source.body
            if isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", None) == "OPENTHERM_BINARY_SENSOR_KEYS"
        )
        opentherm_inputs = set()
        for key in real_keys:
            sensor = object.__new__(self.module.WiserOpenThermAttributeBinarySensor)
            sensor._data = data
            sensor._sensor_key = key
            get_unique_id = Mock(return_value="unique-id")
            with unittest.mock.patch.object(
                self.module, "get_unique_id", get_unique_id
            ):
                sensor.unique_id
            opentherm_inputs.add(get_unique_id.call_args.args[1:])

        self.assertEqual(len(circuit_inputs), 4)
        self.assertIn(
            ("binary_sensor", "opentherm_hot_water_active", 0), opentherm_inputs
        )
        self.assertFalse(circuit_inputs & opentherm_inputs)
        # Stricter: the entity types alone never overlap, whatever the IDs.
        self.assertFalse(
            {args[1] for args in circuit_inputs}
            & {args[1] for args in opentherm_inputs}
        )

    def test_english_names(self) -> None:
        for path in (
            SOURCE_PATH.parent / "strings.json",
            SOURCE_PATH.parent / "translations/en.json",
            SOURCE_PATH.parent / "translations/en-GB.json",
        ):
            sensors = json.loads(path.read_text(encoding="utf-8"))["entity"][
                "binary_sensor"
            ]
            with self.subTest(path=path.name):
                self.assertEqual(
                    {
                        key: sensors[key]["name"]
                        for key in (
                            "heating_active",
                            "heating_channel_active",
                            "hot_water_circuit_active",
                        )
                    },
                    {
                        "heating_active": "Heating active",
                        "heating_channel_active": "Heating channel {channel} active",
                        "hot_water_circuit_active": "Hot water active",
                    },
                )

    def test_only_the_channel_name_uses_a_placeholder(self) -> None:
        files = [
            SOURCE_PATH.parent / "strings.json",
            *(SOURCE_PATH.parent / "translations").glob("*.json"),
        ]
        for path in files:
            sensors = json.loads(path.read_text(encoding="utf-8"))["entity"][
                "binary_sensor"
            ]
            with self.subTest(path=path.name):
                self.assertEqual(
                    sensors["heating_channel_active"]["name"].count("{"), 1
                )
                for key in ("heating_active", "hot_water_circuit_active"):
                    self.assertNotIn("{", sensors[key]["name"])

    def test_icons_default_to_inactive_with_explicit_on_override(self) -> None:
        # Unknown/unavailable states must not use the active icon.
        icons = json.loads(
            (SOURCE_PATH.parent / "icons.json").read_text(encoding="utf-8")
        )["entity"]["binary_sensor"]
        expected = {
            "heating_active": ("mdi:radiator-disabled", "mdi:radiator"),
            "heating_channel_active": ("mdi:radiator-disabled", "mdi:radiator"),
            "hot_water_circuit_active": ("mdi:fire-off", "mdi:fire"),
        }
        for key, (default, on) in expected.items():
            with self.subTest(key=key):
                self.assertEqual(
                    icons[key], {"default": default, "state": {"on": on}}
                )


class WiserTranslatedStatesTest(unittest.TestCase):
    """Use stable backend states, not a panel-specific English formatter."""

    @classmethod
    def setUpClass(cls):
        cls.sensors = _load_sensor_module()

    def setUp(self):
        self.system = SimpleNamespace(
            name="Hub", signal=SimpleNamespace(displayed_signal_strength="VeryGood"),
            cloud=SimpleNamespace(connection_status="Connected"),
            is_away_mode_enabled=False,
        )
        self.hotwater = SimpleNamespace(
            mode="Auto", is_boosted=False, is_override=False,
            is_away_mode=False, boost_time_remaining=720,
        )
        self.data = SimpleNamespace(wiserhub=SimpleNamespace(
            system=self.system, hotwater=self.hotwater,
            rooms=SimpleNamespace(get_by_device_id=lambda _id: None),
        ))

    def test_signal_and_cloud_publish_lowercase_translation_keys(self):
        signal = self.sensors.WiserDeviceSignalSensor(self.data, 0, "Controller")
        self.assertEqual(signal.native_value, "very_good")
        signal.async_write_ha_state = Mock()
        for raw, expected in (("NoSignal", "no_signal"), ("Online", "online"), ("Unknown", None)):
            self.system.signal.displayed_signal_strength = raw
            signal._handle_coordinator_update()
            self.assertEqual(signal.native_value, expected)
        cloud = self.sensors.WiserSystemCloudSensor(self.data, sensor_type="Cloud")
        cloud.async_write_ha_state = Mock()
        for raw, expected in (("Connected", "connected"), ("Disconnected", "disconnected"), ("Unknown", None)):
            self.system.cloud.connection_status = raw
            cloud._handle_coordinator_update()
            self.assertEqual(cloud.native_value, expected)

    def test_operation_modes_have_finite_states_and_preserve_boost_duration(self):
        operation = self.sensors.WiserSystemOperationModeSensor(self.data)
        self.assertEqual(operation.mode, "normal")
        self.system.is_away_mode_enabled = True
        self.assertEqual(operation.mode, "away_mode")
        preset = self.sensors.WiserSystemHotWaterPreset(self.data)
        self.assertEqual(preset.extra_state_attributes["boost_time_remaining"], 0)
        preset.async_write_ha_state = Mock()
        for attribute, expected in ((None, "auto"), ("is_boosted", "boost"), ("is_override", "override"), ("is_away_mode", "away_mode")):
            self.hotwater.is_boosted = self.hotwater.is_override = self.hotwater.is_away_mode = False
            if attribute:
                setattr(self.hotwater, attribute, True)
            preset._handle_coordinator_update()
            self.assertEqual(preset.native_value, expected)
            self.assertEqual(preset.extra_state_attributes["boost_time_remaining"], 720 if attribute == "is_boosted" else 0)


class WiserPowerTagPhaseSensorTest(unittest.TestCase):
    """Exercise phase selection, live readings and measurement metadata."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.sensor_module = _load_sensor_module()

    def setUp(self) -> None:
        self.power = SimpleNamespace(
            active_power=306, active_power_ph_b=0, active_power_ph_c=365,
            total_active_power=672,
            rms_current=2, rms_current_ph_b=0, rms_current_ph_c=2,
            rms_voltage=234, rms_voltage_ph_b=234, rms_voltage_ph_c=233,
        )
        self.device = SimpleNamespace(
            id=9, equipment=SimpleNamespace(number_of_phases="Three", power=self.power)
        )
        self.devices = {9: self.device}
        self.data = SimpleNamespace(wiserhub=SimpleNamespace(
            devices=SimpleNamespace(get_by_id=self.devices.get),
            rooms=SimpleNamespace(get_by_device_id=lambda _id: None),
            system=SimpleNamespace(name="WiserHeat123456"),
        ))

    def test_three_phase_sensors_preserve_phase_a_and_total_readings(self) -> None:
        sensors = self.sensor_module._power_tag_phase_sensors(self.data, self.device)
        expected = {
            ("power", "A"): 306,
            ("power", "B"): 0, ("voltage", "B"): 234, ("current", "B"): 0,
            ("power", "C"): 365, ("voltage", "C"): 233, ("current", "C"): 2,
        }
        self.assertEqual(len(sensors), 7)
        self.assertEqual(len({sensor.unique_id for sensor in sensors}), 7)
        for sensor in sensors:
            with self.subTest(quantity=sensor._quantity, phase=sensor._phase):
                self.assertEqual(sensor.native_value, expected[sensor._quantity, sensor._phase])
                self.assertEqual(sensor.state, sensor.native_value)
                self.assertEqual(sensor._attr_state_class, "measurement")
                self.assertFalse(sensor._attr_entity_registry_enabled_default)
                self.assertEqual(sensor._attr_translation_placeholders, {"phase": sensor._phase})
                self.assertEqual(sensor._attr_translation_key, f"phase_{sensor._quantity}")
                self.assertEqual(sensor._attr_device_class, sensor._quantity)
                self.assertEqual(sensor._attr_native_unit_of_measurement, {
                    "power": "W", "voltage": "V", "current": "A"
                }[sensor._quantity])
                self.assertEqual(sensor.device_info["identifiers"], {("wiser", "identifier")})
        for quantity, expected_value in (("Voltage", 234), ("Current", 2)):
            sensor = self.sensor_module.WiserCurrentVoltageSensor(self.data, 9, quantity)
            self.assertEqual(sensor.state, expected_value)
            self.assertEqual(sensor._attr_state_class, "measurement")
            self.assertEqual(sensor._sensor_type, quantity)
        self.assertEqual(self.power.total_active_power, 672)

    def test_single_phase_unknown_or_missing_equipment_adds_no_sensors(self) -> None:
        for phases in ("Single", "One", "Unknown", None):
            with self.subTest(phases=phases):
                self.device.equipment.number_of_phases = phases
                self.assertEqual(self.sensor_module._power_tag_phase_sensors(self.data, self.device), [])
        self.device.equipment = None
        self.assertEqual(self.sensor_module._power_tag_phase_sensors(self.data, self.device), [])

    def test_missing_readings_remain_unknown_and_refresh_uses_current_device(self) -> None:
        sensor = self.sensor_module.WiserPowerTagPhaseSensor(self.data, 9, "power", "B")
        unique_id = sensor.unique_id
        del self.power.active_power_ph_b
        self.assertIsNone(sensor.native_value)
        self.devices[9] = SimpleNamespace(equipment=SimpleNamespace(
            number_of_phases="Three", power=SimpleNamespace(active_power_ph_b=-150)
        ))
        sensor.async_write_ha_state = Mock()
        sensor._handle_coordinator_update()
        sensor.async_write_ha_state.assert_called_once()
        self.assertEqual(sensor.native_value, -150)
        self.assertEqual(sensor.unique_id, unique_id)
        self.devices[9].equipment.number_of_phases = "One"
        self.assertIsNone(sensor.native_value)
        self.devices[9].equipment = None
        self.assertIsNone(sensor.native_value)
        del self.devices[9]
        self.assertIsNone(sensor.native_value)
