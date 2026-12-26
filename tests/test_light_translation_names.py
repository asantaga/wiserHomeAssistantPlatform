"""Exercise translated light names with real channel naming and catalogues."""

import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from test_light_optimistic_state import _load_light_module
from test_light_unique_id_migration import _load_helpers_module
from test_sensor import _load_binary_sensor_module
from test_switch_hot_water import _load_switch_module


COMPONENT_PATH = Path(__file__).parents[1] / "custom_components/wiser"


class LightTranslationNamesTest(unittest.TestCase):
    """Every light channel must keep its label and translate its entity suffix."""

    @classmethod
    def setUpClass(cls):
        cls.helpers = _load_helpers_module()
        cls.light = _load_light_module()
        cls.switch = _load_switch_module()
        cls.binary_sensor = _load_binary_sensor_module()
        for module in (cls.light, cls.switch, cls.binary_sensor):
            module.get_light_translation_context = cls.helpers.get_light_translation_context
        cls.light.get_light_entity_name = cls.helpers.get_light_entity_name

    def entities(self, channel_count):
        """Build all three entities from the same physical light metadata."""
        physical = SimpleNamespace(
            id=10, name="Dimmer", is_dimmable=True,
            is_led_indicator_supported=False, is_output_mode_supported=True,
            is_power_on_behaviour_supported=False,
        )
        lights = [
            SimpleNamespace(
                id=10, light_id=index, name=f"Dimmer Channel {index}",
                schedule=None, away_mode_action="Off", is_dimmable=True,
            )
            for index in range(1, channel_count + 1)
        ]
        data = SimpleNamespace(wiserhub=SimpleNamespace(
            system=SimpleNamespace(name="Hub"),
            devices=SimpleNamespace(
                all=[physical], get_by_id=lambda _id: physical,
                lights=SimpleNamespace(
                    all=lights, get_by_light_id=lambda index: lights[index - 1],
                ),
            ),
        ))
        for light in lights:
            yield "light", light.light_id, self.light.WiserLight(data, light.light_id)
            yield "switch", light.light_id, self.switch.WiserLightAwayActionSwitch(
                data, light.light_id, "Away Mode Turns Off"
            )
            for capability in (
                "Is Dimmable", "Is LED Indicator Supported",
                "Is Output Mode Supported", "Is Power On Behaviour Supported",
            ):
                yield "binary_sensor", light.light_id, self.binary_sensor.WiserStateIsDimmable(
                    data, light.light_id, capability
                )

    def test_names_resolve_in_every_language_without_duplicate_device_names(self):
        for channel_count in (1, 2):
            for domain, channel, entity in self.entities(channel_count):
                if domain == "light":
                    self.assertEqual(entity._attr_name, f"Channel {channel}" if channel_count > 1 else None)
                    continue
                key = entity._attr_translation_key
                placeholders = entity._attr_translation_placeholders
                self.assertEqual(
                    placeholders,
                    {"channel": f"Channel {channel}"} if channel_count > 1 else {},
                )
                for path in (COMPONENT_PATH / "translations").glob("*.json"):
                    catalogue = json.loads(path.read_text())["entity"][domain]
                    with self.subTest(language=path.stem, key=key, channel=channel):
                        name = catalogue[key]["name"].format(**placeholders)
                        self.assertNotIn("Dimmer", name)
                        if channel_count > 1:
                            self.assertIn(f"Channel {channel}", name)
                        if path.stem == "fr" and domain == "light":
                            self.assertIn("Lumière", name)

    def test_light_capability_names_are_distinct_and_match_their_actual_states(self):
        expected = {
            "Is Dimmable": ("is_dimmable", True),
            "Is LED Indicator Supported": ("is_led_indicator_supported", False),
            "Is Output Mode Supported": ("is_output_mode_supported", True),
            "Is Power On Behaviour Supported": ("is_power_on_behaviour_supported", False),
        }
        for count in (1, 2):
            names = {}
            for domain, channel, entity in self.entities(count):
                if domain != "binary_sensor":
                    continue
                key, state = expected[entity._sensor_type]
                self.assertEqual(entity._attr_translation_key, key + ("_channel" if count > 1 else ""))
                self.assertEqual(entity.is_on, state)
                for path in [COMPONENT_PATH / "strings.json", *(COMPONENT_PATH / "translations").glob("*.json")]:
                    label = json.loads(path.read_text())["entity"][domain][entity._attr_translation_key]["name"].format(**entity._attr_translation_placeholders)
                    names.setdefault((path.name, channel), set()).add(label)
            self.assertTrue(all(len(labels) == 4 for labels in names.values()))

    def test_entity_names_do_not_override_home_assistant_translation_lookup(self):
        for _, _, entity in self.entities(1):
            self.assertNotIn("name", type(entity).__dict__)
            if not isinstance(entity, self.light.WiserLight):
                self.assertNotIn("_attr_name", entity.__dict__)

