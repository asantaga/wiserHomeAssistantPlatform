"""Keep Wiser source metadata aligned with the supported protocol origins."""

import ast
import json
from pathlib import Path
import unittest

from attribute_test_helpers import load_attribute_helpers


ROOT = Path(__file__).parents[1]
COMPONENT = ROOT / "custom_components/wiser"


class ControlOriginTranslationsTest(unittest.TestCase):
    def test_all_supported_origins_have_labels_in_every_catalogue(self):
        tree = ast.parse((COMPONENT / "climate.py").read_text())
        mapping = next(
            node.value
            for node in tree.body
            if isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id == "WISER_PRESET_TO_HASS"
                for target in node.targets
            )
        )
        origins = [ast.literal_eval(key) for key in mapping.keys]
        normalize = load_attribute_helpers()["normalize_wiser_attributes"]
        catalogues = [COMPONENT / "strings.json", *sorted(
            (COMPONENT / "translations").glob("*.json")
        )]
        for path in catalogues:
            climate = json.loads(path.read_text())["entity"]["climate"]
            for entity, attribute in (
                ("heating", "target_temperature_origin"),
                ("hot_water", "current_control_source"),
            ):
                states = climate[entity]["state_attributes"][attribute]["state"]
                for origin in origins:
                    with self.subTest(language=path.stem, entity=entity, origin=origin):
                        key = normalize({attribute: origin})[attribute]
                        self.assertTrue(states.get(key))
                        self.assertNotEqual(states[key], key)
                # Older hub aliases still need display metadata.
                self.assertIn("from_manual", states)
                self.assertIn("from_override", states)

    def test_origin_values_remain_protocol_identifiers(self):
        normalize = load_attribute_helpers()["normalize_wiser_attributes"]
        for attribute in ("target_temperature_origin", "current_control_source"):
            self.assertEqual(
                normalize({attribute: "FromEcoIQ"}),
                {attribute: "from_eco_iq"},
            )


if __name__ == "__main__":
    unittest.main()
