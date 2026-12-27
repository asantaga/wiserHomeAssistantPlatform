"""Shared Home Assistant entity behaviour for Wiser."""

from .const import DOMAIN
from .helpers import get_hub_entity_object_id


def add_wiser_entities(data, domain, async_add_entities, entities, update_before_add=False):
    """Register entities through the normal platform with demo IDs when needed."""
    if getattr(data, "is_demo", False) is True:
        _set_demo_entity_ids(data, domain, entities)
    if update_before_add:
        async_add_entities(entities, True)
    else:
        async_add_entities(entities)


def _set_demo_entity_ids(data, domain, entities):
    """Prefix demo IDs up front and move any existing demo registry rows in place."""
    from homeassistant.helpers import area_registry as ar
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from homeassistant.helpers.entity import Entity
    from homeassistant.util import slugify

    from .demo_data import DEMO_NAME

    prefix = f"{slugify(DEMO_NAME)}_"
    entry_id = data.config_entry.entry_id
    registry = er.async_get(data.hass)
    areas = ar.async_get(data.hass)
    devices_by_identifier = {
        identifier: device
        for device in dr.async_entries_for_config_entry(dr.async_get(data.hass), entry_id)
        for identifier in device.identifiers
    }
    for entity in entities:
        existing_id = registry.async_get_entity_id(domain, DOMAIN, entity.unique_id)
        if existing_id:
            entry = registry.async_get(existing_id)
            if entry.config_entry_id != entry_id:
                continue

        info = entity.device_info or {}
        device = next(
            (devices_by_identifier[key] for key in info.get("identifiers", ())
             if key in devices_by_identifier),
            None,
        )
        area_name = info.get("suggested_area")
        if device is not None and device.area_id and (area := areas.async_get_area(device.area_id)):
            area_name = area.name
        device_name = info.get("name")
        if device_name == DEMO_NAME:
            device_name = None
        # Avoid caching Home Assistant's name before platform translations load.
        name = (
            entity.name if type(entity).name is not Entity.name
            else getattr(entity, "_attr_name", None)
        )
        if not isinstance(name, str):
            name = entity.translation_key or getattr(entity, "device_class", None)
        parts = (DEMO_NAME, area_name, device_name, name)
        object_id = slugify(" ".join(part for part in parts if part))
        # Supply the default on every setup so Home Assistant can reset the ID.
        entity.entity_id = f"{domain}.{object_id}"
        if existing_id and not existing_id.partition(".")[2].startswith(prefix):
            available_id = getattr(registry, "async_get_available_entity_id", None)
            if available_id is None:
                available_id = registry.async_generate_entity_id
            new_id = available_id(domain, object_id, current_entity_id=existing_id)
            registry.async_update_entity(existing_id, new_entity_id=new_id)


class WiserEntityMixin:
    """Apply stable object IDs to entities attached to the physical HeatHub."""

    @property
    def suggested_object_id(self):
        """Suggest a MAC-derived object ID for newly registered hub entities."""
        device_info = self.device_info
        hub_identifier = (DOMAIN, self._data.wiserhub.system.name)

        if device_info and hub_identifier in device_info.get("identifiers", set()):
            # Home Assistant builds default entity IDs from area + effective
            # device name + suggested object ID. Use the registry name here so
            # a user override is handled differently from our default hub name.
            device_entry = getattr(self, "device_entry", None)
            device_name = None
            if device_entry is not None:
                device_name = device_entry.name_by_user or device_entry.name
            return get_hub_entity_object_id(self._data, self.name, device_name)

        return super().suggested_object_id
