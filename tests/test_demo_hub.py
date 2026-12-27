"""Verify demo setup gates, local commands and entry-scoped cleanup."""

import asyncio
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import ClientConnectionError, ClientSession

from test_ui_options import COMPONENT, load_functions

# Import the standalone simulator without initializing Home Assistant.
package = ModuleType("wiser_demo_test")
package.__path__ = [str(COMPONENT)]
sys.modules[package.__name__] = package
data = import_module("wiser_demo_test.demo_data")
DemoHub = import_module("wiser_demo_test.demo_hub").DemoHub


class DemoHubTest(unittest.IsolatedAsyncioTestCase):
    def test_demo_entity_ids_combine_device_and_entity_labels_once(self):
        functions = load_functions("entity.py", {"_demo_object_id"}, {})
        for area, device, entity, expected in (
            ("", "wiser_ev_charger", "ev_charger", "ev_charger"),
            ("", "wiser_hot_water", "hot_water_demand", "hot_water_demand"),
            ("demo_lounge", "wiser_dimmablelight_ceiling_light", "light_mode", "lounge_dimmablelight_ceiling_light_mode"),
            ("demo_lounge", "wiser_shutter_window_blind", "shutter", "lounge_shutter_window_blind"),
            ("demo_lounge", "wiser_windowdoorsensor_front_window", "active", "lounge_windowdoorsensor_front_window_active"),
        ):
            with self.subTest(entity=entity):
                self.assertEqual(
                    functions._demo_object_id("wiser_heathub_demo", area, device, entity),
                    f"wiser_heathub_demo_{expected}",
                )

    def test_fixtures_report_real_device_types_for_native_naming(self):
        domain, _, _ = data.demo_fixtures("relay")
        devices = {device["id"]: device for device in domain["Device"]}
        for device_id, expected_type in (
            (4, "DimmableLight"), (6, "TemperatureHumiditySensor"),
            (7, "WindowDoorSensor"), (9, "PowerTagE"), (10, "LoadControl"),
        ):
            with self.subTest(device_id=device_id):
                self.assertEqual(devices[device_id]["ProductType"], expected_type)
        self.assertEqual(devices[3]["Name"], "Smart Plug")
        self.assertNotIn("Name", devices[4])
        self.assertEqual(domain["Light"][0]["Name"], "Ceiling Light")
        self.assertEqual(devices[7]["Name"], "Front Window")
        self.assertEqual(devices[7]["BatteryLevel"], "TwoThirds")
        self.assertNotIn("BatteryVoltage", devices[7])
        self.assertEqual(devices[7]["DisplayedSignalStrength"], "Good")
        self.assertLess(devices[7]["ReceptionOfDevice"]["Rssi"], 0)

    async def test_two_instances_do_not_share_state_or_accept_each_others_secret(self):
        relay, boiler = DemoHub("relay"), DemoHub("opentherm_fault")
        for demo in (relay, boiler):
            await demo.async_start()
            self.addAsyncCleanup(demo.async_close)
        relay_url = f"http://127.0.0.1:{relay.port}/data/v2"
        boiler_url = f"http://127.0.0.1:{boiler.port}/data/v2"
        directory = Path(relay.extra_config_file).parent
        async with ClientSession() as client:
            async with client.patch(
                relay_url + "/domain/SmartPlug/30",
                headers={"SECRET": boiler.secret}, json={"RequestOutput": "On"},
            ) as response:
                self.assertEqual(response.status, 401)
            async with client.patch(
                relay_url + "/domain/SmartPlug/30",
                headers={"SECRET": relay.secret}, json={"RequestOutput": "On"},
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual((await response.json())["OutputState"], "On")
            async with client.get(boiler_url + "/domain", headers={"SECRET": boiler.secret}) as response:
                self.assertEqual(response.status, 200)
                domain = await response.json()
                self.assertEqual(domain["SmartPlug"][0]["OutputState"], "Off")
                self.assertNotIn("HotWater", domain)
                self.assertEqual(domain["System"]["OpenThermConnectionStatus"], "Connected")
            async with client.get(boiler_url + "/opentherm", headers={"SECRET": boiler.secret}) as response:
                self.assertEqual((await response.json())["operationalData"]["SlaveStatus"] & 1, 1)
            for endpoint, field, value in (
                ("/openTherm/", "dhwFlowSetpoint", 510),
                ("/opentherm/preDefinedRemoteBoilerParameters", "dhwSetpoint", 520),
            ):
                async with client.patch(
                    boiler_url + endpoint, headers={"SECRET": boiler.secret}, json={field: value},
                ) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual((await response.json())[field], value)
            async with client.get(relay_url + "/schedules", headers={"SECRET": relay.secret}) as response:
                schedules = await response.json()
                self.assertEqual([plan["id"] for plan in schedules["Smart"]["Overview"]], [901, 902])
                self.assertTrue(schedules["Heating"][0]["Next"])
            await relay.async_close()
            self.assertFalse(directory.exists())
            with self.assertRaises(ClientConnectionError):
                await client.get(relay_url + "/domain", headers={"SECRET": relay.secret})
            async with client.get(boiler_url + "/domain", headers={"SECRET": boiler.secret}) as response:
                self.assertEqual(response.status, 200)

    def test_tariff_and_smart_plan_across_summer_clock_change(self):
        now = datetime(2026, 3, 29, 0, tzinfo=timezone.utc)
        self.assertEqual(len(data.demo_tariff(now)["EnergyTariff"]["CurrentDay"]), 23)
        plan = data.demo_smart_plan(902, now)["Rolling24hView"]
        self.assertEqual([command["timestamp"] for command in plan["commands"]],
                         ["2026-03-29T00:30:00+00:00", "2026-03-29T05:30:00+01:00",
                          "2026-03-30T00:30:00+01:00"])


class DemoFlowTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.functions = load_functions(
            "config_flow.py",
            {"_demo_available", "_async_demo_menu_labels", "async_step_init", "async_step_user",
             "async_step_developer_setup", "async_step_demo_hub",
             "async_step_demo_profile", "async_step_demo_remove"},
            {**vars(data), "Path": Path, "DOMAIN": "wiser",
             "async_get_translations": AsyncMock(return_value={
                 "component.wiser.config.step.developer_setup.menu_options.manual_hub": "Connecter une box Wiser",
                 "component.wiser.options.step.init.menu_options.demo_profile": "Changer le profil de simulation",
             }),
             "config_entries": SimpleNamespace(SOURCE_USER="user"),
             "get_unique_id": lambda name: f"wiser-{name}", "CONF_NAME": "name",
             "CONF_LEGACY_NAMING": "legacy_naming", "CONF_SHOW_WISER_SIDEBAR": "show_wiser_sidebar",
             "CONF_EQUIPMENT_SENSORS": "equipment_sensors",
             "CONF_OPENTHERM_HOT_WATER_CONTROL": "opentherm_hot_water_control",
             "CONF_AUTOMATIONS_PASSIVE": "automations_passive",
             "_demo_profile_schema": Mock(), "vol": SimpleNamespace(Schema=dict, Required=str),
             "BooleanSelector": Mock()},
        )

    async def test_demo_options_show_localized_labels_and_fallbacks(self):
        flow = SimpleNamespace(
            config_entry=SimpleNamespace(data={"demo_hub": True}),
            hass=SimpleNamespace(config=SimpleNamespace(language="fr")),
            _opentherm=lambda: True,
            async_show_menu=lambda **kwargs: kwargs,
        )
        menu = await self.functions.async_step_init(flow)
        self.assertEqual(menu["step_id"], "init")
        self.assertEqual(menu["menu_options"]["demo_profile"], "Changer le profil de simulation")
        self.assertEqual(menu["menu_options"]["demo_remove"], "Remove demo hub")
        self.assertEqual(menu["menu_options"]["opentherm"], "OpenTherm")

    async def test_setup_requires_local_marker_and_explicit_confirmation(self):
        with TemporaryDirectory() as directory:
            marker = Path(directory, data.DEMO_ENABLE_FILE)
            flow = SimpleNamespace(
                context={"source": "user"},
                hass=SimpleNamespace(
                    config=SimpleNamespace(language="fr", path=lambda name: str(Path(directory, name))),
                    async_add_executor_job=AsyncMock(side_effect=lambda func: func()),
                ),
                async_abort=Mock(), async_create_entry=Mock(), async_show_form=Mock(),
                async_show_menu=Mock(), async_set_unique_id=AsyncMock(),
                _abort_if_unique_id_configured=Mock(),
            )
            flow._demo_available = lambda: self.functions._demo_available(flow)
            flow.async_step_developer_setup = lambda: self.functions.async_step_developer_setup(flow)
            self.assertFalse(await flow._demo_available())
            await self.functions.async_step_demo_hub(flow, {"confirm_demo": True, "demo_profile": "relay"})
            flow.async_abort.assert_called_once_with(reason="demo_unavailable")
            marker.touch()
            flow.context["source"] = "zeroconf"
            self.assertFalse(await flow._demo_available())
            flow.context["source"] = "user"
            await self.functions.async_step_user(flow)
            flow.async_show_menu.assert_called_once_with(
                step_id="developer_setup",
                menu_options={
                    "manual_hub": "Connecter une box Wiser",
                    "demo_hub": "Advanced developer setup",
                },
            )
            await self.functions.async_step_demo_hub(flow, {"confirm_demo": False, "demo_profile": "relay"})
            flow.async_create_entry.assert_not_called()
            await self.functions.async_step_demo_hub(flow, {"confirm_demo": True, "demo_profile": "relay"})
            flow.async_set_unique_id.assert_awaited_with("wiser-WiserDemo")
            flow._abort_if_unique_id_configured.assert_called()
            result = flow.async_create_entry.call_args.kwargs
            self.assertEqual(result["data"], {"name": "WiserDemo", "demo_hub": True})
            self.assertEqual(result["options"]["demo_profile"], "relay")

    async def test_profile_change_and_remove_are_demo_only(self):
        remove = AsyncMock(return_value={"require_restart": False})
        real = SimpleNamespace(entry_id="real", data={}, options={"setting": True})
        demo = SimpleNamespace(entry_id="demo", data={"demo_hub": True}, options={"setting": True})
        flow = SimpleNamespace(
            config_entry=real, async_abort=Mock(), async_create_entry=Mock(), async_show_form=Mock(),
            hass=SimpleNamespace(config_entries=SimpleNamespace(async_remove=remove)),
        )
        await self.functions.async_step_demo_remove(flow, {"confirm": True})
        await self.functions.async_step_demo_profile(flow, {"demo_profile": "opentherm"})
        remove.assert_not_awaited()
        flow.async_create_entry.assert_not_called()
        flow.config_entry = demo
        await self.functions.async_step_demo_profile(flow, {"demo_profile": "opentherm"})
        flow.async_create_entry.assert_called_once_with(data={"setting": True, "demo_profile": "opentherm"})
        await self.functions.async_step_demo_remove(flow, {"confirm": False})
        remove.assert_not_awaited()
        await self.functions.async_step_demo_remove(flow, {"confirm": True})
        remove.assert_awaited_once_with("demo")


class DemoLifecycleTest(unittest.IsolatedAsyncioTestCase):
    def test_restored_demo_entity_id_uses_the_registered_default(self):
        old_id = "select.wiser_heatingactuator_output_type"
        suggested = "wiser_heathub_demo_kitchen_heatingactuator_heating_actuator_output_type"
        registry = SimpleNamespace(
            async_get_available_entity_id=Mock(return_value=f"select.{suggested}"),
            async_update_entity=Mock(),
        )
        entity_registry = SimpleNamespace(
            async_get=Mock(return_value=registry),
            async_entries_for_config_entry=Mock(return_value=[
                SimpleNamespace(entity_id=old_id, suggested_object_id=suggested),
                SimpleNamespace(entity_id="sensor.wiser_heathub_demo_battery", suggested_object_id="wiser_heathub_demo_battery"),
                SimpleNamespace(entity_id="sensor.test_without_suggestion", suggested_object_id=None),
            ]),
        )
        helpers = ModuleType("homeassistant.helpers")
        helpers.entity_registry = entity_registry
        util = ModuleType("homeassistant.util")
        util.slugify = Mock(return_value="wiser_heathub_demo")
        functions = load_functions(
            "entity.py", {"repair_restored_demo_entity_ids", "_rename_demo_entity"},
            {"__package__": package.__name__},
        )
        with patch.dict(sys.modules, {"homeassistant.helpers": helpers, "homeassistant.util": util}):
            functions.repair_restored_demo_entity_ids(object(), "demo")
        entity_registry.async_entries_for_config_entry.assert_called_once_with(registry, "demo")
        registry.async_update_entity.assert_called_once_with(old_id, new_entity_id=f"select.{suggested}")

    async def test_demo_removes_only_unchanged_areas_it_created_and_uses_exclusively(self):
        timestamp = datetime(2026, 12, 26, tzinfo=timezone.utc)
        areas = {
            name: SimpleNamespace(id=name, modified_at=timestamp)
            for name in ("existing", "shared_device", "shared_entity", "edited")
        }

        def create_area(name):
            area = SimpleNamespace(id=name, modified_at=timestamp)
            areas[name] = area
            return area

        registry = SimpleNamespace(
            async_get_area_by_name=areas.get,
            async_create=Mock(side_effect=create_area),
            async_get_area=areas.get,
            async_delete=Mock(),
        )
        update_entry = Mock()
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update_entry))
        entry = SimpleNamespace(data={"demo_hub": True})
        functions = load_functions(
            "__init__.py", {"_prepare_demo_room_areas", "_remove_demo_room_areas"},
            {
                **vars(data), "ar": SimpleNamespace(async_get=Mock(return_value=registry)),
                "dr": SimpleNamespace(
                    async_get=Mock(),
                    async_entries_for_area=lambda _, area: {
                        "demo": [SimpleNamespace(config_entry_id="demo")],
                        "shared_device": [SimpleNamespace(config_entries={"real"})],
                    }.get(area, []),
                ),
                "er": SimpleNamespace(
                    async_get=Mock(),
                    async_entries_for_area=lambda _, area: (
                        [SimpleNamespace(config_entry_id="real")] if area == "shared_entity" else []
                    ),
                ),
            },
        )
        functions._prepare_demo_room_areas(
            hass, entry, [SimpleNamespace(name="existing"), SimpleNamespace(name="demo")]
        )
        registry.async_create.assert_called_once_with("demo")
        self.assertEqual(update_entry.call_args.kwargs["data"][data.DEMO_CREATED_AREAS], {
            "demo": timestamp.isoformat(),
        })
        functions._remove_demo_room_areas(hass, "demo", {
            "demo": timestamp.isoformat(), "shared_device": timestamp.isoformat(),
            "shared_entity": timestamp.isoformat(), "edited": "prior-version",
        })
        registry.async_delete.assert_called_once_with("demo")

    async def test_unload_and_delete_leave_the_real_hub_and_shared_services_in_place(self):
        simulator = SimpleNamespace(async_close=AsyncMock())
        real = SimpleNamespace(is_demo=False, wiserhub=SimpleNamespace(hotwater=False))
        demo = SimpleNamespace(is_demo=True, external_room_control=SimpleNamespace(async_shutdown=AsyncMock()))
        real_runtime = {"data": real}
        demo_runtime = {"data": demo, data.DEMO_SERVER: simulator, "listener": Mock()}
        hass = SimpleNamespace(
            data={"wiser": {"real": real_runtime, "demo": demo_runtime}},
            config_entries=SimpleNamespace(async_unload_platforms=AsyncMock(return_value=True)),
        )
        cleanup = AsyncMock()
        store = Mock(return_value=SimpleNamespace(async_remove=cleanup))
        namespace = {
            **vars(data), "DOMAIN": "wiser", "DATA": "data", "UPDATE_LISTENER": "listener",
            "WISER_PLATFORMS": ["switch"], "ROOM_NAMES_STORAGE_KEY": "wiser.{}.room_names",
            "_async_refresh_shared_services": AsyncMock(), "async_unload_card_updates": AsyncMock(),
            "async_update_wiser_panel": AsyncMock(), "update_hub_device_names": Mock(),
            "Store": store, "asyncio": asyncio, "_LOGGER": Mock(),
        }
        functions = load_functions(
            "__init__.py", {"_shared_service_owner", "async_unload_entry", "async_remove_entry"}, namespace
        )
        self.assertIs(functions._shared_service_owner(hass), real)
        real_entry = SimpleNamespace(entry_id="real", data={})
        demo_entry = SimpleNamespace(entry_id="demo", data={"demo_hub": True})
        await functions.async_remove_entry(hass, real_entry)
        store.assert_not_called()
        self.assertTrue(await functions.async_unload_entry(hass, demo_entry))
        await functions.async_remove_entry(hass, demo_entry)
        simulator.async_close.assert_awaited_once()
        hass.config_entries.async_unload_platforms.assert_awaited_once_with(demo_entry, ["switch"])
        functions._async_refresh_shared_services.assert_not_awaited()
        functions.async_unload_card_updates.assert_not_awaited()
        functions.update_hub_device_names.assert_not_called()
        self.assertEqual(hass.data["wiser"], {"real": real_runtime})
        self.assertEqual(cleanup.await_count, 4)
        self.assertTrue(all("demo" in args[2] for args, _ in store.call_args_list))
