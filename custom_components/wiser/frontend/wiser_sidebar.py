"""Manage the single shared Wiser sidebar panel."""

from __future__ import annotations

import math
from pathlib import Path
from uuid import uuid4

from homeassistant.components import frontend, panel_custom

from . import async_card_resource, card_version
from .registry import get_manifest
from ..const import (
    CONF_SHOW_WISER_SIDEBAR,
    CONF_WISER_PANEL_CONFIG,
    DATA,
    DOMAIN,
    URL_BASE,
)

# Keep the UI route outside URL_BASE: a direct request to the static-file
# directory returns 403 instead of loading the Home Assistant frontend.
PANEL_PATH = "wiser-panel"
PANEL_STATE = "wiser_sidebar_panel"
PANEL_COMPONENT = "wiser-panel"
PANEL_FILENAME = "wiser-panel.js"
_PANEL_TABS_CONFIG = "_panel_tabs"
PANEL_CONFIG_EXPORT_FORMAT = "wiser-panel-config"
PANEL_CONFIG_EXPORT_VERSION = 1


def _panel_enabled(options):
    """Return the unified preference, enabled by default."""
    return options.get(CONF_SHOW_WISER_SIDEBAR, True)


def _enabled_entries(hass):
    """Yield loaded hubs enabled for the shared Wiser panel."""
    loaded = hass.data.get(DOMAIN, {})
    entries = sorted(
        hass.config_entries.async_entries(DOMAIN),
        key=lambda entry: bool(getattr(loaded.get(entry.entry_id, {}).get(DATA), "is_demo", False)),
    )
    for entry in entries:
        if (
            entry.entry_id in loaded
            and not entry.disabled_by
            and _panel_enabled(entry.options)
        ):
            yield loaded[entry.entry_id][DATA].wiserhub.system.name, entry


def _panel_title(component):
    """Derive a readable tab title from the panel custom element."""
    name = component.removeprefix("wiser-").removesuffix("-panel")
    return name.replace("-", " ").title()


def _legacy_panel_titles(module):
    """Return former default titles derived from renamed card bundles."""
    titles = set()
    for filename in module.get("legacy_filenames", []):
        name = filename.removeprefix("wiser-").removesuffix("-card.js")
        titles.add(name.replace("-", " ").title())
    return titles


def _stored_config(entry, panel_id):
    """Return settings from the shared container for any panel."""
    generic = entry.options.get(CONF_WISER_PANEL_CONFIG, {})
    if isinstance(generic, dict) and isinstance(generic.get(panel_id), dict):
        return dict(generic[panel_id])
    return {}


