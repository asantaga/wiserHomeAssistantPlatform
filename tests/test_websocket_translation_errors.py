"""WebSocket errors keep HA metadata and English diagnostic details together."""

import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from exception_test_helpers import HomeAssistantError
from test_power_notifications import HELPERS
from test_opentherm_hot_water import validated_schedule, default_schedule

ROOT = Path(__file__).parents[1] / "custom_components/wiser"


class WebsocketTranslationErrorsTest(unittest.TestCase):
    def test_preserves_native_and_wiser_exception_metadata(self):
        for domain, key, placeholders in [
            ("climate", "temp_out_of_range", {"check_temp": "60", "min_temp": "35", "max_temp": "55"}),
            ("wiser", "temperature_limiter_external_control_required", None),
        ]:
            error = HomeAssistantError("English diagnostic", translation_domain=domain,
                                       translation_key=key, translation_placeholders=placeholders)
            connection = SimpleNamespace(send_error=Mock())
            HELPERS["send_wiser_error"](connection, 42, "invalid_schedule", error)
            connection.send_error.assert_called_once_with(
                42, "invalid_schedule", "English diagnostic", translation_domain=domain,
                translation_key=key, translation_placeholders=placeholders)
            self.assertEqual(str(error), "English diagnostic")

    def test_untranslated_failures_get_metadata_without_losing_diagnostics(self):
        for code, key in [("invalid_schedule", "schedule_invalid"),
                          ("invalid_config", "panel_configuration_invalid"),
                          ("refresh_failed", "notification_refresh_failed"),
                          ("write_failed", "device_update_rejected"),
                          ("wiser error", "websocket_request_failed")]:
            connection = SimpleNamespace(send_error=Mock())
            HELPERS["send_wiser_error"](connection, 2, code, ValueError("Original English detail"))
            self.assertEqual(connection.send_error.call_args.args, (2, code, "Original English detail"))
            self.assertEqual(connection.send_error.call_args.kwargs["translation_key"], key)
            for path in (ROOT / "translations").glob("*.json"):
                self.assertTrue(json.loads(path.read_text())["exceptions"][key]["message"])

    def test_local_temperature_validation_uses_native_ha_range_message(self):
        schedule = default_schedule(35)
        schedule["ScheduleData"][0]["slots"][0]["Setpoint"] = "60"
        with self.assertRaises(ValueError) as caught:
            validated_schedule(schedule, 35, 55)
        connection = SimpleNamespace(send_error=Mock())
        HELPERS["send_wiser_error"](connection, 1, "invalid_schedule", caught.exception)
        self.assertIn("between 35 and 55", connection.send_error.call_args.args[2])
        self.assertEqual(connection.send_error.call_args.kwargs, {
            "translation_domain": "climate", "translation_key": "temp_out_of_range",
            "translation_placeholders": {"check_temp": "60.0", "min_temp": "35", "max_temp": "55"},
        })

    def test_every_websocket_error_uses_the_metadata_preserving_boundary(self):
        tree = ast.parse((ROOT / "websockets.py").read_text())
        direct = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                  and isinstance(node.func, ast.Attribute) and node.func.attr == "send_error"]
        self.assertEqual(len(direct), 1)
        self.assertIn("translation_key", {kw.arg for kw in direct[0].keywords})
