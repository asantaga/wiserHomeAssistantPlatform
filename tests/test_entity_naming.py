"""Regression tests for Home Assistant entity naming conventions."""

import ast
import json
from pathlib import Path
import re
import unittest


COMPONENT_PATH = Path(__file__).parents[1] / "custom_components/wiser"

ENTITY_BASE_CLASSES = {
    "binary_sensor.py": {
        "BaseBinarySensor",
        "SystemBinarySensor",
        "RoomBinarySensor",
    },
    "button.py": {"WiserButton"},
    "climate.py": {"WiserTempProbe", "WiserRoom", "WiserHotWater"},
    "cover.py": {"WiserShutter"},
    "light.py": {"WiserLight"},
    "opentherm_hot_water.py": {"WiserOpenThermHotWater"},
    "number.py": {
        "WiserAwayModeTempNumber",
        "WiserFloorTempSensorNumber",
        "WiserDiscomfortIndoorTempNumber",
        "WiserDiscomfortOutdoorTempNumber",
        "WiserPowerOnLevelNumber",
    },
    "select.py": {"WiserSelectEntity"},
    "sensor.py": {"WiserSensor"},
    "switch.py": {"WiserSwitch"},
}

TRANSLATED_ENTITY_BASE_CLASSES = {
    "light.py": {"WiserLight"},
    "binary_sensor.py": {
        "BaseBinarySensor",
        "SystemBinarySensor",
        "RoomBinarySensor",
    },
    "button.py": {"WiserButton"},
    "climate.py": {"WiserTempProbe", "WiserRoom"},
    "number.py": {
        "WiserAwayModeTempNumber",
        "WiserFloorTempSensorNumber",
        "WiserDiscomfortIndoorTempNumber",
        "WiserDiscomfortOutdoorTempNumber",
        "WiserPowerOnLevelNumber",
    },
    "opentherm_hot_water.py": {"WiserOpenThermHotWater"},
    "select.py": {"WiserSelectEntity"},
    "sensor.py": {"WiserSensor"},
    "switch.py": {"WiserSwitch"},
}