async def _discover_panels(hass, entries):
    """Find installed panel components from the active frontend registry."""
    panels = []
    hubs = [hub for hub, _ in entries]
    manifest = get_manifest(hass)
    definitions = {module["id"]: module for module in manifest}
    for module in manifest:
        component = module.get("panel")
        if not component:
            continue
        filename = module["filename"]
        path, module_url, _ = await async_card_resource(hass, filename)
        try:
            source = await hass.async_add_executor_job(path.read_text, "utf-8")
        except OSError:
            continue
        if component not in source:
            continue
        panel_id = module["id"]
        default_title = _panel_title(component)
        panels.append(
            {
                "id": panel_id,
                "title": default_title,
                "default_title": default_title,
                "component": component,
                "module_url": module_url,
                "config": {
                    "panel_id": panel_id,
                    "hubs": hubs,
                    "hub_ids": {
                        hub: entry.entry_id for hub, entry in entries
                    },
                    "card_configs": {
                        hub: _stored_config(entry, panel_id)
                        for hub, entry in entries
                    },
                    "card_url": module_url,
                },
            }
        )
    stored_tabs = None
    for _, entry in entries:
        generic = entry.options.get(CONF_WISER_PANEL_CONFIG, {})
        if isinstance(generic, dict) and isinstance(
            generic.get(_PANEL_TABS_CONFIG), list
        ):
            stored_tabs = generic[_PANEL_TABS_CONFIG]
            break

    if not stored_tabs:
        return panels

    preferences = {
        item["id"]: item
        for item in stored_tabs
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    for panel in panels:
        title = preferences.get(panel["id"], {}).get("title")
        if isinstance(title, str) and title.strip():
            stored_title = title.strip()
            if stored_title not in _legacy_panel_titles(definitions[panel["id"]]):
                panel["title"] = stored_title

    order = {item["id"]: index for index, item in enumerate(stored_tabs)}
    discovered_order = {panel["id"]: index for index, panel in enumerate(panels)}
    panels.sort(
        key=lambda panel: (
            order.get(panel["id"], len(order) + discovered_order[panel["id"]])
        )
    )
    return panels


async def async_update_wiser_panel(hass):
    """Register, refresh, or remove the single Wiser sidebar panel."""
    entries = list(_enabled_entries(hass))
    if not entries:
        if PANEL_STATE in hass.data:
            frontend.async_remove_panel(hass, PANEL_PATH)
            hass.data.pop(PANEL_STATE)
        return

    panels = await _discover_panels(hass, entries)
    panel_path = Path(__file__).parent / PANEL_FILENAME
    # The built-in shell is unversioned so card_version hashes its contents.
    panel_version = await hass.async_add_executor_job(card_version, panel_path)
    panel_url = f"{URL_BASE}/{PANEL_FILENAME}?v={panel_version}"
    # Include the shell URL so an integration reload refreshes a changed shell bundle.
    state = {
        "panels": panels,
        "module_url": panel_url,
        "export_format": PANEL_CONFIG_EXPORT_FORMAT,
        "export_version": PANEL_CONFIG_EXPORT_VERSION,
    }
    if state == hass.data.get(PANEL_STATE):
        return

    # Home Assistant includes this config in its panel list. Fetch the shared
    # settings through the authenticated Wiser WebSocket command instead.
    registration = {"config_id": uuid4().hex}
    config = {
        **registration,
        "_panel_custom": {
            "name": PANEL_COMPONENT,
            "module_url": panel_url,
            "embed_iframe": False,
            "trust_external": False,
        },
    }
    if PANEL_STATE in hass.data:
        frontend.async_register_built_in_panel(
            hass,
            component_name="custom",
            frontend_url_path=PANEL_PATH,
            sidebar_title="Wiser",
            sidebar_icon="wiser:wiser",
            config=config,
            update=True,
        )
    else:
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL_PATH,
            webcomponent_name=PANEL_COMPONENT,
            sidebar_title="Wiser",
            sidebar_icon="wiser:wiser",
            module_url=panel_url,
            config=registration,
        )
    hass.data[PANEL_STATE] = state


def _is_json_value(value, depth=0):
    """Accept finite JSON data, including future card options."""
    if depth > 64:
        return False
    if type(value) in (str, bool, int, type(None)):
        return True
    if type(value) is float:
        return math.isfinite(value)
    if type(value) is list:
        return all(_is_json_value(item, depth + 1) for item in value)
    if type(value) is dict:
        return all(
            type(key) is str and _is_json_value(item, depth + 1)
            for key, item in value.items()
        )
    return False


def _known_panel_ids(hass):
    """Return the registry-defined panels that can store settings."""
    return {card["id"] for card in get_manifest(hass) if card.get("panel")}


def _clean_panel_settings(config):
    """Validate and remove runtime-only values from panel settings."""
    if type(config) is not dict or not _is_json_value(config):
        raise ValueError("Invalid panel setting")
    return {
        key: value
        for key, value in config.items()
        if key not in {"type", "hub", "hubs", "_panel_hide_title"}
    }


