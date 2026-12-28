"""Test External Room Control without requiring Home Assistant."""

from __future__ import annotations

import ast
from asyncio import CancelledError, Event, Lock, create_task
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import logging
import math
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from exception_test_helpers import HomeAssistantError

from test_ui_options import load_functions

COMPONENT = Path(__file__).parents[1] / "custom_components/wiser"


class ExternalRoomControlClimateContractTest(unittest.TestCase):
    """Guard the climate entity against owning Passive Mode behaviour."""

    def test_external_control_does_not_replace_room_preset_or_range(self):
        tree = ast.parse((COMPONENT / "climate.py").read_text())
        obsolete_names = {
            "TEXT_EXTERNAL_ROOM_CONTROL",
            "_external_room_control_preset_modes",
        }
        self.assertFalse(
            {
                node.id
                for node in ast.walk(tree)
                if isinstance(node, ast.Name) and node.id in obsolete_names
            }
        )

    def test_passive_types_share_one_room_level_entity(self):
        tree = ast.parse((COMPONENT / "switch.py").read_text())
        classes = {
            node.name: node
            for node in tree.body
            if isinstance(node, ast.ClassDef)
        }
        passive_turn_on = next(
            node
            for node in classes["WiserPassiveModeSwitch"].body
            if isinstance(node, ast.AsyncFunctionDef) and node.name == "async_turn_on"
        )
        self.assertNotIn(
            "external_room_control", ast.unparse(passive_turn_on)
        )
        self.assertNotIn("WiserExternalRoomControlSwitch", classes)
        self.assertNotIn("WiserExternalPassiveModeSwitch", classes)
        self.assertIn(
            "data.external_room_control.is_enabled(room.id)",
            (COMPONENT / "switch.py").read_text(),
        )
        self.assertIn(
            "if data.passive_mode_enabled",
            (COMPONENT / "switch.py").read_text(),
        )

    def test_climate_reports_external_passive_overrides(self):
        climate_source = (COMPONENT / "climate.py").read_text()

        self.assertIn(
            "external_room_control.has_passive_override(self._room_id)",
            climate_source,
        )

    def test_climate_reports_passive_control_type(self):
        climate_source = (COMPONENT / "climate.py").read_text()

        self.assertIn('if self._room.is_passive_mode:', climate_source)
        self.assertIn('attrs["passive_control_type"]', climate_source)
        self.assertIn(
            "external_room_control.uses_temperature_limiter",
            climate_source,
        )
        self.assertIn('else "modulating"', climate_source)


class AdvanceScheduleClimateTest(unittest.IsolatedAsyncioTestCase):
    """Exercise the climate preset entry point for Passive schedule controls."""

    def setUp(self):
        values = SimpleNamespace(
            advance_schedule=SimpleNamespace(value="Advance Schedule"),
            cancel_overrides=SimpleNamespace(value="Cancel Overrides"),
        )
        namespace = {
            "WISER_PRESET_TO_API": {},
            "WiserPresetOptionsEnum": values,
            "_LOGGER": logging.getLogger(__name__),
            "HomeAssistantError": RuntimeError,
        }
        room_class = next(
            node for node in ast.parse((COMPONENT / "climate.py").read_text()).body
            if isinstance(node, ast.ClassDef) and node.name == "WiserRoom"
        )
        method = next(
            node for node in room_class.body
            if isinstance(node, ast.AsyncFunctionDef) and node.name == "async_set_preset_mode"
        )
        method.decorator_list = []
        exec(compile(ast.Module(body=[method], type_ignores=[]), "climate.py", "exec"), namespace)
        self.controller = SimpleNamespace(
            async_advance_passive_schedule=AsyncMock(),
            async_cancel_passive_lower_override=AsyncMock(),
            async_cancel_upper_override=AsyncMock(),
            is_schedule_advanced=lambda _room: True,
        )
        self.room = SimpleNamespace(
            id=1, name="Office", passive_mode_enabled=False,
            available_presets=["Advance Schedule", "Cancel Overrides"],
            set_preset=AsyncMock(),
            cancel_overrides=AsyncMock(return_value=True),
            is_override=True,
        )
        self.hub = SimpleNamespace(get_hub_data=AsyncMock())
        self.coordinator = SimpleNamespace(
            passive_mode_enabled=True, external_room_control=self.controller,
            wiserhub=self.hub, hub_update_lock=Lock(),
        )
        confirmation = load_functions("coordinator.py", {"async_cancel_passive_overrides"}, {
            "HomeAssistantError": RuntimeError,
            "WiserHubConnectionError": OSError,
            "WiserHubAuthenticationError": OSError,
            "WiserHubRESTError": OSError,
        })
        self.coordinator.async_cancel_passive_overrides = (
            lambda room: confirmation.async_cancel_passive_overrides(self.coordinator, room)
        )
        self.entity = SimpleNamespace(
            _room=self.room, _room_id=1, _data=self.coordinator,
            async_force_update=AsyncMock(),
        )
        self.set_preset = namespace["async_set_preset_mode"]

    async def test_advance_and_cancel_route_while_passive_is_disabled(self):
        self.coordinator.passive_mode_enabled = False
        await self.set_preset(self.entity, "Advance Schedule")
        self.controller.async_advance_passive_schedule.assert_awaited_once_with(self.room)
        await self.set_preset(self.entity, "Cancel Overrides")
        self.room.set_preset.assert_not_awaited()
        self.room.cancel_overrides.assert_awaited_once()
        self.hub.get_hub_data.assert_not_awaited()
        self.controller.async_cancel_passive_lower_override.assert_awaited_once_with(1)
        self.controller.async_cancel_upper_override.assert_awaited_once_with(1)

    async def test_unconfirmed_cancel_requires_a_fresh_read_without_an_override(self):
        for rooms, confirmed in (
            ([{"id": 1, "OverrideType": "Manual"}], False),
            ([{"id": 1}], False),
            ([{"id": 2, "OverrideType": "None"}], False),
            (None, False),
            ([{"id": 1, "OverrideType": "None"}], True),
        ):
            with self.subTest(rooms=rooms):
                self.setUp()
                self.room.cancel_overrides.return_value = False

                async def read_hub_data():
                    self.assertTrue(self.coordinator.hub_update_lock.locked())
                    self.entity.async_force_update.assert_not_awaited()
                    self.controller.async_cancel_upper_override.assert_not_awaited()
                    return {"Domain": {"Room": rooms}}

                self.hub.get_hub_data.side_effect = read_hub_data
                if confirmed:
                    async def refresh():
                        self.controller.async_cancel_passive_lower_override.assert_awaited_once_with(1)
                        self.controller.async_cancel_upper_override.assert_awaited_once_with(1)

                    self.entity.async_force_update.side_effect = refresh
                    await self.set_preset(self.entity, "Cancel Overrides")
                    self.entity.async_force_update.assert_awaited_once()
                else:
                    with self.assertRaisesRegex(RuntimeError, "Could not confirm"):
                        await self.set_preset(self.entity, "Cancel Overrides")
                    self.controller.async_cancel_passive_lower_override.assert_not_awaited()
                    self.controller.async_cancel_upper_override.assert_not_awaited()
                    self.entity.async_force_update.assert_not_awaited()
                self.hub.get_hub_data.assert_awaited_once()


class FakeStore:
    """Minimal Home Assistant Store replacement."""

    def __init__(self, *_args):
        self.async_load = AsyncMock(return_value=None)
        self.async_save = AsyncMock()


class FakeRegistry:
    """Return no registry entry unless a test explicitly adds one."""

    def __init__(self):
        self.entries = {}

    def async_get(self, entity_id):
        return self.entries.get(entity_id)


class FakeDateTimeUtil:
    """Small subset of Home Assistant datetime helpers used by the controller."""

    @staticmethod
    def now():
        return datetime.now()

    @staticmethod
    def utcnow():
        return datetime.now(timezone.utc)

    @staticmethod
    def as_utc(value):
        return value.astimezone(timezone.utc)

    @staticmethod
    def parse_datetime(value):
        return datetime.fromisoformat(value) if value else None


class FakeTemperatureConverter:
    """Convert the temperature units exercised by the controller tests."""

    @staticmethod
    def convert(value, from_unit, to_unit):
        if from_unit == to_unit:
            return value
        if from_unit == "°C" and to_unit == "°F":
            return value * 9 / 5 + 32
        if from_unit == "°F" and to_unit == "°C":
            return (value - 32) * 5 / 9
        raise ValueError(f"Unsupported conversion: {from_unit} to {to_unit}")


def load_controller():
    """Load the real controller class with lightweight dependencies."""
    tree = ast.parse((COMPONENT / "external_room_control.py").read_text())
    class_node = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef)
        and node.name == "ExternalRoomControlController"
    )
    module = ast.Module(body=[class_node], type_ignores=[])
    ast.fix_missing_locations(module)
    registry = FakeRegistry()
    namespace = {
        "ATTR_ENTITY_ID": "entity_id",
        "ATTR_HVAC_MODES": "hvac_modes",
        "ATTR_MAX_TEMP": "max_temp",
        "ATTR_MIN_TEMP": "min_temp",
        "ATTR_TARGET_TEMP_STEP": "target_temp_step",
        "ATTR_TEMPERATURE": "temperature",
        "CLIMATE_DOMAIN": "climate",
        "CONF_AUTOMATIONS_EXTERNAL_ROOM_CONTROL": "automations_external_room_control",
        "CONF_EXTERNAL_ROOM_CONTROL_ASSIGNMENTS": "external_room_control_assignments",
        "CONF_EXTERNAL_TEMPERATURE_SENSOR_ASSIGNMENTS": "external_temperature_sensor_assignments",
        "CONF_EXTERNAL_TEMPERATURE_TOLERANCE": "external_temperature_tolerance",
        "CONF_EXTERNAL_TEMPERATURE_BOOST_DURATION": "external_temperature_boost_duration",
        "CONF_EXTERNAL_TEMPERATURE_BOOST_MODE": "external_temperature_boost_mode",
        "CONF_EXTERNAL_TEMPERATURE_FIXED_BOOST": "external_temperature_fixed_boost",
        "CONF_EXTERNAL_TEMPERATURE_PROPORTIONAL_MULTIPLIER": "external_temperature_proportional_multiplier",
        "CONF_EXTERNAL_TEMPERATURE_MAX_BOOST": "external_temperature_max_boost",
        "CONF_EXTERNAL_TEMPERATURE_STALE_MINUTES": "external_temperature_stale_minutes",
        "DEFAULT_EXTERNAL_TEMPERATURE_TOLERANCE": 0.5,
        "DEFAULT_EXTERNAL_TEMPERATURE_BOOST_DURATION": 60,
        "DEFAULT_EXTERNAL_TEMPERATURE_FIXED_BOOST": 1.0,
        "DEFAULT_EXTERNAL_TEMPERATURE_PROPORTIONAL_MULTIPLIER": 1.5,
        "DEFAULT_EXTERNAL_TEMPERATURE_MAX_BOOST": 5.0,
        "DEFAULT_EXTERNAL_TEMPERATURE_STALE_MINUTES": 30,
        "EXTERNAL_TEMPERATURE_BOOST_FIXED": "fixed",
        "EXTERNAL_TEMPERATURE_BOOST_PROPORTIONAL": "proportional",
        "CONTROL_STRATEGIES": ["modulating", "temperature_limiter"],
        "CONTROL_STRATEGY_TEMPERATURE_LIMITER": "temperature_limiter",
        "DEFAULT_PASSIVE_CONTROL_STRATEGY": "modulating",
        "DOMAIN": "wiser",
        "FROST_PROTECTION_TEMPERATURE": 5.0,
        "HVACMode": SimpleNamespace(
            HEAT="heat", COOL="cool", HEAT_COOL="heat_cool", OFF="off", AUTO="auto"
        ),
        "HomeAssistantError": HomeAssistantError,
        "CancelledError": CancelledError,
        "Lock": Lock,
        "MAX_SCHEDULE_TEMPERATURE": 30.0,
        "OFF_TEMPERATURE": -20.0,
        "SERVICE_SET_TEMPERATURE": "set_temperature",
        "STATE_UNAVAILABLE": "unavailable",
        "STATE_UNKNOWN": "unknown",
        "ATTR_UNIT_OF_MEASUREMENT": "unit_of_measurement",
        "UnitOfTemperature": SimpleNamespace(CELSIUS="°C", FAHRENHEIT="°F"),
        "TemperatureConverter": FakeTemperatureConverter,
        "room_supports_external_temperature_feedback": lambda room: bool(
            getattr(room, "number_of_smartvalves", 0)
            and not getattr(room, "roomstat_id", None)
            and not any(
                getattr(device, "product_type", None)
                in {"RoomStat", "TemperatureHumiditySensor"}
                for device in (getattr(room, "devices", None) or [])
            )
        ),
        "STORAGE_VERSION": 1,
        "Store": FakeStore,
        "active_wiser_rooms": load_functions(
            "helpers.py", {"active_wiser_rooms"}, {}
        ).active_wiser_rooms,
        "confirmed_deleted_room_ids": load_functions(
            "device.py", {"confirmed_deleted_room_ids"}, {}
        ).confirmed_deleted_room_ids,
        "external_climates_assigned_to_other_hubs": load_functions(
            "helpers.py",
            {"external_climates_assigned_to_other_hubs"},
            {
                "DOMAIN": "wiser",
                "CONF_AUTOMATIONS_EXTERNAL_ROOM_CONTROL": "automations_external_room_control",
                "CONF_EXTERNAL_ROOM_CONTROL_ASSIGNMENTS": "external_room_control_assignments",
            },
        ).external_climates_assigned_to_other_hubs,
        "WEEKDAYS": (
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ),
        "_LOGGER": logging.getLogger(__name__),
        "datetime": datetime,
        "timedelta": timedelta,
        "math": math,
        "deepcopy": deepcopy,
        "dt_util": FakeDateTimeUtil,
        "er": SimpleNamespace(async_get=lambda _hass: registry),
    }
    exec(compile(module, "external_room_control.py", "exec"), namespace)
    return namespace["ExternalRoomControlController"], registry


