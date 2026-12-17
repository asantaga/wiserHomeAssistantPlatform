"""Regression tests for Wiser services."""

import ast
from functools import wraps
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock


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

    def test_hub_wide_actions_use_admin_registration(self):
        tree = ast.parse(SERVICES_PATH.read_text())
        handlers = {
            node.args[3].id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "async_register_admin_service"
        }
        self.assertTrue(
            {
                "get_schedule",
                "set_schedule",
                "set_schedule_from_data",
                "copy_schedule",
                "assign_schedule",
                "async_set_opentherm_parameter",
            }.issubset(handlers)
        )

    def test_schedule_websocket_writes_require_an_admin(self):
        tree = ast.parse(SERVICES_PATH.with_name("websockets.py").read_text())
        handlers = {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef)
            and any(ast.unparse(decorator) == "websocket_api.require_admin" for decorator in node.decorator_list)
        }
        for action in ("assign", "create", "rename", "delete", "save", "copy"):
            self.assertIn(f"websocket_{action}_schedule", handlers)


class DeviceModePermissionTest(unittest.IsolatedAsyncioTestCase):
    async def test_checks_every_target_before_changing_any_device(self):
        tree = ast.parse(SERVICES_PATH.read_text())
        handler = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.AsyncFunctionDef) and node.name == "set_device_mode"
        )
        denied = "select.denied"
        permissions = Mock(check_entity=lambda entity, _: entity != denied)
        user = SimpleNamespace(is_admin=False, permissions=permissions)
        lookup = Mock()
        scope = {
            "callback": lambda func: func,
            "hass": SimpleNamespace(auth=SimpleNamespace(async_get_user=AsyncMock(return_value=user))),
            "get_entity_from_entity_id": lookup,
            "ATTR_ENTITY_ID": "entity_id",
            "ATTR_MODE": "mode",
            "POLICY_CONTROL": "control",
            "Unauthorized": Mock(return_value=PermissionError()),
        }
        exec(compile(ast.Module(body=[handler], type_ignores=[]), "services.py", "exec"), scope)
        call = SimpleNamespace(
            data={"entity_id": ["select.allowed", denied], "mode": "auto"},
            context=SimpleNamespace(user_id="user"),
        )
        with self.assertRaises(PermissionError):
            await scope["set_device_mode"](call)
        lookup.assert_not_called()


class HotWaterBoostPermissionTest(unittest.IsolatedAsyncioTestCase):
    async def test_requires_control_of_the_selected_hubs_hot_water_device(self):
        tree = ast.parse(SERVICES_PATH.read_text())
        guard = next(
            node for node in tree.body
            if getattr(node, "name", "") == "_async_require_hotwater_control"
        )
        device = SimpleNamespace(id="hot-water-device")
        registry = SimpleNamespace(async_get_device=Mock(return_value=device))
        entries = [
            SimpleNamespace(
                domain="switch", entity_id="switch.other_hub", platform="wiser",
                config_entry_id="other",
            ),
            SimpleNamespace(
                domain="sensor", entity_id="sensor.hot_water", platform="wiser",
                config_entry_id="selected",
            ),
        ]
        scope = {
            "dr": SimpleNamespace(async_get=Mock(return_value=registry)),
            "er": SimpleNamespace(async_get=Mock(), async_entries_for_device=Mock(return_value=entries)),
            "get_identifier": Mock(return_value="stored-hot-water-device"),
            "DOMAIN": "wiser",
            "POLICY_CONTROL": "control",
            "Unauthorized": Mock(return_value=PermissionError()),
        }
        exec(compile(ast.Module(body=[guard], type_ignores=[]), "services.py", "exec"), scope)
        check = scope["_async_require_hotwater_control"]
        user = SimpleNamespace(is_admin=False, permissions=Mock())
        user.permissions.check_entity.side_effect = lambda entity, _: entity != "switch.hot_water"
        hass = SimpleNamespace(auth=SimpleNamespace(async_get_user=AsyncMock(return_value=user)))
        instance = SimpleNamespace(
            config_entry=SimpleNamespace(entry_id="selected"),
            wiserhub=SimpleNamespace(hotwater=SimpleNamespace(id=1)),
        )
        context = SimpleNamespace(user_id="normal")
        with self.assertRaises(PermissionError):
            await check(hass, context, instance)
        user.permissions.check_entity.assert_not_called()

        entries.append(
            SimpleNamespace(
                domain="switch", entity_id="switch.hot_water", platform="wiser",
                config_entry_id="selected",
            )
        )
        with self.assertRaises(PermissionError):
            await check(hass, context, instance)
        user.permissions.check_entity.side_effect = None
        user.permissions.check_entity.return_value = True
        await check(hass, context, instance)
        registry.async_get_device.assert_called_with(
            identifiers={("wiser", "stored-hot-water-device")}
        )

        registry.async_get_device.reset_mock()
        registry.async_get_device_by_identifier = Mock(return_value=device)
        await check(hass, context, instance)
        registry.async_get_device_by_identifier.assert_called_once_with(
            ("wiser", "stored-hot-water-device"), "selected"
        )

        registry.async_get_device_by_identifier.return_value = None
        with self.assertRaises(PermissionError):
            await check(hass, context, instance)
        registry.async_get_device.assert_not_called()


class HubReadPermissionTest(unittest.TestCase):
    def test_sidebar_and_topology_use_read_permissions(self):
        tree = ast.parse(SERVICES_PATH.with_name("websockets.py").read_text())
        handlers = {
            node.name: [ast.unparse(decorator) for decorator in node.decorator_list]
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("websocket_get_")
        }
        for name in ("wiser_panel_config", "zigbee_data", "power_notifications", "notifications"):
            decorators = handlers[f"websocket_get_{name}"]
            self.assertIn("_require_hub_read", decorators)
            self.assertNotIn("websocket_api.require_admin", decorators)

    def test_requires_unrestricted_read_access(self):
        tree = ast.parse(SERVICES_PATH.with_name("websockets.py").read_text())
        guard = next(node for node in tree.body if getattr(node, "name", "") == "_require_hub_read")
        scope = {
            "callback": lambda func: func,
            "wraps": wraps,
            "POLICY_READ": "read",
            "Unauthorized": PermissionError,
        }
        exec(compile(ast.Module(body=[guard], type_ignores=[]), "websockets.py", "exec"), scope)
        handler = Mock()
        checked = scope["_require_hub_read"](handler)
        for allowed in (False, True):
            permissions = Mock(access_all_entities=Mock(return_value=allowed))
            connection = SimpleNamespace(
                user=SimpleNamespace(is_admin=False, permissions=permissions)
            )
            if allowed:
                checked(None, connection, {})
                handler.assert_called_once_with(None, connection, {})
            else:
                with self.assertRaises(PermissionError):
                    checked(None, connection, {})
                handler.assert_not_called()
            permissions.access_all_entities.assert_called_once_with("read")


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
