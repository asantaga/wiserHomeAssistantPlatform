"""Preserve optional entities while their hub capabilities are unsupported."""

from .const import CONF_OPTIONAL_ENTITY_SUPPORT, DOMAIN


def sync_optional_entities(
    hass, config_entry, entities, domain, is_supported, *, remember_support=False
) -> None:
    """Set defaults and reverse only integration-owned registry disablement.

    Opt-in capabilities are remembered per entry after real data proves support.
    Registry presence alone is not evidence: unsupported entities exist there too.
    Other capabilities, such as installed shutters, still follow current support.
    """
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    entry_data = getattr(config_entry, "data", {})
    stored = entry_data.get(CONF_OPTIONAL_ENTITY_SUPPORT, []) if remember_support else []
    known = (
        {value for value in stored if isinstance(value, str)}
        if isinstance(stored, list) else set()
    )
    previous = known.copy()
    for entity in entities:
        reported = is_supported(entity)
        support_key = f"{domain}:{entity.unique_id}"
        supported = reported or support_key in known
        entity._attr_entity_registry_enabled_default = supported
        entity_id = registry.async_get_entity_id(domain, DOMAIN, entity.unique_id)
        entry = registry.async_get(entity_id) if entity_id else None
        if remember_support and reported and (
            entry is None or entry.config_entry_id == config_entry.entry_id
        ):
            known.add(support_key)
        if entry is None or entry.config_entry_id != config_entry.entry_id:
            continue
        if not supported and entry.disabled_by is None:
            registry.async_update_entity(
                entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
            )
        elif supported and entry.disabled_by == er.RegistryEntryDisabler.INTEGRATION:
            registry.async_update_entity(entity_id, disabled_by=None)
    if remember_support and known != previous:
        hass.config_entries.async_update_entry(
            config_entry,
            data={**entry_data, CONF_OPTIONAL_ENTITY_SUPPORT: sorted(known)},
        )
