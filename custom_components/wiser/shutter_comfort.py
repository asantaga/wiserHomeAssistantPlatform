"""Enable hub shutter-comfort entities only when their API data is supported."""

from .optional_entities import sync_optional_entities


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

    sync_optional_entities(
        hass,
        config_entry,
        comfort_entities,
        domain,
        lambda entity: shutter_comfort_supported(data, entity._attr_translation_key),
    )
