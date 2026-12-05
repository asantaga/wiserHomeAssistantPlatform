"""Tests for the shared heating and hot-water circuit state logic."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest


SOURCE_PATH = Path(__file__).parents[1] / "custom_components/wiser/circuit_state.py"


def _load_circuit_state_module() -> ModuleType:
    """Load circuit_state.py with only the API constants it needs stubbed."""
    sys.modules.setdefault("aioWiserHeatAPI", ModuleType("aioWiserHeatAPI"))
    # Extend any stub another test module registered rather than replacing it.
    const = sys.modules.setdefault(
        "aioWiserHeatAPI.const", ModuleType("aioWiserHeatAPI.const")
    )
    const.TEXT_ON = "On"
    const.TEXT_OFF = "Off"
    const.TEXT_UNKNOWN = "Unknown"

    spec = importlib.util.spec_from_file_location(
        "wiser_circuit_state_test", SOURCE_PATH
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CircuitStateTest(unittest.TestCase):
    """Tests for the raw circuit state shared by text and binary sensors."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.module = _load_circuit_state_module()

    @staticmethod
    def _channel(relay: str, demand: str) -> SimpleNamespace:
        return SimpleNamespace(
            id=4, heating_relay_status=relay, demand_on_off_output=demand
        )

    def _relay_context(self, demand=29, *, device_id=31):
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(opentherm=SimpleNamespace(
                    is_relay_controlled=True, enabled=False,
                    connection_status="Connected",
                )),
                raw_hub_data={"Domain": {
                    "BoilerInterface": [{"id": 7, "DeviceId": 31}],
                    "HeatingChannel": [
                        {"id": 1, "DeviceId": 0, "PercentageDemand": 100},
                        {"id": 4, "DeviceId": device_id, "PercentageDemand": demand},
                    ],
                }},
            ),
            config_entry=SimpleNamespace(data={"opentherm_ever_connected": True}),
        )
        return self.module.heating_channel_context(data)

    def test_boiler_interface_partial_demand_tracks_observed_relay_cycle(self):
        # #846: output cycles while the physical relay stays closed, including
        # when IsSmartValvePreventingDemand is true. Only zero demand opens it.
        for demand, output, preventing, expected in (
            (28, "Off", True, "On"),
            (29, "On", False, "On"),
            (30, "Off", False, "On"),
            (31, "Off", False, "On"),
            (27, "On", False, "On"),
            (0, "Off", False, "Off"),
        ):
            with self.subTest(demand=demand, output=output):
                channel = self._channel("Unknown", output)
                channel.is_smart_valve_preventing_demand = preventing
                context = self._relay_context(demand)
                self.assertEqual(context["boiler_interface_demands"], {4: demand})
                self.assertTrue(self.module.heating_channel_is_available(channel, **context))
                state = self.module.heating_channel_output_state(channel, **context)
                self.assertEqual(state, expected)
                self.assertIs(self.module.output_state_is_on(state), expected == "On")

    def test_boiler_interface_demand_never_overrides_known_relay_feedback(self):
        for relay, demand in (("Off", 100), ("On", 0)):
            with self.subTest(relay=relay):
                self.assertEqual(
                    self.module.heating_channel_output_state(
                        self._channel(relay, "Off"), **self._relay_context(demand)
                    ), relay,
                )

    def test_non_boiler_interface_channels_keep_output_fallback(self):
        for device_id in (0, 99):
            with self.subTest(device_id=device_id):
                self.assertEqual(
                    self.module.heating_channel_output_state(
                        self._channel("Unknown", "Off"),
                        **self._relay_context(100, device_id=device_id),
                    ), "Off",
                )

    def test_invalid_boiler_interface_demand_remains_unknown(self):
        for demand in (None, True, False, "29", -1, 101, float("nan"), float("inf")):
            with self.subTest(demand=demand):
                self.assertEqual(
                    self.module.heating_channel_output_state(
                        self._channel("Unknown", "On"), **self._relay_context(demand)
                    ), "Unknown",
                )

    def test_boiler_interface_demand_requires_explicit_relay_configuration(self):
        for ot in (None, SimpleNamespace(enabled=False, connection_status="Disconnected")):
            self.assertEqual(
                self.module.heating_channel_output_state(
                    self._channel("Unknown", "Off"), ot,
                    boiler_interface_demands={4: 100},
                ), "Off",
            )

    def test_opentherm_ignores_boiler_interface_demand(self):
        channel = self._channel("Unknown", "On")
        for status, demand, expected in ((0, 100, "Off"), (2, 0, "On"), (None, 100, "Unknown")):
            with self.subTest(status=status):
                ot = SimpleNamespace(
                    is_relay_controlled=False, enabled=True,
                    connection_status="Connected",
                    operational_data=SimpleNamespace(slave_status=status),
                )
                self.assertEqual(
                    self.module.heating_channel_output_state(
                        channel, ot, boiler_interface_demands={4: demand}
                    ), expected,
                )
        ot.connection_status = "Disconnected"
        self.assertEqual(
            self.module.heating_channel_output_state(
                channel, ot, opentherm_detected=True,
                boiler_interface_demands={4: 100},
            ), "Unknown",
        )

    def test_heating_uses_relay_when_known(self) -> None:
        self.assertEqual(
            self.module.heating_channel_output_state(self._channel("On", "Off")),
            "On",
        )

    def test_heating_falls_back_to_demand_when_relay_unknown(self) -> None:
        self.assertEqual(
            self.module.heating_channel_output_state(
                self._channel("Unknown", "On")
            ),
            "On",
        )

    def test_heating_unknown_when_both_unknown(self) -> None:
        self.assertEqual(
            self.module.heating_channel_output_state(
                self._channel("Unknown", "Unknown")
            ),
            "Unknown",
        )

    def test_hot_water_reads_current_state(self) -> None:
        self.assertEqual(
            self.module.hot_water_output_state(
                SimpleNamespace(current_state="Off")
            ),
            "Off",
        )

    def test_output_state_is_on(self) -> None:
        self.assertIs(self.module.output_state_is_on("On"), True)
        self.assertIs(self.module.output_state_is_on("Off"), False)
        for raw_state in ("Unknown", "", None):
            with self.subTest(raw_state=raw_state):
                self.assertIsNone(self.module.output_state_is_on(raw_state))

    def test_opentherm_uses_boiler_activity_even_when_relay_disagrees(self):
        for relay, demand in (("On", "On"), ("Off", "Off"), ("Unknown", "Off")):
            for status, expected in ((0, "Off"), (2, "On"), (4, "Off"), (8, "Off"), (10, "On")):
                with self.subTest(relay=relay, demand=demand, status=status):
                    ot = SimpleNamespace(
                        enabled=True, connection_status="Connected",
                        operational_data=SimpleNamespace(slave_status=status),
                    )
                    self.assertEqual(
                        self.module.heating_channel_output_state(
                            self._channel(relay, demand), ot
                        ),
                        expected,
                    )

    def test_invalid_boiler_status_remains_unknown(self):
        for status in (None, True, False, "2", 2.0):
            with self.subTest(status=status):
                ot = SimpleNamespace(
                    enabled=True, connection_status="Connected",
                    operational_data=SimpleNamespace(slave_status=status),
                )
                self.assertEqual(
                    self.module.heating_channel_output_state(
                        self._channel("On", "On"), ot
                    ),
                    "Unknown",
                )

    def test_known_opentherm_without_live_data_never_uses_relay(self):
        for ot in (
            None,
            SimpleNamespace(enabled=True, connection_status="Disconnected"),
            SimpleNamespace(enabled=False, connection_status="Connected"),
            SimpleNamespace(
                is_configured=True, enabled=False, connection_status="Disconnected"
            ),
        ):
            with self.subTest(opentherm=ot):
                channel = self._channel("On", "On")
                context = {"opentherm": ot, "opentherm_detected": True}
                self.assertFalse(
                    self.module.heating_channel_is_available(channel, **context)
                )
                self.assertEqual(
                    self.module.heating_channel_output_state(channel, **context),
                    "Unknown",
                )

    def test_explicit_opentherm_startup_outage_without_remembered_connection(self):
        channel = self._channel("On", "On")
        ot = SimpleNamespace(
            is_configured=True, enabled=False, connection_status="Disconnected"
        )
        self.assertFalse(self.module.heating_channel_is_available(channel, ot))
        self.assertEqual(
            self.module.heating_channel_output_state(channel, ot), "Unknown"
        )

    def test_persisted_detection_is_used_even_without_boiler_object(self):
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(system=SimpleNamespace(opentherm=None)),
            config_entry=SimpleNamespace(data={"opentherm_ever_connected": True}),
        )
        context = self.module.heating_channel_context(data)
        self.assertEqual(
            self.module.heating_channel_output_state(
                self._channel("On", "On"), **context
            ),
            "Unknown",
        )

    def test_missing_circuits_are_unknown(self):
        self.assertEqual(self.module.heating_channel_output_state(None), "Unknown")
        self.assertEqual(self.module.hot_water_output_state(None), "Unknown")

    def test_explicit_relay_overrides_connected_and_remembered_opentherm(self):
        ot = SimpleNamespace(
            is_relay_controlled=True, enabled=False,
            connection_status="Connected", is_configured=False,
        )
        for relay, expected in (("On", True), ("Off", False)):
            with self.subTest(relay=relay):
                channel = self._channel(relay, "Off")
                context = {"opentherm": ot, "opentherm_detected": True}
                self.assertTrue(self.module.heating_channel_is_available(channel, **context))
                state = self.module.heating_channel_output_state(channel, **context)
                self.assertIs(self.module.output_state_is_on(state), expected)


if __name__ == "__main__":
    unittest.main()
