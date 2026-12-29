"""Behavioral coverage for currency labels and read-only tariff schedules."""

import asyncio
from datetime import datetime
import threading
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, call, patch

import voluptuous as vol

from test_sensor import _load_sensor_module
from test_ui_options import load_functions


ROOT = Path(__file__).parents[1] / "custom_components/wiser"
spec = importlib.util.spec_from_file_location("tariff_helpers", ROOT / "tariffs.py")
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)


def interval(start="2026-11-30T00:00:00", end="2026-11-30T07:00:00", price=0.21):
    """Build an interval using the API's read-only property names."""
    return SimpleNamespace(id=1, begin=start, end=end, price=price)


def data(energy=None, currency="GBP", timezone="Europe/London"):
    """Build a hub coordinator with optional tariff data."""
    return SimpleNamespace(
        last_update_success=True, tariff_currency_override=None,
        _tariff_timezones=helpers._resolve_timezones(timezone, timezone),
        hass=SimpleNamespace(config=SimpleNamespace(currency=currency, time_zone=timezone)),
        wiserhub=SimpleNamespace(
            system=SimpleNamespace(
                name="WiserHeat123456", timezone_identifier=timezone, hardware_generation=2
            ),
            rooms=SimpleNamespace(get_by_device_id=lambda _: None),
            tariffs=SimpleNamespace(energy_tariff=energy),
        ),
    )


class TariffDataTest(unittest.TestCase):
    def test_currency_follows_ha_and_override_is_hub_scoped(self):
        hub = data()
        other = data(currency="USD")
        self.assertEqual(helpers.tariff_currency(hub), "GBP")
        hub.hass.config.currency = "EUR"
        self.assertEqual(helpers.tariff_currency(hub), "EUR")
        hub.tariff_currency_override = " gbp "
        self.assertEqual(helpers.tariff_currency(hub), "GBP")
        self.assertEqual(helpers.tariff_currency(other), "USD")
        self.assertIsNone(helpers.normalize_tariff_currency("<script>"))
        self.assertIsNone(helpers.tariff_currency(data(currency=None)))

    def test_scaled_units_do_not_assume_every_currency_has_cents(self):
        self.assertEqual(helpers.tariff_price_unit("EUR"), "EUR/kWh")
        self.assertEqual(helpers.tariff_price_unit("EUR", 100), "ct/kWh")
        self.assertEqual(helpers.tariff_price_unit("GBP", 100), "p/kWh")
        self.assertEqual(helpers.tariff_price_unit("JPY", 100), "JPY/100 kWh")

    def test_interval_data_is_sorted_normalized_and_never_mutated(self):
        first = interval(price=0)
        second = interval("2026-11-30T07:00:00", "2026-11-30T12:00:00", -0.05)
        raw = [second, first]
        hub = data(SimpleNamespace(current_price=-0.05, current_day=raw))
        result = helpers.tariff_schedule_data(hub)
        self.assertEqual([item["price"] for item in result["current_day"]], [0, -0.05])
        self.assertEqual(result["current_price"], -0.05)
        self.assertTrue(result["available"])
        self.assertTrue(result["current_day"][0]["from"].endswith("+00:00"))
        self.assertEqual(raw, [second, first])
        self.assertEqual(first.begin, "2026-11-30T00:00:00")

    def test_invalid_intervals_and_nonfinite_prices_are_not_published(self):
        values = [interval(price=float("nan")), interval(price=True),
                  interval(start="bad"), interval(end="2026-11-29T00:00:00")]
        result = helpers.tariff_schedule_data(data(SimpleNamespace(forecast=values)))
        self.assertEqual(result["forecast"], [])
        self.assertFalse(result["available"])

    def test_gen1_does_not_publish_tariff_readings(self):
        hub = data(SimpleNamespace(current_price=0, forecast=[interval()]))
        hub.wiserhub.system.hardware_generation = 1
        result = helpers.tariff_schedule_data(hub)
        self.assertFalse(result["available"])
        self.assertIsNone(result["current_price"])
        self.assertEqual(result["forecast"], [])

    def test_daylight_saving_days_have_their_real_elapsed_duration(self):
        for start, end, hours in (
            ("2026-03-29T00:00:00", "2026-03-30T00:00:00", 23),
            ("2026-10-25T00:00:00", "2026-10-26T00:00:00", 25),
        ):
            with self.subTest(start=start):
                result = helpers.tariff_schedule_data(
                    data(SimpleNamespace(current_day=[interval(start, end)]))
                )["current_day"][0]
                duration = datetime.fromisoformat(result["to"]) - datetime.fromisoformat(result["from"])
                self.assertEqual(duration.total_seconds() / 3600, hours)
        self.assertEqual(helpers.tariff_schedule_data(data(SimpleNamespace(
            current_day=[interval("2026-03-29T01:30:00", "2026-03-29T03:00:00")]
        )))["current_day"], [])

    def test_hub_timezone_is_used_for_naive_data_and_ha_timezone_for_display(self):
        hub = data(SimpleNamespace(current_day=[interval()]), timezone="UTC")
        hub.wiserhub.system.timezone_identifier = "Europe/Paris"
        hub._tariff_timezones = helpers._resolve_timezones("UTC", "Europe/Paris")
        result = helpers.tariff_schedule_data(hub)
        self.assertEqual(result["time_zone"], "UTC")
        self.assertEqual(result["current_day"][0]["from"], "2026-11-29T23:00:00+00:00")

    def test_missing_tariffs_and_hub_outages_are_explicit(self):
        hub = data()
        self.assertFalse(helpers.tariff_schedule_data(hub)["available"])
        hub.wiserhub.tariffs.energy_tariff = SimpleNamespace(current_price=0)
        self.assertTrue(helpers.tariff_schedule_data(hub)["available"])
        hub.last_update_success = False
        self.assertFalse(helpers.tariff_schedule_data(hub)["available"])


class TariffTimezoneTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hub = data(SimpleNamespace(current_day=[interval()]))
        del self.hub._tariff_timezones
        self.hub.hass.async_add_executor_job = AsyncMock(side_effect=asyncio.to_thread)

    async def test_cold_zone_lookups_run_off_loop_and_readers_do_no_io(self):
        loop_thread = threading.get_ident()
        zone_info = helpers.ZoneInfo

        def checked_lookup(name):
            self.assertNotEqual(threading.get_ident(), loop_thread)
            return zone_info(name)

        with patch.object(helpers, "ZoneInfo", side_effect=checked_lookup) as lookup:
            await helpers.async_prepare_tariff_timezones(self.hub)
            self.assertEqual(lookup.call_count, 2)
        with patch.object(helpers, "ZoneInfo", side_effect=AssertionError("event-loop I/O")):
            for _ in range(3):
                await helpers.async_prepare_tariff_timezones(self.hub)
                snapshot = helpers.tariff_schedule_data(self.hub)
                self.assertEqual(snapshot["time_zone"], "Europe/London")
                self.assertEqual(helpers.reported_tariff_sensor_keys(self.hub), {"current_day"})
            sensor = _load_sensor_module().WiserTariffSensor(self.hub, "current_day")
            self.assertEqual(sensor.native_value, 1)
        self.hub.hass.async_add_executor_job.assert_awaited_once()

    async def test_unknown_hub_zone_is_cached_and_falls_back_with_dst(self):
        self.hub.wiserhub.system.timezone_identifier = "Unknown"
        self.hub.wiserhub.tariffs.energy_tariff.current_day = [
            interval("2026-07-01T00:00:00", "2026-07-01T01:00:00")
        ]
        await helpers.async_prepare_tariff_timezones(self.hub)
        self.assertEqual(helpers.tariff_schedule_data(self.hub)["current_day"][0]["from"],
                         "2026-06-30T23:00:00+00:00")
        with patch.object(helpers, "ZoneInfo", side_effect=AssertionError("repeated lookup")):
            await helpers.async_prepare_tariff_timezones(self.hub)
            helpers.tariff_schedule_data(self.hub)
        self.hub.hass.async_add_executor_job.assert_awaited_once()

    async def test_changed_identifiers_refresh_and_hubs_are_independent(self):
        await helpers.async_prepare_tariff_timezones(self.hub)
        self.hub.wiserhub.system.timezone_identifier = "Europe/Paris"
        await helpers.async_prepare_tariff_timezones(self.hub)
        snapshot = helpers.tariff_schedule_data(self.hub)
        self.assertEqual(snapshot["current_day"][0]["from"], "2026-11-29T23:00:00+00:00")
        self.hub.hass.config.time_zone = "UTC"
        await helpers.async_prepare_tariff_timezones(self.hub)
        self.assertEqual(helpers.tariff_schedule_data(self.hub)["time_zone"], "UTC")
        self.assertEqual(helpers.tariff_schedule_data(data())["time_zone"], "Europe/London")
        self.assertEqual(self.hub.hass.async_add_executor_job.await_count, 3)

    async def test_missing_or_malformed_zones_use_utc_without_breaking_refresh(self):
        for name in (None, "Unknown", "../invalid", "/invalid", "x" * 1024):
            with self.subTest(name=name):
                self.hub.hass.config.time_zone = name
                self.hub.wiserhub.system.timezone_identifier = name
                await helpers.async_prepare_tariff_timezones(self.hub)
                snapshot = helpers.tariff_schedule_data(self.hub)
                self.assertEqual(snapshot["time_zone"], "UTC")
                self.assertEqual(snapshot["current_day"][0]["from"], "2026-11-30T00:00:00+00:00")

    async def test_unprepared_snapshot_is_safe_during_startup_failure(self):
        with patch.object(helpers, "ZoneInfo", side_effect=AssertionError("event-loop I/O")):
            self.assertEqual(helpers.tariff_schedule_data(self.hub)["time_zone"], "UTC")


class TariffSensorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = _load_sensor_module()

    def test_price_values_metadata_and_ids_remain_correct(self):
        hub = data(SimpleNamespace(current_price=0.21, current_pricex100=21,
                                   daily_average=0.19, daily_averagex100=19))
        for key, value, unit, state_class in (
            ("current_price", 0.21, "GBP/kWh", "measurement"),
            ("current_price_100_multiplier", 21, "p/kWh", "measurement"),
            ("daily_average", 0.19, "GBP/kWh", None),
        ):
            with self.subTest(key=key):
                sensor = self.module.WiserTariffSensor(hub, key)
                self.assertEqual(sensor.native_value, value)
                self.assertEqual(sensor.native_unit_of_measurement, unit)
                self.assertEqual(sensor.state_class, state_class)
                with patch.object(self.module, "get_unique_id") as unique_id:
                    sensor.unique_id
                    unique_id.assert_called_once_with(hub, "sensor", f"energy_tariff_{key}", 0)

    def test_schedule_counts_keep_intervals_and_refresh_after_replacement(self):
        hub = data(SimpleNamespace(current_day=[interval(), interval(price=-0.1)]))
        sensor = self.module.WiserTariffSensor(hub, "current_day")
        sensor.async_write_ha_state = Mock()
        self.assertEqual(sensor.native_value, 2)
        self.assertEqual(len(sensor._attr_extra_state_attributes["intervals"]), 2)
        self.assertIsNone(sensor.state_class)
        hub.wiserhub.tariffs.energy_tariff = None
        sensor._handle_coordinator_update()
        self.assertIsNone(sensor.native_value)
        self.assertEqual(sensor._attr_extra_state_attributes["intervals"], [])

    def test_missing_schedule_intervals_are_unavailable_with_other_live_tariffs(self):
        for key, other_key in (("forecast", "current_day"), ("current_day", "forecast")):
            for missing in ("absent", None, [], [interval(start="invalid")]):
                with self.subTest(key=key, missing=missing):
                    hub = data(SimpleNamespace(current_price=0, **{key: [interval()]}))
                    sensor = self.module.WiserTariffSensor(hub, key)
                    sensor.async_write_ha_state = Mock()
                    unique_id = sensor.unique_id
                    self.assertEqual(sensor.native_value, 1)
                    self.assertTrue(sensor.available)

                    values = {"current_price": 0, other_key: [interval(price=-0.1)]}
                    if missing != "absent":
                        values[key] = missing
                    hub.wiserhub.tariffs.energy_tariff = SimpleNamespace(**values)
                    sensor._handle_coordinator_update()
                    self.assertIsNone(sensor.native_value)
                    self.assertFalse(sensor.available)
                    self.assertEqual(sensor._attr_extra_state_attributes["intervals"], [])
                    self.assertEqual(sensor.unique_id, unique_id)

                    values[key] = [interval(price=-0.05)]
                    hub.wiserhub.tariffs.energy_tariff = SimpleNamespace(**values)
                    sensor._handle_coordinator_update()
                    self.assertEqual(sensor.native_value, 1)
                    self.assertTrue(sensor.available)
                    self.assertEqual(sensor.unique_id, unique_id)
                    self.assertEqual(sensor._attr_extra_state_attributes["intervals"][0]["price"], -0.05)

    def test_schedule_sensor_is_unavailable_during_hub_outage(self):
        for key in ("forecast", "current_day"):
            with self.subTest(key=key):
                hub = data(SimpleNamespace(**{key: [interval()]}))
                sensor = self.module.WiserTariffSensor(hub, key)
                self.assertTrue(sensor.available)
                hub.last_update_success = False
                sensor._update_state()
                self.assertIsNone(sensor.native_value)
                self.assertFalse(sensor.available)


