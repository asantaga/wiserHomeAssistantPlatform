"""Regression tests for Home Assistant config-flow compatibility."""

import ast
import json
from pathlib import Path
import re
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import ClientConnectionError, ClientPayloadError, InvalidURL
import voluptuous as vol
from awesomeversion import AwesomeVersion
from awesomeversion.exceptions import AwesomeVersionException

from test_ui_options import load_functions


COMPONENT = Path(__file__).parents[1] / "custom_components/wiser"


def make_selector_config_schema(schema_dict=None):
    """Model the schema helper provided by Home Assistant."""
    return vol.Schema(
        vol.All(
            lambda value: {} if value is None else value,
            {vol.Optional("read_only"): bool, **(schema_dict or {})},
        )
    )


class SelectorConfigTest(unittest.TestCase):
    """Exercise the Wiser selectors using Home Assistant's schema contract."""

    def _load(self, native_helper=make_selector_config_schema):
        selector_module = ModuleType("homeassistant.helpers.selector")
        selector_module.make_selector_config_schema = native_helper

        class Selector:
            """Validate selector configuration during construction."""

            def __init__(self, config=None):
                self.config = self.CONFIG_SCHEMA(config)

        selector_module.Selector = Selector
        selector_module.SELECTORS = SimpleNamespace(register=lambda _key: lambda cls: cls)
        for name in (
            "BooleanSelector", "EntitySelector", "EntitySelectorConfig",
            "SelectSelector", "SelectSelectorConfig", "SelectSelectorMode", "selector",
        ):
            setattr(selector_module, name, Mock())
        tree = ast.parse((COMPONENT / "config_flow.py").read_text())
        nodes = [
            node for node in tree.body
            if (
                isinstance(node, ast.ImportFrom)
                and node.module == "homeassistant.helpers.selector"
            ) or (
                isinstance(node, ast.ClassDef)
                and node.name in {
                    "OpenThermPresetsSelector", "ExternalTemperatureCalculationSelector"
                }
            )
        ]
        namespace = {
            "vol": vol,
            "Any": object,
            "MAX_OPENTHERM_HOT_WATER_PRESETS": 10,
        }
        load_functions(
            "config_flow.py", {"_validate_opentherm_hot_water_presets"}, namespace
        )
        with patch.dict(sys.modules, {selector_module.__name__: selector_module}):
            exec(compile(ast.Module(body=nodes, type_ignores=[]), "config_flow.py", "exec"), namespace)
        return SimpleNamespace(**namespace)

    def test_selectors_accept_empty_config_and_preserve_defaults(self):
        flow = self._load()
        for config in (None, {}):
            with self.subTest(config=config):
                self.assertEqual(
                    flow.OpenThermPresetsSelector(config).config,
                    {"minimum": 35.0, "maximum": 55.0},
                )
                self.assertEqual(flow.ExternalTemperatureCalculationSelector(config).config, {})

    def test_config_validates_bounds_and_read_only(self):
        """Retain configuration coercion and reject invalid editor options."""
        flow = self._load()
        self.assertEqual(
            flow.OpenThermPresetsSelector(
                {"minimum": "40", "maximum": "60", "read_only": True}
            ).config,
            {"minimum": 40.0, "maximum": 60.0, "read_only": True},
        )
        for config in ({"minimum": "bad"}, {"read_only": "yes"}, {"unexpected": True}):
            with self.subTest(config=config), self.assertRaises(vol.Invalid):
                flow.OpenThermPresetsSelector(config)

    def test_selectors_use_home_assistant_schema_helper(self):
        native = Mock(return_value=vol.Schema({}))
        flow = self._load(native)
        self.assertIs(flow.make_selector_config_schema, native)
        self.assertEqual(native.call_count, 2)

    def test_expanded_presets_pass_the_form_schema(self):
        """Keep automatic timed defaults editable through HA validation."""
        flow = self._load()
        presets = [
            {"name": f"Preset {index}", "temperature": 45, "duration_minutes": 0}
            for index in range(10)
        ] + [
            {"name": f"Boost {duration}", "temperature": 50, "duration_minutes": duration}
            for duration in (15, 30, 45)
        ]
        schema = vol.Schema({"presets": flow.OpenThermPresetsSelector({
            "minimum": 40, "maximum": 50, "max_presets": len(presets)
        })})
        self.assertEqual(schema({"presets": presets})["presets"], [
            {**preset, "icon": ""} for preset in presets
        ])
        with self.assertRaises(vol.Invalid):
            flow.OpenThermPresetsSelector()(presets)
        for invalid in (
            presets + [{"name": "Extra", "temperature": 45}],
            [{**presets[0], "temperature": 55}, *presets[1:]],
            [{**presets[0], "name": "Auto"}, *presets[1:]],
        ):
            with self.subTest(invalid=invalid), self.assertRaises(vol.Invalid):
                schema({"presets": invalid})


