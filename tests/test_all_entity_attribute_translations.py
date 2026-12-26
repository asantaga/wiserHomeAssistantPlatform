"""Ensure every emitted Wiser attribute has native or integration metadata."""

import ast
import json
from pathlib import Path
import re
import unittest

from attribute_test_helpers import load_attribute_helpers

C = Path(__file__).parents[1] / "custom_components/wiser"
NATIVE = json.loads(
    (Path(__file__).parent / "fixtures/native_attribute_keys.json").read_text()
)


def canonical(key):
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key).lower().replace(" ", "_")


CLASS_CONTEXTS = {
    "WiserShutter": ("cover", ["shutter"]),
    "WiserBatterySensor": ("sensor", ["battery"]),
    "WiserDeviceSignalSensor": ("sensor", ["signal"]),
    "WiserSystemHotWaterPreset": ("sensor", ["hot_water_operation_mode"]),
    "WiserSystemCircuitState": ("sensor", ["heating", "heating_channel", "hot_water"]),
    "WiserSystemOperationModeSensor": ("sensor", ["heating_operation_mode"]),
    "WiserExternalTemperatureDeltaSensor": ("sensor", ["temperature_delta"]),
    "WiserLTSOpenthermSensor": ("sensor", ["boiler_flow_temperature"]),
    "WiserEquipmentSensor": ("sensor", ["equipment_power"]),
    "WiserRoom": ("climate", ["heating"]),
    "WiserHotWater": ("climate", ["hot_water"]),
    "WiserOpenThermHotWater": ("water_heater", ["opentherm_hot_water"]),
    "WiserLight": ("light", ["light"]),
    "WiserDimmableLight": ("light", ["light"]),
    "WiserSystemSwitch": ("switch", ["away_mode", "daylight_saving"]),
    "WiserSmartPlugSwitch": ("switch", ["outlet"]),
    "WiserEVSESwitch": ("switch", ["ev_charger"]),
    "WiserShutterSummerComfortSwitch": ("switch", ["respect_summer_comfort"]),
    "WiserShutterSeasonalComfortSwitch": ("switch", ["respect_seasonal_comfort"]),
    "WiserHotWaterSwitch": ("switch", ["hot_water"]),
    "WiserSmokeAlarm": ("binary_sensor", ["smoke_alarm"]),
    "WiserSummerDiscomfortPrevention": (
        "binary_sensor",
        ["summer_discomfort_prevention"],
    ),
    "WiserPCMDeviceLimitReached": ("binary_sensor", ["pcm_device_limit_reached"]),
    "WiserStateActive": ("binary_sensor", ["active"]),
}


# Include every concrete extra-attribute producer, not just classes already translated.
def emitted(method):
    parents = {
        child: parent
        for parent in ast.walk(method)
        for child in ast.iter_child_nodes(parent)
    }

    def nested_record(node):
        while node in parents:
            parent = parents[node]
            if isinstance(parent, ast.Dict) and any(
                value is node and key is not None
                for key, value in zip(parent.keys, parent.values)
            ):
                return True
            node = parent
        return False

    keys = set()
    for n in ast.walk(method):
        if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Store):
            if isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str):
                keys.add(n.slice.value)
            elif isinstance(n.slice, ast.Name) and n.slice.id == "ATTR_BATTERY_LEVEL":
                keys.add("battery_level")
            elif not (
                isinstance(n.slice, ast.Name) and n.slice.id in {"attribute", "key"}
            ):
                raise AssertionError(
                    "Uninventoried dynamic attribute key: " + ast.unparse(n.slice)
                )
        if isinstance(n, ast.Dict) and not nested_record(n):
            keys.update(
                k.value
                for k in n.keys
                if isinstance(k, ast.Constant) and isinstance(k.value, str)
            )
            if any(
                isinstance(k, ast.Name) and k.id == "ATTR_BATTERY_LEVEL" for k in n.keys
            ):
                keys.add("battery_level")
        if (
            isinstance(n, ast.For)
            and isinstance(n.target, ast.Name)
            and n.target.id == "attribute"
            and isinstance(n.iter, (ast.Tuple, ast.List))
        ):
            keys.update(
                k.value
                for k in n.iter.elts
                if isinstance(k, ast.Constant) and isinstance(k.value, str)
            )
    return {canonical(k) for k in keys}