class TariffOptionsTest(unittest.IsolatedAsyncioTestCase):
    async def test_override_saves_normalized_currency_and_blank_restores_ha(self):
        functions = load_functions("config_flow.py", {"async_step_tariffs"}, {
            "vol": vol, "TARIFF_CURRENCY_OPTION": "tariff_currency",
            "normalize_tariff_currency": helpers.normalize_tariff_currency,
        })
        flow = SimpleNamespace(config_entry=SimpleNamespace(options={"existing": True}),
                               async_create_entry=lambda **kwargs: kwargs,
                               async_show_form=lambda **kwargs: kwargs)
        saved = await functions.async_step_tariffs(flow, {"tariff_currency": " eur "})
        self.assertEqual(saved["data"], {"existing": True, "tariff_currency": "EUR"})
        flow.config_entry.options = saved["data"]
        cleared = await functions.async_step_tariffs(flow, {"tariff_currency": ""})
        self.assertEqual(cleared["data"], {"existing": True})
        invalid = await functions.async_step_tariffs(flow, {"tariff_currency": "euros"})
        self.assertEqual(invalid["errors"], {"tariff_currency": "invalid_tariff_currency"})

    async def test_websocket_reads_only_selected_hub_and_handles_unknown_hub(self):
        hub = data(SimpleNamespace(current_price=0.21))
        functions = load_functions("websockets.py", {"websocket_get_tariffs"}, {
            "get_api_for_hub": lambda name: hub if name == "selected" else None,
            "send_wiser_error": __import__("test_power_notifications").HELPERS["send_wiser_error"],
            "tariff_schedule_data": helpers.tariff_schedule_data,
        })
        connection = SimpleNamespace(send_result=Mock(), send_error=Mock())
        await functions.websocket_get_tariffs(hub.hass, connection, {"id": 1, "hub": "selected"})
        self.assertEqual(connection.send_result.call_args.args[1]["current_price"], 0.21)
        await functions.websocket_get_tariffs(hub.hass, connection, {"id": 2, "hub": "other"})
        connection.send_error.assert_called_once_with(2, "wiser error", "hub not recognised",
            translation_domain="wiser", translation_key="opentherm_hub_not_found", translation_placeholders=None)


