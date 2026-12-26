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


def track_optional_entities(
    hass, config_entry, coordinator, entities, domain, *, group, capability_key,
    detect, rediscover=(),
) -> None:
    """Bind optional entities to the hub's remembered capabilities."""
    from .capabilities import get_capability_tracker

    tracker = get_capability_tracker(hass, config_entry, coordinator)

    def sync():
        """Apply remembered support without changing current sensor availability."""
        sync_optional_entities(
            hass, config_entry, entities, domain,
            lambda entity: tracker.supports(capability_key(entity)),
        )

    legacy_aliases = {}
    for entity in entities:
        capability = capability_key(entity)
        legacy_aliases[f"{domain}:{entity.unique_id}"] = (
            None if capability in rediscover else capability
        )
    tracker.register(group, detect, sync, legacy_aliases)
