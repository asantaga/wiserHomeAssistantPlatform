"""Shared lightweight module loader for Wiser switch tests."""

from __future__ import annotations

import __future__
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

from attribute_test_helpers import load_attribute_helpers

SOURCE_PATH = Path(__file__).parents[1] / "custom_components/wiser/switch.py"


def _module(name: str, **attributes: object) -> ModuleType:
    """Create and register a lightweight module stub."""
    module = ModuleType(name)
    module.__dict__.update(attributes)
    sys.modules[name] = module
    return module


def _load_switch_module() -> ModuleType:
    """Load the switch module with only the imports needed by this test."""
    _module("voluptuous", Schema=lambda *a, **k: None, Required=lambda *a, **k: None, Coerce=lambda *a, **k: None)

    _module("homeassistant")
    _module("homeassistant.components")

    class SwitchEntity:
        pass

    _module(
        "homeassistant.components.switch",
        SwitchDeviceClass=SimpleNamespace(OUTLET="outlet"),
        SwitchEntity=SwitchEntity,
    )
    _module("homeassistant.const", ATTR_ENTITY_ID="entity_id")
    _module("homeassistant.helpers")
    _module("homeassistant.helpers.config_validation", entity_id=lambda x: x)
    _module(
        "homeassistant.helpers.entity_registry",
        async_get=lambda _hass: SimpleNamespace(async_get_entity_id=lambda *_args: None),
    )
    _module("homeassistant.core", HomeAssistant=object, callback=lambda func: func)

    class CoordinatorEntity:
        def __init__(self, *args: object) -> None:
            pass

        async def async_will_remove_from_hass(self) -> None:
            self.removed = True

    _module(
        "homeassistant.helpers.update_coordinator", CoordinatorEntity=CoordinatorEntity
    )

    package = _module("wiser")
    package.__path__ = [str(SOURCE_PATH.parent)]
    _module(
        "wiser.const",
        DATA="data",
        DOMAIN="wiser",
        CONF_OPTIONAL_ENTITY_SUPPORT="optional_entity_support",
        CONF_KNOWN_CAPABILITIES="known_capabilities",
        ENTITY_PREFIX="Wiser",
        HOT_WATER="hot_water",
        MANUFACTURER="Drayton",
        MANUFACTURER_SCHNEIDER="Schneider Electric",
    )

    def hub_error_handler(func):
        return func

    _module(
        "wiser.helpers",
        **load_attribute_helpers(),
        active_wiser_rooms=lambda data: [
            room
            for room in data.wiserhub.rooms.all
            if str(getattr(room, "_data", {}).get("Invalid", "")).casefold()
            != "nothingassigned"
        ],
        get_device_name=lambda _data, device_id, device_type="device": (
            "Hot Water" if device_type == "Hot Water" else "Wiser HeatHub"
        ),
        get_hub_device_info=lambda _data: {"identifiers": {("wiser", "hub")}},
        get_hub_via_device_info=lambda _data: {},
        get_identifier=lambda *_args: "identifier",
        get_legacy_device_name=lambda *_args, **_kwargs: "Wiser HeatHub",
        get_legacy_unique_id=lambda *_args: "legacy-unique-id",
        get_light_translation_context=lambda _data, _light, key: (key, {}),
        get_physical_entity_unique_id=lambda *_args: "physical-entity-id",
        get_room_entity_unique_id=lambda *_args: "room-entity-id",
        get_unique_id=lambda *_args: "unique-id",
        get_uuid_unique_id=lambda *_args: "uuid-unique-id",
        hub_error_handler=hub_error_handler,
    )

    class WiserEntityMixin:
        pass

    _module("wiser.entity", WiserEntityMixin=WiserEntityMixin,
            add_wiser_entities=lambda _data, _domain, add, entities, *args: add(entities, *args))

    class WiserScheduleEntity:
        pass

    _module("custom_components")
    _module("custom_components.wiser")
    _module("custom_components.wiser.schedules", WiserScheduleEntity=WiserScheduleEntity)

    spec = importlib.util.spec_from_file_location("wiser.switch", SOURCE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    # The integration targets Home Assistant's newer Python runtime. Compile
    # annotations lazily so this lightweight regression test also runs with the
    # older system Python available in the local development environment.
    source = SOURCE_PATH.read_text(encoding="utf-8")
    code = compile(
        source,
        SOURCE_PATH,
        "exec",
        flags=__future__.annotations.compiler_flag,
    )
    exec(code, module.__dict__)
    return module


