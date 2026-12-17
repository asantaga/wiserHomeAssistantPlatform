"""Exercise UI options and migrations without requiring a running HA instance."""

from __future__ import annotations

import ast
import logging
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import ANY, AsyncMock, Mock

import voluptuous as vol

COMPONENT = Path(__file__).parents[1] / "custom_components/wiser"


def load_functions(filename, names, namespace):
    """Execute actual flow/migration methods with minimal HA dependencies."""
    tree = ast.parse((COMPONENT / filename).read_text())
    functions = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in names
    ]
    for node in functions:
        node.decorator_list = []
    module = ast.Module(
        body=[
            ast.ImportFrom(
                module="__future__",
                names=[ast.alias(name="annotations")],
                level=0,
            ),
            *functions,
        ],
        type_ignores=[],
    )
    ast.fix_missing_locations(module)
    exec(compile(module, filename, "exec", dont_inherit=True), namespace)
    return SimpleNamespace(**namespace)


def function_call_lines(filename, function_name):
    """Return call names and line numbers from a function's syntax tree."""
    source = (COMPONENT / filename).read_text()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        # The local test runner can be older than the integration's supported
        # Python version. Platform setup precedes the entity classes, so parse
        # only that section when later syntax is unsupported by the runner.
        tree = ast.parse(source.partition("\nclass ")[0])
    function = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == function_name
    )
    calls = []
    for node in ast.walk(function):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name):
            calls.append((node.func.id, node.lineno))
        elif isinstance(node.func, ast.Attribute):
            calls.append((node.func.attr, node.lineno))
    return calls


