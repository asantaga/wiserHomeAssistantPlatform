"""Exercise real climate preset methods without a running HA installation."""

import ast
import json
import logging
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

C = Path(__file__).parents[1] / 'custom_components/wiser'
NATIVE = json.loads((Path(__file__).parent / 'fixtures/native_attribute_keys.json').read_text())
ACTIONS = {
    'advance_schedule': 'Advance Schedule', 'cancel_overrides': 'Cancel Overrides',
    'boost_30m': 'Boost 30m', 'boost_1h': 'Boost 1h', 'boost_2h': 'Boost 2h', 'boost_3h': 'Boost 3h',
}
CUSTOM = {'away_boost', 'away_override', 'override', 'passive'}
# Display-only labels used by the native summary, never reported as preset values.
PASSIVE_DISPLAY_LABELS = {'modulating', 'temperature_limiter'}


def load_presets(class_name):
    """Compile production mappings and methods with only protocol/HA constants stubbed."""
    tree = ast.parse((C / 'climate.py').read_text())
    namespace = {f'PRESET_{name.upper()}': name for name in ['none', 'eco', 'away', 'boost', 'comfort']}
    namespace.update({
        'WiserPresetOptionsEnum': SimpleNamespace(**{key: SimpleNamespace(value=value) for key, value in ACTIONS.items() if key in ['advance_schedule', 'cancel_overrides']},
            boost30=SimpleNamespace(value='Boost 30m'), boost60=SimpleNamespace(value='Boost 1h'), boost120=SimpleNamespace(value='Boost 2h'), boost180=SimpleNamespace(value='Boost 3h')),
        'WISER_BOOST_DURATION': dict(zip(['Boost 30m', 'Boost 1h', 'Boost 2h', 'Boost 3h'], [30, 60, 120, 180])),
        'TEXT_BOOST': 'Boost', '_LOGGER': logging.getLogger(__name__),
    })
    mappings = [node for node in tree.body if isinstance(node, ast.Assign) and any(
        isinstance(target, ast.Name) and (target.id.startswith('PRESET_') or target.id.startswith('WISER_PRESET_')) for target in node.targets)]
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    methods = [node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in {'preset_mode', 'preset_modes', 'async_set_preset_mode'}]
    for method in methods:
        method.decorator_list = []
    exec(compile(ast.Module(body=mappings + methods, type_ignores=[]), 'climate.py', 'exec'), namespace)
    return namespace


class ClimatePresetStatesTest(unittest.TestCase):
    def test_room_states_are_finite_and_preserve_native_preset_semantics(self):
        functions = load_presets('WiserRoom')
        room = SimpleNamespace(is_passive_mode=False, preset_mode='', target_temperature_origin='FromSchedule')
        entity = SimpleNamespace(_room=room)
        cases = {'FromAwayMode':'away', 'FromManualMode':'none', 'FromBoost':'boost',
                 'FromManualOverrideDuringAway':'away_override', 'FromBoostDuringAway':'away_boost',
                 'FromManualOverride':'override', 'FromEcoIQ':'eco', 'FromSchedule':'none',
                 'FromComfortMode':'comfort', 'FromNoControl':'none', 'FutureOrigin':'none'}
        for origin, expected in cases.items():
            room.target_temperature_origin = origin
            self.assertEqual(functions['preset_mode'](entity), expected)
        room.preset_mode = 'Boost'
        for remaining in [0, 59, 60, 2520, None]:
            room.boost_time_remaining = remaining
            self.assertEqual(functions['preset_mode'](entity), 'boost')
        room.is_passive_mode = True
        self.assertEqual(functions['preset_mode'](entity), 'passive')

    def test_hot_water_uses_the_same_native_status_and_action_keys(self):
        functions = load_presets('WiserHotWater')
        hotwater = SimpleNamespace(is_boosted=True, boost_time_remaining=2520, current_control_source='FromBoost', available_presets=list(ACTIONS.values()))
        entity = SimpleNamespace(hotwater=hotwater)
        self.assertEqual(functions['preset_mode'](entity), 'boost')
        hotwater.is_boosted = False
        hotwater.current_control_source = 'FromAwayMode'
        self.assertEqual(functions['preset_mode'](entity), 'away')
        self.assertEqual(functions['preset_modes'](entity), list(ACTIONS))

    def test_only_wiser_specific_states_are_maintained_in_all_catalogues(self):
        native = set(NATIVE['domains']['climate']['preset_mode']['states'])
        for path in [C / 'strings.json', *sorted((C / 'translations').glob('*.json'))]:
            catalogue = json.loads(path.read_text())
            for key in ['heating', 'hot_water']:
                attributes = catalogue['entity']['climate'][key]['state_attributes']
                labels = attributes['preset_mode']['state']
                expected = CUSTOM | PASSIVE_DISPLAY_LABELS if key == "heating" else CUSTOM - {"passive"}
                self.assertEqual(set(labels), set(ACTIONS) | expected, path.name)
                self.assertFalse(set(labels) & native)
                self.assertTrue(all(labels[state].strip() for state in expected))
                self.assertEqual(set(attributes['preset_modes']['state']), set(ACTIONS))

    def test_compact_passive_labels_preserve_full_strategy_names(self):
        for filename in ['strings.json', 'translations/en.json', 'translations/en-GB.json']:
            attributes = json.loads((C / filename).read_text())['entity']['climate']['heating']['state_attributes']
            labels = attributes['preset_mode']['state']
            self.assertEqual(labels['passive'], 'Passive mode')
            self.assertEqual(labels['temperature_limiter'], 'Limiter')
            self.assertEqual(labels['modulating'], 'Modulation')
            self.assertEqual(attributes['passive_control_type']['state']['temperature_limiter'], 'Temperature limiter')
            self.assertEqual(attributes['passive_control_type']['state']['modulating'], 'Modulating')


class HotWaterPresetActionsTest(unittest.IsolatedAsyncioTestCase):
    async def test_new_and_legacy_action_inputs_reach_the_same_protocol_actions(self):
        functions = load_presets('WiserHotWater')
        for stable, legacy in ACTIONS.items():
            for value in [stable, legacy]:
                with self.subTest(value=value):
                    hotwater = SimpleNamespace(name='Water', available_presets=list(ACTIONS.values()), cancel_boost=AsyncMock(), schedule_advance=AsyncMock(), boost=AsyncMock())
                    entity = SimpleNamespace(hotwater=hotwater, _hotwater=hotwater, preset_modes=list(ACTIONS), native_current_temperature=40, native_target_temperature_high=55, async_force_update=AsyncMock())
                    await functions['async_set_preset_mode'](entity, value)
                    if stable == 'cancel_overrides': hotwater.cancel_boost.assert_awaited_once_with()
                    elif stable == 'advance_schedule': hotwater.schedule_advance.assert_awaited_once_with()
                    else: hotwater.boost.assert_awaited_once_with(functions['WISER_BOOST_DURATION'][legacy], 'On')
                    entity.async_force_update.assert_awaited_once_with()
