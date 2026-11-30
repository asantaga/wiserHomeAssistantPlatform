"""Behavioral coverage for currency labels and read-only tariff schedules."""

from datetime import datetime
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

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
        hass=SimpleNamespace(config=SimpleNamespace(currency=currency, time_zone=timezone)),
        wiserhub=SimpleNamespace(
            system=SimpleNamespace(name="WiserHeat123456", timezone_identifier=timezone),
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
            "tariff_schedule_data": helpers.tariff_schedule_data,
        })
        connection = SimpleNamespace(send_result=Mock(), send_error=Mock())
        await functions.websocket_get_tariffs(hub.hass, connection, {"id": 1, "hub": "selected"})
        self.assertEqual(connection.send_result.call_args.args[1]["current_price"], 0.21)
        await functions.websocket_get_tariffs(hub.hass, connection, {"id": 2, "hub": "other"})
        connection.send_error.assert_called_once_with(2, "wiser error", "hub not recognised")