class UIOptionsTest(unittest.IsolatedAsyncioTestCase):
    async def test_main_options_preserve_discovered_capabilities(self):
        functions = load_functions("config_flow.py", {"async_step_main_params"}, {
            "CONF_HOST": "host", "CONF_PORT": "port",
            "CONF_PASSWORD": "password", "CONF_NAME": "name",
        })
        original = {
            "host": "wiser.local", "port": 80, "password": "example", "name": "Hub",
            "optional_entity_support": ["sensor:tariff", "binary_sensor:pcm"],
            "known_capabilities": ["tariff.current_price", "pcm.online"],
            "opentherm_ever_connected": True,
            "opentherm_hot_water_capable": True,
        }
        entry = SimpleNamespace(data=original.copy(), options={"scan_interval": 30})
        update = Mock(side_effect=lambda entry, *, data: setattr(entry, "data", data))
        flow = SimpleNamespace(
            config_entry=entry,
            hass=SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update)),
            async_create_entry=lambda **kwargs: kwargs,
        )
        for host, port in (("wiser.local", 80), ("new-hub.local", 8080)):
            with self.subTest(host=host, port=port):
                result = await functions.async_step_main_params(flow, {
                    "host": host, "port": port, "scan_interval": 60,
                })
                self.assertEqual(entry.data, {**original, "host": host, "port": port})
                self.assertEqual(result["data"], {"scan_interval": 60})

    def setUp(self):
        self.namespace = {
            "CONF_ADDITIONAL_SENSORS": "additional_sensors",
            "ATTR_TEMPERATURE": "temperature",
            "ATTR_HVAC_MODES": "hvac_modes",
            "HVACMode": SimpleNamespace(HEAT="heat"),
            "CONF_AUTOMATIONS_EXTERNAL_ROOM_CONTROL": (
                "automations_external_room_control"
            ),
            "CONF_AUTOMATIONS_EXTERNAL_PASSIVE": (
                "automations_external_passive_mode"
            ),
            "CONF_AUTOMATIONS_PASSIVE": "automations_passive_mode",
            "CONF_AUTOMATIONS_PASSIVE_TYPE": "passive_type",
            "CONF_PASSIVE_ROOM_STRATEGIES": "room_strategies",
            "CONF_PASSIVE_DISABLE_WHEN_AWAY": "disable_when_away",
            "CONF_CONTROL_STRATEGY": "control_strategy",
            "CONF_EXTERNAL_ROOM_CONTROL_ASSIGNMENTS": (
                "external_room_control_assignments"
            ),
            "CONF_EXTERNAL_TEMPERATURE_SENSOR_ASSIGNMENTS": "external_temperature_sensor_assignments",
            "CONF_EXTERNAL_TEMPERATURE_TOLERANCE": "external_temperature_tolerance",
            "CONF_EXTERNAL_TEMPERATURE_BOOST_DURATION": "external_temperature_boost_duration",
            "CONF_EXTERNAL_TEMPERATURE_BOOST_MODE": "external_temperature_boost_mode",
            "CONF_EXTERNAL_TEMPERATURE_FIXED_BOOST": "external_temperature_fixed_boost",
            "CONF_EXTERNAL_TEMPERATURE_PROPORTIONAL_MULTIPLIER": "external_temperature_proportional_multiplier",
            "CONF_EXTERNAL_TEMPERATURE_MAX_BOOST": "external_temperature_max_boost",
            "CONF_EXTERNAL_TEMPERATURE_STALE_MINUTES": "external_temperature_stale_minutes",
            "DEFAULT_EXTERNAL_TEMPERATURE_TOLERANCE": 0.5,
            "DEFAULT_EXTERNAL_TEMPERATURE_BOOST_DURATION": 60,
            "DEFAULT_EXTERNAL_TEMPERATURE_FIXED_BOOST": 1.0,
            "DEFAULT_EXTERNAL_TEMPERATURE_PROPORTIONAL_MULTIPLIER": 1.5,
            "DEFAULT_EXTERNAL_TEMPERATURE_MAX_BOOST": 5.0,
            "DEFAULT_EXTERNAL_TEMPERATURE_STALE_MINUTES": 30,
            "EXTERNAL_TEMPERATURE_BOOST_FIXED": "fixed",
            "EXTERNAL_TEMPERATURE_BOOST_PROPORTIONAL": "proportional",
            "CONF_LEGACY_PASSIVE_TEMP_INCREMENT": (
                "passive_mode_temperature_increments"
            ),
            "CONF_TEMPERATURE_INCREMENT": "temperature_increment",
            "CONF_LEGACY_NAMING": "legacy_naming",
            "CONF_EQUIPMENT_SENSORS": "equipment_sensors",
            "CONF_SCHEDULE_SETPOINT_ROOMS": "schedule_setpoint_rooms",
            "CONF_OPENTHERM_EVER_CONNECTED": "opentherm_ever_connected",
            "CONF_OPENTHERM_HOT_WATER_CAPABLE": "opentherm_hot_water_capable",
            "CONF_OPENTHERM_HOT_WATER_CONTROL": "opentherm_hot_water_control",
            "CONF_OPENTHERM_HOT_WATER_SENSOR_ENTITY_ID": "opentherm_hot_water_sensor_entity_id",
            "CONF_LOAD_DASHBOARD_CARDS": "load_dashboard_cards",
            "CONF_PRE_CACHE_RESOURCE_IMAGES": "pre_cache_resource_images",
            "CONF_SHOW_WISER_SIDEBAR": "show_wiser_sidebar",
            "CONF_WISER_CLIMATE_CONTROLS": "wiser_climate_controls",
            "WISER_CLIMATE_CONTROLS_MIN_HA_VERSION": (2026, 7),
            "CONF_NAME": "name",
            "DATA": "data",
            "DOMAIN": "wiser",
            "loaded_wiser_entries": lambda hass: hass.config_entries.async_entries("wiser"),
            "DEFAULT_PASSIVE_CONTROL_STRATEGY": "modulating",
            "CONTROL_STRATEGY_TEMPERATURE_LIMITER": "temperature_limiter",
            "DEFAULT_PASSIVE_TYPE": "internal",
            "PASSIVE_TYPE_EXTERNAL": "external",
            "CONTROL_STRATEGIES": ["modulating", "temperature_limiter"],
            "HomeAssistant": object,
            "ConfigEntry": object,
            "FlowResult": dict,
            "Any": object,
            "_LOGGER": logging.getLogger(__name__),
            "validate_input": AsyncMock(return_value={"title": "Wiser", "unique_id": "1"}),
            "MAJOR_VERSION": 2026,
            "MINOR_VERSION": 8,
            "room_has_climate": lambda room: bool(room.devices),
            "room_supports_temperature_control": lambda room: bool(
                room.temperature_control
            ),
            "room_supports_external_temperature_feedback": lambda room: bool(
                room.temperature_control
                and room.number_of_smartvalves
                and not room.roomstat_id
                and not any(
                    getattr(device, "product_type", None)
                    in {"RoomStat", "TemperatureHumiditySensor"}
                    for device in room.devices
                )
            ),
            "_passive_room_strategies": lambda strategies, assignments, enabled: {
                str(room_id): strategy
                for room_id, strategy in strategies.items()
                if enabled
                and strategy in {"modulating", "temperature_limiter"}
                and assignments.get(str(room_id))
            },
        }
        load_functions(
            "helpers.py",
            {"active_wiser_rooms", "schedule_setpoint_room_ids"},
            self.namespace,
        )

    def test_per_room_strategy_constants_are_imported(self):
        tree = ast.parse((COMPONENT / "config_flow.py").read_text())
        const_import = next(
            node
            for node in tree.body
            if isinstance(node, ast.ImportFrom)
            and node.level == 1
            and node.module == "const"
        )
        imported_names = {alias.name for alias in const_import.names}

        self.assertIn("CONF_PASSIVE_ROOM_STRATEGIES", imported_names)
        self.assertIn("CONTROL_STRATEGIES", imported_names)

    def test_opentherm_detection_uses_live_or_remembered_connection(self):
        functions = load_functions(
            "opentherm_detection.py", {"opentherm_is_detected"}, self.namespace
        )
        disconnected = SimpleNamespace(
            enabled=True, connection_status="Disconnected"
        )
        connected = SimpleNamespace(enabled=True, connection_status="Connected")

        self.assertFalse(
            functions.opentherm_is_detected(
                SimpleNamespace(data={}), disconnected
            )
        )
        self.assertTrue(
            functions.opentherm_is_detected(SimpleNamespace(data={}), connected)
        )
        self.assertTrue(
            functions.opentherm_is_detected(
                SimpleNamespace(data={"opentherm_ever_connected": True}),
                disconnected,
            )
        )
        self.assertFalse(
            functions.opentherm_is_detected(SimpleNamespace(data={}), None)
        )

    def test_configured_opentherm_startup_outage_keeps_entities_visible(self):
        sync_registry = Mock()
        self.namespace["_sync_opentherm_entity_registry"] = sync_registry
        functions = load_functions(
            "__init__.py", {"_remember_opentherm_connection"}, self.namespace
        )
        detection = load_functions(
            "opentherm_detection.py", {"opentherm_is_detected"}, self.namespace
        )
        entry = SimpleNamespace(data={"host": "wiser.local"})
        update = Mock()
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update))
        ot = SimpleNamespace(
            is_configured=True, enabled=False,
            connection_status="Disconnected", json_data={},
        )
        coordinator = SimpleNamespace(
            wiserhub=SimpleNamespace(system=SimpleNamespace(opentherm=ot))
        )
        self.assertTrue(detection.opentherm_is_detected(entry, ot))
        functions._remember_opentherm_connection(hass, entry, coordinator)
        update.assert_not_called()
        sync_registry.assert_called_once_with(hass, entry, coordinator, detected=True)

    def test_first_opentherm_connection_is_remembered_once(self):
        sync_registry = Mock()
        self.namespace["_sync_opentherm_entity_registry"] = sync_registry
        functions = load_functions(
            "__init__.py", {"_remember_opentherm_connection"}, self.namespace
        )
        update = Mock()
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=update)
        )
        entry = SimpleNamespace(data={"host": "wiser.local"})
        opentherm = SimpleNamespace(
            enabled=True, connection_status="Disconnected"
        )
        coordinator = SimpleNamespace(
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(opentherm=opentherm)
            )
        )

        functions._remember_opentherm_connection(hass, entry, coordinator)
        update.assert_not_called()
        sync_registry.assert_called_once_with(
            hass, entry, coordinator, detected=False
        )

        sync_registry.reset_mock()
        functions._remember_opentherm_connection(hass, entry, coordinator)
        update.assert_not_called()
        sync_registry.assert_not_called()

        opentherm.connection_status = "Connected"
        functions._remember_opentherm_connection(hass, entry, coordinator)
        update.assert_called_once_with(
            entry,
            data={"host": "wiser.local", "opentherm_ever_connected": True},
        )
        sync_registry.assert_called_once_with(
            hass, entry, coordinator, detected=True
        )

        update.reset_mock()
        sync_registry.reset_mock()
        entry.data = {"host": "wiser.local", "opentherm_ever_connected": True}
        opentherm.connection_status = "Disconnected"
        functions._remember_opentherm_connection(hass, entry, coordinator)
        update.assert_not_called()
        sync_registry.assert_not_called()

    def test_writable_hot_water_capability_is_remembered(self):
        sync_registry = Mock()
        self.namespace["_sync_opentherm_entity_registry"] = sync_registry
        functions = load_functions(
            "__init__.py", {"_remember_opentherm_connection"}, self.namespace
        )
        update = Mock()
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=update)
        )
        entry = SimpleNamespace(
            data={"opentherm_ever_connected": True}
        )
        opentherm = SimpleNamespace(
            enabled=True,
            connection_status="Connected",
            boiler_parameters=SimpleNamespace(hw_setpoint_read_write=True),
        )
        coordinator = SimpleNamespace(
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(opentherm=opentherm)
            )
        )

        functions._remember_opentherm_connection(hass, entry, coordinator)

        update.assert_called_once_with(
            entry,
            data={
                "opentherm_ever_connected": True,
                "opentherm_hot_water_capable": True,
            },
        )

    def test_hot_water_support_survives_capability_data_gap(self):
        functions = load_functions(
            "opentherm_detection.py",
            {"opentherm_hot_water_control_is_supported"},
            self.namespace,
        )
        opentherm = SimpleNamespace(boiler_parameters=SimpleNamespace())

        self.assertTrue(
            functions.opentherm_hot_water_control_is_supported(
                SimpleNamespace(
                    data={"opentherm_hot_water_capable": True}, options={}
                ),
                opentherm,
            )
        )
        self.assertTrue(
            functions.opentherm_hot_water_control_is_supported(
                SimpleNamespace(
                    data={}, options={"opentherm_hot_water_control": True}
                ),
                opentherm,
            )
        )

    async def test_opentherm_retry_option_defaults_to_one_and_saves_zero(self):
        retry_key = "opentherm_command_retries"
        self.namespace.update(
            CONF_OPENTHERM_COMMAND_RETRIES=retry_key,
            DEFAULT_OPENTHERM_COMMAND_RETRIES=1,
            MAX_OPENTHERM_COMMAND_RETRIES=5,
            vol=vol,
        )
        functions = load_functions(
            "config_flow.py",
            {"async_step_opentherm_command_retries"},
            self.namespace,
        )
        flow = SimpleNamespace(
            config_entry=SimpleNamespace(options={"scan_interval": 30}),
            _opentherm=object,
            async_show_form=lambda **kwargs: kwargs,
            async_create_entry=lambda **kwargs: kwargs,
        )
        form = await functions.async_step_opentherm_command_retries(flow)
        schema = form["data_schema"]
        self.assertEqual(schema({}), {retry_key: "1"})
        with self.assertRaises(vol.Invalid):
            schema({retry_key: "6"})
        result = await functions.async_step_opentherm_command_retries(
            flow, schema({retry_key: "0"})
        )
        self.assertEqual(result["data"], {"scan_interval": 30, retry_key: 0})
        flow.config_entry.options = result["data"]
        form = await functions.async_step_opentherm_command_retries(flow)
        self.assertEqual(form["data_schema"]({}), {retry_key: "0"})

    async def test_hot_water_presets_follow_boiler_limits(self):
        self.namespace.update(
            vol=SimpleNamespace(Invalid=ValueError),
            MAX_OPENTHERM_HOT_WATER_PRESETS=10,
            DEFAULT_OPENTHERM_HOT_WATER_PRESET_TEMP=55.0,
            OPENTHERM_HOT_WATER_DEFAULT_BOOSTS=(15, 30, 45),
            CONF_OPENTHERM_HOT_WATER_PRESETS="presets",
            CONF_OPENTHERM_HOT_WATER_MANUAL_TEMP="manual_temperature",
            DEFAULT_OPENTHERM_HOT_WATER_MANUAL_TEMP=45.0,
            opentherm_hot_water_limits=lambda _: (40, 50),
            opentherm_hot_water_control_is_supported=lambda *_: True,
        )
        functions = load_functions(
            "config_flow.py",
            {
                "_validate_opentherm_hot_water_presets",
                "async_step_opentherm_hot_water_control",
            },
            self.namespace,
        )
        ensure = load_functions(
            "opentherm_detection.py",
            {"ensure_opentherm_timed_presets"},
            self.namespace,
        ).ensure_opentherm_timed_presets
        defaults = ensure(None, 40, 50)
        self.assertEqual([preset["duration_minutes"] for preset in defaults], [15, 30, 45])
        self.assertEqual([preset["icon"] for preset in defaults],
                         ["wiser:boost-15", "wiser:boost-30", "wiser:boost-45"])
        self.assertTrue(
            all(preset["temperature"] == 50 for preset in defaults)
        )
        stored = [{
            "name": "Boost",
            "temperature": 55,
            "duration_minutes": 15,
        }]
        with self.assertRaises(ValueError):
            functions._validate_opentherm_hot_water_presets(stored, 40, 50)
        clamped = functions._validate_opentherm_hot_water_presets(
            stored, 40, 50, clamp_temperature=True
        )
        self.assertEqual(clamped[0]["temperature"], 50)
        self.assertEqual(ensure(clamped, 40, 50), clamped)
        untimed = [{**defaults[0], "duration_minutes": 0}]
        with_defaults = ensure(untimed, 40, 50)
        self.assertEqual(with_defaults[0], untimed[0])
        self.assertEqual(
            [preset["duration_minutes"] for preset in with_defaults], [0, 15, 30, 45]
        )
        self.assertNotEqual(with_defaults[0]["name"], with_defaults[1]["name"])
        for stored in ({}, {"presets": []}, {"presets": clamped}):
            with self.subTest(stored=stored):
                flow = SimpleNamespace(
                    _opentherm=object,
                    config_entry=SimpleNamespace(options=stored),
                    async_create_entry=lambda *, data: data,
                )
                result = await functions.async_step_opentherm_hot_water_control(
                    flow, {"opentherm_hot_water_control": True, **stored}
                )
                self.assertEqual(
                    result["presets"], clamped if stored.get("presets") else defaults
                )

        existing_presets = [
            {
                "name": f"Untimed {index}",
                "icon": "",
                "temperature": 45,
                "duration_minutes": 0,
            }
            for index in range(10)
        ]
        expanded_presets = existing_presets + defaults
        enabled = "opentherm_hot_water_control"
        for existing, submitted, enable, expected in (
            (existing_presets, existing_presets, True, expanded_presets),
            (existing_presets, expanded_presets, True, expanded_presets),
            (expanded_presets, expanded_presets, True, expanded_presets),
            (expanded_presets, expanded_presets, False, expanded_presets),
        ):
            with self.subTest(
                existing=len(existing), submitted=len(submitted), enable=enable
            ):
                flow = SimpleNamespace(
                    _opentherm=object,
                    config_entry=SimpleNamespace(
                        options={enabled: True, "presets": existing}
                    ),
                    async_create_entry=lambda *, data: data,
                )
                result = await functions.async_step_opentherm_hot_water_control(
                    flow, {enabled: enable, "presets": submitted}
                )
                self.assertEqual(result["presets"], expected)
                self.assertEqual(result[enabled], enable)

    def test_disabling_opentherm_clears_remembered_connection(self):
        sync_registry = Mock()
        self.namespace["_sync_opentherm_entity_registry"] = sync_registry
        functions = load_functions(
            "__init__.py", {"_remember_opentherm_connection"}, self.namespace
        )
        update = Mock()
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=update)
        )
        entry = SimpleNamespace(
            data={
                "host": "wiser.local",
                "opentherm_ever_connected": True,
                "opentherm_hot_water_capable": True,
            }
        )
        coordinator = SimpleNamespace(
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(
                    opentherm=SimpleNamespace(
                        enabled=False,
                        connection_status="Disconnected",
                        json_data={"Enabled": False},
                    )
                )
            )
        )

        functions._remember_opentherm_connection(hass, entry, coordinator)

        update.assert_called_once_with(
            entry,
            data={"host": "wiser.local"},
        )
        sync_registry.assert_called_once_with(
            hass, entry, coordinator, detected=False
        )

    def test_explicit_relay_clears_false_detection_without_endpoint_data(self):
        sync_registry = Mock()
        self.namespace["_sync_opentherm_entity_registry"] = sync_registry
        functions = load_functions(
            "__init__.py", {"_remember_opentherm_connection"}, self.namespace
        )
        detection = load_functions(
            "opentherm_detection.py", {"opentherm_is_detected"}, self.namespace
        )
        update = Mock()
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update))
        entry = SimpleNamespace(data={
            "host": "wiser.local", "opentherm_ever_connected": True,
            "opentherm_hot_water_capable": True,
        })
        ot = SimpleNamespace(
            is_relay_controlled=True, enabled=False,
            connection_status="Connected", json_data={},
        )
        coordinator = SimpleNamespace(
            wiserhub=SimpleNamespace(system=SimpleNamespace(opentherm=ot))
        )
        self.assertFalse(detection.opentherm_is_detected(entry, ot))
        functions._remember_opentherm_connection(hass, entry, coordinator)
        update.assert_called_once_with(entry, data={"host": "wiser.local"})
        sync_registry.assert_called_once_with(hass, entry, coordinator, detected=False)

    def test_missing_opentherm_data_preserves_remembered_capabilities(self):
        """An endpoint outage must not look like explicit disablement."""
        sync_registry = Mock()
        self.namespace["_sync_opentherm_entity_registry"] = sync_registry
        functions = load_functions(
            "__init__.py", {"_remember_opentherm_connection"}, self.namespace
        )
        for status in ("Connected", "Disconnected"):
            for raw_data in ({}, None, {"Enabled": None}):
                with self.subTest(status=status, raw_data=raw_data):
                    update = Mock()
                    entry = SimpleNamespace(data={
                        "opentherm_ever_connected": True,
                        "opentherm_hot_water_capable": True,
                    })
                    coordinator = SimpleNamespace(wiserhub=SimpleNamespace(
                        system=SimpleNamespace(opentherm=SimpleNamespace(
                            enabled=False,
                            connection_status=status,
                            json_data=raw_data,
                        ))
                    ))
                    functions._remember_opentherm_connection(
                        SimpleNamespace(config_entries=SimpleNamespace(
                            async_update_entry=update
                        )),
                        entry,
                        coordinator,
                    )
                    update.assert_not_called()
                    sync_registry.assert_called_with(
                        ANY, entry, coordinator, detected=True
                    )

    def test_missing_system_preserves_remembered_connection(self):
        sync_registry = Mock()
        self.namespace["_sync_opentherm_entity_registry"] = sync_registry
        functions = load_functions(
            "__init__.py", {"_remember_opentherm_connection"}, self.namespace
        )
        update = Mock()
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=update)
        )
        entry = SimpleNamespace(
            data={
                "host": "wiser.local",
                "opentherm_ever_connected": True,
            }
        )
        coordinator = SimpleNamespace(wiserhub=SimpleNamespace(system=None))

        functions._remember_opentherm_connection(hass, entry, coordinator)

        update.assert_not_called()
        sync_registry.assert_not_called()

    def test_opentherm_registry_entries_are_disabled_without_detection(self):
        integration = "integration"
        registry = SimpleNamespace(async_update_entity=Mock())
        entries = [
            SimpleNamespace(
                domain="sensor",
                unique_id="flow",
                entity_id="sensor.boiler_flow_temperature",
                disabled_by=None,
            ),
            SimpleNamespace(
                domain="sensor",
                unique_id="return",
                entity_id="sensor.boiler_return_temperature",
                disabled_by="user",
            ),
            SimpleNamespace(
                domain="sensor",
                unique_id="cloud",
                entity_id="sensor.cloud",
                disabled_by=None,
            ),
        ]
        fake_er = SimpleNamespace(
            RegistryEntryDisabler=SimpleNamespace(INTEGRATION=integration),
            async_get=lambda _hass: registry,
            async_entries_for_config_entry=lambda _registry, _entry_id: entries,
        )
        self.namespace.update(
            er=fake_er,
            opentherm_entity_unique_ids=lambda _data: {
                ("sensor", "flow"),
                ("sensor", "return"),
            },
            opentherm_is_detected=lambda entry, opentherm: bool(
                entry.data.get("opentherm_ever_connected")
                or opentherm.connection_status == "Connected"
            ),
        )
        functions = load_functions(
            "__init__.py", {"_sync_opentherm_entity_registry"}, self.namespace
        )
        config_entry = SimpleNamespace(entry_id="entry", data={})

        functions._sync_opentherm_entity_registry(
            object(),
            config_entry,
            SimpleNamespace(wiserhub=SimpleNamespace(system=None)),
        )
        registry.async_update_entity.assert_not_called()

        coordinator = SimpleNamespace(
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(
                    opentherm=SimpleNamespace(connection_status="Disconnected")
                )
            )
        )

        functions._sync_opentherm_entity_registry(
            object(), config_entry, coordinator
        )
        registry.async_update_entity.assert_called_once_with(
            "sensor.boiler_flow_temperature", disabled_by=integration
        )

        registry.async_update_entity.reset_mock()
        entries[0].disabled_by = integration
        config_entry.data["opentherm_ever_connected"] = True
        functions._sync_opentherm_entity_registry(
            object(), config_entry, coordinator
        )
        registry.async_update_entity.assert_called_once_with(
            "sensor.boiler_flow_temperature", disabled_by=None
        )

    def test_options_hide_opentherm_until_detected(self):
        detection = load_functions(
            "opentherm_detection.py", {"opentherm_is_detected"}, self.namespace
        )
        self.namespace["opentherm_is_detected"] = detection.opentherm_is_detected
        self.namespace.update(DATA="data", DOMAIN="wiser")
        functions = load_functions("config_flow.py", {"_opentherm"}, self.namespace)
        opentherm = SimpleNamespace(
            enabled=True, connection_status="Disconnected"
        )
        coordinator = SimpleNamespace(
            wiserhub=SimpleNamespace(system=SimpleNamespace(opentherm=opentherm))
        )
        flow = SimpleNamespace(
            config_entry=SimpleNamespace(entry_id="entry", data={}),
            hass=SimpleNamespace(data={"wiser": {"entry": {"data": coordinator}}}),
        )

        self.assertIsNone(functions._opentherm(flow))
        flow.config_entry.data["opentherm_ever_connected"] = True
        self.assertIs(functions._opentherm(flow), opentherm)

    def test_sensor_setup_requires_detected_opentherm(self):
        for filename in ("sensor.py", "binary_sensor.py"):
            with self.subTest(filename=filename):
                calls = function_call_lines(filename, "async_setup_entry")
                self.assertIn("opentherm_is_detected", {name for name, _ in calls})

    def test_detection_precedes_listener_and_reload_snapshot(self):
        calls = function_call_lines("__init__.py", "async_setup_entry")
        call_lines = {name: line for name, line in calls}

        self.assertLess(
            call_lines["_remember_opentherm_connection"],
            call_lines["add_update_listener"],
        )
        self.assertLess(
            call_lines["add_update_listener"],
            call_lines["integration_reload_settings"],
        )

    async def test_new_manual_and_discovered_install_defaults(self):
        for method in ("async_step_user", "async_step_zeroconf_confirm"):
            for version, expected in (((2025, 12), True), ((2026, 7), True),
                                      ((2026, 8), False), ((2026, 9), False),
                                      ((2027, 1), False)):
                with self.subTest(method=method, version=version):
                    self.namespace.update(MAJOR_VERSION=version[0], MINOR_VERSION=version[1])
                    functions = load_functions("config_flow.py", {method}, self.namespace)
                    flow = SimpleNamespace(
                        hass=object(), async_set_unique_id=AsyncMock(),
                        _abort_if_unique_id_configured=Mock(),
                        async_create_entry=lambda **kwargs: kwargs,
                    )
                    result = await getattr(functions, method)(flow, {"host": "test"})
                    self.assertEqual(result["options"], {"legacy_naming": expected})

    async def test_discovery_suffix_uses_configured_hub(self):
        self.namespace.update(
            CONF_HOST="host",
            CONF_PORT="port",
            CONF_HOSTNAME="hostname",
            ZeroconfServiceInfo=object,
        )
        functions = load_functions(
            "config_flow.py",
            {"_configured_hub_entry", "get_unique_id", "async_step_zeroconf"},
            self.namespace,
        )
        entry = SimpleNamespace(
            data={"name": "WiserHeat05E6A6"},
            title="WiserHeat05E6A6",
            unique_id="wiser-WiserHeat05E6A6",
        )
        flow = SimpleNamespace(
            hass=SimpleNamespace(
                config_entries=SimpleNamespace(
                    async_entries=lambda _domain: [entry]
                )
            ),
            discovery_info={},
            context={},
            async_set_unique_id=AsyncMock(),
            async_abort=Mock(return_value={"type": "abort"}),
            _abort_if_unique_id_configured=Mock(),
            async_step_zeroconf_confirm=AsyncMock(return_value={"type": "form"}),
        )
        discovery = SimpleNamespace(
            name="WiserHeat05E6A6-4._http._tcp.local.",
            type="_http._tcp.local.",
            host="192.0.2.1",
            port=80,
            hostname="WiserHeat05E6A6-4.local.",
        )

        result = await functions.async_step_zeroconf(flow, discovery)

        flow.async_set_unique_id.assert_awaited_once_with(
            "wiser-WiserHeat05E6A6"
        )
        flow.async_abort.assert_called_once_with(reason="already_configured")
        flow._abort_if_unique_id_configured.assert_not_called()
        flow.async_step_zeroconf_confirm.assert_not_awaited()
        self.assertEqual(result, {"type": "abort"})

    async def test_discovery_host_matches_legacy_configured_entry(self):
        self.namespace.update(
            CONF_HOST="host",
            CONF_PORT="port",
            CONF_HOSTNAME="hostname",
            ZeroconfServiceInfo=object,
        )
        functions = load_functions(
            "config_flow.py",
            {"_configured_hub_entry", "get_unique_id", "async_step_zeroconf"},
            self.namespace,
        )
        entry = SimpleNamespace(
            data={"host": "192.168.0.17"},
            title="Drayton Wiser Integration for Home Assistant",
            unique_id="legacy-hub-id",
        )
        flow = SimpleNamespace(
            hass=SimpleNamespace(
                config_entries=SimpleNamespace(
                    async_entries=lambda _domain: [entry]
                )
            ),
            discovery_info={},
            context={},
            async_set_unique_id=AsyncMock(),
            async_abort=Mock(return_value={"type": "abort"}),
            _abort_if_unique_id_configured=Mock(),
            async_step_zeroconf_confirm=AsyncMock(return_value={"type": "form"}),
        )
        discovery = SimpleNamespace(
            name="WiserHeat05C3CC._http._tcp.local.",
            type="_http._tcp.local.",
            host="192.168.0.17",
            port=80,
            hostname="WiserHeat05C3CC.local.",
        )

        result = await functions.async_step_zeroconf(flow, discovery)

        flow.async_set_unique_id.assert_awaited_once_with("legacy-hub-id")
        flow.async_abort.assert_called_once_with(reason="already_configured")
        flow.async_step_zeroconf_confirm.assert_not_awaited()
        self.assertEqual(result, {"type": "abort"})

    def test_unknown_discovery_does_not_match_configured_hub(self):
        functions = load_functions(
            "config_flow.py",
            {"_configured_hub_entry"},
            self.namespace,
        )
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_entries=lambda _domain: [])
        )

        self.assertIsNone(
            functions._configured_hub_entry(hass, "WiserHeat05E6A6-4")
        )

    async def test_migration_enables_legacy_and_preserves_other_options(self):
        functions = load_functions("__init__.py", {"async_migrate_entry"}, self.namespace)
        for options, expected in (({"scan_interval": 30}, True),
                                  ({"legacy_naming": False}, False)):
            entry = SimpleNamespace(version=1, minor_version=4, options=options)
            update = Mock()
            hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update))
            self.assertTrue(await functions.async_migrate_entry(hass, entry))
            saved = update.call_args.kwargs
            self.assertEqual(
                saved["options"],
                options | {"legacy_naming": expected},
            )
            self.assertEqual(saved["minor_version"], 9)

    async def test_migration_preserves_native_passive_settings(self):
        functions = load_functions(
            "__init__.py", {"async_migrate_entry"}, self.namespace
        )
        options = {
            "automations_passive_mode": {
                "automations_passive_mode": True,
                "passive_mode_temperature_increments": 1.5,
            },
            "automations_external_passive_mode": {"ignored": True},
        }
        entry = SimpleNamespace(version=1, minor_version=5, options=options)
        update = Mock()
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update))

        self.assertTrue(await functions.async_migrate_entry(hass, entry))

        saved = update.call_args.kwargs
        self.assertEqual(
            saved["options"]["automations_passive_mode"],
            {
                "automations_passive_mode": True,
                "temperature_increment": 1.5,
                "room_strategies": {},
            },
        )
        self.assertNotIn(
            "automations_external_passive_mode", saved["options"]
        )
        self.assertEqual(saved["minor_version"], 9)

    async def test_migration_preserves_version_six_passive_increment(self):
        functions = load_functions(
            "__init__.py", {"async_migrate_entry"}, self.namespace
        )
        entry = SimpleNamespace(
            version=1,
            minor_version=6,
            options={
                "automations_passive_mode": {
                    "automations_passive_mode": True,
                    "passive_mode_temperature_increments": 1.5,
                }
            },
        )
        update = Mock()
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=update)
        )

        self.assertTrue(await functions.async_migrate_entry(hass, entry))

        saved = update.call_args.kwargs
        self.assertEqual(
            saved["options"]["automations_passive_mode"],
            {
                "automations_passive_mode": True,
                "temperature_increment": 1.5,
                "room_strategies": {},
            },
        )
        self.assertEqual(saved["minor_version"], 9)

    async def test_migration_keeps_original_passive_internal(self):
        functions = load_functions("__init__.py", {"async_migrate_entry"}, self.namespace)
        entry = SimpleNamespace(
            version=1,
            minor_version=6,
            options={
                "automations_passive_mode": {
                    "automations_passive_mode": True,
                    "temperature_increment": 0.5,
                    "control_strategy": "temperature_limiter",
                },
                "automations_external_room_control": {
                    "automations_external_room_control": True,
                },
            },
        )
        update = Mock()
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=update)
        )

        self.assertTrue(await functions.async_migrate_entry(hass, entry))

        saved = update.call_args.kwargs
        self.assertEqual(
            saved["options"]["automations_passive_mode"],
            {
                "automations_passive_mode": True,
                "temperature_increment": 0.5,
                "room_strategies": {},
            },
        )
        self.assertNotIn(
            "automations_external_passive_mode", saved["options"]
        )
        self.assertEqual(saved["minor_version"], 9)

    async def test_migration_ignores_experimental_external_passive(self):
        functions = load_functions("__init__.py", {"async_migrate_entry"}, self.namespace)
        entry = SimpleNamespace(
            version=1,
            minor_version=7,
            options={
                "automations_external_passive_mode": {
                    "automations_external_passive_mode": True,
                    "control_strategy": "temperature_limiter",
                },
                "automations_external_room_control": {
                    "automations_external_room_control": True,
                },
            },
        )
        update = Mock()
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=update)
        )

        self.assertTrue(await functions.async_migrate_entry(hass, entry))

        saved = update.call_args.kwargs
        self.assertNotIn("automations_passive_mode", saved["options"])
        self.assertNotIn(
            "automations_external_passive_mode", saved["options"]
        )
        self.assertEqual(
            saved["options"]["automations_external_room_control"],
            {"automations_external_room_control": True},
        )
        self.assertEqual(saved["minor_version"], 9)

    async def test_migration_expands_global_external_type_to_assigned_rooms(self):
        functions = load_functions("__init__.py", {"async_migrate_entry"}, self.namespace)
        entry = SimpleNamespace(
            version=1,
            minor_version=8,
            options={
                "automations_passive_mode": {
                    "automations_passive_mode": True,
                    "passive_type": "external",
                    "control_strategy": "temperature_limiter",
                },
                "automations_external_room_control": {
                    "automations_external_room_control": True,
                    "external_room_control_assignments": {
                        "1": ["climate.office"],
                        "2": ["climate.kitchen"],
                    },
                },
            },
        )
        update = Mock()
        hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=update)
        )

        self.assertTrue(await functions.async_migrate_entry(hass, entry))

        saved = update.call_args.kwargs
        self.assertEqual(
            saved["options"]["automations_passive_mode"],
            {
                "automations_passive_mode": True,
                "room_strategies": {
                    "1": "temperature_limiter",
                    "2": "temperature_limiter",
                },
            },
        )
        self.assertEqual(saved["minor_version"], 9)

    def test_semantic_entity_migrations_run_before_catch_all_uuid_migration(self):
        config_migration_calls = {
            name
            for name, _line in function_call_lines(
                "__init__.py", "async_migrate_entry"
            )
        }
        self.assertNotIn("migrate_entity_unique_ids", config_migration_calls)

        calls = function_call_lines("__init__.py", "async_setup_entry")
        call_lines = {name: line for name, line in calls}

        self.assertLess(
            call_lines["migrate_room_device_registry"],
            call_lines["migrate_entity_unique_ids"],
        )
        self.assertLess(
            call_lines["async_migrate_physical_entity_unique_ids"],
            call_lines["migrate_entity_unique_ids"],
        )
        self.assertLess(
            call_lines["migrate_entity_unique_ids"],
            call_lines["async_forward_entry_setups"],
        )

    async def test_menu_available_without_opentherm(self):
        functions = load_functions("config_flow.py", {"async_step_init"}, self.namespace)
        flow = SimpleNamespace(
            _connection_security_available=lambda: False,
            _opentherm=lambda: None,
            _equipment_available=lambda: False,
            config_entry=SimpleNamespace(options={}),
            async_show_menu=lambda **kw: kw,
        )
        result = await functions.async_step_init(flow)
        self.assertIn("ui_options", result["menu_options"])
        self.assertNotIn("opentherm", result["menu_options"])
        self.assertNotIn("external_room_control_assignments", result["menu_options"])
        self.assertNotIn("equipment_sensors", result["menu_options"])
        self.assertNotIn("additional_sensors", result["menu_options"])

    async def test_additional_sensors_is_section_in_automation_parameters(self):
        source = (COMPONENT / "config_flow.py").read_text()
        tree = ast.parse(source)
        function = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef)
            and node.name == "async_step_automation_params"
        )
        self.assertIn(
            "vol.Required(CONF_ADDITIONAL_SENSORS)", ast.unparse(function)
        )
        self.assertNotIn("async_step_additional_sensors", source)

    def test_room_choices_exclude_rooms_with_climate(self):
        functions = load_functions(
            "config_flow.py", {"_rooms_without_climate"}, self.namespace
        )
        kitchen = SimpleNamespace(
            id=4, name="Kitchen", devices=[], _data={"Invalid": "NothingAssigned"}
        )
        lounge = SimpleNamespace(id=5, name="Lounge", devices=[object()], _data={})
        retired = SimpleNamespace(
            id=6,
            name="Airing Cupboard",
            devices=[SimpleNamespace(product_type="SmartPlug")],
            _data={"Invalid": "NothingAssigned"},
        )
        flow = SimpleNamespace(
            hass=SimpleNamespace(
                data={
                    "wiser": {
                        "entry": {
                            "data": SimpleNamespace(
                                wiserhub=SimpleNamespace(
                                    rooms=SimpleNamespace(
                                        all=[kitchen, lounge, retired]
                                    )
                                )
                            )
                        }
                    }
                }
            ),
            config_entry=SimpleNamespace(entry_id="entry"),
        )

        self.assertEqual(functions._rooms_without_climate(flow), [kitchen])

    async def test_schedule_room_list_includes_only_opted_in_device_free_rooms(self):
        inactive = {"Invalid": "NothingAssigned"}
        rooms = [
            SimpleNamespace(id=1, name="Active", devices=[object()]),
            SimpleNamespace(id=2, name="Selected", devices=[], _data=inactive),
            SimpleNamespace(id=3, name="Unselected", devices=[], _data=inactive),
        ]
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(rooms=SimpleNamespace(all=rooms)),
            config_entry=SimpleNamespace(
                options={"additional_sensors": {"schedule_setpoint_rooms": [2]}}
            ),
        )
        functions = load_functions(
            "websockets.py",
            {"websocket_get_rooms"},
            {**self.namespace, "get_api_for_hub": lambda _hub: data},
        )
        connection = Mock()

        await functions.websocket_get_rooms(None, connection, {"id": 1})

        connection.send_result.assert_called_once_with(
            1, [{"Id": 1, "Name": "Active"}, {"Id": 2, "Name": "Selected"}]
        )

    async def test_additional_sensor_section_preserves_other_options(self):
        functions = load_functions(
            "config_flow.py",
            {
                "async_step_automation_params",
                "_external_room_control_duplicate_entities",
            },
            self.namespace,
        )
        flow = SimpleNamespace(
            config_entry=SimpleNamespace(options={"scan_interval": 30}),
            async_create_entry=lambda **kwargs: kwargs,
        )

        saved = await functions.async_step_automation_params(
            flow,
            {
                "additional_sensors": {
                    "schedule_setpoint_rooms": ["4"]
                }
            },
        )
        self.assertEqual(
            saved["data"],
            {
                "scan_interval": 30,
                "additional_sensors": {
                    "schedule_setpoint_rooms": ["4"]
                },
            },
        )

    def test_external_room_control_room_fields_are_unique_and_readable(self):
        functions = load_functions(
            "config_flow.py", {"_external_room_control_room_fields"}, self.namespace
        )
        rooms = [
            SimpleNamespace(id=1, name="Office"),
            SimpleNamespace(id=3, name="Bedroom"),
            SimpleNamespace(id=4, name="andys Bedroom"),
            SimpleNamespace(id=2, name="Bedroom"),
        ]
        flow = SimpleNamespace(_wiser_rooms=lambda: rooms)

        fields = functions._external_room_control_room_fields(flow)

        self.assertEqual(
            list(fields.items()),
            [
                ("andys Bedroom", "4"),
                ("Bedroom (2)", "2"),
                ("Bedroom (3)", "3"),
                ("Office", "1"),
            ],
        )
        self.assertEqual(
            fields,
            {
                "andys Bedroom": "4",
                "Bedroom (2)": "2",
                "Bedroom (3)": "3",
                "Office": "1",
            },
        )

    def test_external_room_control_selector_lists_all_supported_entities(self):
        rooms = [
            SimpleNamespace(id=1, name="Office"),
            SimpleNamespace(id=2, name="Bedroom"),
        ]
        entries = [
            SimpleNamespace(
                entity_id="climate.office_wiser",
                platform="wiser",
                area_id="office",
                original_device_class=None,
            ),
            SimpleNamespace(
                entity_id="climate.office_trv",
                platform="mqtt",
                area_id="office",
                original_device_class=None,
            ),
            SimpleNamespace(
                entity_id="climate.office_range",
                platform="mqtt",
                area_id="office",
                original_device_class=None,
            ),
            SimpleNamespace(
                entity_id="climate.office_ac",
                platform="mqtt",
                area_id="office",
                original_device_class=None,
            ),
            SimpleNamespace(
                entity_id="switch.office",
                platform="mqtt",
                area_id="office",
                original_device_class=None,
            ),
            SimpleNamespace(
                entity_id="climate.bedroom_trv",
                platform="zha",
                area_id="bedroom",
                original_device_class=None,
            ),
            SimpleNamespace(
                entity_id="climate.other",
                platform="mqtt",
                area_id="other",
                original_device_class=None,
            ),
            SimpleNamespace(
                entity_id="sensor.external_temperature",
                platform="mqtt",
                area_id=None,
                device_id="office_sensor",
                original_device_class="temperature",
            ),
            SimpleNamespace(
                entity_id="number.office_temperature_setpoint",
                platform="mqtt",
                area_id="office",
                original_device_class="temperature",
            ),
            SimpleNamespace(
                entity_id="sensor.bedroom_temperature",
                platform="mqtt",
                area_id="bedroom",
                original_device_class="temperature",
            ),
            SimpleNamespace(
                entity_id="sensor.wiser_temperature",
                platform="wiser",
                area_id="office",
                original_device_class="temperature",
            ),
        ]
        entity_registry = SimpleNamespace(
            entities=SimpleNamespace(values=lambda: entries)
        )
        areas = {
            "Office": SimpleNamespace(id="office"),
            "Bedroom": SimpleNamespace(id="bedroom"),
        }
        area_registry = SimpleNamespace(
            async_get_area_by_name=lambda name: areas.get(name)
        )
        self.namespace.update(
            ar=SimpleNamespace(async_get=lambda _hass: area_registry),
            er=SimpleNamespace(async_get=lambda _hass: entity_registry),
            dr=SimpleNamespace(
                async_get=lambda _hass: SimpleNamespace(
                    async_get={"office_sensor": SimpleNamespace(area_id="office")}.get
                ),
            ),
        )
        functions = load_functions(
            "config_flow.py",
            {"_external_room_control_entities_by_room"},
            self.namespace,
        )
        states = {
            "climate.office_trv": SimpleNamespace(
                attributes={"temperature": 20.0, "hvac_modes": ["heat", "off"]}
            ),
            "climate.office_range": SimpleNamespace(
                attributes={"target_temp_low": 18.0, "target_temp_high": 24.0}
            ),
            "climate.bedroom_trv": SimpleNamespace(
                attributes={"temperature": 19.0, "hvac_modes": ["heat", "off"]}
            ),
            "climate.office_ac": SimpleNamespace(
                attributes={"temperature": 23.0, "hvac_modes": ["cool", "off"]}
            ),
        }
        flow = SimpleNamespace(
            hass=SimpleNamespace(
                states=SimpleNamespace(get=lambda entity_id: states.get(entity_id))
            ),
            _wiser_rooms=lambda: rooms,
        )

        self.assertEqual(
            functions._external_room_control_entities_by_room(flow),
            {
                "1": [
                    "climate.office_trv",
                    "sensor.external_temperature",
                ],
                "2": [
                    "climate.bedroom_trv",
                    "sensor.bedroom_temperature",
                ],
            },
        )

    def test_external_room_control_form_shows_only_temperature_control_rooms(self):
        functions = load_functions(
            "config_flow.py",
            {"_external_room_control_form_rooms"},
            self.namespace,
        )
        flow = SimpleNamespace(
            _external_room_control_room_fields=lambda: {
                "Bedroom": "2",
                "Kitchen": "3",
                "Utility": "4",
                "Office": "1",
            },
            _external_room_control_entities_by_room=lambda: {
                "1": ["climate.office_trv"],
                "2": [],
                "3": [],
                "4": [],
            },
            _wiser_rooms=lambda: [
                SimpleNamespace(id=1, temperature_control=True),
                SimpleNamespace(id=2, temperature_control=True),
                SimpleNamespace(id=3, temperature_control=True),
                SimpleNamespace(id=4, temperature_control=False),
            ],
        )

        room_fields, entities_by_room = functions._external_room_control_form_rooms(flow)

        self.assertEqual(
            room_fields,
            {
                "Bedroom": "2",
                "Kitchen": "3",
                "Office": "1",
            },
        )
        self.assertEqual(
            entities_by_room,
            {
                "1": ["climate.office_trv"],
                "2": [],
                "3": [],
                "4": [],
            },
        )

    def test_external_temperature_sensor_rooms_exclude_wiser_sensors(self):
        functions = load_functions(
            "config_flow.py",
            {"_external_temperature_sensor_room_ids"},
            self.namespace,
        )
        flow = SimpleNamespace(
            _wiser_rooms=lambda: [
                SimpleNamespace(
                    id=1,
                    temperature_control=True,
                    number_of_smartvalves=1,
                    roomstat_id=None,
                    devices=[],
                ),
                SimpleNamespace(
                    id=2,
                    temperature_control=True,
                    number_of_smartvalves=1,
                    roomstat_id=22,
                    devices=[],
                ),
                SimpleNamespace(
                    id=3,
                    temperature_control=False,
                    number_of_smartvalves=1,
                    roomstat_id=None,
                    devices=[],
                ),
                SimpleNamespace(
                    id=4,
                    temperature_control=True,
                    number_of_smartvalves=1,
                    roomstat_id=None,
                    devices=[
                        SimpleNamespace(product_type="TemperatureHumiditySensor")
                    ],
                ),
                SimpleNamespace(
                    id=5,
                    temperature_control=True,
                    number_of_smartvalves=0,
                    roomstat_id=None,
                    devices=[],
                ),
            ]
        )

        self.assertEqual(
            functions._external_temperature_sensor_room_ids(flow), {"1"}
        )

    async def test_external_temperature_sensor_step_aborts_without_rooms(self):
        functions = load_functions(
            "config_flow.py",
            {"async_step_external_temperature_sensors"},
            self.namespace,
        )
        flow = SimpleNamespace(
            _external_room_control_form_rooms=lambda: ({}, {}),
            _external_temperature_sensor_room_ids=lambda: set(),
            async_abort=lambda **kwargs: kwargs,
        )

        result = await functions.async_step_external_temperature_sensors(flow)

        self.assertEqual(result, {"reason": "no_external_temperature_rooms"})

    async def test_external_temperature_sensor_fields_have_no_submit_defaults(self):
        optional = Mock(side_effect=lambda name, **_kwargs: name)
        self.namespace.update(
            vol=SimpleNamespace(Optional=optional, Schema=dict),
            EntitySelector=lambda config: config,
            EntitySelectorConfig=dict,
        )
        functions = load_functions(
            "config_flow.py",
            {"async_step_external_temperature_sensors"},
            self.namespace,
        )
        flow = SimpleNamespace(
            _external_room_control_form_rooms=lambda: (
                {"Office": "1", "Bedroom": "2"},
                {"1": ["sensor.office"], "2": ["sensor.bedroom"]},
            ),
            _external_temperature_sensor_room_ids=lambda: {"1", "2"},
            _external_temperature_common_schema=lambda _options: {},
            config_entry=SimpleNamespace(
                options={
                    "automations_external_room_control": {
                        "external_temperature_sensor_assignments": {
                            "1": "sensor.office"
                        }
                    }
                }
            ),
            async_show_form=lambda **kwargs: kwargs,
        )

        await functions.async_step_external_temperature_sensors(flow)

        optional.assert_any_call(
            "Office", description={"suggested_value": "sensor.office"}
        )
        optional.assert_any_call("Bedroom", description=None)

    def test_room_has_wiser_temperature_sensor_supports_both_sensor_types(self):
        functions = load_functions(
            "helpers.py", {"room_has_wiser_temperature_sensor"}, {}
        )

        self.assertTrue(
            functions.room_has_wiser_temperature_sensor(
                SimpleNamespace(roomstat_id=22, devices=[])
            )
        )
        self.assertTrue(
            functions.room_has_wiser_temperature_sensor(
                SimpleNamespace(
                    roomstat_id=None,
                    devices=[
                        SimpleNamespace(product_type="TemperatureHumiditySensor")
                    ],
                )
            )
        )
        self.assertFalse(
            functions.room_has_wiser_temperature_sensor(
                SimpleNamespace(
                    roomstat_id=None,
                    devices=[SimpleNamespace(product_type="iTRV")],
                )
            )
        )

    def test_room_has_wiser_smartvalve_supports_count_and_devices(self):
        functions = load_functions(
            "helpers.py", {"room_has_wiser_smartvalve"}, {}
        )

        self.assertTrue(
            functions.room_has_wiser_smartvalve(
                SimpleNamespace(number_of_smartvalves=1, devices=[])
            )
        )
        self.assertTrue(
            functions.room_has_wiser_smartvalve(
                SimpleNamespace(
                    number_of_smartvalves=0,
                    devices=[SimpleNamespace(product_type="iTRV")],
                )
            )
        )
        self.assertFalse(
            functions.room_has_wiser_smartvalve(
                SimpleNamespace(number_of_smartvalves=0, devices=[])
            )
        )

    def test_external_temperature_feedback_uses_shared_eligibility(self):
        functions = load_functions(
            "helpers.py",
            {
                "room_has_wiser_smartvalve",
                "room_has_wiser_temperature_sensor",
                "room_supports_external_temperature_feedback",
                "room_supports_temperature_control",
            },
            {},
        )

        self.assertTrue(
            functions.room_supports_external_temperature_feedback(
                SimpleNamespace(
                    capabilities=None,
                    number_of_smartvalves=1,
                    number_of_heating_actuators=0,
                    roomstat_id=None,
                    devices=[],
                )
            )
        )
        self.assertFalse(
            functions.room_supports_external_temperature_feedback(
                SimpleNamespace(
                    capabilities=None,
                    number_of_smartvalves=1,
                    number_of_heating_actuators=0,
                    roomstat_id=None,
                    devices=[
                        SimpleNamespace(product_type="TemperatureHumiditySensor")
                    ],
                )
            )
        )

    def test_room_supports_temperature_control_uses_capability_and_fallbacks(self):
        functions = load_functions(
            "helpers.py", {"room_supports_temperature_control"}, {}
        )

        self.assertTrue(
            functions.room_supports_temperature_control(
                SimpleNamespace(
                    capabilities=SimpleNamespace(temperature_control=True)
                )
            )
        )
        self.assertFalse(
            functions.room_supports_temperature_control(
                SimpleNamespace(
                    capabilities=SimpleNamespace(temperature_control=False),
                    number_of_smartvalves=0,
                    number_of_heating_actuators=0,
                    roomstat_id=None,
                )
            )
        )
        self.assertTrue(
            functions.room_supports_temperature_control(
                SimpleNamespace(capabilities=None, number_of_smartvalves=1)
            )
        )

    def test_external_room_control_rejects_duplicate_room_assignments(self):
        functions = load_functions(
            "config_flow.py",
            {"_external_room_control_duplicate_entities"},
            self.namespace,
        )

        duplicates = functions._external_room_control_duplicate_entities(
            {
                "1": ["climate.office_trv", "climate.shared_trv"],
                "2": ["climate.shared_trv"],
                "3": ["climate.bedroom_trv"],
            }
        )

        self.assertEqual(duplicates, {"climate.shared_trv"})

    def test_passive_strategies_require_room_assignments(self):
        functions = load_functions(
            "config_flow.py",
            {"_passive_room_strategies"},
            self.namespace,
        )
        self.assertEqual(
            functions._passive_room_strategies(
                {"1": "temperature_limiter", "2": "modulating"},
                {"1": ["climate.office"]},
                True,
            ),
            {"1": "temperature_limiter"},
        )
        self.assertEqual(
            functions._passive_room_strategies(
                {"1": "temperature_limiter"},
                {"1": ["climate.office"]},
                False,
            ),
            {},
        )

    def test_external_room_control_has_dedicated_options_menu(self):
        source = (COMPONENT / "config_flow.py").read_text()
        tree = ast.parse(source)
        automation_step = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef)
            and node.name == "async_step_automation_params"
        )
        external_step = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef)
            and node.name == "async_step_external_room_control"
        )
        automation_source = ast.get_source_segment(source, automation_step)
        external_source = ast.get_source_segment(source, external_step)

        self.assertNotIn(
            "vol.Required(CONF_AUTOMATIONS_EXTERNAL_ROOM_CONTROL)",
            automation_source,
        )
        self.assertIn('"external_climate_devices"', external_source)
        self.assertIn('"external_temperature_sensors"', external_source)

    def test_external_room_control_separates_climates_and_sensors(self):
        source = (COMPONENT / "config_flow.py").read_text()
        tree = ast.parse(source)
        climate_step = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef)
            and node.name == "async_step_external_climate_devices"
        )
        sensor_step = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef)
            and node.name == "async_step_external_temperature_sensors"
        )
        climate_source = ast.get_source_segment(source, climate_step)
        sensor_source = ast.get_source_segment(source, sensor_step)

        self.assertIn('domain="climate"', climate_source)
        self.assertIn('domain="sensor"', sensor_source)
        self.assertIn('device_class="temperature"', sensor_source)
        self.assertIn("_external_temperature_common_schema", sensor_source)
        self.assertIn('calculation["mode"]', sensor_source)
        self.assertNotIn("BooleanSelector", climate_source)
        self.assertNotIn("BooleanSelector", sensor_source)

    def test_external_temperature_calculation_updates_live(self):
        flow_source = (COMPONENT / "config_flow.py").read_text()
        frontend_source = (
            COMPONENT / "frontend/wiser-hot-water-control.js"
        ).read_text()

        self.assertIn(
            '@SELECTORS.register("external_temperature_calculation_v1")',
            flow_source,
        )
        self.assertIn(
            "ExternalTemperatureCalculationSelector({})", flow_source
        )
        self.assertIn('fixed_boost', frontend_source)
        self.assertIn('proportional_multiplier', frontend_source)
        self.assertIn('...(!fixed', frontend_source)
        self.assertIn('this._form.computeHelper', frontend_source)
        self.assertIn(
            'settingsText(this, "boost_proportional_multiplier_help")',
            frontend_source,
        )

    async def test_passive_strategy_is_not_exposed_in_integration_options(self):
        source = (COMPONENT / "config_flow.py").read_text()
        tree = ast.parse(source)
        function = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef)
            and node.name == "async_step_automation_params"
        )
        function_source = ast.get_source_segment(source, function)
        self.assertNotIn(
            "vol.Required(CONF_AUTOMATIONS_EXTERNAL_PASSIVE)", function_source
        )
        self.assertIn("CONF_PASSIVE_ROOM_STRATEGIES", function_source)
        self.assertNotIn("_passive_strategy_room_fields", function_source)
        self.assertNotIn('f"{field_name} strategy"', function_source)
        self.assertNotIn("CompactSelectSelector", function_source)

    def test_passive_strategy_is_exposed_as_an_eligible_room_select(self):
        source = (COMPONENT / "select.py").read_text()
        tree = ast.parse(source)
        setup = next(
            node
            for node in tree.body
            if isinstance(node, ast.AsyncFunctionDef)
            and node.name == "async_setup_entry"
        )
        setup_source = ast.get_source_segment(source, setup)
        strategy_select = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef)
            and node.name == "WiserPassiveModeStrategySelect"
        )
        select_source = ast.get_source_segment(source, strategy_select)

        self.assertIn("data.passive_mode_enabled", setup_source)
        self.assertIn("data.external_room_control.is_enabled(room.id)", setup_source)
        self.assertIn("CONF_PASSIVE_ROOM_STRATEGIES", select_source)
        self.assertIn("select_passive_mode_strategy", select_source)
        self.assertIn("get_identifier", select_source)

    async def test_passive_away_option_is_saved_with_existing_room_strategies(self):
        functions = load_functions(
            "config_flow.py", {"async_step_automation_params"}, self.namespace
        )
        options = {
            "scan_interval": 30,
            "automations_external_room_control": {
                "external_room_control_assignments": {"1": ["climate.trv"]},
            },
            "automations_passive_mode": {
                "automations_passive_mode": True,
                "room_strategies": {"1": "temperature_limiter"},
            },
        }
        flow = SimpleNamespace(
            config_entry=SimpleNamespace(options=options),
            async_create_entry=lambda **kwargs: kwargs,
        )
        for disabled in (True, False):
            saved = await functions.async_step_automation_params(flow, {
                "automations_passive_mode": {
                    "automations_passive_mode": True,
                    "disable_when_away": disabled,
                    "temperature_increment": 0.5,
                },
            })
            passive = saved["data"]["automations_passive_mode"]
            self.assertIs(passive["disable_when_away"], disabled)
            self.assertEqual(passive["room_strategies"], {"1": "temperature_limiter"})
            self.assertEqual(saved["data"]["scan_interval"], 30)
            flow.config_entry.options = saved["data"]

    async def test_room_passive_strategy_is_preserved_by_options_flow(self):
        functions = load_functions(
            "config_flow.py", {"async_step_automation_params"}, self.namespace
        )
        flow = SimpleNamespace(
            _external_room_control_form_rooms=lambda: (
                {"Office": "1"},
                {"1": ["climate.external_trv"]},
            ),
            config_entry=SimpleNamespace(
                options={
                    "automations_external_room_control": {
                        "automations_external_room_control": True,
                        "external_room_control_assignments": {
                            "1": ["climate.external_trv"]
                        },
                    },
                    "automations_passive_mode": {
                        "automations_passive_mode": True,
                        "room_strategies": {"1": "temperature_limiter"},
                    }
                }
            ),
            async_create_entry=lambda **kwargs: kwargs,
        )

        preserved = await functions.async_step_automation_params(
            flow,
            {
                "automations_passive_mode": {
                    "automations_passive_mode": True,
                }
            },
        )
        self.assertEqual(
            preserved["data"]["automations_passive_mode"]["room_strategies"],
            {"1": "temperature_limiter"},
        )

        flow.config_entry.options = {
            "automations_external_room_control": {
                "automations_external_room_control": True,
                "external_room_control_assignments": {
                    "1": ["climate.external_trv"]
                }
            },
            "automations_passive_mode": {
                "automations_passive_mode": True,
            },
        }
        defaulted = await functions.async_step_automation_params(
            flow,
            {
                "automations_passive_mode": {
                    "automations_passive_mode": True,
                }
            },
        )
        self.assertEqual(
            defaulted["data"]["automations_passive_mode"]["room_strategies"],
            {},
        )

    def test_external_room_control_is_enabled_by_assignments(self):
        functions = load_functions(
            "config_flow.py",
            {"_save_external_room_control_options"},
            self.namespace,
        )
        flow = SimpleNamespace(
            config_entry=SimpleNamespace(
                options={
                    "automations_passive_mode": {
                        "room_strategies": {"1": "temperature_limiter"}
                    }
                },
            ),
            async_create_entry=lambda **kwargs: kwargs,
        )

        climates = functions._save_external_room_control_options(
            flow,
            {
                "external_room_control_assignments": {
                    "1": ["climate.office"]
                },
                "external_temperature_sensor_assignments": {},
            },
        )
        self.assertEqual(
            climates["data"]["automations_external_room_control"]
            ["automations_external_room_control"],
            True,
        )
        self.assertEqual(
            climates["data"]["automations_passive_mode"]["room_strategies"],
            {"1": "temperature_limiter"},
        )

        sensors = functions._save_external_room_control_options(
            flow,
            {
                "external_room_control_assignments": {},
                "external_temperature_sensor_assignments": {
                    "2": "sensor.bedroom_temperature"
                },
            },
        )
        self.assertEqual(
            sensors["data"]["automations_external_room_control"]
            ["automations_external_room_control"],
            True,
        )
        self.assertEqual(
            sensors["data"]["automations_passive_mode"]["room_strategies"],
            {},
        )

        empty = functions._save_external_room_control_options(
            flow,
            {
                "external_room_control_assignments": {},
                "external_temperature_sensor_assignments": {},
            },
        )
        self.assertEqual(
            empty["data"]["automations_external_room_control"]
            ["automations_external_room_control"],
            False,
        )

    async def test_equipment_menu_is_below_opentherm(self):
        functions = load_functions(
            "config_flow.py", {"async_step_init"}, self.namespace
        )
        flow = SimpleNamespace(
            _connection_security_available=lambda: False,
            _opentherm=lambda: object(),
            _equipment_available=lambda: True,
            config_entry=SimpleNamespace(options={}),
            async_show_menu=lambda **kw: kw,
        )
        result = await functions.async_step_init(flow)
        self.assertLess(
            result["menu_options"].index("opentherm"),
            result["menu_options"].index("equipment_sensors"),
        )

    async def test_opentherm_menu_groups_control_and_sensors(self):
        self.namespace["opentherm_hot_water_control_is_supported"] = (
            lambda entry, opentherm: True
        )
        functions = load_functions(
            "config_flow.py", {"async_step_opentherm"}, self.namespace
        )
        flow = SimpleNamespace(
            _opentherm=lambda: object(),
            config_entry=SimpleNamespace(),
            async_show_menu=lambda **kwargs: kwargs,
        )
        result = await functions.async_step_opentherm(flow)
        self.assertEqual(result["step_id"], "opentherm")
        self.assertEqual(
            result["menu_options"],
            [
                "opentherm_command_retries",
                "opentherm_hot_water_control",
                "opentherm_sensors",
            ],
        )

    async def test_opentherm_menu_hides_unsupported_hot_water_control(self):
        self.namespace["opentherm_hot_water_control_is_supported"] = (
            lambda entry, opentherm: False
        )
        functions = load_functions(
            "config_flow.py", {"async_step_opentherm"}, self.namespace
        )
        flow = SimpleNamespace(
            _opentherm=lambda: object(),
            config_entry=SimpleNamespace(),
            async_show_menu=lambda **kwargs: kwargs,
        )
        result = await functions.async_step_opentherm(flow)
        self.assertEqual(
            result["menu_options"], ["opentherm_command_retries", "opentherm_sensors"]
        )

    async def test_equipment_menu_does_not_require_opentherm(self):
        functions = load_functions(
            "config_flow.py", {"async_step_init"}, self.namespace
        )
        flow = SimpleNamespace(
            _connection_security_available=lambda: False,
            _opentherm=lambda: None,
            _equipment_available=lambda: True,
            config_entry=SimpleNamespace(options={}),
            async_show_menu=lambda **kw: kw,
        )
        result = await functions.async_step_init(flow)
        self.assertIn("equipment_sensors", result["menu_options"])
        self.assertNotIn("opentherm", result["menu_options"])

    async def test_enabled_equipment_option_remains_available_during_data_gap(self):
        self.namespace.update(
            vol=SimpleNamespace(
                Optional=lambda key, default: (key, default),
                Schema=lambda data: data,
            ),
            BooleanSelector=lambda: bool,
        )
        functions = load_functions(
            "config_flow.py",
            {"async_step_init", "async_step_equipment_sensors"},
            self.namespace,
        )
        flow = SimpleNamespace(
            _connection_security_available=lambda: False,
            _opentherm=lambda: None,
            _equipment_available=lambda: False,
            config_entry=SimpleNamespace(options={"equipment_sensors": True}),
            async_show_menu=lambda **kwargs: kwargs,
            async_show_form=lambda **kwargs: kwargs,
            async_create_entry=lambda **kwargs: kwargs,
        )

        menu = await functions.async_step_init(flow)
        self.assertIn("equipment_sensors", menu["menu_options"])

        form = await functions.async_step_equipment_sensors(flow)
        self.assertIn(("equipment_sensors", True), form["data_schema"])

        saved = await functions.async_step_equipment_sensors(
            flow, {"equipment_sensors": False}
        )
        self.assertEqual(saved["data"], {"equipment_sensors": False})

    async def test_unconfigured_equipment_option_aborts_without_data(self):
        functions = load_functions(
            "config_flow.py", {"async_step_equipment_sensors"}, self.namespace
        )
        flow = SimpleNamespace(
            _equipment_available=lambda: False,
            config_entry=SimpleNamespace(options={}),
            async_abort=lambda **kwargs: kwargs,
        )

        result = await functions.async_step_equipment_sensors(flow)
        self.assertEqual(result["reason"], "equipment_not_available")

    def test_equipment_menu_requires_a_compatible_device(self):
        functions = load_functions(
            "config_flow.py", {"_equipment_available"}, self.namespace
        )

        def flow_with_devices(
            *,
            smartplugs=(),
            power_tags=(),
            power_tags_c=(),
            actuators=(),
            equipments=(),
        ):
            devices = SimpleNamespace(
                smartplugs=SimpleNamespace(all=smartplugs),
                power_tags=SimpleNamespace(all=power_tags),
                power_tags_c=SimpleNamespace(all=power_tags_c),
                heating_actuators=SimpleNamespace(all=actuators),
                equipments=SimpleNamespace(all=equipments),
            )
            return SimpleNamespace(
                config_entry=SimpleNamespace(entry_id="entry"),
                hass=SimpleNamespace(
                    data={
                        "wiser": {
                            "entry": {
                                "data": SimpleNamespace(
                                    wiserhub=SimpleNamespace(devices=devices)
                                )
                            }
                        }
                    }
                ),
            )

        self.assertFalse(functions._equipment_available(flow_with_devices()))
        self.assertTrue(
            functions._equipment_available(
                flow_with_devices(
                    power_tags=(SimpleNamespace(equipment=object()),)
                )
            )
        )
        self.assertFalse(
            functions._equipment_available(
                flow_with_devices(
                    smartplugs=(SimpleNamespace(equipment=None),),
                    actuators=(SimpleNamespace(equipment=None),),
                )
            )
        )
        self.assertTrue(
            functions._equipment_available(
                flow_with_devices(
                    power_tags_c=(SimpleNamespace(equipment=object()),)
                )
            )
        )
        self.assertTrue(
            functions._equipment_available(
                flow_with_devices(equipments=(SimpleNamespace(id=21),))
            )
        )

    async def test_equipment_option_defaults_off_and_preserves_options(self):
        self.namespace.update(
            vol=SimpleNamespace(
                Optional=lambda key, default: (key, default),
                Schema=lambda data: data,
            ),
            BooleanSelector=lambda: bool,
        )
        functions = load_functions(
            "config_flow.py", {"async_step_equipment_sensors"}, self.namespace
        )
        flow = SimpleNamespace(
            _equipment_available=lambda: True,
            config_entry=SimpleNamespace(options={"scan_interval": 30}),
            async_show_form=lambda **kwargs: kwargs,
            async_create_entry=lambda **kwargs: kwargs,
        )
        form = await functions.async_step_equipment_sensors(flow)
        self.assertIn(("equipment_sensors", False), form["data_schema"])

        saved = await functions.async_step_equipment_sensors(
            flow, {"equipment_sensors": True}
        )
        self.assertEqual(
            saved["data"],
            {"scan_interval": 30, "equipment_sensors": True},
        )

    async def test_saving_ui_options_preserves_other_options(self):
        functions = load_functions("config_flow.py", {"async_step_ui_options"}, self.namespace)
        for enabled in (False, True):
            flow = SimpleNamespace(
                hass=SimpleNamespace(config_entries=SimpleNamespace(async_entries=lambda domain: [object()])),
                config_entry=SimpleNamespace(options={"scan_interval": 30}),
                async_create_entry=lambda **kwargs: kwargs,
            )
            preferences = {
                "legacy_naming": enabled,
                "show_wiser_sidebar": enabled,
                "wiser_climate_controls": enabled,
                "pre_cache_resource_images": enabled,
                "load_dashboard_cards": enabled,
            }
            result = await functions.async_step_ui_options(flow, preferences)
            self.assertEqual(result["data"], {"scan_interval": 30} | preferences)

    async def test_form_uses_saved_preference(self):
        self.namespace.update(
            vol=SimpleNamespace(Optional=lambda key, default: (key, default), Schema=lambda data: data),
            BooleanSelector=lambda: bool,
        )
        functions = load_functions("config_flow.py", {"async_step_ui_options"}, self.namespace)
        for enabled in (False, True):
            flow = SimpleNamespace(
                hass=SimpleNamespace(config_entries=SimpleNamespace(async_entries=lambda domain: [object()])),
                config_entry=SimpleNamespace(options={
                    "legacy_naming": enabled,
                    "show_wiser_sidebar": enabled,
                    "wiser_climate_controls": enabled,
                    "pre_cache_resource_images": enabled,
                    "load_dashboard_cards": enabled,
                }),
                async_show_form=lambda **kwargs: kwargs,
            )
            result = await functions.async_step_ui_options(flow)
            self.assertIn(("load_dashboard_cards", enabled), result["data_schema"])
            self.assertEqual(
                [key for key, default in result["data_schema"]],
                ["legacy_naming", "show_wiser_sidebar", "load_dashboard_cards",
                 "wiser_climate_controls", "pre_cache_resource_images"],
            )
            self.assertIn(("pre_cache_resource_images", enabled), result["data_schema"])
            self.assertIn(("legacy_naming", enabled), result["data_schema"])
            self.assertIn(("show_wiser_sidebar", enabled), result["data_schema"])
            self.assertIn(
                ("wiser_climate_controls", enabled), result["data_schema"]
            )

    async def test_climate_controls_option_requires_home_assistant_2026_7(self):
        self.namespace.update(
            MINOR_VERSION=6,
            vol=SimpleNamespace(Optional=lambda key, default: (key, default), Schema=lambda data: data),
            BooleanSelector=lambda: bool,
        )
        functions = load_functions("config_flow.py", {"async_step_ui_options"}, self.namespace)
        flow = SimpleNamespace(
            hass=SimpleNamespace(config_entries=SimpleNamespace(async_entries=lambda domain: [object()])),
            config_entry=SimpleNamespace(options={"wiser_climate_controls": True}),
            async_show_form=lambda **kwargs: kwargs,
            async_create_entry=lambda **kwargs: kwargs,
        )
        form = await functions.async_step_ui_options(flow)
        self.assertIn(("load_dashboard_cards", True), form["data_schema"])
        self.assertIn(("pre_cache_resource_images", False), form["data_schema"])
        self.assertEqual(
            [key for key, default in form["data_schema"]][-2:],
            ["load_dashboard_cards", "pre_cache_resource_images"],
        )
        self.assertNotIn(("wiser_climate_controls", True), form["data_schema"])
        result = await functions.async_step_ui_options(
            flow, {"wiser_climate_controls": False, "show_wiser_sidebar": True}
        )
        self.assertEqual(
            result["data"], {"wiser_climate_controls": True, "show_wiser_sidebar": True}
        )
        self.namespace["MINOR_VERSION"] = 7
        form = await functions.async_step_ui_options(flow)
        self.assertIn(("wiser_climate_controls", True), form["data_schema"])


    async def test_ui_descriptions_follow_configured_hub_count(self):
        self.namespace.update(
            vol=SimpleNamespace(Optional=lambda key, default: (key, default), Schema=lambda data: data),
            BooleanSelector=lambda: bool,
        )
        functions = load_functions("config_flow.py", {"async_step_ui_options", "async_step_ui_options_multi_hub"}, self.namespace)
        for count in (1, 2, 3):
            entries = [SimpleNamespace(options={}) for _ in range(count)]
            flow = SimpleNamespace(
                hass=SimpleNamespace(config_entries=SimpleNamespace(async_entries=lambda domain: entries)),
                config_entry=entries[0],
                async_show_form=lambda **kwargs: kwargs,
                async_create_entry=lambda **kwargs: kwargs,
            )
            flow.async_step_ui_options = lambda user_input=None: functions.async_step_ui_options(flow, user_input)
            form = await flow.async_step_ui_options()
            self.assertEqual(form["step_id"], "ui_options" if count == 1 else "ui_options_multi_hub")
            self.assertEqual(
                [key for key, default in form["data_schema"]],
                ["legacy_naming", "show_wiser_sidebar", "load_dashboard_cards",
                 "wiser_climate_controls", "pre_cache_resource_images"],
            )
            if count > 1:
                # The alternative form ID must submit through the same save path.
                result = await functions.async_step_ui_options_multi_hub(
                    flow, {"load_dashboard_cards": False, "pre_cache_resource_images": False}
                )
                self.assertEqual(result["data"], {
                    "load_dashboard_cards": False, "pre_cache_resource_images": False
                })


    async def test_ignored_discoveries_do_not_show_multihub_descriptions(self):
        self.namespace.update(
            vol=SimpleNamespace(Optional=lambda key, default: (key, default), Schema=lambda data: data),
            BooleanSelector=lambda: bool,
            loaded_wiser_entries=load_functions(
                "helpers.py", {"loaded_wiser_entries"}, {"DOMAIN": "wiser"}
            ).loaded_wiser_entries,
        )
        functions = load_functions("config_flow.py", {"async_step_ui_options"}, self.namespace)
        hub = SimpleNamespace(entry_id="hub", disabled_by=None, options={})
        entries = [
            hub,
            SimpleNamespace(entry_id="ignored-1", source="ignore", disabled_by=None, options={}),
            SimpleNamespace(entry_id="ignored-2", source="ignore", disabled_by=None, options={}),
            SimpleNamespace(entry_id="unloaded", disabled_by=None, options={}),
            SimpleNamespace(entry_id="disabled", disabled_by="user", options={}),
        ]
        loaded = {"hub": {}, "disabled": {}}
        flow = SimpleNamespace(
            hass=SimpleNamespace(
                data={"wiser": loaded},
                config_entries=SimpleNamespace(async_entries=lambda domain: entries),
            ),
            config_entry=hub,
            async_show_form=lambda **kwargs: kwargs,
        )
        form = await functions.async_step_ui_options(flow)
        self.assertEqual(form["step_id"], "ui_options")
        self.assertIn(("pre_cache_resource_images", False), form["data_schema"])
        loaded["unloaded"] = {}
        form = await functions.async_step_ui_options(flow)
        self.assertEqual(form["step_id"], "ui_options_multi_hub")