class HubRegistryCompatibilityTest(unittest.TestCase):
    """Exercise hub naming through both device registry APIs."""

    def test_hub_names_use_available_registry_api(self):
        """Keep hub renaming working on both minimum and current HA."""
        for current_api in (False, True):
            with self.subTest(current_api=current_api):
                device = SimpleNamespace(id="hub-device")
                lookup = Mock(return_value=device)
                registry = SimpleNamespace(async_update_device=Mock())
                if current_api:
                    registry.async_get_device_by_identifier = lookup
                else:
                    registry.async_get_device = lookup
                data = SimpleNamespace(wiserhub=SimpleNamespace(
                    system=SimpleNamespace(name="WiserHeat123")
                ))
                hass = SimpleNamespace(data={"wiser": {"entry-id": {"data": data}}})
                functions = load_functions(
                    "__init__.py", {"_device_by_identifier", "update_hub_device_names"},
                    {
                        "DOMAIN": "wiser", "DATA": "data",
                        "dr": SimpleNamespace(async_get=lambda _hass: registry),
                        "get_hub_device_name": lambda _data: "Wiser HeatHub",
                    },
                )
                functions.update_hub_device_names(hass)
                if current_api:
                    lookup.assert_called_once_with(("wiser", "WiserHeat123"), "entry-id")
                else:
                    lookup.assert_called_once_with(identifiers={("wiser", "WiserHeat123")})
                registry.async_update_device.assert_called_once_with(
                    "hub-device", name="Wiser HeatHub"
                )
                self.assertFalse(data._wiser_show_hub_suffix)
                lookup.return_value = None
                registry.async_update_device.reset_mock()
                functions.update_hub_device_names(hass)
                registry.async_update_device.assert_not_called()


class ConfigFlowCompatibilityTest(unittest.TestCase):
    def test_connection_class_is_declared_only_in_manifest(self):
        """The deprecated ConfigFlow CONNECTION_CLASS must not be restored."""
        tree = ast.parse((COMPONENT / "config_flow.py").read_text())
        flow = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "WiserFlowHandler"
        )

        assignments = {
            target.id
            for node in flow.body
            if isinstance(node, (ast.Assign, ast.AnnAssign))
            for target in (
                node.targets if isinstance(node, ast.Assign) else [node.target]
            )
            if isinstance(target, ast.Name)
        }
        self.assertNotIn("CONNECTION_CLASS", assignments)

        manifest = json.loads((COMPONENT / "manifest.json").read_text())
        self.assertEqual(manifest["iot_class"], "local_polling")


class ConnectionSecurityTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.connection_error = type("WiserHubConnectionError", (Exception,), {})
        self.auth_error = type("WiserHubAuthenticationError", (Exception,), {})
        self.rest_error = type("WiserHubRESTError", (Exception,), {})
        self.response_error = type("WiserHubResponseError", (Exception,), {})
        self.namespace = {
            "_LOGGER": Mock(),
            "re": re,
            "vol": vol,
            "AwesomeVersion": AwesomeVersion,
            "AwesomeVersionException": AwesomeVersionException,
            "HUB_GEN2_MIN_HTTPS_VERSION": SimpleNamespace(version="4.42.22"),
            "DOMAIN": "wiser",
            "DATA": "data",
            "CONF_DIAGNOSTIC_SENSORS": "diagnostic_sensors",
            "CONF_EQUIPMENT_SENSORS": "equipment_sensors",
            "CONF_REQUIRE_HTTPS": "require_https",
            "CONF_HTTPS_FINGERPRINT": "https_fingerprint",
            "CONF_HOST": "host",
            "CONF_PORT": "port",
            "CONF_PASSWORD": "password",
            "CONF_NAME": "name",
            "CONF_HOSTNAME": "hostname",
            "CUSTOM_DATA_STORE": "/wiser",
            "DATA_SCHEMA": vol.Schema({}),
            "BooleanSelector": lambda: bool,
            "ClientConnectionError": ClientConnectionError,
            "ClientPayloadError": ClientPayloadError,
            "InvalidURL": InvalidURL,
            "WiserHubConnectionError": self.connection_error,
            "WiserHubAuthenticationError": self.auth_error,
            "WiserHubRESTError": self.rest_error,
            "WiserHubResponseError": self.response_error,
            "get_unique_id": lambda name: f"wiser-{name}",
        }
        self.client = Mock(
            return_value=SimpleNamespace(
                read_hub_data=AsyncMock(), system=SimpleNamespace(name="WiserHeat123")
            )
        )
        self.namespace["WiserAPI"] = self.client
        load_functions("connection.py", {"https_api_options", "hub_supports_https"}, self.namespace)
        self.functions = load_functions(
            "config_flow.py",
            {
                "_https_schema", "_validated_https_options", "validate_input",
                "_hub_validation_errors", "async_step_user", "async_step_zeroconf_confirm",
                "_connection_security_available", "async_step_init",
                "async_step_connection_security",
            },
            self.namespace,
        )
        self.entry = SimpleNamespace(
            entry_id="hub",
            data={"host": "wiser.local", "port": 443, "password": "existing"},
            options={"scan_interval": 60},
        )
        self.update_entry = Mock()
        self.flow = SimpleNamespace(
            config_entry=self.entry,
            discovery_info={**self.entry.data, "name": "Wiser", "hostname": "wiser.local"},
            hass=SimpleNamespace(
                data={},
                config=SimpleNamespace(config_dir="/config"),
                config_entries=SimpleNamespace(async_update_entry=self.update_entry),
            ),
            async_create_entry=Mock(side_effect=lambda **kwargs: kwargs),
            async_show_form=lambda **kwargs: kwargs,
            async_show_menu=lambda **kwargs: kwargs,
            _opentherm=lambda: None,
            _equipment_available=lambda: False,
        )
        self.flow._connection_security_available = (
            lambda: self.functions._connection_security_available(self.flow)
        )

    async def test_connection_security_is_offered_per_hub_firmware(self):
        for generation, firmware, visible in (
            (1, "4.52.3", False),
            (2, "4.42.21", False),
            (2, "unknown", False),
            (2, "4.42.22-abcdef", True),
            (2, "4.52.3", True),
        ):
            with self.subTest(generation=generation, firmware=firmware):
                system = SimpleNamespace(
                    hardware_generation=generation, active_system_version=firmware
                )
                coordinator = SimpleNamespace(wiserhub=SimpleNamespace(system=system))
                self.flow.hass.data = {"wiser": {"hub": {"data": coordinator}}}
                result = await self.functions.async_step_init(self.flow)
                self.assertEqual("connection_security" in result["menu_options"], visible)

    async def test_active_verified_https_can_be_reconfigured_without_hub_data(self):
        result = await self.functions.async_step_init(self.flow)
        self.assertNotIn("connection_security", result["menu_options"])

        self.entry.data["require_https"] = True
        result = await self.functions.async_step_init(self.flow)
        self.assertIn("connection_security", result["menu_options"])

    async def test_pinned_connection_uses_saved_credentials_and_validates_before_persisting(self):
        user_input = {"require_https": True, "https_fingerprint": ":".join(["AB"] * 32)}
        result = await self.functions.async_step_connection_security(self.flow, user_input)

        self.client.assert_called_once_with(
            host="wiser.local", port=443, secret="existing",
            extra_config_file="/config/wiser", enable_automations=False,
            require_https=True, https_fingerprint="ab" * 32,
        )
        self.client.return_value.read_hub_data.assert_awaited_once()
        self.update_entry.assert_called_once_with(self.entry, data=self.entry.data | user_input)
        self.assertEqual(result["data"], self.entry.options)

    async def test_connection_security_form_links_to_the_guide(self):
        result = await self.functions.async_step_connection_security(self.flow)
        self.assertEqual(
            result["description_placeholders"]["documentation_url"],
            "https://github.com/asantaga/wiserHomeAssistantPlatform/blob/dev/docs/verified-https.md",
        )
        for path in [COMPONENT / "strings.json", *(COMPONENT / "translations").glob("*.json")]:
            description = json.loads(path.read_text())["options"]["step"]["connection_security"]["description"]
            self.assertIn("]({documentation_url})", description, path.name)

    async def test_invalid_or_untrusted_fingerprint_cannot_replace_settings(self):
        bad_format = {"require_https": True, "https_fingerprint": "::"}
        result = await self.functions.async_step_connection_security(self.flow, bad_format)
        self.assertEqual(result["errors"], {"https_fingerprint": "invalid_https_fingerprint"})
        self.client.assert_not_called()

        self.client.return_value.read_hub_data.side_effect = self.connection_error()
        wrong_pin = {"require_https": True, "https_fingerprint": "aa" * 32}
        result = await self.functions.async_step_connection_security(self.flow, wrong_pin)
        self.assertEqual(result["errors"], {"base": "verified_https_failed"})
        self.update_entry.assert_not_called()

    async def test_setup_reports_why_hub_validation_failed(self):
        read_hub_data = self.client.return_value.read_hub_data
        incomplete_payload = self.connection_error("Incomplete response")
        incomplete_payload.__cause__ = ClientPayloadError()
        for step, connectivity_error in (
            (self.functions.async_step_user, "cannot_connect"),
            (self.functions.async_step_zeroconf_confirm, "cannot_connect_discovery"),
            (self.functions.async_step_connection_security, "verified_https_failed"),
        ):
            for error, expected in (
                (self.auth_error(), "auth_failure"),
                (self.connection_error(self.auth_error()), "auth_failure"),
                (self.connection_error(self.connection_error()), connectivity_error),
                (self.connection_error(self.rest_error()), "unexpected_response"),
                (self.connection_error(self.response_error()), "unexpected_response"),
                (self.connection_error(incomplete_payload), "unexpected_response"),
                (TypeError("'NoneType' object is not iterable"), "unexpected_response"),
                (RuntimeError("Unexpected library failure"), "unknown"),
            ):
                with self.subTest(step=step.__name__, error=error, expected=expected):
                    read_hub_data.side_effect = error
                    data = dict(self.entry.data)
                    if step == self.functions.async_step_connection_security:
                        data["require_https"] = True
                    result = await step(self.flow, data)
                    self.assertEqual(result["errors"], {"base": expected})
        self.flow.async_create_entry.assert_not_called()
        self.update_entry.assert_not_called()

    async def test_setup_rejects_an_invalid_hub_name(self):
        self.client.return_value.system.name = None
        result = await self.functions.async_step_user(self.flow, self.entry.data)
        self.assertEqual(result["errors"], {"base": "unexpected_response"})
        self.flow.async_create_entry.assert_not_called()

    def test_default_and_disabled_modes_use_legacy_transport(self):
        options = self.functions.https_api_options
        self.assertEqual(options(self.entry.data), {})
        self.assertEqual(options({"require_https": False, "https_fingerprint": "ab" * 32}), {})
        self.assertEqual(options({"require_https": True}), {"require_https": True})


if __name__ == "__main__":
    unittest.main()
