"""Regression tests for the light unique_id migration (#681/#683).

Verifies build_light_unique_id_migration() rebuilds the pre-fix unique_ids and
maps them to the new per-channel light_id scheme, without any Home Assistant
runtime dependency.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest


SOURCE_PATH = Path(__file__).parents[1] / "custom_components/wiser/helpers.py"

ENTITY_PREFIX = "Wiser"
SYSTEM_NAME = "WiserHeatTEST"


def _module(name: str, **attributes: object) -> ModuleType:
    """Create and register a lightweight module stub."""
    module = ModuleType(name)
    module.__dict__.update(attributes)
    sys.modules[name] = module
    return module


def _load_helpers_module() -> ModuleType:
    """Load helpers.py with only the imports it needs stubbed out."""
    _module(
        "aioWiserHeatAPI",
    )
    _module(
        "aioWiserHeatAPI.wiserhub",
        WiserHubConnectionError=type("WiserHubConnectionError", (Exception,), {}),
        WiserHubAuthenticationError=type(
            "WiserHubAuthenticationError", (Exception,), {}
        ),
        WiserHubRESTError=type("WiserHubRESTError", (Exception,), {}),
    )
    _module("homeassistant")
    _module("homeassistant.const", MAJOR_VERSION=2026, MINOR_VERSION=10)
    _module("homeassistant.core", HomeAssistant=object)

    package = _module("wiser")
    package.__path__ = []
    _module(
        "wiser.const",
        CONF_ADDITIONAL_SENSORS="additional_sensors",
        CONF_AUTOMATIONS_EXTERNAL_ROOM_CONTROL="automations_external_room_control",
        CONF_EXTERNAL_ROOM_CONTROL_ASSIGNMENTS="external_room_control_assignments",
        CONF_SCHEDULE_SETPOINT_ROOMS="schedule_setpoint_rooms",
        DATA="data",
        DOMAIN="wiser",
        ENTITY_PREFIX=ENTITY_PREFIX,
        MANUFACTURER="Drayton",
    )

    spec = importlib.util.spec_from_file_location("wiser.helpers", SOURCE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _light(*, device_id: int, light_id: int, product_type: str, name: str):
    return SimpleNamespace(
        id=device_id, light_id=light_id, product_type=product_type, name=name
    )


def _hub_data():
    """A hub with two single-gang lights and one two-gang dimmer (shared id)."""
    lights = [
        _light(device_id=101, light_id=1, product_type="DimmableLight", name="Diele"),
        _light(device_id=102, light_id=2, product_type="OnOffLight", name="Flur"),
        # Two-gang dimmer: both channels share physical device id 200.
        _light(
            device_id=200,
            light_id=3,
            product_type="DimmableLight",
            name="DualRelay Lightsource1",
        ),
        _light(
            device_id=200,
            light_id=4,
            product_type="DimmableLight",
            name="DualRelay Lightsource2",
        ),
    ]
    # get_device_name resolves the physical device during migration, while the
    # light naming helper also uses it to remove the shared device portion from
    # a multi-gang channel name.
    devices_by_id = {
        101: SimpleNamespace(id=101, product_type="DimmableLight", name="Diele"),
        102: SimpleNamespace(id=102, product_type="OnOffLight", name="Flur"),
        200: SimpleNamespace(
            id=200, product_type="DimmableLight", name="DualRelay"
        ),
    }
    rooms_by_device = {
        101: SimpleNamespace(name="Diele"),
        102: None,  # exercise the no-room name path
    }

    def get_by_id(device_id: int):
        return devices_by_id[device_id]

    def get_by_device_id(device_id: int):
        return rooms_by_device[device_id]

    return SimpleNamespace(
        wiserhub=SimpleNamespace(
            system=SimpleNamespace(name=SYSTEM_NAME),
            rooms=SimpleNamespace(get_by_device_id=get_by_device_id),
            devices=SimpleNamespace(
                get_by_id=get_by_id,
                lights=SimpleNamespace(all=lights),
            ),
        )
    )


class LightUniqueIdMigrationTest(unittest.TestCase):
    """Tests for build_light_unique_id_migration()."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.helpers = _load_helpers_module()

    def _mapping(self):
        return self.helpers.build_light_unique_id_migration(_hub_data())

    def _unique_id(self, device_type, entity_type, device_id):
        return self.helpers.get_unique_id(_hub_data(), device_type, entity_type, device_id)

    def test_light_entity_maps_name_to_light_id(self) -> None:
        mapping = self._mapping()
        old = self._unique_id(
            "device", "light", "Wiser DimmableLight Diele Diele Light"
        )
        self.assertEqual(mapping[old], self._unique_id("device", "light", 1))

    def test_selects_map_device_id_to_light_id(self) -> None:
        mapping = self._mapping()
        for kind in ("mode-select", "led-indicator", "power_on_behaviour_select"):
            old = self._unique_id("DimmableLight", kind, 101)
            self.assertEqual(mapping[old], self._unique_id("DimmableLight", kind, 1))

    def test_away_switch_maps_name_and_id(self) -> None:
        mapping = self._mapping()
        old = self._unique_id(
            "DimmableLight",
            "Wiser DimmableLight Diele Diele Away Mode Turns Off",
            101,
        )
        new = self._unique_id("switch", "light_away_mode_turns_off", 1)
        self.assertEqual(mapping[old], new)

    def test_light_and_smart_plug_away_switch_ids_cannot_collide(self) -> None:
        light_id = self._unique_id(
            "switch", "light_away_mode_turns_off", 2
        )
        smart_plug_id = self._unique_id(
            "switch", "away_mode_turns_off", 2
        )

        self.assertNotEqual(light_id, smart_plug_id)

    def test_capability_binary_sensors_map_name(self) -> None:
        mapping = self._mapping()
        data = _hub_data()
        light = data.wiserhub.devices.lights.all[0]
        old = self._unique_id(
            "binary_sensor",
            "Is Dimmable",
            "Wiser DimmableLight Diele Diele Is Dimmable",
        )
        new = self._unique_id("binary_sensor", "Is Dimmable", 1)
        self.assertEqual(mapping[old], new)
        self.assertEqual(
            self.helpers.get_light_binary_sensor_unique_id(
                data, light, "Is Dimmable"
            ),
            new,
        )

    def test_no_room_light_uses_type_and_name(self) -> None:
        mapping = self._mapping()
        old = self._unique_id("device", "light", "Wiser OnOffLight Flur Light")
        self.assertEqual(mapping[old], self._unique_id("device", "light", 2))

    def test_single_light_entity_name_omits_physical_device_name(self) -> None:
        data = _hub_data()
        light = data.wiserhub.devices.lights.all[0]

        self.assertEqual(
            self.helpers.get_light_entity_name(
                data, light, "Away Mode Turns Off"
            ),
            "Away Mode Turns Off",
        )

    def test_multi_gang_entity_name_keeps_only_channel_name(self) -> None:
        data = _hub_data()
        light = data.wiserhub.devices.lights.all[2]

        self.assertEqual(
            self.helpers.get_light_entity_name(
                data, light, "Away Mode Turns Off"
            ),
            "Lightsource1 Away Mode Turns Off",
        )

    def test_translated_single_channel_name_has_no_redundant_prefix(self) -> None:
        data = _hub_data()
        light = data.wiserhub.devices.lights.all[0]
        self.assertEqual(
            self.helpers.get_light_translation_context(data, light, "power_on_behavior"),
            ("power_on_behavior", {}),
        )

    def test_translated_multi_gang_names_retain_distinct_channel_labels(self) -> None:
        data = _hub_data()
        channels = data.wiserhub.devices.lights.all[2:]
        contexts = [self.helpers.get_light_translation_context(
            data, light, "power_on_behavior"
        ) for light in channels]
        self.assertEqual(contexts, [
            ("power_on_behavior_channel", {"channel": "Lightsource1"}),
            ("power_on_behavior_channel", {"channel": "Lightsource2"}),
        ])

    def test_translated_names_preserve_legacy_naming(self) -> None:
        data = _hub_data()
        data.legacy_naming = True
        light = data.wiserhub.devices.lights.all[0]
        self.assertEqual(
            self.helpers.get_light_translation_context(data, light, "power_on_behavior"),
            ("power_on_behavior_channel", {"channel": "Wiser Diele"}),
        )

    def test_prefixed_device_name_is_removed_from_channel_name(self) -> None:
        light = _light(
            device_id=300,
            light_id=5,
            product_type="DimmableLight",
            name="Dobbeltrelæ Bordlampe",
        )
        physical_device = SimpleNamespace(
            id=300,
            product_type="DimmableLight",
            name="Wiser Dobbeltrelæ",
        )
        data = SimpleNamespace(
            legacy_naming=False,
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(
                    get_by_id=lambda _device_id: physical_device
                )
            ),
        )

        self.assertEqual(
            self.helpers.get_light_entity_name(data, light, "Is Dimmable"),
            "Bordlampe Is Dimmable",
        )

    def test_single_dimmer_omits_its_only_light_source_name(self) -> None:
        light = _light(
            device_id=400,
            light_id=6,
            product_type="DimmableLight",
            name="Dimmer Loftlampe",
        )
        light._data = {"Name": "Dimmer"}
        light.node_id = 50
        data = SimpleNamespace(
            legacy_naming=False,
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(
                    all=[light],
                    lights=SimpleNamespace(all=[light]),
                    get_by_id=lambda _device_id: light,
                )
            ),
        )

        self.assertEqual(
            self.helpers.get_light_entity_name(data, light, "Is Dimmable"),
            "Is Dimmable",
        )

    def test_dual_relay_uses_embedded_name_for_synthetic_channel_ids(
        self,
    ) -> None:
        light = _light(
            device_id=300001,
            light_id=5,
            product_type="DimmableLight",
            name="Dobbeltrelæ Bordlampe",
        )
        light._data = {"Name": "Dobbeltrelæ"}
        light.node_id = 42
        other_light = SimpleNamespace(
            id=300002,
            product_type="DimmableLight",
            name="Dobbeltrelæ Loftlampe",
            node_id=42,
        )
        button_panel = SimpleNamespace(
            id=300,
            product_type="DimmableLight",
            name="Dobbeltrelæ",
            node_id=21,
            number_of_gangs=2,
            events=[],
        )
        data = SimpleNamespace(
            legacy_naming=False,
            wiserhub=SimpleNamespace(
                devices=SimpleNamespace(
                    all=[other_light, button_panel],
                    lights=SimpleNamespace(all=[light, other_light]),
                    get_by_id=lambda _device_id: other_light,
                )
            ),
        )

        self.assertEqual(
            self.helpers.get_light_entity_name(data, light, "Is Dimmable"),
            "Bordlampe Is Dimmable",
        )

    def test_legacy_naming_retains_full_light_name(self) -> None:
        data = _hub_data()
        data.legacy_naming = True
        light = data.wiserhub.devices.lights.all[0]

        self.assertEqual(
            self.helpers.get_light_entity_name(
                data, light, "Away Mode Turns Off"
            ),
            "Wiser Diele Away Mode Turns Off",
        )

    def test_multi_gang_channels_are_skipped(self) -> None:
        mapping = self._mapping()
        # No mapping may reference the shared physical device id 200 ...
        for kind in ("mode-select", "led-indicator", "power_on_behaviour_select"):
            shared_id = self._unique_id("DimmableLight", kind, 200)
            self.assertNotIn(shared_id, mapping)
            self.assertNotIn(shared_id, mapping.values())
        # ... nor target the multi-gang channels' light_ids (3, 4).
        self.assertNotIn(self._unique_id("device", "light", 3), mapping.values())
        self.assertNotIn(self._unique_id("device", "light", 4), mapping.values())

    def test_no_noop_entries_and_exact_count(self) -> None:
        mapping = self._mapping()
        # Every entry is a real rename.
        self.assertTrue(all(old != new for old, new in mapping.items()))
        # 2 lights x (1 light + 3 selects + 2 away aliases + 4 binary) = 20.
        self.assertEqual(len(mapping), 20)


if __name__ == "__main__":
    unittest.main()
