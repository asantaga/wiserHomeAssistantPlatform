"""Regression tests for EV charger switches without Home Assistant runtime deps."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from switch_test_helpers import _load_switch_module


class _FakeEVSE:
    def __init__(self, *, is_on: bool) -> None:
        self.is_on = is_on
        self.control_state = "selfManagement" if is_on else "consumptionForceOff"
        self.model = "EVSCKT/OUTLET/1"
        self.firmware_version = "2.10.0"
        self.commands = []

    async def turn_on(self) -> None:
        self.commands.append("turn_on")

    async def turn_off(self) -> None:
        self.commands.append("turn_off")


class WiserEVSESwitchTest(unittest.TestCase):
    """Tests for EV charger switch commands and registry identity."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.switch_module = _load_switch_module()

    def _switch(self, *, is_on: bool):
        device = _FakeEVSE(is_on=is_on)
        evse = SimpleNamespace(get_by_id=lambda _id: device)
        data = SimpleNamespace(
            wiserhub=SimpleNamespace(
                system=SimpleNamespace(name="WiserHeat045XXX"),
                devices=SimpleNamespace(evse=evse),
            )
        )
        switch = self.switch_module.WiserEVSESwitch(data, 12)
        switch.async_force_update = self._noop_async
        return switch, device

    async def _noop_async(self, *_args, **_kwargs) -> None:
        return None

    def test_exposes_generated_plan_attributes(self) -> None:
        switch, device = self._switch(is_on=True)
        device.equipment = SimpleNamespace(overview_schedule_id=4)
        overview = {"id": 4, "Rolling24hView": {"currentState": "selfManagement"}}
        switch._data.wiserhub.raw_hub_data = {"Schedule": {"Smart": [{"Overview": [overview]}]}}
        attrs = switch.extra_state_attributes
        self.assertEqual(attrs["overview_schedule_id"], 4)
        self.assertEqual(attrs["overview_schedule"], overview)
        attrs["overview_schedule"]["Rolling24hView"]["currentState"] = "changed"
        self.assertEqual(overview["Rolling24hView"]["currentState"], "selfManagement")

    def test_turn_on_returns_control_to_wiser(self) -> None:
        switch, device = self._switch(is_on=False)

        asyncio.run(switch.async_turn_on())

        self.assertEqual(device.commands, ["turn_on"])

    def test_turn_off_force_disables_charging(self) -> None:
        switch, device = self._switch(is_on=True)

        asyncio.run(switch.async_turn_off())

        self.assertEqual(device.commands, ["turn_off"])

    def test_uses_physical_device_identity(self) -> None:
        switch, _device = self._switch(is_on=True)

        self.assertEqual(switch.unique_id, "physical-entity-id")
        self.assertEqual(switch.device_info["model"], "EVSCKT/OUTLET/1")

    def test_setup_only_exposes_supported_equipment_commands(self) -> None:
        """Cloud chargers without advertised control states have no switch."""
        module = self.switch_module
        for states, expected_count in (
            ([], 0),
            (["selfManagement"], 0),
            (["selfManagement", "consumptionForceOff"], 1),
        ):
            with self.subTest(states=states):
                charger = SimpleNamespace(
                    id=-21, available_control_states=states,
                    has_physical_device=False, identify=False,
                )
                devices = SimpleNamespace(
                    all=[charger],
                    lights=SimpleNamespace(all=[]),
                    smartplugs=SimpleNamespace(all=[]),
                    shutters=SimpleNamespace(all=[]),
                    power_tags_c=SimpleNamespace(all=[]),
                    evse=SimpleNamespace(all=[charger]),
                )
                data = SimpleNamespace(
                    wiserhub=SimpleNamespace(devices=devices, hotwater=None),
                    passive_mode_enabled=False, enable_hw_climate=False,
                )
                hass = SimpleNamespace(data={"wiser": {"entry": {"data": data}}})
                added = Mock()
                with patch.object(module, "WISER_SWITCHES", [{
                    "type": "device", "key": "identify", "name": "Identify",
                    "icon": "mdi:help",
                }]), patch.object(
                    module, "_remove_disabled_passive_mode_entities"
                ), patch.object(module, "WiserEVSESwitch") as switch, patch.object(
                    module, "WiserDeviceSwitch"
                ) as device_switch:
                    asyncio.run(module.async_setup_entry(
                        hass, SimpleNamespace(entry_id="entry"), added
                    ))
                self.assertEqual(switch.call_count, expected_count)
                device_switch.assert_not_called()
                self.assertEqual(len(added.call_args.args[0]), expected_count)


if __name__ == "__main__":
    unittest.main()
