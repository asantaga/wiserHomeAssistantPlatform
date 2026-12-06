"""Keep standard shutter displays native and translate only Wiser attributes."""

import ast
from datetime import datetime
import json
from pathlib import Path
import re
from types import SimpleNamespace
import unittest


COMPONENT = Path(__file__).parents[1] / "custom_components/wiser"


class ShutterNativeAttributesTest(unittest.TestCase):
    """Verify native data types and the small Wiser-only catalogue extension."""

    def test_native_fields_and_states_are_not_duplicated(self):
        for path in [COMPONENT / "strings.json", *(COMPONENT / "translations").glob("*.json")]:
            attributes = json.loads(path.read_text())["entity"]["cover"]["shutter"]["state_attributes"]
            self.assertFalse(set(attributes) & {
                "current_position", "current_tilt_position", "current_state",
                "is_open", "is_closed", "lift_movement", "tilt_movement",
            }, path)
            self.assertFalse(set(attributes["control_source"]["state"]) & {
                "on", "off", "open", "closed", "unknown", "unavailable", "true", "false",
            }, path)

    def test_shutter_uses_native_dates_and_a_stable_wiser_source_key(self):
        tree = ast.parse((COMPONENT / "cover.py").read_text())
        entity = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "WiserShutter")
        method = next(node for node in entity.body if isinstance(node, ast.FunctionDef) and node.name == "extra_state_attributes")
        base = type("Base", (), {"state_attributes": property(lambda _self: {})})
        entity.bases = [ast.Name(id="Base", ctx=ast.Load())]
        entity.body = [method]
        module = ast.fix_missing_locations(ast.Module(body=[entity], type_ignores=[]))
        namespace = {"Base":base,"re":re,"MANUFACTURER_SCHNEIDER":"Schneider"}
        exec(compile(module, "cover.py", "exec"), namespace)

        class Device(SimpleNamespace):
            def __getattr__(self, _name):
                return None

        shutter = namespace["WiserShutter"]()
        shutter._device_id = 1
        shutter._device = Device(
            control_source="FromSeasonalComfort", is_open=False, is_closed=True,
            drive_config=Device(tilt_enabled=False),
            schedule=Device(name="Thursday", next=Device(
                day="Thursday",time="22:20:00",datetime=datetime(2026,12,3,22,20),setting=0,
            )),
        )
        shutter._data = Device(wiserhub=Device(rooms=Device(get_by_id=lambda _id:None)))
        attributes = shutter.extra_state_attributes
        self.assertEqual(attributes["control_source"], "from_seasonal_comfort")
        self.assertEqual(attributes["next_day_change"], "2026-12-03")
        self.assertEqual(attributes["schedule_name"], "Thursday")
        self.assertIs(attributes["is_closed"], True)
