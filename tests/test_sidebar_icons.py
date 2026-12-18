"""Check custom sidebar icons load without opening a Lovelace dashboard."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, call

ROOT = Path(__file__).resolve().parents[1] / "custom_components/wiser/frontend"


class SidebarIconsTest(unittest.IsolatedAsyncioTestCase):
    def test_icons_include_official_wiser_w(self):
        source = (ROOT / "wiser-icons.js").read_text()
        self.assertIn('wiser: {', source)
        self.assertIn('viewBox: "0 0 877 768"', source)
        self.assertIn('{ name: "wiser", keywords:', source)

    async def test_icons_register_after_static_path_without_lovelace(self):
        tree = ast.parse((ROOT / "__init__.py").read_text())
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "JSModuleRegistration")
        method = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "async_register")
        register = Mock()
        version = Mock(return_value="sha256-icons")
        namespace = {
            "__file__": str(ROOT / "__init__.py"), "Path": Path,
            "card_version": version, "add_extra_js_url": register,
            "async_load_registry": AsyncMock(),
            "async_update_image_precache": AsyncMock(),
            "URL_BASE": "/wiser", "MODE_STORAGE": "storage",
            "MAJOR_VERSION": 2026, "MINOR_VERSION": 7,
            "WISER_CLIMATE_CONTROLS_MIN_HA_VERSION": (2026, 7),
        }
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(ROOT / "__init__.py"), "exec"), namespace)
        host = SimpleNamespace(
            hass=SimpleNamespace(async_add_executor_job=AsyncMock(side_effect=lambda fn, *args: fn(*args))),
            lovelace=None,
            _async_register_path=AsyncMock(),
            _async_wait_for_lovelace_resources=AsyncMock(),
        )
        register.side_effect = lambda *args: host._async_register_path.assert_awaited_once()
        await namespace["async_register"](host)
        self.assertEqual(
            version.call_args_list,
            [
                call(ROOT / "wiser-icons.js"),
                call(ROOT / "wiser-connection-security-help.js"),
                call(ROOT / "wiser-hot-water-control.js"),
                call(ROOT / "wiser-climate-controls.js"),
            ],
        )
        self.assertEqual(
            register.call_args_list,
            [
                call(host.hass, "/wiser/wiser-icons.js?v=sha256-icons"),
                call(host.hass, "/wiser/wiser-connection-security-help.js?v=sha256-icons"),
                call(
                    host.hass,
                    "/wiser/wiser-hot-water-control.js?v=sha256-icons",
                ),
                call(
                    host.hass,
                    "/wiser/wiser-climate-controls.js?v=sha256-icons",
                ),
            ],
        )
        host._async_wait_for_lovelace_resources.assert_not_awaited()

        register.reset_mock()
        host._async_register_path.reset_mock()
        namespace["MINOR_VERSION"] = 6
        await namespace["async_register"](host)
        self.assertEqual(
            register.call_args_list,
            [
                call(host.hass, "/wiser/wiser-icons.js?v=sha256-icons"),
                call(host.hass, "/wiser/wiser-connection-security-help.js?v=sha256-icons"),
                call(host.hass, "/wiser/wiser-hot-water-control.js?v=sha256-icons"),
            ],
        )