def attribute_contexts():
    contexts = {}
    class_attrs = {}
    for path in C.glob("*.py"):
        tree = ast.parse(path.read_text())
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
            for method in cls.body:
                if (
                    isinstance(method, ast.FunctionDef)
                    and method.name == "extra_state_attributes"
                ):
                    assert cls.name in CLASS_CONTEXTS, cls.name
                    keys = emitted(method)
                    if cls.name == "WiserRoom":
                        keys |= emitted(
                            next(
                                n
                                for n in cls.body
                                if isinstance(n, ast.FunctionDef)
                                and n.name == "_external_temperature_attributes"
                            )
                        )
                    if cls.name == "WiserLTSOpenthermSensor":
                        ot = ast.parse((C / "opentherm.py").read_text())
                        v = next(
                            n.value
                            for n in ot.body
                            if isinstance(n, ast.Assign)
                            and any(
                                isinstance(t, ast.Name)
                                and t.id == "OPENTHERM_SENSOR_PATHS"
                                for t in n.targets
                            )
                        )
                        keys |= set(ast.literal_eval(v)) - {"flame_statistics"}
                    class_attrs[cls.name] = sorted(keys)
                    domain, schemas = CLASS_CONTEXTS[cls.name]
                    for key in schemas:
                        filtered = keys
                        if cls.name == "WiserSystemSwitch":
                            filtered = {
                                (
                                    "away_mode_temperature"
                                    if key == "away_mode"
                                    else "hub_time"
                                )
                            }
                        if cls.name == "WiserSystemCircuitState":
                            heating = {
                                "percentage_demand",
                                "room_ids",
                                "is_smartvalve_preventing_demand",
                                "heating_channel_name",
                                "ch_flow_temperature",
                                "ch_pressure_bar",
                                "ch_return_temperature",
                                "relative_modulation_level",
                                "hw_temperature",
                            }
                            filtered = (
                                (keys & heating)
                                if key != "hot_water"
                                else (keys - heating)
                            )
                        contexts.setdefault(domain + "." + key, set()).update(filtered)
    for key in [
        "daily_average",
        "daily_average_100_multiplier",
        "current_price",
        "current_price_100_multiplier",
        "forecast",
        "current_day",
    ]:
        contexts["sensor.energy_tariff_" + key] = (
            {"currency", "intervals", "price_unit"}
            if key in {"forecast", "current_day"}
            else {"currency", "price_multiplier"}
        )
    contexts["water_heater.opentherm_hot_water"].update(
        {
            "operation_mode",
            "operation_list",
            "temperature",
            "temperature_unit",
            "target_temp_step",
        }
    )
    contexts["climate.heating"].update({"preset_mode", "preset_modes"})
    return contexts