class EntityNamingTest(unittest.TestCase):
    """Ensure entity names rely on Home Assistant's device context."""

    def test_closed_sensor_uses_native_boolean_states_not_inverted_opening_states(self):
        tree = ast.parse((COMPONENT_PATH / "binary_sensor.py").read_text())
        closed = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                      and node.name == "WiserStateIsClosed")
        self.assertFalse(any(isinstance(node, ast.Attribute) and node.attr == "OPENING"
                             for node in ast.walk(closed)))

    def test_entity_bases_enable_modern_naming(self) -> None:
        for filename, class_names in ENTITY_BASE_CLASSES.items():
            tree = ast.parse((COMPONENT_PATH / filename).read_text())
            classes = {
                node.name: node
                for node in tree.body
                if isinstance(node, ast.ClassDef)
            }
            for class_name in class_names:
                assignments = {
                    target.id: statement.value
                    for statement in classes[class_name].body
                    if isinstance(statement, ast.Assign)
                    for target in statement.targets
                    if isinstance(target, ast.Name)
                }
                value = assignments.get("_attr_has_entity_name")
                self.assertIsInstance(value, ast.Constant, class_name)
                self.assertTrue(value.value, class_name)

    def test_room_binary_sensor_uses_logical_room_metadata(self) -> None:
        """The window sensor must not label a room as the hub Controller."""
        source = (COMPONENT_PATH / "binary_sensor.py").read_text()
        room_source = source[
            source.index("class RoomBinarySensor"):
            source.index("class WiserSmokeAlarm")
        ]

        self.assertIn('"model": ROOM', room_source)
        self.assertNotIn('"sw_version"', room_source)

    def test_flow_translation_catalogues_have_matching_keys(self) -> None:
        """Every language must describe the live config and options flows."""

        def key_paths(value, prefix=()):
            paths = set()
            if isinstance(value, dict):
                for key, child in value.items():
                    path = (*prefix, key)
                    paths.add(path)
                    paths.update(key_paths(child, path))
            return paths

        catalogues = (
            COMPONENT_PATH / "strings.json",
            *sorted((COMPONENT_PATH / "translations").glob("*.json")),
        )
        reference = json.loads(catalogues[0].read_text())
        expected = key_paths(
            {section: reference[section] for section in ("config", "options")}
        )
        for path in catalogues[1:]:
            with self.subTest(path=path):
                translated = json.loads(path.read_text())
                actual = key_paths(
                    {
                        section: translated[section]
                        for section in ("config", "options")
                    }
                )
                self.assertEqual(actual, expected)

    def test_names_do_not_embed_device_or_room_names(self) -> None:
        forbidden_helpers = {"get_device_name", "get_room_name"}
        for filename in ENTITY_BASE_CLASSES:
            tree = ast.parse((COMPONENT_PATH / filename).read_text())
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if node.name != "name":
                    continue
                called_names = {
                    call.func.id
                    for call in ast.walk(node)
                    if isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Name)
                }
                self.assertFalse(
                    called_names & forbidden_helpers,
                    f"{filename}:{node.lineno} embeds device context",
                )

    def test_translated_entities_do_not_read_name_during_initialization(self) -> None:
        """Translation context is unavailable while entity constructors run."""
        for filename, class_names in TRANSLATED_ENTITY_BASE_CLASSES.items():
            tree = ast.parse((COMPONENT_PATH / filename).read_text())
            classes = {
                node.name: node
                for node in tree.body
                if isinstance(node, ast.ClassDef)
            }
            for class_name in class_names:
                init_method = next(
                    (
                        node
                        for node in classes[class_name].body
                        if isinstance(node, ast.FunctionDef)
                        and node.name == "__init__"
                    ),
                    None,
                )
                if init_method is None:
                    continue
                name_reads = [
                    attribute
                    for attribute in ast.walk(init_method)
                    if isinstance(attribute, ast.Attribute)
                    and isinstance(attribute.value, ast.Name)
                    and attribute.value.id == "self"
                    and attribute.attr == "name"
                ]
                self.assertEqual(
                    name_reads,
                    [],
                    f"{filename}:{init_method.lineno} reads translated name early",
                )

    def test_unique_ids_do_not_depend_on_new_entity_names(self) -> None:
        for filename in ENTITY_BASE_CLASSES:
            tree = ast.parse((COMPONENT_PATH / filename).read_text())
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if node.name != "unique_id":
                    continue
                name_reads = [
                    attribute
                    for attribute in ast.walk(node)
                    if isinstance(attribute, ast.Attribute)
                    and isinstance(attribute.value, ast.Name)
                    and attribute.value.id == "self"
                    and attribute.attr == "name"
                ]
                self.assertEqual(
                    name_reads,
                    [],
                    f"{filename}:{node.lineno} unique ID depends on entity name",
                )

    def test_all_entity_unique_ids_are_uuid_backed(self) -> None:
        uuid_helpers = {
            "get_light_binary_sensor_unique_id",
            "get_physical_entity_unique_id",
            "get_room_entity_unique_id",
            "get_unique_id",
            "get_uuid_unique_id",
        }
        for filename in ENTITY_BASE_CLASSES:
            tree = ast.parse((COMPONENT_PATH / filename).read_text())
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if node.name != "unique_id":
                    continue
                called_names = {
                    call.func.id
                    for call in ast.walk(node)
                    if isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Name)
                }
                self.assertTrue(
                    called_names & uuid_helpers,
                    f"{filename}:{node.lineno} does not generate a UUID",
                )

    def test_room_climate_has_a_translated_control_name(self) -> None:
        tree = ast.parse((COMPONENT_PATH / "climate.py").read_text())
        wiser_room = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "WiserRoom"
        )
        assignments = {
            target.id: statement.value
            for statement in wiser_room.body
            if isinstance(statement, ast.Assign)
            for target in statement.targets
            if isinstance(target, ast.Name)
        }
        translation_key = assignments.get("_attr_translation_key")
        self.assertIsInstance(translation_key, ast.Constant)
        self.assertEqual(translation_key.value, "heating")
        self.assertFalse(
            any(
                isinstance(node, ast.FunctionDef) and node.name == "name"
                for node in wiser_room.body
            )
        )

    def test_room_climate_translation_is_available(self) -> None:
        expected_names = {
            "strings.json": "Heating",
            "translations/en.json": "Heating",
            "translations/de.json": "Heizung",
            "translations/fr.json": "Chauffage",
        }
        for filename, expected_name in expected_names.items():
            translations = json.loads((COMPONENT_PATH / filename).read_text())
            self.assertEqual(
                translations["entity"]["climate"]["heating"]["name"],
                expected_name,
                filename,
            )

    def test_room_climate_preset_icons_use_entity_translation_key(self) -> None:
        icons = json.loads((COMPONENT_PATH / "icons.json").read_text())
        preset_icons = icons["entity"]["climate"]["heating"][
            "state_attributes"
        ]["preset_mode"]

        self.assertEqual(preset_icons["default"], "mdi:tune-variant")
        self.assertEqual(
            set(preset_icons["state"]),
            {
                "advance_schedule",
                "cancel_overrides",
                "boost_30m",
                "boost_1h",
                "boost_2h",
                "boost_3h",
            },
        )
        strings = json.loads((COMPONENT_PATH / "strings.json").read_text())
        labels = strings["entity"]["climate"]["heating"][
            "state_attributes"
        ]["preset_mode"]["state"]
        # Compact strategy translations are display-only; they are not preset
        # actions and deliberately do not add entries to the icon/action list.
        self.assertEqual(
            set(labels),
            set(preset_icons["state"])
            | {"away_boost", "away_override", "override", "passive"}
            | {"modulating", "temperature_limiter"},
        )
        self.assertTrue(
            all(re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", key) for key in labels)
        )
        for path in sorted((COMPONENT_PATH / "translations").glob("*.json")):
            translated = json.loads(path.read_text())
            translated_labels = translated["entity"]["climate"]["heating"][
                "state_attributes"
            ]["preset_mode"]["state"]
            self.assertEqual(set(translated_labels), set(labels), path.name)

        climate_source = (COMPONENT_PATH / "climate.py").read_text()
        self.assertIn(
            "WISER_PRESET_FROM_API.get(preset, preset)",
            climate_source,
        )
        self.assertIn(
            "WISER_PRESET_TO_API.get(preset_mode, preset_mode)",
            climate_source,
        )

    def test_smart_plug_control_is_presented_as_an_outlet(self) -> None:
        tree = ast.parse((COMPONENT_PATH / "switch.py").read_text())
        smart_plug = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef)
            and node.name == "WiserSmartPlugSwitch"
        )
        device_class = next(
            statement.value
            for statement in smart_plug.body
            if isinstance(statement, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id == "_attr_device_class"
                for target in statement.targets
            )
        )
        self.assertIsInstance(device_class, ast.Attribute)
        self.assertEqual(device_class.attr, "OUTLET")

        init_method = next(
            node
            for node in smart_plug.body
            if isinstance(node, ast.FunctionDef) and node.name == "__init__"
        )
        self.assertTrue(
            any(
                isinstance(node, ast.Assign)
                and any(
                    isinstance(target, ast.Attribute)
                    and target.attr == "_attr_translation_key"
                    for target in node.targets
                )
                and isinstance(node.value, ast.Constant)
                and node.value.value == "outlet"
                for node in init_method.body
            )
        )

    def test_entity_translation_catalogs_have_matching_keys(self) -> None:
        """Every supported language must expose the same entity labels."""
        catalogs = {
            filename: json.loads((COMPONENT_PATH / filename).read_text())["entity"]
            for filename in (
                "strings.json",
                "translations/en.json",
                "translations/de.json",
                "translations/fr.json",
            )
        }
        expected = {
            domain: set(entries)
            for domain, entries in catalogs["strings.json"].items()
        }
        for filename, catalog in catalogs.items():
            self.assertEqual(
                {domain: set(entries) for domain, entries in catalog.items()},
                expected,
                filename,
            )

    def test_standard_measurements_do_not_duplicate_ha_translations(self) -> None:
        """Device classes let Home Assistant supply standard measurement names."""
        sensor_translations = json.loads(
            (COMPONENT_PATH / "strings.json").read_text()
        )["entity"]["sensor"]
        for key in (
            "battery",
            "current",
            "humidity",
            "illuminance",
            "power",
            "temperature",
            "voltage",
            "signal_strength",
            "wifi_signal_strength",
        ):
            self.assertNotIn("name", sensor_translations.get(key, {}))

        sensor_source = (COMPONENT_PATH / "sensor.py").read_text()
        self.assertNotIn("self._attr_name = None", sensor_source)
        self.assertNotIn('self.__dict__.pop("_attr_name", None)', sensor_source)

    def test_lts_sensor_api_keys_are_never_assigned_as_names(self) -> None:
        """Legacy LTS labels may identify data but must not become UI names."""
        tree = ast.parse((COMPONENT_PATH / "sensor.py").read_text())
        wiser_sensor = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "WiserSensor"
        )
        init_method = next(
            node
            for node in wiser_sensor.body
            if isinstance(node, ast.FunctionDef) and node.name == "__init__"
        )
        name_assignments = [
            node
            for node in ast.walk(init_method)
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Attribute)
                and target.attr == "_attr_name"
                for target in node.targets
            )
        ]
        self.assertEqual(len(name_assignments), 1)
        assignment = name_assignments[0]
        self.assertIsInstance(assignment.value, ast.Name)
        self.assertEqual(assignment.value.id, "sensor_type")

        guarded_by_device_class_name = any(
            isinstance(node, ast.If)
            and any(
                isinstance(child, ast.Name)
                and child.id == "use_device_class_name"
                for child in ast.walk(node.test)
            )
            and assignment in node.body
            for node in ast.walk(init_method)
        )
        self.assertTrue(guarded_by_device_class_name)

    def test_custom_integration_translations_use_resolved_text(self) -> None:
        """Custom integrations cannot use Core's build-time translation references."""
        translations = json.loads(
            (COMPONENT_PATH / "translations/en.json").read_text()
        )
        expected = {
            ("select", "mode"): "Mode",
            ("switch", "identify"): "Identify",
            ("binary_sensor", "is_open"): "Open",
            ("binary_sensor", "is_closed"): "Closed",
            ("binary_sensor", "active"): "Active",
            ("sensor", "target_temperature"): "Target temperature",
        }
        for (domain, key), expected_name in expected.items():
            self.assertEqual(
                translations["entity"][domain][key]["name"], expected_name
            )
        for translation in sorted(
            (COMPONENT_PATH / "translations").glob("*.json")
        ):
            self.assertNotIn("[%key:", translation.read_text())
