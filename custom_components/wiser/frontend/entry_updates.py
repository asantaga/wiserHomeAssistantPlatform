"""Apply panel preferences live and reload other integration settings."""

from .wiser_sidebar import async_update_wiser_panel
from ..const import (
    CONF_OPTIONAL_ENTITY_SUPPORT,
    CONF_KNOWN_CAPABILITIES,
    CONF_OPENTHERM_COMMAND_RETRIES,
    CONF_SHOW_WISER_SIDEBAR,
    CONF_WISER_PANEL_CONFIG,
    DOMAIN,
)


def integration_reload_settings(entry):
    """Capture settings that require an integration reload when changed."""
    return (
        {
            key: value for key, value in entry.data.items()
            if key not in {CONF_OPTIONAL_ENTITY_SUPPORT, CONF_KNOWN_CAPABILITIES}
        },
        {
            key: value
            for key, value in entry.options.items()
            if key not in {
                CONF_OPENTHERM_COMMAND_RETRIES,
                CONF_SHOW_WISER_SIDEBAR,
                CONF_WISER_PANEL_CONFIG,
            }
        },
    )


async def async_handle_entry_update(hass, entry):
    """Apply panel preferences live; retain reloads for other integration changes."""
    loaded = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    settings = integration_reload_settings(entry)
    if loaded is not None and loaded.get("reload_settings") == settings:
        await async_update_wiser_panel(hass)
        return
    await hass.config_entries.async_reload(entry.entry_id)
