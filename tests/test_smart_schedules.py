"""Smart plan contracts, using the shape reported in issue #834."""

import ast
import asyncio
from datetime import datetime, timezone
from functools import wraps
import importlib
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, AsyncMock, patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
package = ModuleType("_wiser_smart_schedule_test")
package.__path__ = [str(ROOT / "custom_components/wiser")]
with patch.dict(sys.modules, {package.__name__: package}):
    smart = importlib.import_module(f"{package.__name__}.smart_schedules")


def hub(smart_data):
    return NS(raw_hub_data={"Schedule": {"Smart": smart_data}},
              system=NS(timezone_identifier="Europe/Paris"),
              devices=NS(equipments=NS(all=[])))


class SmartScheduleTests(unittest.TestCase):
    def test_dict_and_list_payloads_and_both_rolling_spellings(self):
        for key in ("Rolling24hView", "Rolling24HView"):
            overview = {"id": 1, key: {"currentState": "consumptionForceOff",
                "expirationDate": "2026-12-13T01:30", "commands": [
                    {"timestamp": "2026-12-12T01:30", "state": "selfManagement"}]}}
            for payload in ({"Overview": [overview]}, [{"Overview": None}, {"Overview": [overview]}]):
                wiserhub = hub(payload)
                data = smart.smart_schedule_panel_data(wiserhub,
                    zone=ZoneInfo("Europe/Paris"),
                    now=datetime(2026, 12, 13, 0, 0, tzinfo=timezone.utc))
                plan = data["schedules"][0]
                self.assertEqual(plan["current_state"], "consumptionForceOff")
                self.assertEqual(plan["expires_at"], "2026-12-13T01:30:00+01:00")
                self.assertFalse(plan["expired"])
                self.assertTrue(plan["read_only"])
                plan["commands"].clear()
                plan["overview"][key]["commands"].clear()
                self.assertEqual(len(overview[key]["commands"]), 1)

    def test_missing_null_and_malformed_data(self):
        for payload in (None, {}, [], {"Overview": None}, {"Overview": [None, {}, "bad"]}):
            self.assertEqual(smart.smart_schedule_panel_data(hub(payload))["schedules"], [])
        for view in (None, {}, {"commands": None}, {"commands": "invalid"}):
            data = smart.smart_schedule_panel_data(hub({"Overview": [{"id": 0, "Rolling24hView": view}]}))
            self.assertEqual(data["schedules"][0]["commands"], [])
            self.assertIsNone(data["schedules"][0]["expired"])

    def test_equipment_ids_do_not_collide_with_device_application_ids(self):
        wiserhub = hub({"Overview": [{"id": 1}]})
        wiserhub.devices.equipments.all = [
            NS(id=6, device_id=1, device_type="SmartPlug", equipment_name="Plug", overview_schedule_id=1),
            NS(id=21, device_id=1, device_type="EVSE", equipment_name="Charger", overview_schedule_id="1"),
            NS(id=22, device_id=1, device_type="EVSE", equipment_name="Other", overview_schedule_id=2),
        ]
        data = smart.smart_schedule_panel_data(wiserhub, lambda equipment: f"switch.equipment_{equipment.id}")
        self.assertEqual([device["entity_id"] for device in data["schedules"][0]["devices"]],
                         ["switch.equipment_6", "switch.equipment_21"])

    def test_device_attributes_link_the_correct_plan_and_are_detached(self):
        wiserhub = hub({"Overview": [{"id": 1, "extra": []}, {"id": 2}]})
        attrs = smart.overview_schedule_attributes(wiserhub, NS(equipment=NS(overview_schedule_id="1")))
        self.assertEqual(attrs["overview_schedule"]["id"], 1)
        attrs["overview_schedule"]["extra"].append("changed")
        self.assertEqual(smart.smart_overviews(wiserhub)[0]["extra"], [])
        self.assertIsNone(smart.overview_schedule_attributes(wiserhub, NS())["overview_schedule"])

    def test_expired_offset_uses_absolute_time(self):
        wiserhub = hub({"Overview": [{"id": 1, "Rolling24hView": {"expirationDate": "2026-12-12T01:30Z"}}]})
        data = smart.smart_schedule_panel_data(wiserhub, zone=ZoneInfo("Europe/London"),
                    now=datetime(2026, 12, 13, tzinfo=timezone.utc))
        self.assertEqual(data["time_zone"], "Europe/London")
        self.assertTrue(data["schedules"][0]["expired"])

    def test_expiry_in_dst_gap_is_unknown_but_explicit_offsets_are_valid(self):
        zone = ZoneInfo("Europe/London")
        now = datetime(2027, 3, 28, 1, 0, tzinfo=timezone.utc)
        for value, expected, expired in (
            ("2027-03-28T01:30:00", None, None),
            ("2027-03-28T01:30:00+00:00", "2027-03-28T01:30:00+00:00", False),
            ("2027-03-28T02:30:00", "2027-03-28T02:30:00+01:00", False),
        ):
            with self.subTest(value=value):
                wiserhub = hub({"Overview": [{"id": 1, "Rolling24hView": {
                    "expirationDate": value,
                }}]})
                plan = smart.smart_schedule_panel_data(
                    wiserhub, zone=zone, now=now,
                )["schedules"][0]
                self.assertEqual(plan["expiration_date"], value)
                self.assertEqual(plan["expires_at"], expected)
                self.assertIs(plan["expired"], expired)


