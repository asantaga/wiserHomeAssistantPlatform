"""Enable hub shutter-comfort entities only when their API data is supported."""

from .const import DOMAIN


SHUTTER_COMFORT_KEYS = frozenset(
    {
        "summer_comfort_enabled",
        "seasonal_comfort_enabled",
        "indoor_discomfort_temperature",
        "outdoor_discomfort_temperature",
        "summer_discomfort_prevention",
        "summer_comfort_available",
    }
)


def shutter_comfort_supported(data, key: str) -> bool:
    """Require installed shutters and a reported property; off still means supported."""
    system = data.wiserhub.system
    generation = getattr(data, "hub_version", None)
    if generation is None:
        generation = getattr(system, "hardware_generation", 1)
    shutters = getattr(getattr(data.wiserhub, "devices", None), "shutters", None)
    return bool(
        generation >= 2
        and getattr(shutters, "all", ())
        and getattr(system, key, None) is not None
    )


def sync_shutter_comfort_entities(hass, config_entry, data, entities, domain) -> None:
    """Disable unused entities without losing registry IDs or user settings."""
    comfort_entities = [
        entity
        for entity in entities
        if getattr(entity, "_attr_translation_key", None) in SHUTTER_COMFORT_KEYS
    ]
    if not comfort_entities:
        return

    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    for entity in comfort_entities:
        supported = shutter_comfort_supported(data, entity._attr_translation_key)
        entity._attr_entity_registry_enabled_default = supported
        entity_id = registry.async_get_entity_id(domain, DOMAIN, entity.unique_id)
        entry = registry.async_get(entity_id) if entity_id else None
        if entry is None or entry.config_entry_id != config_entry.entry_id:
            continue
        if not supported and entry.disabled_by is None:
            registry.async_update_entity(
                entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
            )
        elif supported and entry.disabled_by == er.RegistryEntryDisabler.INTEGRATION:
            registry.async_update_entity(entity_id, disabled_by=None)