class _TariffDiscoveryFixture:
    def setUp(self):
        self.module = _load_sensor_module()
        self.hub = data()
        self.hass = self.hub.hass
        self.entries = {}
        self.states = {}
        self.registry = Mock()
        self.registry.async_get_entity_id.side_effect = lambda _domain, _platform, unique_id: (
            self.entries[unique_id].entity_id if unique_id in self.entries else None
        )
        self.registry.async_get.side_effect = lambda entity_id: next(
            (entry for entry in self.entries.values() if entry.entity_id == entity_id), None
        )
        self.hass.states = SimpleNamespace(
            get=self.states.get, async_remove=Mock(side_effect=lambda entity_id: self.states.pop(entity_id, None))
        )
        import sys
        er = sys.modules["homeassistant.helpers.entity_registry"]
        patcher = patch.object(er, "async_get", return_value=self.registry, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(self.module, "get_unique_id", side_effect=lambda _data, _domain, key, _id: key)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.listeners = []
        self.unsubscribe = Mock()
        self.hub.async_add_listener = Mock(side_effect=self.subscribe)
        self.entry = SimpleNamespace(entry_id="entry", data={}, async_on_unload=Mock())
        self.hass.config_entries = SimpleNamespace(async_update_entry=Mock(
            side_effect=lambda entry, *, data: setattr(entry, "data", data)
        ))
        self.add_entities = Mock()

    def subscribe(self, callback):
        self.listeners.append(callback)
        return self.unsubscribe

    def register(self, key, state="unknown", owner="entry", disabled_by=None):
        entry = SimpleNamespace(
            entity_id=f"sensor.test_{key}", config_entry_id=owner, disabled_by=disabled_by
        )
        self.entries[f"energy_tariff_{key}"] = entry
        if state is not None:
            self.states[entry.entity_id] = SimpleNamespace(state=state)
        return entry

    def setup_sensors(self):
        return self.module._tariff_sensors(self.hass, self.entry, self.hub)

    def refresh(self, energy):
        self.hub.wiserhub.tariffs.energy_tariff = energy
        for listener in self.listeners:
            listener()


class TariffDiscoveryTest(_TariffDiscoveryFixture, unittest.TestCase):
    def test_gen1_does_not_register_new_tariff_sensors(self):
        self.hub.wiserhub.system.hardware_generation = 1
        self.assertEqual(self.setup_sensors(), [])
        self.registry.async_update_entity.assert_not_called()
        self.hub.async_add_listener.assert_not_called()

    def test_gen1_disables_existing_sensors_even_with_remembered_support(self):
        self.hub.wiserhub.system.hardware_generation = 1
        self.entry.data["known_capabilities"] = [
            f"tariff.{key}" for key in helpers.TARIFF_SENSOR_KEYS
        ]
        self.register("forecast", disabled_by="user")
        self.register("current_day", owner="other")
        self.assertEqual(self.setup_sensors(), [])
        self.registry.async_update_entity.assert_not_called()

        enabled_entries = [
            self.register(key) for key in helpers.TARIFF_SENSOR_KEYS
        ]
        self.assertEqual(self.setup_sensors(), [])
        self.assertEqual(self.registry.async_update_entity.call_args_list, [
            call(entry.entity_id, disabled_by="integration") for entry in enabled_entries
        ])
        self.registry.async_remove.assert_not_called()

    def test_empty_api_placeholders_register_all_metrics_disabled(self):
        for energy in (None, SimpleNamespace(), SimpleNamespace(current_price=None),
                       SimpleNamespace(current_price=False, current_day=[], forecast=[])):
            with self.subTest(energy=energy):
                self.hub.wiserhub.tariffs.energy_tariff = energy
                sensors = self.setup_sensors()
                self.assertEqual(len(sensors), 6)
                self.assertTrue(all(not sensor._attr_entity_registry_enabled_default for sensor in sensors))
        self.add_entities.assert_not_called()

    def test_only_reported_metrics_are_enabled_including_zero_negative_and_intervals(self):
        self.hub.wiserhub.tariffs.energy_tariff = SimpleNamespace(
            current_price=0, daily_average=-0.05, forecast=[interval(price=-0.1)],
            current_pricex100=float("nan"), current_day=[]
        )
        sensors = self.setup_sensors()
        enabled = [sensor for sensor in sensors if sensor._attr_entity_registry_enabled_default]
        self.assertEqual({sensor._tariff_key for sensor in enabled},
                         {"current_price", "daily_average", "forecast"})
        self.assertTrue(all(sensor.available for sensor in enabled))

    def test_late_support_enables_existing_entities_without_duplicates(self):
        entry = self.register("current_price", disabled_by="integration")
        sensors = self.setup_sensors()
        self.refresh(SimpleNamespace(current_price=0))
        self.registry.async_update_entity.assert_called_once_with(entry.entity_id, disabled_by=None)
        self.assertTrue(next(sensor for sensor in sensors if sensor._tariff_key == "current_price")._attr_entity_registry_enabled_default)
        self.registry.reset_mock()
        self.refresh(SimpleNamespace(current_price=0))
        self.registry.async_update_entity.assert_not_called()
        self.refresh(SimpleNamespace(current_price=0.25, current_pricex100=25))
        self.assertTrue(next(sensor for sensor in sensors if sensor._tariff_key == "current_price_100_multiplier")._attr_entity_registry_enabled_default)
        self.add_entities.assert_not_called()

    def test_invalid_data_does_not_prove_support(self):
        sensors = self.setup_sensors()
        self.refresh(SimpleNamespace(current_price=float("inf"), daily_average=True,
                                     current_day=[interval(start="invalid")]))
        self.assertTrue(all(not sensor._attr_entity_registry_enabled_default for sensor in sensors))
        self.add_entities.assert_not_called()

    def test_outage_does_not_enable_stale_values_and_recovers_later(self):
        sensors = self.setup_sensors()
        self.hub.last_update_success = False
        self.refresh(SimpleNamespace(current_price=0.25))
        self.assertTrue(all(not sensor._attr_entity_registry_enabled_default for sensor in sensors))
        self.hub.last_update_success = True
        self.refresh(SimpleNamespace(current_price=0.25))
        self.assertTrue(next(sensor for sensor in sensors if sensor._tariff_key == "current_price")._attr_entity_registry_enabled_default)

    def test_supported_sensor_survives_missing_data_without_disablement(self):
        self.hub.wiserhub.tariffs.energy_tariff = SimpleNamespace(current_price=0.25)
        sensor = next(sensor for sensor in self.setup_sensors() if sensor._tariff_key == "current_price")
        sensor.async_write_ha_state = Mock()
        self.refresh(None)
        sensor._handle_coordinator_update()
        self.assertFalse(sensor.available)
        self.assertIsNone(sensor.native_value)
        self.assertTrue(sensor._attr_entity_registry_enabled_default)
        self.registry.async_remove.assert_not_called()
        self.refresh(SimpleNamespace(current_price=-0.05))
        sensor._handle_coordinator_update()
        self.assertTrue(sensor.available)
        self.assertEqual(sensor.native_value, -0.05)
        self.add_entities.assert_not_called()

    def test_supported_schedule_stays_enabled_when_its_intervals_disappear(self):
        self.register("forecast")
        self.hub.wiserhub.tariffs.energy_tariff = SimpleNamespace(
            current_price=0, forecast=[interval()]
        )
        sensor = next(sensor for sensor in self.setup_sensors() if sensor._tariff_key == "forecast")
        sensor.async_write_ha_state = Mock()
        self.refresh(SimpleNamespace(current_price=0))
        sensor._handle_coordinator_update()
        self.assertTrue(sensor._attr_entity_registry_enabled_default)
        self.assertIsNone(sensor.native_value)
        self.assertFalse(sensor.available)
        self.registry.async_update_entity.assert_not_called()
        self.registry.async_remove.assert_not_called()
        self.add_entities.assert_not_called()

    def test_reload_without_prices_or_intervals_retains_confirmed_metrics(self):
        self.register("current_price")
        self.register("forecast")
        self.hub.wiserhub.tariffs.energy_tariff = SimpleNamespace(
            current_price=0, forecast=[interval(price=-0.1)]
        )
        self.setup_sensors()
        saved = dict(self.entry.data)
        self.assertEqual(len(saved["known_capabilities"]), 2)

        # Recreate the entry and discovery callbacks, retaining only persisted data.
        self.entry = SimpleNamespace(entry_id="entry", data=saved, async_on_unload=Mock())
        self.listeners.clear()
        del self.hub.optional_capabilities
        self.registry.reset_mock()
        self.hub.wiserhub.tariffs.energy_tariff = None
        sensors = self.setup_sensors()
        for sensor in sensors:
            expected = sensor._tariff_key in {"current_price", "forecast"}
            self.assertIs(sensor._attr_entity_registry_enabled_default, expected)
            self.assertFalse(sensor.available)
        self.registry.async_update_entity.assert_not_called()

        self.refresh(SimpleNamespace(current_price=-0.05, forecast=[interval()]))
        for sensor in sensors:
            if sensor._tariff_key in {"current_price", "forecast"}:
                sensor.async_write_ha_state = Mock()
                sensor._handle_coordinator_update()
                self.assertTrue(sensor.available)
        self.registry.async_update_entity.assert_not_called()

    def test_user_disabled_entries_are_not_overridden(self):
        entry = self.register("current_price", disabled_by="user")
        self.setup_sensors()
        self.refresh(SimpleNamespace(current_price=0.25))
        self.assertEqual(entry.disabled_by, "user")
        self.registry.async_update_entity.assert_not_called()
        self.registry.async_remove.assert_not_called()

    def test_existing_unsupported_entity_is_disabled_without_deletion(self):
        entry = self.register("current_price")
        self.setup_sensors()
        self.registry.async_update_entity.assert_called_once_with(entry.entity_id, disabled_by="integration")
        self.registry.async_remove.assert_not_called()
        self.hass.states.async_remove.assert_not_called()

    def test_other_hub_entries_are_not_changed(self):
        self.register("current_price", owner="other")
        self.setup_sensors()
        self.registry.async_update_entity.assert_not_called()

    def test_discovery_listener_is_registered_for_unload_cleanup(self):
        self.setup_sensors()
        self.entry.async_on_unload.assert_called_once_with(self.unsubscribe)
        self.entry.async_on_unload.call_args.args[0]()
        self.unsubscribe.assert_called_once_with()
