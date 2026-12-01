"""Preserve optional entities while their hub capabilities are unsupported."""

from .const import DOMAIN


def sync_optional_entities(hass, config_entry, entities, domain, is_supported) -> None:
    """Set defaults and reverse only integration-owned registry disablement."""
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    for entity in entities:
        supported = is_supported(entity)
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