class SmartWebsocketTests(unittest.TestCase):
    def setUp(self):
        path = ROOT / "custom_components/wiser/websockets.py"
        self.tree = ast.parse(path.read_text())
        self.functions = {node.name: node for node in ast.walk(self.tree)
                          if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def load(self, name, namespace):
        node = self.functions[name]
        node.decorator_list = []
        exec(compile(ast.Module(body=[node], type_ignores=[]), "websockets", "exec"), namespace)
        return namespace[name]

    def test_smart_lookup_bypasses_regular_enum_and_serializer(self):
        coordinator = NS(wiserhub=hub({"Overview": [{"id": 7}]}))
        connection = Mock()
        namespace = dict(ActiveConnection=object, get_api_for_hub=lambda _: coordinator,
                         _smart_schedule_data=lambda _, data: smart.smart_schedule_panel_data(data.wiserhub),
                         send_wiser_error=Mock())
        handler = self.load("websocket_get_schedule_by_id", namespace)
        for schedule_id in (7, 8):
            asyncio.run(handler(None, connection, {"id": 42, "schedule_type": "Smart", "schedule_id": schedule_id}))
        self.assertEqual(connection.send_result.call_args.args[1]["id"], 7)
        namespace["send_wiser_error"].assert_called_once()

    def test_smart_reads_agree_on_time_zone_and_resolve_switches_by_equipment_id(self):
        wiserhub = hub({"Overview": [{"id": 1, "Rolling24hView": {
            "expirationDate": "2026-12-27T20:00",
        }}]})
        wiserhub.system.timezone_identifier = None
        wiserhub.devices.equipments.all = [
            NS(id=6, device_id=1, device_type="SmartPlug", equipment_name="Plug", overview_schedule_id=1),
            NS(id=21, device_id=1, device_type="EVSE", equipment_name="Charger", overview_schedule_id=1),
            NS(id=31, device_id=1, device_type="SmartPlug", equipment_name="Unmatched", overview_schedule_id=1),
        ]
        wiserhub.devices.smartplugs = NS(all=[NS(id=1, equipment_id=7), NS(id=42, equipment_id=6)])
        wiserhub.devices.evse = NS(all=[NS(id=-21, equipment_id=21)])
        registry = NS(async_get_entity_id=lambda _domain, _platform, unique: "switch." + unique)
        now = datetime(2026, 12, 27, 19, 30, tzinfo=timezone.utc)
        paris = ZoneInfo("Europe/Paris")
        namespace = dict(ActiveConnection=object, DOMAIN="wiser", UTC=timezone.utc,
            get_api_for_hub=lambda _: NS(
                wiserhub=wiserhub, last_update_success=True,
                _tariff_timezones=(paris, paris),
            ),
            smart_schedule_panel_data=lambda *args, **kwargs: smart.smart_schedule_panel_data(
                *args, **kwargs, now=now
            ),
            er=NS(async_get=lambda _: registry), send_wiser_error=Mock(),
            get_physical_entity_unique_id=lambda _data, _domain, device_id, entity_type: f"{entity_type}_{device_id}")
        self.load("_smart_schedule_data", namespace)
        list_plans = self.load("websocket_get_smart_schedules", namespace)
        get_plan = self.load("websocket_get_schedule_by_id", namespace)
        connection = Mock()
        hass = NS(states=NS(get=lambda _: object()))
        asyncio.run(list_plans(hass, connection, {"id": 42}))
        result = connection.send_result.call_args.args[1]
        plan = result["schedules"][0]
        self.assertEqual(result["time_zone"], "Europe/Paris")
        self.assertEqual(plan["expires_at"], "2026-12-27T20:00:00+01:00")
        self.assertTrue(plan["expired"])
        self.assertEqual([device["entity_id"] for device in plan["devices"]],
                         ["switch.outlet_42", "switch.ev_charger_-21", None])
        asyncio.run(get_plan(hass, connection, {"id": 43, "schedule_type": "Smart", "schedule_id": 1}))
        connection.send_result.assert_called_with(43, plan)

    def test_smart_reads_reject_cached_plans_when_the_hub_is_unavailable(self):
        coordinator = NS(
            wiserhub=hub({"Overview": [{"id": 7}]}), last_update_success=False
        )
        namespace = dict(
            ActiveConnection=object,
            get_api_for_hub=lambda _: coordinator,
            send_wiser_error=Mock(),
        )
        self.load("_smart_schedule_data", namespace)
        for handler_name, msg in (
            ("websocket_get_smart_schedules", {"id": 42}),
            ("websocket_get_schedule_by_id", {
                "id": 42, "schedule_type": "Smart", "schedule_id": 7,
            }),
        ):
            with self.subTest(handler=handler_name):
                connection = Mock()
                handler = self.load(handler_name, namespace)
                asyncio.run(handler(None, connection, msg))
                connection.send_result.assert_not_called()
                self.assertEqual(namespace["send_wiser_error"].call_args.args[:3],
                                 (connection, 42, "hub_unavailable"))

    def test_panel_missing_hub_returns_structured_error(self):
        namespace = dict(ActiveConnection=object, get_api_for_hub=lambda _: None,
                         send_wiser_error=Mock())
        handler = self.load("websocket_get_smart_schedules", namespace)
        connection = Mock()
        asyncio.run(handler(None, connection, {"id": 42}))
        connection.send_result.assert_not_called()
        namespace["send_wiser_error"].assert_called_once()

    def test_generated_plans_cannot_enter_any_schedule_write_handler(self):
        namespace = dict(wraps=wraps, send_wiser_error=Mock())
        decorate = self.load("_editable_schedule_only", namespace)
        writer = AsyncMock()
        asyncio.run(decorate(writer)(None, Mock(), {"id": 1, "schedule_type": "Smart"}))
        writer.assert_not_awaited()
        namespace["send_wiser_error"].assert_called_once()
        for action in ("assign", "create", "rename", "delete", "save", "copy"):
            decorators = [ast.unparse(node) for node in
                          self.functions[f"websocket_{action}_schedule"].decorator_list]
            self.assertIn("_editable_schedule_only", decorators)
            # HA schedules async handlers through async_response; the async
            # rejection guard must be inside that synchronous callback wrapper.
            self.assertLess(decorators.index("websocket_api.async_response"),
                            decorators.index("_editable_schedule_only"))

    def test_smart_endpoint_is_registered_and_protected(self):
        node = self.functions["websocket_get_smart_schedules"]
        self.assertIn("_require_hub_read", [ast.unparse(decorator) for decorator in node.decorator_list])
        registration = [node for node in ast.walk(self.tree) if isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name) and node.func.id == "async_register_command"]
        self.assertTrue(any(ast.unparse(node.args[1]) == "websocket_get_smart_schedules" for node in registration))


if __name__ == "__main__":
    unittest.main()