class AllEntityAttributeTranslationsTest(unittest.TestCase):
    def test_nested_record_keys_are_not_mistaken_for_entity_attributes(self):
        method = ast.parse(
            "def extra_state_attributes(self):\n return {'presets':[{'mode':'boost_15m'}], **({'boost_end':None} if True else {})}"
        ).body[0]
        self.assertEqual(emitted(method), {"presets", "boost_end"})

    def test_every_emitted_attribute_is_translatable_in_native_cards(self):
        contexts = attribute_contexts()
        for path in [C / "strings.json", *(C / "translations").glob("*.json")]:
            catalogue = json.loads(path.read_text())
            for context, attributes in contexts.items():
                domain, key = context.split(".")
                entry = catalogue["entity"][domain][key]
                for attribute in attributes:
                    native = NATIVE["domains"][domain].get(attribute, {})
                    with self.subTest(
                        language=path.stem, context=context, attribute=attribute
                    ):
                        if native.get("name") or attribute in NATIVE["global"]:
                            self.assertNotIn(
                                "name",
                                entry.get("state_attributes", {}).get(attribute, {}),
                            )
                        else:
                            self.assertTrue(
                                entry.get("state_attributes", {})
                                .get(attribute, {})
                                .get("name")
                            )

    def test_no_catalogue_duplicates_native_attribute_definitions(self):
        for path in [C / "strings.json", *(C / "translations").glob("*.json")]:
            for domain, entries in json.loads(path.read_text())["entity"].items():
                for key, entry in entries.items():
                    for attribute, metadata in entry.get(
                        "state_attributes", {}
                    ).items():
                        native = NATIVE["domains"].get(domain, {}).get(attribute, {})
                        with self.subTest(
                            language=path.stem,
                            context=f"{domain}.{key}",
                            attribute=attribute,
                        ):
                            if native.get("name") or attribute in NATIVE["global"]:
                                self.assertNotIn("name", metadata)
                            self.assertFalse(
                                set(metadata.get("state", {}))
                                & set(native.get("states", []))
                            )
                            self.assertEqual(attribute, canonical(attribute))
                            self.assertFalse(
                                set(metadata.get("state", {}))
                                & {"unknown", "unavailable", "true", "false"}
                            )

    def test_missing_values_booleans_codes_and_user_names_keep_native_types(self):
        normalize = load_attribute_helpers()["normalize_wiser_attributes"]
        values = normalize(
            {
                "displayed_signal_strength": "VeryGood",
                "last_reset_reason": "Unknown",
                "pcm_status": "FaultSignalLost",
                "pcm_online": True,
                "power_on_behaviour": "LastOnBrightness",
                "led_indicator": "OffAfter2s",
                "output_type": "FilPilote",
                "covering_type": "Window",
                "facade": "NorthEast",
                "device_reception_RSSI": -70,
                "wifi_SSID": "My_Network",
                "equipment_UUID": "AABBCC",
                "control_output_state": "Off",
                "room": "Unknown",
                "name": "Normal",
                "schedule_name": "Manual",
                "available_control_states": ["selfManagement", "consumptionForceOff"],
            }
        )
        self.assertEqual(values["displayed_signal_strength"], "very_good")
        self.assertIsNone(values["last_reset_reason"])
        self.assertEqual(values["pcm_status"], "fault_signal_lost")
        self.assertIs(values["pcm_online"], True)
        self.assertIs(values["control_output_state"], False)
        self.assertEqual(values["device_reception_rssi"], -70)
        self.assertEqual(values["wifi_ssid"], "My_Network")
        self.assertEqual(values["equipment_uuid"], "AABBCC")
        self.assertEqual(values["room"], "Unknown")
        self.assertEqual(values["name"], "Normal")
        self.assertEqual(values["schedule_name"], "Manual")
        self.assertEqual(
            values["available_control_states"],
            ["self_management", "consumption_force_off"],
        )
        self.assertEqual(values["power_on_behaviour"], "last_brightness")
        self.assertEqual(values["led_indicator"], "off_after_2s")
        self.assertEqual(values["output_type"], "pilot_wire")
        self.assertEqual(values["covering_type"], "window")
        self.assertEqual(values["facade"], "northeast")
        self.assertEqual(normalize(values), values)

    def test_metadata_only_keys_keep_native_default_entity_names(self):
        catalogue = json.loads((C / "strings.json").read_text())
        for domain, key in [
            ("sensor", "battery"),
            ("light", "light"),
            ("switch", "outlet"),
        ]:
            self.assertNotIn("name", catalogue["entity"][domain][key])

    def test_default_hot_water_boosts_share_localized_labels_in_every_language(self):
        english=json.loads((C / "translations/en.json").read_text())["entity"]["water_heater"]["opentherm_hot_water"]["state"]
        for path in (C / "translations").glob("*.json"):
            entry=json.loads(path.read_text())["entity"]["water_heater"]["opentherm_hot_water"]
            for minutes in (15,30,45):
                key=f"boost_{minutes}m"
                label=entry["state"][key]
                with self.subTest(locale=path.stem,preset=key):
                    self.assertIn(str(minutes),label)
                    self.assertEqual(entry["state_attributes"]["operation_list"]["state"][key],label)
                    self.assertEqual(entry["state_attributes"]["operation_mode"]["state"][key],label)
                    if path.stem not in {"en","en-GB"}:
                        self.assertNotEqual(label,english[key])
                        self.assertNotIn("boost",label.lower())

    def test_observed_pcm_faults_are_translated_on_both_attribute_sources(self):
        normalize = load_attribute_helpers()["normalize_wiser_attributes"]
        for raw in ("FaultSignalLost", "FaultedGridUnavailable"):
            state = normalize({"pcm_status": raw})["pcm_status"]
            for path in [C / "strings.json", *(C / "translations").glob("*.json")]:
                catalogue = json.loads(path.read_text())
                for domain, key in [
                    ("sensor", "signal"),
                    ("binary_sensor", "pcm_device_limit_reached"),
                ]:
                    with self.subTest(state=state, language=path.stem, source=key):
                        translated = catalogue["entity"][domain][key][
                            "state_attributes"
                        ]["pcm_status"]["state"][state]
                        self.assertTrue(translated)
                        self.assertNotEqual(translated, state)

    def test_platforms_import_the_shared_helpers_they_call(self):
        helpers = {
            "normalize_wiser_attributes",
            "normalize_wiser_enum",
            "get_schedule_change_date",
        }
        for path in C.glob("*.py"):
            if path.name == "helpers.py":
                continue
            tree = ast.parse(path.read_text())
            used = {
                node.func.id
                for node in ast.walk(tree)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in helpers
            }
            imported = {
                alias.asname or alias.name
                for node in tree.body
                if isinstance(node, ast.ImportFrom)
                and node.level == 1
                and node.module == "helpers"
                for alias in node.names
            }
            with self.subTest(platform=path.name):
                self.assertFalse(
                    used - imported, f"Missing helper imports: {used - imported}"
                )

    def test_tariff_attribute_assignment_is_the_only_nonproperty_producer(self):
        classes = set()
        for path in C.glob("*.py"):
            tree = ast.parse(path.read_text())
            for node in tree.body:
                if isinstance(node, ast.ClassDef) and any(
                    isinstance(child, ast.Attribute)
                    and child.attr == "_attr_extra_state_attributes"
                    for child in ast.walk(node)
                ):
                    classes.add(node.name)
        self.assertEqual(classes, {"WiserTariffSensor"})