def _validated_panel_tabs(hass, tabs):
    """Validate and normalise shared panel tab preferences."""
    if type(tabs) is not list:
        raise ValueError("Invalid Wiser panel tabs")

    known_ids = _known_panel_ids(hass)
    saved_tabs = []
    seen = set()
    for tab in tabs:
        if type(tab) is not dict:
            raise ValueError("Invalid Wiser panel tab")
        panel_id = tab.get("id")
        title = tab.get("title")
        if (
            type(panel_id) is not str
            or panel_id not in known_ids
            or panel_id in seen
            or type(title) is not str
            or not title.strip()
            or len(title.strip()) > 64
        ):
            raise ValueError("Invalid Wiser panel tab")
        seen.add(panel_id)
        saved_tabs.append({"id": panel_id, "title": title.strip()})
    return saved_tabs


def save_panel_config(hass, panel_id, configs):
    """Save settings for any registry-defined panel using the shared option."""
    if panel_id not in _known_panel_ids(hass):
        raise ValueError("Unknown Wiser panel")
    if type(configs) is not dict:
        raise ValueError("Invalid panel setting")
    entries = dict(_enabled_entries(hass))
    updates = []
    for hub, config in configs.items():
        if hub not in entries:
            raise ValueError("Hub is not available in the Wiser panel")
        settings = _clean_panel_settings(config)
        entry = entries[hub]
        generic = entry.options.get(CONF_WISER_PANEL_CONFIG, {})
        if not isinstance(generic, dict):
            generic = {}
        updates.append((entry, {**generic, panel_id: settings}))
    for entry, generic in updates:
        hass.config_entries.async_update_entry(
            entry,
            options={**entry.options, CONF_WISER_PANEL_CONFIG: generic},
        )


def save_wiser_panel_tabs(hass, tabs):
    """Save the shared panel tab order and custom titles for every hub."""
    saved_tabs = _validated_panel_tabs(hass, tabs)

    entries = list(_enabled_entries(hass))
    for _, entry in entries:
        generic = entry.options.get(CONF_WISER_PANEL_CONFIG, {})
        if not isinstance(generic, dict):
            generic = {}
        hass.config_entries.async_update_entry(
            entry,
            options={
                **entry.options,
                CONF_WISER_PANEL_CONFIG: {
                    **generic,
                    _PANEL_TABS_CONFIG: saved_tabs,
                },
            },
        )


def import_panel_config_bundle(hass, panels, tabs=None):
    """Atomically validate and import selected registry-defined panel settings."""
    if type(panels) is not dict:
        raise ValueError("Invalid Wiser panel configuration file")

    known_ids = _known_panel_ids(hass)
    entries = dict(_enabled_entries(hass))
    updates = {
        hub: dict(entry.options.get(CONF_WISER_PANEL_CONFIG, {}))
        if isinstance(entry.options.get(CONF_WISER_PANEL_CONFIG), dict)
        else {}
        for hub, entry in entries.items()
    }

    for panel_id, configs in panels.items():
        if type(panel_id) is not str or panel_id not in known_ids:
            raise ValueError("Unknown Wiser panel")
        if type(configs) is not dict:
            raise ValueError("Invalid panel setting")
        for hub, config in configs.items():
            if hub not in entries:
                raise ValueError("Hub is not available in the Wiser panel")
            updates[hub][panel_id] = _clean_panel_settings(config)

    saved_tabs = None if tabs is None else _validated_panel_tabs(hass, tabs)
    if saved_tabs is not None:
        for generic in updates.values():
            generic[_PANEL_TABS_CONFIG] = saved_tabs

    # Nothing is written until every panel, hub, value and tab has validated.
    for hub, entry in entries.items():
        if updates[hub] == entry.options.get(CONF_WISER_PANEL_CONFIG, {}):
            continue
        hass.config_entries.async_update_entry(
            entry,
            options={
                **entry.options,
                CONF_WISER_PANEL_CONFIG: updates[hub],
            },
        )

    return {
        "panels": len(panels),
        "hubs": len(entries),
        "tabs": saved_tabs is not None,
    }