class ExternalRoomControlControllerTest(unittest.IsolatedAsyncioTestCase):
    """Exercise target mirroring and Passive schedule ownership."""

    def setUp(self):
        controller_class, self.registry = load_controller()
        self.room = SimpleNamespace(
            id=1,
            number_of_smartvalves=1,
            roomstat_id=None,
            mode="Auto",
            is_boosted=False,
            is_away_mode=False,
            is_passive_mode=False,
            passive_mode_enabled=False,
            passive_mode_lower_temp=15.0,
            passive_mode_upper_temp=20.0,
            configured_passive_mode_upper_temp=20.0,
            current_temperature=17.0,
            current_target_temperature=19.0,
            scheduled_target_temperature=19.0,
            is_override=False,
            boost_end_time=None,
            schedule=None,
            set_passive_mode_lower_temp=AsyncMock(),
            set_passive_mode_upper_temp=AsyncMock(),
            set_passive_mode=AsyncMock(),
            set_target_temperature=AsyncMock(),
            schedule_advance=AsyncMock(return_value=True),
            cancel_overrides=AsyncMock(),
            boost=AsyncMock(return_value=True),
            cancel_boost=AsyncMock(return_value=True),
        )
        self.room.set_passive_mode.side_effect = lambda enabled: setattr(
            self.room, "passive_mode_enabled", enabled
        )
        wiserhub = SimpleNamespace(
            rooms=SimpleNamespace(all=[self.room]),
            system=SimpleNamespace(sunrise_times={}, sunset_times={}),
        )
        self.state = SimpleNamespace(
            state="heat",
            attributes={"temperature": 25.0, "min_temp": 5.0, "max_temp": 30.0},
            last_reported=FakeDateTimeUtil.utcnow(),
        )
        self.hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda _entity_id: self.state),
            services=SimpleNamespace(async_call=AsyncMock()),
            config_entries=SimpleNamespace(async_entries=lambda _domain: []),
            config=SimpleNamespace(
                units=SimpleNamespace(temperature_unit="°C")
            ),
        )
        config_entry = SimpleNamespace(
            entry_id="entry",
            options={
                "automations_external_room_control": {
                    "automations_external_room_control": True,
                    "external_room_control_assignments": {
                        "1": ["climate.external_trv"]
                    },
                }
            },
        )
        coordinator = SimpleNamespace(
            wiserhub=wiserhub,
            hub_update_lock=Lock(),
            passive_mode_enabled=True,
            passive_room_strategies={},
            passive_temperature_increment=0.5,
        )
        coordinator.passive_room_strategy = lambda room_id: (
            coordinator.passive_room_strategies.get(str(room_id), "modulating")
        )
        self.controller = controller_class(self.hass, config_entry, coordinator)
        self.controller._rooms = {
            "1": {
                "passive_upper_override": None,
                "passive_lower_override": None,
                "passive_override_schedule_transition": None,
                "passive_schedule_original_enabled": None,
            }
        }
        self.controller._upper_schedules = {}
        self.controller._lower_schedules = {}

    async def test_mirrors_normal_wiser_room_target(self):
        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 19.0},
            blocking=True,
        )
        self.assertEqual(
            self.controller._controlled_climates["climate.external_trv"],
            {
                "original_target": 25.0,
                "expected_target": 19.0,
                "unit": "°C",
            },
        )

    async def test_removing_assignment_restores_owned_external_target(self):
        await self.controller.async_update()
        self.state.attributes["temperature"] = 19.0
        self.hass.services.async_call.reset_mock()
        self.controller.assignments = {}
        self.controller.available = False

        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 25.0},
            blocking=True,
        )
        self.assertNotIn(
            "climate.external_trv", self.controller._controlled_climates
        )

    async def test_removing_assignment_preserves_user_modified_target(self):
        await self.controller.async_update()
        self.state.attributes["temperature"] = 21.0
        self.hass.services.async_call.reset_mock()
        self.controller.assignments = {}
        self.controller.available = False

        await self.controller.async_update()

        self.hass.services.async_call.assert_not_awaited()
        self.assertNotIn(
            "climate.external_trv", self.controller._controlled_climates
        )

    async def test_rejected_target_keeps_last_accepted_target_owned(self):
        self.room.current_target_temperature = 30.0
        await self.controller.async_update()
        self.state.attributes["temperature"] = 30.0
        self.room.current_target_temperature = 5.0
        self.hass.services.async_call.side_effect = HomeAssistantError("target rejected")

        await self.controller.async_update()

        entity_id = "climate.external_trv"
        saved = self.controller._store.async_save.await_args.args[0]
        self.assertEqual(saved["controlled_climates"][entity_id]["expected_target"], 30.0)
        self.hass.services.async_call.side_effect = None
        self.hass.services.async_call.reset_mock()
        await self.controller.async_shutdown()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": entity_id, "temperature": 25.0},
            blocking=True,
        )

    async def test_shutdown_restores_owned_target_despite_reported_cooling_mode(self):
        """Reported HVAC mode must not prevent releasing an assigned TRV."""
        self.state.attributes.update(
            temperature=16.0, hvac_modes=["heat", "cool", "off"]
        )
        await self.controller.async_update()
        self.state.state = "cool"
        self.state.attributes["temperature"] = 19.0
        self.hass.services.async_call.reset_mock()

        await self.controller.async_shutdown()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 16.0},
            blocking=True,
        )
        self.assertNotIn("climate.external_trv", self.controller._controlled_climates)

    async def test_limiter_holds_target_until_missing_room_is_confirmed_deleted(self):
        self.controller.coordinator.passive_room_strategies = {"1": "temperature_limiter"}
        self.room.is_passive_mode = self.room.passive_mode_enabled = True
        await self.controller.async_update()
        self.state.attributes["temperature"] = 30.0
        self.hass.services.async_call.reset_mock()

        self.room.current_temperature = None
        await self.controller.async_update()
        self.hass.services.async_call.assert_not_awaited()

        rooms = self.controller.coordinator.wiserhub.rooms.all
        rooms.clear()
        for _ in range(2):
            await self.controller.async_update()
        self.hass.services.async_call.assert_not_awaited()

        await self.controller.async_update()
        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 25.0},
            blocking=True,
        )

    async def test_removing_assignment_converts_stored_target_unit(self):
        self.hass.config.units.temperature_unit = "°F"
        self.state.attributes = {
            "temperature": 75.0,
            "min_temp": 41.0,
            "max_temp": 86.0,
        }
        await self.controller.async_update()
        self.assertEqual(
            self.controller._controlled_climates["climate.external_trv"][
                "unit"
            ],
            "°F",
        )

        self.hass.config.units.temperature_unit = "°C"
        self.state.attributes = {
            "temperature": 19.0,
            "min_temp": 5.0,
            "max_temp": 30.0,
        }
        self.hass.services.async_call.reset_mock()
        self.controller.assignments = {}
        self.controller.available = False

        await self.controller.async_update()

        call = self.hass.services.async_call.await_args
        self.assertEqual(call.args[:2], ("climate", "set_temperature"))
        self.assertEqual(call.args[2]["entity_id"], "climate.external_trv")
        self.assertAlmostEqual(call.args[2]["temperature"], 23.8888889)
        self.assertTrue(call.kwargs["blocking"])

    async def test_shutdown_releases_all_owned_state(self):
        await self.controller.async_update()
        self.state.attributes["temperature"] = 19.0
        self.hass.services.async_call.reset_mock()
        self.room.name = "Office"
        self.room.passive_mode_enabled = True
        self.controller._rooms["1"][
            "passive_schedule_original_enabled"
        ] = False
        self.room.is_boosted = True
        self.room.is_override = True
        expected_end = FakeDateTimeUtil.utcnow() + timedelta(minutes=30)
        self.room.boost_end_time = expected_end
        self.room.current_target_temperature = 22.0
        self.controller._sensor_boosts["1"] = {
            "expected_end": expected_end.isoformat(),
            "expected_target": 22.0,
        }

        await self.controller.async_shutdown()

        self.room.set_passive_mode.assert_awaited_once_with(False)
        self.room.cancel_overrides.assert_awaited_once_with()
        self.room.cancel_boost.assert_awaited_once_with()
        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 25.0},
            blocking=True,
        )
        self.assertIsNone(
            self.controller._rooms["1"][
                "passive_schedule_original_enabled"
            ]
        )
        self.assertNotIn("1", self.controller._sensor_boosts)
        self.assertFalse(self.controller._controlled_climates)

    def test_unload_releases_external_room_control(self):
        source = (COMPONENT / "__init__.py").read_text()

        self.assertIn(
            "await coordinator.external_room_control.async_shutdown()", source
        )

    async def test_mirrors_wiser_target_in_fahrenheit_installation(self):
        self.hass.config.units.temperature_unit = "°F"
        self.state.attributes = {
            "temperature": 70.0,
            "min_temp": 41.0,
            "max_temp": 86.0,
            "target_temp_step": 1.0,
        }

        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 66.0},
            blocking=True,
        )

    async def test_does_not_repeat_rounded_fahrenheit_target(self):
        self.hass.config.units.temperature_unit = "°F"
        self.room.current_target_temperature = 21.0
        self.state.attributes = {
            "temperature": 70.0,
            "min_temp": 41.0,
            "max_temp": 86.0,
            "target_temp_step": 1.0,
        }

        await self.controller.async_update()

        self.hass.services.async_call.assert_not_awaited()
        self.assertNotIn(
            "climate.external_trv", self.controller._controlled_climates
        )

    async def test_ignores_range_based_external_climate(self):
        self.state.attributes = {
            "target_temp_low": 18.0,
            "target_temp_high": 24.0,
            "min_temp": 5.0,
            "max_temp": 30.0,
        }

        await self.controller.async_update()

        self.hass.services.async_call.assert_not_awaited()
        self.assertNotIn(
            "climate.external_trv", self.controller._controlled_climates
        )

    def _use_external_temperature_sensor(self, temperature=17.0):
        self.controller.assignments = {}
        self.controller.temperature_sensors = {"1": "sensor.office_temperature"}
        self.state.state = str(temperature)
        self.state.attributes = {"unit_of_measurement": "°C"}

    async def test_external_sensor_starts_proportional_owned_boost(self):
        self._use_external_temperature_sensor(17.0)

        await self.controller.async_update()

        self.room.boost.assert_awaited_once_with(3.0, 60)
        self.assertEqual(self.controller._sensor_boosts["1"]["delta"], 3.0)
        saved = self.controller._store.async_save.await_args.args[0]
        self.assertIn("1", saved["sensor_boosts"])

    async def test_external_sensor_supports_a_fixed_boost(self):
        self._use_external_temperature_sensor(17.0)
        self.controller.temperature_boost_mode = "fixed"
        self.controller.temperature_fixed_boost = 1.5
        self.controller.temperature_max_boost = 0.5

        await self.controller.async_update()

        self.room.boost.assert_awaited_once_with(1.5, 60)

    async def test_external_sensor_is_ignored_when_room_has_wiser_thermostat(self):
        self._use_external_temperature_sensor(17.0)
        self.room.roomstat_id = 42

        await self.controller.async_update()

        self.room.boost.assert_not_awaited()
        self.assertFalse(self.controller.has_temperature_sensor(self.room.id))

    async def test_external_sensor_is_ignored_when_room_has_wiser_sensor(self):
        self._use_external_temperature_sensor(17.0)
        self.room.devices = [
            SimpleNamespace(product_type="TemperatureHumiditySensor")
        ]

        await self.controller.async_update()

        self.room.boost.assert_not_awaited()
        self.assertFalse(self.controller.has_temperature_sensor(self.room.id))

    async def test_external_sensor_is_ignored_when_room_has_no_wiser_trv(self):
        self._use_external_temperature_sensor(17.0)
        self.room.number_of_smartvalves = 0

        await self.controller.async_update()

        self.room.boost.assert_not_awaited()
        self.assertFalse(self.controller.has_temperature_sensor(self.room.id))

    async def test_external_sensor_never_cancels_a_manual_boost(self):
        self._use_external_temperature_sensor(20.0)
        self.room.is_boosted = True
        self.room.is_override = True

        await self.controller.async_update()

        self.room.cancel_boost.assert_not_awaited()
        self.room.boost.assert_not_awaited()

    async def test_external_sensor_cancels_owned_boost_within_tolerance(self):
        self._use_external_temperature_sensor(17.0)
        await self.controller.async_update()
        expected_end = self.controller._sensor_boosts["1"]["expected_end"]
        self.room.is_boosted = True
        self.room.is_override = True
        self.room.boost_end_time = datetime.fromisoformat(expected_end)
        self.room.current_target_temperature = 22.0
        self.state.state = "18.6"

        await self.controller.async_update()

        self.room.cancel_boost.assert_awaited_once_with()
        self.assertNotIn("1", self.controller._sensor_boosts)

    async def test_external_sensor_preserves_a_user_modified_boost(self):
        self._use_external_temperature_sensor(17.0)
        await self.controller.async_update()
        expected_end = datetime.fromisoformat(
            self.controller._sensor_boosts["1"]["expected_end"]
        )
        self.room.is_boosted = True
        self.room.is_override = True
        self.room.boost_end_time = expected_end + timedelta(minutes=1)
        self.room.current_target_temperature = 25.0
        self.state.state = "20"

        await self.controller.async_update()

        self.room.cancel_boost.assert_not_awaited()
        self.assertNotIn("1", self.controller._sensor_boosts)

    async def test_external_sensor_unavailable_cancels_owned_boost(self):
        self._use_external_temperature_sensor(17.0)
        await self.controller.async_update()
        expected_end = self.controller._sensor_boosts["1"]["expected_end"]
        self.room.is_boosted = True
        self.room.is_override = True
        self.room.boost_end_time = datetime.fromisoformat(expected_end)
        self.room.current_target_temperature = 22.0
        self.state.state = "unavailable"

        await self.controller.async_update()

        self.room.cancel_boost.assert_awaited_once_with()
        self.assertNotIn("1", self.controller._sensor_boosts)

    async def test_modulating_passive_mode_mirrors_room_target(self):
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.current_target_temperature = 15.0

        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 15.0},
            blocking=True,
        )

    def test_away_limiter_cutoff_keeps_valid_range_and_restores_override(self):
        self.room.is_passive_mode = True
        self.room.is_away_mode = True
        self.controller._settings(1)["passive_upper_override"] = 18
        for away in (10, 25):
            self.controller.coordinator.wiserhub.system.away_mode_target_temperature = away
            self.assertEqual(self.controller.upper_temperature(1), max(18, away))
        self.room.is_away_mode = False
        self.assertEqual(self.controller.upper_temperature(1), 18)

    async def test_away_suspension_releases_limiter_and_mirrors_away_target(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_away_mode = True
        self.room.passive_mode_enabled = True
        self.room.is_passive_mode = False
        self.room.current_target_temperature = 10
        self.controller._closed_limiter_rooms.add("1")

        await self.controller.async_update()

        self.assertNotIn("1", self.controller._closed_limiter_rooms)
        self.assertTrue(self.room.passive_mode_enabled)
        self.room.set_passive_mode.assert_not_awaited()
        self.hass.services.async_call.assert_awaited_once_with(
            "climate", "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 10},
            blocking=True,
        )

    async def test_temperature_limiter_opens_external_trv_below_upper(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.current_temperature = 17.0
        self.room.passive_mode_upper_temp = 20.0

        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 30.0},
            blocking=True,
        )

    async def test_limiter_controls_off_and_auto_trvs_with_generic_hvac_modes(self):
        """Zigbee2MQTT TRVs may report cooling modes while used as valves."""
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = self.room.passive_mode_enabled = True
        self.state.attributes["hvac_modes"] = [
            "auto", "off", "cool", "heat", "dry", "fan_only",
        ]

        for mode in ("off", "auto"):
            self.state.state = mode
            for measured, previous_target, expected_target in (
                (17.0, 5.0, 30.0),
                (20.0, 30.0, 5.0),
                (19.8, 5.0, None),
                (19.5, 5.0, 30.0),
            ):
                with self.subTest(mode=mode, measured=measured):
                    self.room.current_temperature = measured
                    self.state.attributes["temperature"] = previous_target
                    self.hass.services.async_call.reset_mock()
                    await self.controller.async_update()
                    if expected_target is None:
                        self.hass.services.async_call.assert_not_awaited()
                    else:
                        self.hass.services.async_call.assert_awaited_once_with(
                            "climate",
                            "set_temperature",
                            {
                                "entity_id": "climate.external_trv",
                                "temperature": expected_target,
                            },
                            blocking=True,
                        )

    async def test_off_trv_with_generic_modes_restores_owned_target(self):
        """Restore the original target after releasing an Off TRV."""
        self.state.state = "off"
        self.state.attributes["hvac_modes"] = ["off", "heat", "cool", "auto"]
        await self.controller.async_update()
        self.state.attributes["temperature"] = 19.0
        self.hass.services.async_call.reset_mock()

        await self.controller.async_shutdown()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 25.0},
            blocking=True,
        )

    async def test_external_limiter_uses_native_passive_flag(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = False
        self.room.passive_mode_enabled = False
        self.room.current_temperature = 17.0
        self.room.current_target_temperature = 19.0
        self.room.passive_mode_lower_temp = 15.0
        self.room.passive_mode_upper_temp = 20.0

        await self.controller.async_update()

        self.room.set_target_temperature.assert_not_awaited()
        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 19.0},
            blocking=True,
        )

    async def test_external_limiter_respects_room_off(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.mode = "Off"
        self.room.current_target_temperature = -20.0
        self.room.passive_mode_lower_temp = 15.0
        self.room.passive_mode_upper_temp = 20.0

        await self.controller.async_update()

        self.room.set_target_temperature.assert_not_awaited()
        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 5.0},
            blocking=True,
        )

    async def test_temperature_limiter_closes_external_trv_at_upper(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.current_temperature = 20.0
        self.room.passive_mode_upper_temp = 20.0

        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 5.0},
            blocking=True,
        )

    async def test_temperature_limiter_uses_hysteresis_before_reopening(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.passive_mode_upper_temp = 20.0
        self.room.current_temperature = 20.0

        await self.controller.async_update()

        self.state.attributes["temperature"] = 5.0
        self.hass.services.async_call.reset_mock()
        self.room.current_temperature = 19.8
        await self.controller.async_update()
        self.hass.services.async_call.assert_not_awaited()

        self.room.current_temperature = 19.5
        await self.controller.async_update()
        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 30.0},
            blocking=True,
        )

    async def test_limiter_hysteresis_survives_reload(self):
        """Save the closed latch even when the TRV already has its closed target."""
        controller = self.controller
        controller.coordinator.passive_room_strategies = {"1": "temperature_limiter"}
        self.room.is_passive_mode = self.room.passive_mode_enabled = True
        self.room.current_temperature = 20.0
        self.state.attributes["temperature"] = 5.0
        await controller.async_update()
        self.hass.services.async_call.assert_not_awaited()
        saved = deepcopy(controller._store.async_save.await_args.args[0])
        self.assertEqual(saved["closed_limiter_rooms"], ["1"])

        reloaded = type(controller)(
            self.hass,
            SimpleNamespace(
                entry_id="entry",
                options={
                    "automations_external_room_control": {
                        "external_room_control_assignments": {
                            "1": ["climate.external_trv"]
                        }
                    }
                },
            ),
            controller.coordinator,
        )
        reloaded._store.async_load.return_value = saved
        await reloaded.async_load()
        self.room.current_temperature = 19.8
        await reloaded.async_update()
        self.hass.services.async_call.assert_not_awaited()

        self.room.current_temperature = 19.5
        await reloaded.async_update()
        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 30.0},
            blocking=True,
        )
        saved = deepcopy(reloaded._store.async_save.await_args.args[0])
        self.assertEqual(saved["closed_limiter_rooms"], [])
        reloaded._store.async_load.return_value = saved
        await reloaded.async_load()
        self.state.attributes["temperature"] = 30.0
        self.room.current_temperature = 19.8
        self.hass.services.async_call.reset_mock()
        await reloaded.async_update()
        self.hass.services.async_call.assert_not_awaited()
        self.assertEqual(reloaded._closed_limiter_rooms, set())

    async def test_leaving_limiter_mode_persists_cleared_hysteresis(self):
        """An old closed latch must not return after changing strategy."""
        self.controller._closed_limiter_rooms.add("1")
        await self.controller.async_update()
        saved = self.controller._store.async_save.await_args.args[0]
        self.assertEqual(saved["closed_limiter_rooms"], [])

    async def test_temperature_limiter_uses_immediate_upper_override(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.current_temperature = 20.0
        self.room.passive_mode_upper_temp = 23.0
        self.room.is_override = True

        await self.controller.async_set_upper_temperature(1, 20.0)
        await self.controller.async_update()

        self.assertEqual(self.controller.upper_temperature(1), 20.0)
        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 5.0},
            blocking=True,
        )

    async def test_auto_upper_override_clears_at_next_schedule(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.schedule = SimpleNamespace(
            id=7,
            next=SimpleNamespace(datetime=datetime(2026, 10, 17, 9, 0)),
        )

        await self.controller.async_set_upper_temperature(1, 21.0)

        self.room.set_target_temperature.assert_not_awaited()
        self.assertTrue(self.controller.has_passive_override(1))
        self.room.is_override = True
        await self.controller.async_update()
        self.assertEqual(self.controller.upper_temperature(1), 21.0)

        self.room.schedule.next.datetime = datetime(2026, 10, 17, 10, 0)
        await self.controller.async_update()

        self.assertEqual(self.controller.upper_temperature(1), 20.0)
        self.assertFalse(self.controller.has_passive_override(1))

    async def test_external_sensor_accepts_a_recent_unchanged_report(self):
        self._use_external_temperature_sensor(17.0)
        self.state.last_updated = FakeDateTimeUtil.utcnow() - timedelta(hours=1)
        self.state.last_reported = self.state.last_updated

        await self.controller.async_update()
        self.room.boost.assert_not_awaited()

        self.state.last_reported = FakeDateTimeUtil.utcnow()

        await self.controller.async_update()
        self.room.boost.assert_awaited_once_with(3.0, 60)

    async def test_auto_lower_slider_creates_schedule_override(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
        )

        await self.controller.async_set_passive_lower_temperature(1, 17.0)

        self.room.set_target_temperature.assert_awaited_once_with(17.0)
        self.assertEqual(
            self.controller._rooms["1"]["passive_lower_override"], 17.0
        )
        self.assertTrue(self.controller.has_passive_override(1))

    async def test_auto_lower_override_clears_at_next_schedule(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            next=SimpleNamespace(datetime=datetime(2026, 10, 17, 9, 0)),
        )

        await self.controller.async_set_passive_lower_temperature(1, 17.0)
        self.room.is_override = True
        await self.controller.async_update()
        self.assertEqual(
            self.controller.passive_lower_temperature(self.room), 17.0
        )

        self.room.schedule.next.datetime = datetime(2026, 10, 17, 10, 0)
        await self.controller.async_update()

        self.assertIsNone(
            self.controller._rooms["1"]["passive_lower_override"]
        )

    async def test_hub_limiter_changes_replace_the_lower_override(self):
        self.controller.coordinator.passive_room_strategies["1"] = "temperature_limiter"
        self.room.is_passive_mode = self.room.passive_mode_enabled = True
        self.room.is_override = True
        self.room.schedule = SimpleNamespace(
            id=7, schedule_type="Heating", assignment_ids=[1],
            current_setting=15.0,
            next=SimpleNamespace(datetime=datetime(2026, 10, 17, 9, 0)),
        )
        settings = self.controller._settings(1)
        settings["passive_upper_override"] = 20.0

        for target in (18.0, 16.0, 21.0):
            with self.subTest(target=target):
                self.room.current_target_temperature = target
                lower = self.controller.passive_lower_temperature(self.room)

                self.assertEqual(lower, min(target, 20.0))
                self.assertEqual(settings["passive_lower_override"], lower)
                self.assertEqual(self.controller.upper_temperature(1), 20.0)
                await self.controller.async_update()
                self.assertFalse(self.controller._passive_lower_changed)
                self.assertEqual(
                    self.controller._store.async_save.call_args.args[0]["rooms"]["1"][
                        "passive_lower_override"
                    ], lower,
                )

        self.room.is_override = False
        self.room.current_target_temperature = 15.0
        self.room.schedule.next.datetime = datetime(2026, 10, 17, 10, 0)
        self.assertEqual(self.controller.passive_lower_temperature(self.room), 15.0)
        await self.controller.async_update()
        self.assertIsNone(settings["passive_lower_override"])

    async def test_hub_target_does_not_replace_a_pending_ha_lower_change(self):
        self.controller.coordinator.passive_room_strategies["1"] = "temperature_limiter"
        self.room.is_passive_mode = self.room.passive_mode_enabled = True
        self.room.is_override = True
        self.room.schedule = SimpleNamespace(
            id=7, schedule_type="Heating", assignment_ids=[1], current_setting=15.0,
        )

        await self.controller.async_set_passive_lower_temperature(1, 17.0)

        self.assertEqual(self.controller.passive_lower_temperature(self.room), 17.0)
        refreshed = deepcopy(self.room)
        refreshed.current_target_temperature = 17.0
        self.assertEqual(self.controller.passive_lower_temperature(refreshed), 17.0)
        refreshed.current_target_temperature = 18.0
        self.assertEqual(self.controller.passive_lower_temperature(refreshed), 18.0)

    def test_limiter_does_not_adopt_its_own_target_or_a_boost(self):
        self.controller.coordinator.passive_room_strategies["1"] = "temperature_limiter"
        self.room.is_passive_mode = self.room.passive_mode_enabled = True
        self.room.is_override = True
        self.room.schedule = SimpleNamespace(
            id=7, schedule_type="Heating", assignment_ids=[1], current_setting=15.0,
        )
        self.room.current_target_temperature = 15.0
        self.assertEqual(self.controller.passive_lower_temperature(self.room), 15.0)
        self.assertIsNone(self.controller._settings(1)["passive_lower_override"])

        self.room.current_target_temperature = 19.0
        for state in ("is_boosted", "is_away_mode"):
            with self.subTest(state=state):
                setattr(self.room, state, True)
                self.assertEqual(self.controller.passive_lower_temperature(self.room), 15.0)
                self.assertIsNone(self.controller._settings(1)["passive_lower_override"])
                setattr(self.room, state, False)

    async def test_combined_auto_range_change_keeps_new_lower_override(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
        )

        await self.controller.async_set_passive_temperature_range(1, 17.0, 22.0)

        self.room.set_target_temperature.assert_awaited_once_with(17.0)
        self.assertEqual(
            self.controller._rooms["1"]["passive_upper_override"], 22.0
        )

    async def test_manual_range_can_move_above_its_previous_upper_limit(self):
        for strategy in ("modulating", "temperature_limiter"):
            with self.subTest(strategy=strategy):
                self.setUp()
                self.room.mode = "Manual"
                self.controller.coordinator.passive_room_strategies = {"1": strategy}

                async def set_upper(temperature):
                    self.room.passive_mode_upper_temp = temperature
                    self.room.configured_passive_mode_upper_temp = temperature

                self.room.set_passive_mode_upper_temp.side_effect = set_upper

                await self.controller.async_set_passive_temperature_range(
                    1, 22.0, 25.0
                )

                self.room.set_passive_mode_lower_temp.assert_awaited_once_with(22.0)
                self.room.set_passive_mode_upper_temp.assert_awaited_once_with(25.0)

    async def test_auto_limiter_range_can_move_below_its_previous_lower_limit(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.passive_mode_lower_temp = 18.0
        self.room.schedule = SimpleNamespace(
            id=7, schedule_type="Heating", assignment_ids=[1]
        )

        await self.controller.async_set_passive_temperature_range(1, 14.0, 16.0)

        self.room.set_target_temperature.assert_awaited_once_with(14.0)
        self.assertEqual(self.controller.upper_temperature(1), 16.0)

    def test_lower_override_keeps_external_upper_limit(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_override = True
        self.room.passive_mode_enabled = True
        self.room.passive_mode_upper_temp = 17.5
        self.room.schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            current_setting=22.0,
        )
        self.controller._settings(1)["passive_lower_override"] = 19.0

        self.assertEqual(
            self.controller.passive_lower_temperature(self.room), 17.5
        )

    async def test_auto_upper_slider_is_external_limiter_only(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.is_passive_mode = True
        self.room.passive_mode_enabled = True
        self.room.schedule = SimpleNamespace(id=7)

        await self.controller.async_set_upper_temperature(1, 22.0)
        self.room.is_override = True

        self.room.set_target_temperature.assert_not_awaited()
        self.assertEqual(
            self.controller.passive_upper_temperature(self.room), 22.0
        )

    async def test_modulating_keeps_native_manual_upper_setting(self):
        self.room.mode = "Manual"

        await self.controller.async_set_upper_temperature(1, 22.0)

        self.room.set_passive_mode_upper_temp.assert_awaited_once_with(22.0)
        self.assertIsNone(
            self.controller._rooms["1"]["passive_upper_override"]
        )

    async def test_cancel_override_restores_native_upper_temperature(self):
        self.room.is_override = True
        self.controller._rooms["1"]["passive_upper_override"] = 18.0

        await self.controller.async_cancel_upper_override(1)

        self.assertEqual(self.controller.upper_temperature(1), 20.0)
        self.assertFalse(self.controller.has_passive_override(1))

    async def test_boost_and_away_still_follow_wiser_target(self):
        self.room.is_boosted = True
        self.room.is_away_mode = True
        self.room.current_target_temperature = 23.0

        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 23.0},
            blocking=True,
        )

    async def test_off_target_is_clamped_to_external_minimum(self):
        self.room.mode = "Off"
        self.room.current_target_temperature = -20.0
        self.state.attributes["min_temp"] = 7.0

        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 7.0},
            blocking=True,
        )

    async def test_climates_without_heating_capability_are_not_controlled(self):
        """External Room Control requires heating capability."""
        self.room.mode = "Off"
        self.room.current_target_temperature = -20.0
        self.state.attributes.update(temperature=23.0, min_temp=16.0)

        for mode, modes in (
            ("cool", ["off", "cool"]),
            ("off", ["off", "cool"]),
            ("auto", ["off", "cool", "auto"]),
            ("heat_cool", ["off", "cool", "heat_cool"]),
        ):
            with self.subTest(mode=mode, modes=modes):
                self.state.state = mode
                self.state.attributes["hvac_modes"] = modes
                await self.controller.async_update()
                self.hass.services.async_call.assert_not_awaited()

    async def test_assigned_heating_climate_is_controlled_regardless_of_reported_mode(self):
        """Generic cooling states and actions must not block assigned TRVs."""
        self.state.attributes.update(
            hvac_modes=["off", "heat", "cool", "auto", "heat_cool"],
            hvac_action="cooling",
        )
        for mode in ("off", "heat", "auto", "cool", "heat_cool"):
            with self.subTest(mode=mode):
                self.state.state = mode
                self.hass.services.async_call.reset_mock()
                await self.controller.async_update()
                self.hass.services.async_call.assert_awaited_once_with(
                    "climate",
                    "set_temperature",
                    {"entity_id": "climate.external_trv", "temperature": 19.0},
                    blocking=True,
                )

    async def test_target_is_clamped_to_external_maximum(self):
        self.room.current_target_temperature = 32.0

        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 30.0},
            blocking=True,
        )

    async def test_target_rounds_down_when_external_maximum_is_between_steps(self):
        self.state.attributes.update(
            min_temp=7.0, max_temp=30.5, target_temp_step=2.0
        )
        self.room.current_target_temperature = 32.0

        await self.controller.async_update()

        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 29.0},
            blocking=True,
        )

    async def test_matching_target_does_not_write_again(self):
        self.state.attributes["temperature"] = 19.0

        await self.controller.async_update()

        self.hass.services.async_call.assert_not_awaited()

    async def test_unavailable_external_entity_is_retried_on_later_updates(self):
        self.state.state = "unavailable"
        await self.controller.async_update()
        self.hass.services.async_call.assert_not_awaited()

        self.state.state = "heat"
        await self.controller.async_update()
        self.hass.services.async_call.assert_awaited_once()

    async def test_never_controls_a_wiser_climate_entity(self):
        self.registry.entries["climate.external_trv"] = SimpleNamespace(
            platform="wiser"
        )

        await self.controller.async_update()

        self.hass.services.async_call.assert_not_awaited()

    async def test_assignment_enables_control_without_a_room_switch(self):
        self.assertTrue(self.controller.is_enabled(1))

        self.controller.available = False

        self.assertFalse(self.controller.is_enabled(1))

    async def test_external_climate_control_waits_for_cross_hub_conflict_to_clear(self):
        await self.controller.async_update()
        self.state.attributes["temperature"] = 19.0
        self.room.current_target_temperature = 24.0
        self.hass.services.async_call.reset_mock()
        other_entry = SimpleNamespace(
            entry_id="other",
            disabled_by=None,
            options={
                "automations_external_room_control": {
                    "external_room_control_assignments": {
                        "2": ["climate.external_trv"]
                    }
                }
            },
        )
        self.hass.config_entries.async_entries = lambda _domain: [other_entry]

        await self.controller.async_update()
        self.assertFalse(self.controller.is_enabled(1))
        self.hass.services.async_call.assert_not_awaited()

        await self.controller.async_shutdown()
        self.hass.services.async_call.assert_not_awaited()

        other_entry.disabled_by = "user"
        await self.controller.async_update()
        self.hass.services.async_call.assert_awaited_once_with(
            "climate",
            "set_temperature",
            {"entity_id": "climate.external_trv", "temperature": 24.0},
            blocking=True,
        )

    async def test_limiter_requires_room_strategy(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.controller.coordinator.passive_room_strategies = {}

        self.assertFalse(self.controller.uses_temperature_limiter(self.room))

    async def test_limiter_strategy_is_selected_per_room(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.controller.assignments["2"] = ["climate.second_trv"]

        self.assertTrue(self.controller.uses_temperature_limiter(1))
        self.assertFalse(self.controller.uses_temperature_limiter(2))

    async def test_native_passive_state_gates_limiter_runtime(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }

        self.assertTrue(self.controller.uses_temperature_limiter(self.room))
        self.assertFalse(self.room.is_passive_mode)

    async def test_duplicate_assignments_are_ignored_at_runtime(self):
        controller_class, _registry = load_controller()
        config_entry = SimpleNamespace(
            entry_id="entry",
            options={
                "automations_external_room_control": {
                    "automations_external_room_control": True,
                    "external_room_control_assignments": {
                        "1": ["climate.shared_trv"],
                        "2": ["climate.shared_trv"],
                    },
                }
            },
        )
        controller = controller_class(
            self.hass,
            config_entry,
            SimpleNamespace(
                wiserhub=SimpleNamespace(
                    rooms=SimpleNamespace(all=[self.room, SimpleNamespace(id=2)]),
                    system=SimpleNamespace(sunrise_times={}, sunset_times={}),
                )
            ),
        )

        self.assertEqual(controller.assigned_entity_ids(1), [])
        self.assertEqual(controller.assigned_entity_ids(2), [])

    async def test_load_removes_obsolete_external_range_state(self):
        self.controller._store.async_load.return_value = {
            "rooms": {
                "1": {
                    "enabled": True,
                    "lower": 15.0,
                    "upper": 20.0,
                    "upper_override": 21.0,
                    "open_targets": {"climate.external_trv": 25.0},
                    "controlled_targets": {"climate.external_trv": 20.0},
                }
            },
            "upper_schedules": {"7": {"Monday": {"06:00": 22.0}}},
        }

        await self.controller.async_load()

        self.assertEqual(
            self.controller._rooms["1"],
            {
                "passive_upper_override": None,
                "passive_lower_override": None,
                "passive_override_schedule_transition": None,
                "passive_schedule_original_enabled": None,
            },
        )
        self.assertEqual(
            self.controller._upper_schedules,
            {"7": {"Monday": {"06:00": 22.0}}},
        )

    async def test_native_passive_schedule_works_when_native_type_selected(self):
        self.controller.coordinator.passive_room_strategies = {}
        self.room.passive_mode_enabled = True
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": "20"}],
                    }
                ]
            },
        )

        data = self.controller.schedule_data(schedule)

        self.assertTrue(data["PassiveRange"])
        self.assertEqual(data["PassiveRangeType"], "native")
        self.assertEqual(
            data["ScheduleData"][0]["slots"][0]["Setpoint"], 15.0
        )
        self.assertEqual(
            data["ScheduleData"][0]["slots"][0]["UpperSetpoint"], 20.0
        )

    def test_scheduled_passive_controls_are_exposed_and_evaluated(self):
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [
                            {"Time": "06:00", "Setpoint": "20"},
                            {"Time": "18:00", "Setpoint": "16"},
                        ],
                    }
                ]
            },
        )
        self.room.schedule = schedule
        self.controller._passive_control_schedules = {
            "7": {
                "Monday": {
                    "06:00": {
                        "scheduled": True,
                        "enabled": True,
                        "strategy": "modulating",
                        "lower": 15.0,
                        "upper": 20.0,
                    },
                    "18:00": {
                        "scheduled": True,
                        "enabled": False,
                        "strategy": "temperature_limiter",
                        "lower": 16.0,
                        "upper": 21.0,
                    },
                }
            }
        }

        data = self.controller.schedule_data(schedule)

        self.assertEqual(data["Capabilities"], {"PassiveControl": True})
        self.assertEqual(
            data["PassiveControlDefaults"],
            {"Enabled": False, "Strategy": "modulating"},
        )
        self.assertTrue(data["PassiveControl"])
        self.assertEqual(data["PassiveRangeType"], "scheduled")
        self.assertEqual(
            data["ScheduleData"][0]["slots"][0],
            {
                "Time": "06:00",
                "Setpoint": 15.0,
                "UpperSetpoint": 20.0,
                "PassiveScheduled": True,
                "PassiveMode": True,
                "PassiveStrategy": "modulating",
            },
        )
        self.assertEqual(
            self.controller.scheduled_passive_control(
                1, datetime(2026, 10, 19, 12, 0)
            )["strategy"],
            "modulating",
        )
        self.assertFalse(
            self.controller.scheduled_passive_control(
                1, datetime(2026, 10, 19, 20, 0)
            )["enabled"]
        )

    async def test_advance_schedule_pairs_limits_from_the_hub_next_slot(self):
        self.room.is_passive_mode = self.room.passive_mode_enabled = True
        self.controller.coordinator.passive_room_strategies["1"] = "temperature_limiter"
        next_time = datetime(2026, 10, 19, 18, 0)
        self.room.schedule = SimpleNamespace(
            id=7, schedule_type="Heating", assignment_ids=[1],
            next=SimpleNamespace(datetime=next_time, setting=25.0),
        )
        self.controller._passive_control_schedules["7"] = {
            "Monday": {
                "06:00": {"enabled": True, "lower": 15.0, "upper": 22.0},
                "18:00": {"enabled": True, "lower": 18.0, "upper": 25.0},
            }
        }
        settings = self.controller._rooms["1"]
        self.room.schedule_advance.return_value = False

        await self.controller.async_advance_passive_schedule(self.room)

        self.assertIsNone(settings["passive_lower_override"])
        self.assertIsNone(settings["passive_upper_override"])
        self.controller._store.async_save.assert_not_awaited()
        self.room.schedule_advance.return_value = True

        await self.controller.async_advance_passive_schedule(self.room)

        self.assertEqual(settings["passive_lower_override"], 18.0)
        self.assertEqual(settings["passive_upper_override"], 25.0)
        self.assertEqual(settings["passive_override_schedule_transition"], next_time.isoformat())
        self.controller._store.async_save.assert_awaited_once()

        # Shared/native schedules advance the hub to the upper setpoint.
        # That write must keep the paired lower setpoint until a user changes it.
        self.room.is_override = True
        self.room.passive_mode_upper_temp = 25.0
        self.assertEqual(self.controller.passive_lower_temperature(self.room), 18.0)
        refreshed = deepcopy(self.room)
        refreshed.current_target_temperature = 25.0
        self.assertEqual(self.controller.passive_lower_temperature(refreshed), 18.0)
        refreshed.current_target_temperature = 19.0
        self.assertEqual(self.controller.passive_lower_temperature(refreshed), 19.0)

    def _configure_advance_controls(
        self, current_strategy="modulating", next_strategy="temperature_limiter",
        current_enabled=True, next_enabled=True,
    ):
        """Use the real coordinator strategy lookup and two scheduled periods."""
        self.room.is_passive_mode = self.room.passive_mode_enabled = current_enabled
        self.room.schedule = SimpleNamespace(
            id=7, schedule_type="Heating", assignment_ids=[1],
            current_setting=20.0,
            next=SimpleNamespace(
                datetime=datetime(2026, 10, 19, 18),
                setting=18.0 if next_strategy == "temperature_limiter" else 25.0,
            ),
            ws_schedule_data={"ScheduleData": [{"day": "Monday", "slots": [
                {"Time": "06:00", "Setpoint": 20.0},
                {"Time": "18:00", "Setpoint": 25.0},
            ]}]},
        )
        self.controller._passive_control_schedules["7"] = {"Monday": {
            "06:00": {
                "scheduled": True, "enabled": current_enabled,
                "strategy": current_strategy, "lower": 15.0, "upper": 20.0,
            },
            "18:00": {
                "scheduled": True, "enabled": next_enabled,
                "strategy": next_strategy, "lower": 18.0, "upper": 25.0,
            },
        }}
        coordinator = self.controller.coordinator
        coordinator.external_room_control = self.controller
        strategy = load_functions("coordinator.py", {"passive_room_strategy"}, {
            "DEFAULT_PASSIVE_CONTROL_STRATEGY": "modulating",
        }).passive_room_strategy
        coordinator.passive_room_strategy = lambda room_id: strategy(coordinator, room_id)

        def set_mode(enabled):
            self.room.passive_mode_enabled = self.room.is_passive_mode = enabled

        def advance():
            self.room.is_override = True
            self.room.current_target_temperature = self.room.schedule.next.setting
            return True

        self.room.set_passive_mode.side_effect = set_mode
        self.room.schedule_advance.side_effect = advance

    async def test_advance_switches_to_limiter_across_refresh_and_restore(self):
        self._configure_advance_controls()
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 12)):
            await self.controller.async_advance_passive_schedule(self.room)
            self.assertTrue(self.controller.uses_temperature_limiter(1))
            self.assertEqual(self.controller.upper_temperature(1), 25.0)
            self.assertEqual(self.controller.passive_lower_temperature(self.room), 18.0)
            await self.controller.async_update()
            self.assertTrue(self.controller.uses_temperature_limiter(1))
            self.controller._store.async_load.return_value = deepcopy(
                self.controller._store.async_save.call_args.args[0]
            )
            self.controller._rooms = {}
            await self.controller.async_load()
            self.assertTrue(self.controller.uses_temperature_limiter(1))
            self.assertEqual(self.controller.upper_temperature(1), 25.0)

    async def test_limiter_upper_edit_takes_precedence_over_advanced_slot(self):
        self._configure_advance_controls()
        await self.controller.async_advance_passive_schedule(self.room)
        await self.controller.async_set_upper_temperature(1, 27.0)

        self.assertEqual(self.controller.upper_temperature(1), 27.0)
        self.assertEqual(self.controller.passive_upper_temperature(self.room), 27.0)

    async def test_advance_switches_to_modulating_with_next_upper_bound(self):
        self._configure_advance_controls("temperature_limiter", "modulating")
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 12)):
            await self.controller.async_advance_passive_schedule(self.room)
            self.assertFalse(self.controller.uses_temperature_limiter(1))
            self.assertEqual(self.controller.passive_upper_temperature(self.room), 25.0)
            self.assertEqual(self.controller.passive_lower_temperature(self.room), 18.0)
            await self.controller.async_update()
            self.assertFalse(self.controller.uses_temperature_limiter(1))

    async def test_advance_applies_next_enablement_without_cancelling_target(self):
        for current, following in ((True, False), (False, True)):
            with self.subTest(current=current, following=following):
                self.setUp()
                self._configure_advance_controls(
                    current_enabled=current, next_enabled=following
                )
                with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 12)):
                    await self.controller.async_advance_passive_schedule(self.room)
                    self.assertIs(self.room.passive_mode_enabled, following)
                    await self.controller.async_update()
                    self.room.set_passive_mode.assert_awaited_once_with(following)
                    self.room.cancel_overrides.assert_not_awaited()

    async def test_advanced_controls_expire_at_next_transition(self):
        self._configure_advance_controls()
        await self.controller.async_advance_passive_schedule(self.room)
        self.assertTrue(self.controller.is_schedule_advanced(self.room))
        self.room.schedule.next.datetime = datetime(2026, 10, 20, 6)
        self.assertFalse(self.controller.is_schedule_advanced(self.room))
        self.controller._passive_control_schedules["7"]["Monday"]["18:00"]["upper"] = 24.0
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 18, 1)):
            self.assertEqual(self.controller.scheduled_passive_control(1)["upper"], 24.0)
            await self.controller.async_update()
        self.assertNotIn("passive_control_override", self.controller._rooms["1"])
        self.assertNotIn("schedule_advance", self.controller._rooms["1"])
        self.assertIsNone(self.controller._rooms["1"]["passive_upper_override"])

    async def test_cancel_overrides_restores_current_passive_controls(self):
        self._configure_advance_controls(next_enabled=False)
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 12)):
            await self.controller.async_advance_passive_schedule(self.room)
            await self.controller.async_cancel_passive_lower_override(1)
            await self.controller.async_cancel_upper_override(1)
            self.assertFalse(self.controller.is_schedule_advanced(self.room))
            self.assertEqual(self.controller.scheduled_passive_control(1)["strategy"], "modulating")
            await self.controller.async_update()
            self.assertTrue(self.room.passive_mode_enabled)

    async def test_regular_schedule_advance_is_recorded_only_after_hub_accepts_it(self):
        self._configure_advance_controls()
        self.controller.coordinator.passive_mode_enabled = False
        self.room.schedule_advance.side_effect = None
        self.room.schedule_advance.return_value = False

        await self.controller.async_advance_passive_schedule(self.room)
        self.assertFalse(self.controller.is_schedule_advanced(self.room))

        self.room.schedule_advance.return_value = True
        await self.controller.async_advance_passive_schedule(self.room)
        self.assertTrue(self.controller.is_schedule_advanced(self.room))
        self.assertFalse(self.controller.has_passive_override(self.room.id))

        await self.controller.async_cancel_passive_lower_override(self.room.id)
        self.assertFalse(self.controller.is_schedule_advanced(self.room))

    async def test_poll_cannot_reapply_pending_passive_mode_during_cancel(self):
        self._configure_advance_controls(
            "modulating", "modulating", current_enabled=False
        )
        room = self.room
        controller = self.controller
        coordinator = controller.coordinator
        # Keep the advanced mode change pending, as after a failed first write.
        room.set_passive_mode.side_effect = None
        await controller.async_advance_passive_schedule(room)
        self.assertFalse(room.passive_mode_enabled)
        room.set_passive_mode.reset_mock()

        def enable_passive(enabled):
            room.passive_mode_enabled = enabled
            room.is_override = enabled

        def cancel_hub_override():
            room.is_override = False
            return False  # The hub accepted the cancel but sent an empty response.

        room.set_passive_mode.side_effect = enable_passive
        room.cancel_overrides.side_effect = cancel_hub_override
        poll_started = Event()
        continue_poll = Event()
        poll_resumed = Event()

        async def finish_poll_reads(**_kwargs):
            poll_started.set()
            await continue_poll.wait()
            poll_resumed.set()

        controller._async_release_unassigned_climates = finish_poll_reads

        async def readback():
            continue_poll.set()
            await poll_resumed.wait()
            return {"Domain": {"Room": [{
                "id": room.id, "OverrideType": "Manual" if room.is_override else "None",
            }]}}

        coordinator.wiserhub.get_hub_data = readback
        cancel = load_functions("coordinator.py", {"async_cancel_passive_overrides"}, {
            "HomeAssistantError": RuntimeError,
        }).async_cancel_passive_overrides
        poll = create_task(controller.async_update())
        try:
            await poll_started.wait()
            await cancel(coordinator, room)
        finally:
            continue_poll.set()
            await poll

        room.set_passive_mode.assert_not_awaited()
        self.assertFalse(room.is_override)
        self.assertFalse(controller.has_passive_override(room.id))

    async def test_advanced_controls_do_not_follow_schedule_reassignment(self):
        self._configure_advance_controls()
        await self.controller.async_advance_passive_schedule(self.room)
        self.room.schedule.id = 8
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 12)):
            self.assertIsNone(self.controller.scheduled_passive_control(1))
            await self.controller.async_update()
        self.assertFalse(self.controller.has_passive_override(1))

    async def test_advance_resolves_symbolic_next_slot_controls(self):
        self._configure_advance_controls()
        self.controller.coordinator.wiserhub.system.sunset_times = {"Monday": "18:00"}
        day = self.controller._passive_control_schedules["7"]["Monday"]
        day["Sunset"] = day.pop("18:00")
        self.room.schedule.ws_schedule_data["ScheduleData"][0]["slots"][1]["Time"] = "Sunset"
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 12)):
            await self.controller.async_advance_passive_schedule(self.room)
            self.assertTrue(self.controller.uses_temperature_limiter(1))
            self.assertEqual(self.controller.upper_temperature(1), 25.0)

    async def test_advance_does_not_skip_to_later_passive_metadata(self):
        self._configure_advance_controls()
        schedule = self.room.schedule
        schedule.next.datetime = datetime(2026, 10, 19, 12)
        schedule.next.setting = 19.0
        schedule.ws_schedule_data["ScheduleData"][0]["slots"].insert(
            1, {"Time": "12:00", "Setpoint": 19.0}
        )

        await self.controller.async_advance_passive_schedule(self.room)

        self.assertEqual(self.room.current_target_temperature, 19.0)
        self.assertFalse(self.controller.uses_temperature_limiter(1))

    async def test_advance_does_not_borrow_a_later_paired_bound(self):
        for strategy, store, key in (
            ("temperature_limiter", "_upper_schedules", "passive_upper_override"),
            ("modulating", "_lower_schedules", "passive_lower_override"),
        ):
            with self.subTest(strategy=strategy):
                self.setUp()
                self._configure_advance_controls(strategy, strategy)
                controller = self.controller
                controller._passive_control_schedules.clear()
                controller.coordinator.passive_room_strategies["1"] = strategy
                schedule = self.room.schedule
                schedule.next.datetime = datetime(2026, 10, 19, 12)
                schedule.next.setting = 19.0
                schedule.ws_schedule_data["ScheduleData"][0]["slots"].insert(
                    1, {"Time": "12:00", "Setpoint": 19.0}
                )
                getattr(controller, store)["7"] = {"Monday": {"18:00": 25.0}}
                controller._settings(1)[key] = 22.0

                await controller.async_advance_passive_schedule(self.room)

                self.assertEqual(self.room.current_target_temperature, 19.0)
                self.assertIsNone(controller._settings(1)[key])

    def test_validated_passive_controls_select_the_hub_setpoint(self):
        schedule = {
            "PassiveControl": True,
            "PassiveRange": True,
            "PassiveRangeType": "native",
            "PassiveControlDefaults": {
                "Enabled": True,
                "Strategy": "temperature_limiter",
            },
            "ScheduleData": [
                {
                    "day": "Monday",
                    "slots": [
                        {
                            "Time": "06:00",
                            "Setpoint": 15,
                            "UpperSetpoint": 20,
                            "PassiveScheduled": True,
                            "PassiveMode": True,
                            "PassiveStrategy": "modulating",
                        },
                        {
                            "Time": "18:00",
                            "Setpoint": 16,
                            "UpperSetpoint": 21,
                            "PassiveScheduled": True,
                            "PassiveMode": True,
                            "PassiveStrategy": "temperature_limiter",
                        },
                        {
                            "Time": "22:00",
                            "Setpoint": 14,
                            "UpperSetpoint": 18,
                            "PassiveScheduled": True,
                            "PassiveMode": False,
                            "PassiveStrategy": "temperature_limiter",
                        },
                        {
                            "Time": "23:00",
                            "Setpoint": 17,
                            "UpperSetpoint": 22,
                            "PassiveScheduled": False,
                        },
                    ],
                }
            ],
        }

        controls, native = self.controller.validated_passive_control_schedule(
            schedule
        )

        self.assertEqual(controls["Monday"]["06:00"]["lower"], 15.0)
        self.assertEqual(
            [slot["Setpoint"] for slot in native["ScheduleData"][0]["slots"]],
            [20.0, 16.0, 14.0, 22],
        )
        self.assertFalse(controls["Monday"]["23:00"]["scheduled"])
        self.assertNotIn("PassiveControl", native)
        self.assertNotIn("Capabilities", native)
        self.assertNotIn("PassiveControlDefaults", native)
        self.assertNotIn("UpperSetpoint", native["ScheduleData"][0]["slots"][0])

    def test_schedule_uses_the_current_room_mode_as_period_defaults(self):
        self.room.passive_mode_enabled = True
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": "17"}],
                    }
                ]
            },
        )
        self.room.schedule = schedule

        data = self.controller.schedule_data(schedule)

        self.assertEqual(
            data["PassiveControlDefaults"],
            {"Enabled": True, "Strategy": "temperature_limiter"},
        )
        self.assertEqual(data["ScheduleData"][0]["slots"][0]["Setpoint"], "17")
        self.assertEqual(data["ScheduleData"][0]["slots"][0]["UpperSetpoint"], 20.0)

    def test_only_heating_schedules_publish_passive_control_capability(self):
        schedule = SimpleNamespace(
            id=7,
            schedule_type="OnOff",
            assignment_ids=[],
            ws_schedule_data={"ScheduleData": []},
        )

        self.assertNotIn("Capabilities", self.controller.schedule_data(schedule))

    def test_disabled_hub_passive_mode_hides_schedule_controls(self):
        self.controller.coordinator.passive_mode_enabled = False
        self.room.passive_mode_enabled = True
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": "17"}],
                    }
                ]
            },
        )
        self.controller._passive_control_schedules = {
            "7": {
                "Monday": {
                    "06:00": {
                        "scheduled": True,
                        "enabled": True,
                        "strategy": "temperature_limiter",
                        "lower": 17.0,
                        "upper": 22.0,
                    }
                }
            }
        }

        data = self.controller.schedule_data(schedule)

        self.assertEqual(data["Capabilities"], {"PassiveControl": False})
        self.assertNotIn("PassiveControlDefaults", data)
        self.assertNotIn("PassiveControl", data)
        self.assertNotIn("PassiveRange", data)
        self.assertEqual(data["ScheduleData"], schedule.ws_schedule_data["ScheduleData"])

    def test_unassigned_schedule_can_use_temperature_limiter(self):
        schedule = SimpleNamespace(assignment_ids=[])

        self.assertTrue(
            self.controller.schedule_supports_temperature_limiter(schedule)
        )

    def test_mixed_strategy_schedule_uses_hub_target_as_limiter_cutoff(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.passive_mode_enabled = True
        native_room = SimpleNamespace(
            id=2,
            passive_mode_enabled=True,
            schedule=None,
        )
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1, 2],
            current_setting=22.0,
        )
        self.room.schedule = schedule
        native_room.schedule = schedule
        self.controller.coordinator.wiserhub.rooms.all.append(native_room)

        self.assertFalse(self.controller.schedule_uses_external_range(schedule))
        self.assertTrue(self.controller.schedule_uses_native_range(schedule))
        self.assertEqual(self.controller.upper_temperature(self.room.id), 22.0)
        self.assertEqual(
            self.controller.passive_upper_temperature(self.room), 22.0
        )

    async def test_update_applies_scheduled_passive_mode(self):
        self.room.schedule = SimpleNamespace(
            id=7,
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "00:00", "Setpoint": "20"}],
                    }
                ]
            },
        )
        self.controller._passive_control_schedules = {
            "7": {
                "Monday": {
                    "00:00": {
                        "scheduled": True,
                        "enabled": True,
                        "strategy": "modulating",
                        "lower": 15.0,
                        "upper": 20.0,
                    }
                }
            }
        }

        await self.controller.async_update()

        self.room.set_passive_mode.assert_awaited_once_with(True)
        self.room.cancel_overrides.assert_not_awaited()
        self.assertFalse(
            self.controller._rooms["1"]["passive_schedule_original_enabled"]
        )

        self.room.passive_mode_enabled = True
        self.controller._passive_control_schedules["7"]["Monday"]["00:00"] = {
            "scheduled": False
        }
        await self.controller.async_update()

        self.assertEqual(
            self.room.set_passive_mode.await_args_list[-1].args,
            (False,),
        )
        self.room.cancel_overrides.assert_awaited_once()

    async def test_failed_passive_restore_keeps_original_mode_and_retries(self):
        self.room.passive_mode_enabled = True
        settings = self.controller._rooms["1"]
        settings["passive_schedule_original_enabled"] = False
        update_room_mode = self.room.set_passive_mode.side_effect
        self.room.set_passive_mode.side_effect = None
        self.room.set_passive_mode.return_value = None

        await self.controller.async_shutdown()
        await self.controller.async_update()

        self.assertIs(settings["passive_schedule_original_enabled"], False)
        self.room.cancel_overrides.assert_not_awaited()

        self.room.set_passive_mode.side_effect = update_room_mode
        await self.controller.async_update()

        self.assertEqual(self.room.set_passive_mode.await_count, 3)
        self.room.cancel_overrides.assert_awaited_once()
        self.assertIsNone(settings["passive_schedule_original_enabled"])

    async def test_scheduled_passive_exit_waits_for_manual_boost_to_end(self):
        self.room.passive_mode_enabled = True
        self.room.is_boosted = True
        self.room.is_override = True
        settings = self.controller._rooms["1"]
        settings["passive_schedule_original_enabled"] = False

        await self.controller.async_update()
        await self.controller.async_shutdown()

        self.room.set_passive_mode.assert_not_awaited()
        self.room.cancel_overrides.assert_not_awaited()
        self.assertIs(settings["passive_schedule_original_enabled"], False)

        self.room.is_boosted = False
        self.room.is_override = False
        await self.controller.async_update()

        self.room.set_passive_mode.assert_awaited_once_with(False)
        self.assertIsNone(settings["passive_schedule_original_enabled"])

    async def test_native_passive_lower_uses_local_schedule(self):
        self.controller.coordinator.passive_room_strategies = {}
        self.room.passive_mode_enabled = True
        self.room.is_passive_mode = True
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": "20"}],
                    }
                ]
            },
        )
        self.room.schedule = schedule
        self.controller._lower_schedules = {
            "7": {"Monday": {"06:00": 17.0}}
        }

        self.assertEqual(
            self.controller.passive_lower_temperature(
                self.room, datetime(2026, 10, 12, 12, 0)
            ),
            17.0,
        )

    async def test_external_passive_schedule_works_when_external_type_selected(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.passive_mode_enabled = True
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": "20"}],
                    }
                ]
            },
        )

        data = self.controller.schedule_data(schedule)

        self.assertEqual(data["PassiveRangeType"], "external")
        self.assertEqual(data["ScheduleData"][0]["slots"][0]["Setpoint"], "20")
        self.assertEqual(
            data["ScheduleData"][0]["slots"][0]["UpperSetpoint"], 20.0
        )

    async def test_external_passive_schedule_uses_room_schedule_link(self):
        """Expose the range when the API assignment cache is not populated."""
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.passive_mode_enabled = True
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": "18"}],
                    }
                ]
            },
        )
        self.room.schedule = schedule

        data = self.controller.schedule_data(schedule)

        self.assertTrue(data["PassiveRange"])
        self.assertEqual(data["PassiveRangeType"], "external")
        self.assertEqual(
            data["ScheduleData"][0]["slots"][0]["UpperSetpoint"], 20.0
        )

    async def test_shared_schedule_does_not_become_external_range(self):
        """Do not change normal rooms through a shared limiter schedule."""
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.passive_mode_enabled = True
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1, 2],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": "18"}],
                    }
                ]
            },
        )
        self.room.schedule = schedule
        normal_room = SimpleNamespace(
            id=2,
            schedule=schedule,
            passive_mode_enabled=False,
        )
        self.controller.coordinator.wiserhub.rooms.all.append(normal_room)

        data = self.controller.schedule_data(schedule)

        self.assertNotIn("PassiveRange", data)
        self.assertEqual(data["ScheduleData"], schedule.ws_schedule_data["ScheduleData"])
        self.assertEqual(data["Capabilities"], {"PassiveControl": True})

    async def test_failed_upper_schedule_save_restores_memory(self):
        self.controller._upper_schedules = {
            "7": {"Monday": {"06:00": 20.0}}
        }
        self.controller._store.async_save.side_effect = RuntimeError("save failed")

        with self.assertRaisesRegex(RuntimeError, "save failed"):
            await self.controller.async_save_upper_schedule(
                7, {"Monday": {"06:00": 22.0}}
            )

        self.assertEqual(
            self.controller._upper_schedules,
            {"7": {"Monday": {"06:00": 20.0}}},
        )

    async def test_failed_combined_schedule_save_restores_all_metadata(self):
        original_upper = {"Monday": {"06:00": 20.0}}
        original_lower = {"Monday": {"06:00": 15.0}}
        original_control = {
            "Monday": {"06:00": {"scheduled": False}}
        }
        self.controller._upper_schedules = {"7": deepcopy(original_upper)}
        self.controller._lower_schedules = {"7": deepcopy(original_lower)}
        self.controller._passive_control_schedules = {
            "7": deepcopy(original_control)
        }
        self.controller._store.async_save.side_effect = RuntimeError("save failed")

        with self.assertRaisesRegex(RuntimeError, "save failed"):
            await self.controller.async_save_schedule_metadata(
                7,
                upper_schedule={"Monday": {"06:00": 22.0}},
                passive_control_schedule={
                    "Monday": {
                        "06:00": {
                            "scheduled": True,
                            "enabled": True,
                            "strategy": "temperature_limiter",
                            "lower": 17.0,
                            "upper": 22.0,
                        }
                    }
                },
            )

        self.assertEqual(self.controller._upper_schedules["7"], original_upper)
        self.assertEqual(self.controller._lower_schedules["7"], original_lower)
        self.assertEqual(
            self.controller._passive_control_schedules["7"], original_control
        )

    async def test_combined_schedule_save_removes_obsolete_metadata(self):
        self.controller._upper_schedules = {
            "7": {"Monday": {"06:00": 22.0}}
        }
        self.controller._lower_schedules = {
            "7": {"Monday": {"06:00": 15.0}}
        }
        self.controller._passive_control_schedules = {
            "7": {"Monday": {"06:00": {"scheduled": False}}}
        }
        replacement_lower = {"Monday": {"06:00": 16.0}}

        await self.controller.async_save_schedule_metadata(
            7,
            lower_schedule=replacement_lower,
        )

        self.assertNotIn("7", self.controller._upper_schedules)
        self.assertEqual(
            self.controller._lower_schedules["7"], replacement_lower
        )
        self.assertNotIn("7", self.controller._passive_control_schedules)

    def test_websocket_saves_schedule_metadata_in_one_operation(self):
        source = (COMPONENT / "websockets.py").read_text()

        self.assertIn("await d.external_room_control.async_write_schedule", source)
        self.assertNotIn(
            "await d.external_room_control.async_save_upper_schedule", source
        )

    async def test_schedule_services_clear_old_passive_metadata(self):
        methods = load_functions(
            "schedules.py",
            {"set_schedule", "set_schedule_from_data"},
            {
                "_LOGGER": logging.getLogger(__name__),
                "HomeAssistantError": HomeAssistantError,
            },
        )
        schedule = SimpleNamespace(
            id=7,
            name="Heating schedule",
            schedule_type="Heating",
            ws_schedule_data={},
            set_schedule_from_yaml_file=AsyncMock(),
            set_schedule_from_yaml_data=AsyncMock(),
        )
        entity = SimpleNamespace(
            name="Office",
            schedule=schedule,
            data=SimpleNamespace(
                external_room_control=self.controller, async_refresh=AsyncMock()
            ),
        )
        for method, writer, payload in (
            (methods.set_schedule, schedule.set_schedule_from_yaml_file, "heating.yaml"),
            (methods.set_schedule_from_data, schedule.set_schedule_from_yaml_data, "Monday: []"),
        ):
            with self.subTest(method=method.__name__):
                self.controller._upper_schedules["7"] = {"Monday": {"06:00": 22.0}}
                self.controller._passive_control_schedules["7"] = {
                    "Monday": {"06:00": {"enabled": True, "strategy": "modulating"}}
                }

                await method(entity, payload)

                writer.assert_awaited_once_with(payload)
                self.assertNotIn("7", self.controller._upper_schedules)
                self.assertNotIn("7", self.controller._passive_control_schedules)

    async def test_assign_schedule_service_rejects_ineligible_rooms(self):
        methods = load_functions(
            "schedules.py",
            {"assign_schedule_by_id_or_name"},
            {"_LOGGER": logging.getLogger(__name__), "HomeAssistantError": HomeAssistantError},
        )
        schedule = SimpleNamespace(id=7, schedule_type="Heating", assign_schedule=AsyncMock())
        self.controller.assignments = {}
        self.controller._passive_control_schedules["7"] = {
            "Monday": {"06:00": {"enabled": True, "strategy": "temperature_limiter"}}
        }
        self.room.name = "Office"
        entity = SimpleNamespace(
            room=self.room,
            get_schedule_type=lambda: SimpleNamespace(value="Heating"),
            data=SimpleNamespace(
                external_room_control=self.controller,
                wiserhub=SimpleNamespace(
                    schedules=SimpleNamespace(get_by_id=lambda *_: schedule)
                ),
            ),
        )

        with self.assertRaisesRegex(HomeAssistantError, "temperature_limiter_external_control_required"):
            await methods.assign_schedule_by_id_or_name(entity, 7, None)

        schedule.assign_schedule.assert_not_awaited()

    async def test_copy_rolls_back_hub_schedule_when_saving_metadata_fails(self):
        source = SimpleNamespace(id=7, schedule_type="Heating", copy_schedule=AsyncMock())
        original_schedule = {"ScheduleData": [{"day": "Monday", "slots": []}]}
        target = SimpleNamespace(
            id=8,
            schedule_type="Heating",
            ws_schedule_data=original_schedule,
            set_schedule_from_ws_data=AsyncMock(),
        )
        original_lower = {"Monday": {"06:00": 12.0}}
        self.controller._lower_schedules["8"] = original_lower
        self.controller._store.async_save.side_effect = OSError("disk full")

        with self.assertRaisesRegex(OSError, "disk full"):
            await self.controller.async_copy_schedule(source, target)

        source.copy_schedule.assert_awaited_once_with(8)
        target.set_schedule_from_ws_data.assert_awaited_once_with(original_schedule)
        self.assertEqual(self.controller._lower_schedules["8"], original_lower)

    async def test_copy_rejects_limiter_schedule_for_an_ineligible_room(self):
        source = SimpleNamespace(id=7, schedule_type="Heating", copy_schedule=AsyncMock())
        target = SimpleNamespace(id=8, assignment_ids=[1])
        self.controller.assignments = {}
        self.controller._passive_control_schedules["7"] = {
            "Monday": {
                "06:00": {"enabled": True, "strategy": "temperature_limiter"}
            }
        }

        with self.assertRaisesRegex(HomeAssistantError, "temperature_limiter_external_control_required"):
            await self.controller.async_copy_schedule(source, target)

        source.copy_schedule.assert_not_awaited()
        self.assertNotIn("8", self.controller._passive_control_schedules)

    async def test_copy_schedule_metadata_replaces_stale_target_values(self):
        self.controller._upper_schedules = {
            "8": {"Monday": {"06:00": 99.0}}
        }
        self.controller._lower_schedules = {
            "8": {"Monday": {"06:00": 12.0}}
        }
        self.controller._passive_control_schedules = {
            "7": {
                "Monday": {
                    "06:00": {
                        "enabled": True,
                        "strategy": "modulating",
                        "lower": 15.0,
                        "upper": 20.0,
                    }
                }
            }
        }

        source = SimpleNamespace(id=7, schedule_type="Heating", copy_schedule=AsyncMock())
        target = SimpleNamespace(id=8, schedule_type="Heating", ws_schedule_data={})

        await self.controller.async_copy_schedule(source, target)

        source.copy_schedule.assert_awaited_once_with(8)
        self.assertNotIn("8", self.controller._upper_schedules)
        self.assertNotIn("8", self.controller._lower_schedules)
        self.assertEqual(
            self.controller._passive_control_schedules["8"],
            self.controller._passive_control_schedules["7"],
        )

    async def test_external_limiter_lower_uses_hub_schedule_target(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.passive_mode_enabled = True
        self.room.is_passive_mode = True
        self.room.schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            current_setting=17.0,
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [
                            {"Time": "06:00", "Setpoint": "20"},
                            {"Time": "18:00", "Setpoint": "22"},
                        ],
                    }
                ]
            },
        )
        self.assertEqual(
            self.controller.passive_lower_temperature(
                self.room, datetime(2026, 10, 12, 19, 0)
            ),
            17.0,
        )

    def test_passive_controls_wait_for_the_hub_schedule_transition(self):
        self._configure_advance_controls("temperature_limiter", "temperature_limiter")
        schedule = self.room.schedule
        schedule.current_setting = 15.0
        # HA has crossed 18:00, but this hub snapshot still has the old slot.
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 18, 0, 2)):
            self.assertEqual(self.controller.passive_lower_temperature(self.room), 15.0)
            self.assertEqual(self.controller.passive_upper_temperature(self.room), 20.0)

            # Switch both bounds together once the hub advances its next slot.
            schedule.current_setting = 18.0
            schedule.next.datetime = datetime(2026, 10, 20, 6)
            self.assertEqual(self.controller.passive_lower_temperature(self.room), 18.0)
            self.assertEqual(self.controller.passive_upper_temperature(self.room), 25.0)

    def test_passive_strategy_waits_for_the_hub_schedule_transition(self):
        for current, following in (
            ("temperature_limiter", "modulating"),
            ("modulating", "temperature_limiter"),
        ):
            with self.subTest(current=current, following=following):
                self.setUp()
                self._configure_advance_controls(current, following)
                with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 18, 0, 2)):
                    self.assertIs(self.controller.uses_temperature_limiter(1), current == "temperature_limiter")
                    self.room.schedule.next.datetime = datetime(2026, 10, 20, 6)
                    self.assertIs(self.controller.uses_temperature_limiter(1), following == "temperature_limiter")

    def test_passive_schedule_preview_uses_the_requested_time(self):
        self._configure_advance_controls("temperature_limiter", "temperature_limiter")
        self.assertEqual(
            self.controller.passive_lower_temperature(self.room, datetime(2026, 10, 19, 19)),
            18.0,
        )

    def test_modulating_bounds_wait_for_the_hub_schedule_transition(self):
        self._configure_advance_controls("modulating", "modulating")
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 18, 0, 2)):
            self.assertEqual(self.controller.passive_lower_temperature(self.room), 15.0)
            self.assertEqual(self.controller.scheduled_passive_control(1)["upper"], 20.0)
            # Modulation takes its upper bound directly from the hub schedule.
            self.assertIsNone(self.controller.passive_upper_temperature(self.room))
            self.room.schedule.next.datetime = datetime(2026, 10, 20, 6)
            self.assertEqual(self.controller.passive_lower_temperature(self.room), 18.0)
            self.assertEqual(self.controller.scheduled_passive_control(1)["upper"], 25.0)
            self.assertIsNone(self.controller.passive_upper_temperature(self.room))

    async def test_scheduled_passive_enablement_waits_for_hub_in_both_strategies(self):
        for strategy in ("modulating", "temperature_limiter"):
            for current_enabled in (False, True):
                with self.subTest(strategy=strategy, enabled=current_enabled):
                    self.setUp()
                    self._configure_advance_controls(
                        strategy, strategy, current_enabled=current_enabled,
                        next_enabled=not current_enabled,
                    )
                    with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 18, 0, 2)):
                        await self.controller.async_update()
                        self.room.set_passive_mode.assert_not_awaited()
                        self.assertIs(self.room.passive_mode_enabled, current_enabled)
                        self.room.schedule.next.datetime = datetime(2026, 10, 20, 6)
                        await self.controller.async_update()
                        self.room.set_passive_mode.assert_awaited_once_with(not current_enabled)
                        self.assertIs(self.room.passive_mode_enabled, not current_enabled)
                        self.room.set_target_temperature.assert_not_awaited()

    async def test_normal_schedule_mirrors_targets_without_passive_writes(self):
        self.room.schedule = SimpleNamespace(id=7, current_setting=17.0)
        for target, overridden in ((17.0, False), (19.0, False), (21.0, True)):
            with self.subTest(target=target, overridden=overridden):
                self.room.current_target_temperature = target
                self.room.schedule.current_setting = 19.0 if overridden else target
                self.room.is_override = overridden
                self.hass.services.async_call.reset_mock()
                await self.controller.async_update()
                self.hass.services.async_call.assert_awaited_once_with(
                    "climate", "set_temperature",
                    {"entity_id": "climate.external_trv", "temperature": target},
                    blocking=True,
                )
                self.room.set_target_temperature.assert_not_awaited()
                self.room.set_passive_mode.assert_not_awaited()
                self.room.cancel_overrides.assert_not_awaited()
                self.assertFalse(self.controller.has_passive_override(1))

    async def test_expired_limiter_overrides_are_ignored_before_update_cleanup(self):
        self._configure_advance_controls("temperature_limiter", "temperature_limiter")
        controls = self.controller._passive_control_schedules["7"]["Monday"]
        controls["18:00"].update(lower=23.0, upper=27.0)
        self.room.set_target_temperature.return_value = True
        await self.controller.async_set_passive_lower_temperature(1, 16.0)
        await self.controller.async_set_upper_temperature(1, 20.0)
        self.room.is_override = True
        self.room.current_target_temperature = 16.0
        self.assertEqual(self.controller.passive_lower_temperature(self.room), 16.0)
        self.assertEqual(self.controller.passive_upper_temperature(self.room), 20.0)

        # The API sees the new slot before async_update clears stored overrides.
        # The snapshot can still show the previous slot's manual target.
        self.room.schedule.current_setting = 23.0
        self.room.schedule.next.datetime = datetime(2026, 10, 20, 6)
        self.assertEqual(self.controller.passive_lower_temperature(self.room), 23.0)
        self.assertEqual(self.controller.passive_upper_temperature(self.room), 27.0)
        self.assertEqual(self.controller.upper_temperature(1), 27.0)

        await self.controller.async_update()
        self.assertFalse(self.controller.has_passive_override(1))

    def test_passive_bounds_stay_paired_when_the_range_drops(self):
        self._configure_advance_controls("temperature_limiter", "temperature_limiter")
        controls = self.controller._passive_control_schedules["7"]["Monday"]
        controls["06:00"].update(lower=19.0, upper=22.0)
        controls["18:00"].update(lower=15.0, upper=18.0)
        self.room.schedule.current_setting = 19.0
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 18, 0, 2)):
            self.assertEqual(self.controller.passive_lower_temperature(self.room), 19.0)
            self.assertEqual(self.controller.passive_upper_temperature(self.room), 22.0)

    def test_passive_controls_follow_the_hub_across_the_week_boundary(self):
        self._configure_advance_controls("temperature_limiter", "temperature_limiter")
        schedule = self.room.schedule
        schedule.ws_schedule_data = {"ScheduleData": [
            {"day": "Sunday", "slots": [{"Time": "18:00", "Setpoint": 15.0}]},
            {"day": "Monday", "slots": [{"Time": "00:00", "Setpoint": 18.0}]},
        ]}
        self.controller._passive_control_schedules["7"] = {
            "Sunday": {"18:00": {
                "enabled": True, "strategy": "temperature_limiter", "lower": 15.0, "upper": 20.0,
            }},
            "Monday": {"00:00": {
                "enabled": True, "strategy": "temperature_limiter", "lower": 18.0, "upper": 25.0,
            }},
        }
        # The API resolves a just-passed Next time to the following week.
        schedule.next.datetime = datetime(2026, 10, 26, 0)
        with patch.object(FakeDateTimeUtil, "now", return_value=datetime(2026, 10, 19, 0, 0, 2)):
            self.assertEqual(self.controller.passive_lower_temperature(self.room), 15.0)
            self.assertEqual(self.controller.passive_upper_temperature(self.room), 20.0)

    async def test_external_passive_schedule_rejects_invalid_range(self):
        schedule = {
            "ScheduleData": [
                {
                    "day": "Monday",
                    "slots": [
                        {
                            "Time": "06:00",
                            "Setpoint": 21,
                            "UpperSetpoint": 20,
                        }
                    ],
                }
            ]
        }

        with self.assertRaisesRegex(ValueError, "must not be below"):
            self.controller.validated_upper_schedule(7, schedule)

    async def test_migrates_experimental_lower_schedule_to_hub(self):
        self.controller.coordinator.passive_room_strategies = {
            "1": "temperature_limiter"
        }
        self.room.passive_mode_enabled = True
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": 22.0}],
                    }
                ]
            },
            set_schedule_from_ws_data=AsyncMock(),
        )
        self.controller.coordinator.wiserhub.schedules = SimpleNamespace(
            heating_schedules=[schedule]
        )
        self.controller._lower_schedules = {
            "7": {"Monday": {"06:00": 18.0}}
        }

        changed = await self.controller.async_migrate_legacy_schedule_ownership()

        self.assertTrue(changed)
        schedule.set_schedule_from_ws_data.assert_awaited_once_with(
            {
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": 18.0}],
                    }
                ]
            }
        )
        self.assertEqual(
            self.controller._upper_schedules,
            {"7": {"Monday": {"06:00": 22.0}}},
        )
        self.assertEqual(self.controller._lower_schedules, {})

    async def test_switching_back_to_native_restores_upper_to_hub(self):
        self.controller.coordinator.passive_room_strategies = {}
        self.room.passive_mode_enabled = True
        schedule = SimpleNamespace(
            id=7,
            schedule_type="Heating",
            assignment_ids=[1],
            ws_schedule_data={
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": 18.0}],
                    }
                ]
            },
            set_schedule_from_ws_data=AsyncMock(),
        )
        self.controller.coordinator.wiserhub.schedules = SimpleNamespace(
            heating_schedules=[schedule]
        )
        self.controller._upper_schedules = {
            "7": {"Monday": {"06:00": 22.0}}
        }

        changed = await self.controller.async_migrate_legacy_schedule_ownership()

        self.assertTrue(changed)
        schedule.set_schedule_from_ws_data.assert_awaited_once_with(
            {
                "ScheduleData": [
                    {
                        "day": "Monday",
                        "slots": [{"Time": "06:00", "Setpoint": 22.0}],
                    }
                ]
            }
        )
        self.assertEqual(
            self.controller._lower_schedules,
            {"7": {"Monday": {"06:00": 18.0}}},
        )
        self.assertEqual(self.controller._upper_schedules, {})


if __name__ == "__main__":
    unittest.main()
