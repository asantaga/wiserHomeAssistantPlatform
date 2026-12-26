"""Verify translated schedule service failures protect file contents."""

import ast
import logging
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from exception_test_helpers import HomeAssistantError


class ScheduleActionErrorsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        path = Path(__file__).parents[1] / "custom_components/wiser/schedules.py"
        tree = ast.parse(path.read_text())
        entity = next(node for node in tree.body if isinstance(node, ast.ClassDef))
        namespace = {"callback": lambda fn: fn, "HomeAssistantError": HomeAssistantError,
                     "DOMAIN": "wiser", "Union": __import__("typing").Union,
                     "_LOGGER": logging.getLogger(__name__)}
        exec(compile(ast.Module(body=[entity], type_ignores=[]), str(path), "exec"), namespace)
        self.entity = namespace["WiserScheduleEntity"]()
        self.error = OSError("disk full")
        self.entity._schedule = SimpleNamespace(name="User schedule", save_schedule_to_yaml_file=AsyncMock(side_effect=self.error),
                                               set_schedule_from_yaml_file=AsyncMock(), set_schedule_from_yaml_data=AsyncMock())
        self.writer = AsyncMock(side_effect=self.error)
        self.entity._data = SimpleNamespace(external_room_control=SimpleNamespace(async_write_schedule=self.writer),
                                            async_refresh=AsyncMock())

    async def test_file_failures_keep_filename_and_hide_raw_error(self):
        for method, key, argument in [("get_schedule", "schedule_save_failed", "schedule.yaml"),
                                      ("set_schedule", "schedule_load_failed", "schedule.yaml")]:
            with self.subTest(method=method):
                with self.assertRaises(HomeAssistantError) as caught:
                    await getattr(self.entity, method)(argument)
                error = caught.exception
                self.assertEqual(error.translation_domain, "wiser")
                self.assertEqual(error.translation_key, key)
                self.assertEqual(error.translation_placeholders["schedule"], "User schedule")
                self.assertEqual(error.translation_placeholders["filename"], argument)
                self.assertNotIn("error", error.translation_placeholders)
                self.assertIsNone(error.__cause__)
                self.assertTrue(error.__suppress_context__)
                self.entity.data.async_refresh.assert_not_awaited()

    async def test_string_import_failure_preserves_diagnostic_context(self):
        with self.assertRaises(HomeAssistantError) as caught:
            await self.entity.set_schedule_from_data("ScheduleData: []")
        error = caught.exception
        self.assertEqual(error.translation_key, "schedule_update_failed")
        self.assertEqual(error.translation_placeholders["error"], "disk full")
        self.assertIs(error.__cause__, self.error)

    async def test_existing_localized_validation_is_preserved(self):
        error = HomeAssistantError(translation_domain="wiser", translation_key="temperature_limiter_external_control_required")
        self.writer.side_effect = error
        for method in ("set_schedule", "set_schedule_from_data"):
            with self.assertRaises(HomeAssistantError) as caught:
                await getattr(self.entity, method)("schedule.yaml")
            self.assertIs(caught.exception, error)
