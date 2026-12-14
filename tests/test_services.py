"""Regression tests for Wiser services."""

import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


SERVICES_PATH = (
    Path(__file__).resolve().parents[1] / "custom_components/wiser/services.py"
)


class ScheduleFileAccessTest(unittest.TestCase):
    def test_resolves_schedule_files_under_wiser(self):
        tree = ast.parse(SERVICES_PATH.read_text())
        helper = next(
            node for node in tree.body if getattr(node, "name", "") == "_resolve_schedule_path"
        )
        scope = {"Path": Path, "ServiceValidationError": ValueError}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), "services.py", "exec"), scope)
        resolve = scope["_resolve_schedule_path"]
        with TemporaryDirectory() as temp:
            config = Path(temp).resolve()
            schedules = config / "wiser" / "schedules"
            schedules.mkdir(parents=True)
            (schedules / "elsewhere").symlink_to(config / "missing")
            expected = str(schedules / "kitchen.yaml")
            self.assertEqual(resolve(temp, "kitchen.yaml"), expected)
            self.assertEqual(resolve(temp, expected), expected)
            for filename in ("", "../outside.yaml", "elsewhere/kitchen.yaml", str(config / "outside.yaml")):
                with self.subTest(filename=filename), self.assertRaises(ValueError):
                    resolve(temp, filename)


    def test_file_actions_use_admin_registration(self):
        tree = ast.parse(SERVICES_PATH.read_text())
        handlers = {
            node.args[3].id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "async_register_admin_service"
        }
        self.assertTrue({"get_schedule", "set_schedule"}.issubset(handlers))


class ScheduleExportDirectoryTest(unittest.TestCase):
    """Test schedule export directory creation."""

    def test_directory_creation_does_not_depend_on_aiofiles_os(self) -> None:
        """Directory creation uses the HA executor without importing aiofiles."""
        source = SERVICES_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported_modules = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        }

        self.assertFalse(
            any(
                module == "aiofiles" or module.startswith("aiofiles.")
                for module in imported_modules
            )
        )
        self.assertIn("hass.async_add_executor_job", source)
        self.assertIn(
            "partial(os.makedirs, file_dir, exist_ok=True)",
            source,
        )
