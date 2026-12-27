"""Wiser configuration and operating-mode selects."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_AUTOMATIONS_PASSIVE,
    CONF_PASSIVE_ROOM_STRATEGIES,
    CONTROL_STRATEGIES,
    DATA,
    DOMAIN,
    HOT_WATER,
    MANUFACTURER,
)
from .entity import WiserEntityMixin, add_wiser_entities

from .helpers import (
    get_device_name,
    get_hub_via_device_info,
    get_light_translation_context,
    get_unique_id,
    get_identifier,
    get_room_entity_unique_id,
    hub_error_handler,
)
from .schedules import WiserScheduleEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, config_entry, async_add_entities):
    """Set up Wiser climate device."""
    data = hass.data[DOMAIN][config_entry.entry_id][DATA]
    wiser_selects = []
    entity_registry = er.async_get(hass)

    if data.wiserhub.hotwater and not data.enable_hw_climate:
        _LOGGER.debug("Setting up Hot Water mode select")
        wiser_selects.extend([WiserHotWaterModeSelect(data)])

    for room in data.wiserhub.rooms.all:
        eligible = bool(
            data.passive_mode_enabled
            and data.external_room_control.is_enabled(room.id)
        )
        unique_id = get_room_entity_unique_id(
            data, room.id, "select_passive_mode_strategy"
        )
        if eligible:
            wiser_selects.append(
                WiserPassiveModeStrategySelect(
                    hass, config_entry, data, room.id
                )
            )
        else:
            entity_id = entity_registry.async_get_entity_id(
                "select", DOMAIN, unique_id
            )
            if entity_id is not None:
                entity_registry.async_remove(entity_id)

    # Add SmartPlugs (if any)
    if data.wiserhub.devices.smartplugs.count > 0:
        _LOGGER.debug("Setting up Smartplug mode select")
        for plug in data.wiserhub.devices.smartplugs.all:
            wiser_selects.extend([WiserSmartPlugModeSelect(data, plug.id)])

            if (
                getattr(plug, "is_led_indicator_supported", False)
                and hasattr(plug, "available_led_indicator")
                and callable(getattr(plug, "set_led_indicator", None))
            ):
                wiser_selects.append(WiserSmartPlugLedIndicatorSelect(data, plug.id))

    if data.wiserhub.devices.lights.count > 0:
        _LOGGER.debug("Setting up Light mode select")
        for light in data.wiserhub.devices.lights.all:
            # Key entities by the unique per-channel light_id, not light.id:
            # multi-gang dimmers (2GANG/DIMMER/2) share one device id across
            # their channels, so get_by_id() returns a list and .available_modes
            # then raises, aborting setup of the whole select platform.
            wiser_selects.extend([WiserLightModeSelect(data, light.light_id)])
            if light.is_led_indicator_supported:
                wiser_selects.extend(
                    [WiserLightLedIndicatorSelect(data, light.light_id)]
                )

            if light.is_dimmable:
                if light.is_power_on_behaviour_supported:
                    wiser_selects.extend(
                        [WiserLightPowerOnBehaviourSelect(data, light.light_id)]
                    )
                if (
                    light.is_output_mode_supported
                    and hasattr(light, "available_output_mode")
                    and callable(getattr(light, "set_output_mode", None))
                ):
                    wiser_selects.extend(
                        [WiserLightOutputModeSelect(data, light.light_id)]
                    )

    if data.wiserhub.devices.shutters.count > 0:
        _LOGGER.debug("Setting up Shutter mode select")
        for shutter in data.wiserhub.devices.shutters.all:
            wiser_selects.extend([WiserShutterModeSelect(data, shutter.id)])

    for actuator in data.wiserhub.devices.heating_actuators.all:
        if (
            callable(getattr(actuator, "set_output_type", None))
            and getattr(actuator, "output_type", None)
            in getattr(actuator, "available_output_type", [])
            and actuator.output_type in ("Relay", "FilPilote")
        ):
            wiser_selects.append(WiserHeatingActuatorOutputTypeSelect(data, actuator.id))

    # Add PTCs
    if data.wiserhub.devices.power_tags_c.count > 0:
        for ptc in data.wiserhub.devices.power_tags_c.all:
            wiser_selects.extend([WiserPowerTagCModeSelect(data, ptc.id)])

    add_wiser_entities(data, "select", async_add_entities, wiser_selects)


class WiserSelectEntity(WiserEntityMixin, CoordinatorEntity, SelectEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "mode"

    def __init__(self, coordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        _LOGGER.debug(
            f"{self._data.wiserhub.system.name} {self._attr_translation_key} initialise"
        )

    async def async_force_update(self, delay: int = 0):
        _LOGGER.debug(f"Hub update initiated by {self._attr_translation_key}")
        if delay:
            await asyncio.sleep(delay)
        await self._data.async_refresh()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._attr_translation_key} updating")

    @property
    def options(self) -> list[str]:
        return self._options

    @property
    def current_option(self) -> str:
        return self._device.mode

    async def async_handle_select_option(self, option: str) -> None:
        """Normalize legacy API values before HA validates translated options."""
        option_values = getattr(self, "_option_values", {})
        option = next(
            (key for key, raw in option_values.items() if raw == option), option
        )
        await super().async_handle_select_option(option)

    @hub_error_handler
    async def async_select_option(self, option: str) -> None:
        _LOGGER.debug(f"Setting {self.name} to {option}")
        if option in self._options:
            await self.async_set_mode(option)
            await self.async_force_update()
        else:
            _LOGGER.error(
                f"{option} is not a valid {self.name}.  Please choose from {self._options}"
            )

    async def async_set_mode(self, option: str) -> None:
        _LOGGER.debug(f"Setting {self.name} mode to {option}")
        await self._device.set_mode(option)

    @property
    def unique_id(self):
        """Return unique ID of device"""
        return get_unique_id(
            self._data, self._device.product_type, "mode-select", self._device_id
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            "manufacturer": MANUFACTURER,
            "model": self._device.product_type,
            "sw_version": self._device.firmware_version,
            **get_hub_via_device_info(self._data),
        }


class WiserPassiveModeStrategySelect(
    WiserEntityMixin, CoordinatorEntity, SelectEntity
):
    """Select the Passive Mode strategy for an externally controlled room."""

    _attr_has_entity_name = True
    _attr_translation_key = "passive_mode_strategy"
    _attr_icon = "mdi:tune-variant"
    _attr_options = CONTROL_STRATEGIES

    def __init__(self, hass, config_entry, coordinator, room_id) -> None:
        """Initialize the room strategy select."""
        super().__init__(coordinator)
        self._hass = hass
        self._config_entry = config_entry
        self._data = coordinator
        self._room_id = room_id

    @property
    def current_option(self) -> str:
        """Return the configured room strategy."""
        return self._data.passive_room_strategy(self._room_id)

    async def async_select_option(self, option: str) -> None:
        """Persist a new room strategy through the config entry."""
        if option not in CONTROL_STRATEGIES:
            raise ValueError(f"Unsupported Passive Mode strategy: {option}")

        self._data.passive_room_strategies[str(self._room_id)] = option
        options = dict(self._config_entry.options)
        passive_options = dict(options.get(CONF_AUTOMATIONS_PASSIVE, {}))
        passive_options[CONF_PASSIVE_ROOM_STRATEGIES] = dict(
            self._data.passive_room_strategies
        )
        options[CONF_AUTOMATIONS_PASSIVE] = passive_options
        self._hass.config_entries.async_update_entry(
            self._config_entry, options=options
        )

    @property
    def unique_id(self):
        """Return the stable room-level unique ID."""
        return get_room_entity_unique_id(
            self._data,
            self._room_id,
            "select_passive_mode_strategy",
        )

    @property
    def device_info(self):
        """Attach the select to the Wiser room device."""
        room = self._data.wiserhub.rooms.get_by_id(self._room_id)
        return {
            "name": get_device_name(self._data, self._room_id, "room"),
            "identifiers": {
                (DOMAIN, get_identifier(self._data, self._room_id, "room"))
            },
            "suggested_area": room.name,
            **get_hub_via_device_info(self._data),
        }


class WiserHotWaterModeSelect(WiserSelectEntity, WiserScheduleEntity):
    def __init__(self, data) -> None:
        """Initialize the sensor."""
        super().__init__(data)
        self._hotwater = self._data.wiserhub.hotwater
        self._device_id = self._hotwater.id
        self._options = self._hotwater.available_modes
        self._schedule = self._hotwater.schedule
        self._state = self._hotwater.mode

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._hotwater = self._data.wiserhub.hotwater
        self._schedule = self._hotwater.schedule
        self.async_write_ha_state()

    @property
    def current_option(self) -> str:
        return self._hotwater.mode

    async def async_set_mode(self, option: str) -> None:
        _LOGGER.debug(f"Setting {self.name} mode to {option}")
        if self._hotwater.is_override:
            await self._hotwater.cancel_overrides()
        await self._hotwater.set_mode(option)

    @property
    def unique_id(self):
        """Return unique Id."""
        return get_unique_id(self._data, "hotwater", "mode-select", 0)

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(
                self._data, self._data.wiserhub.hotwater.id, "Hot Water"
            ),
            "identifiers": {
                (
                    DOMAIN,
                    get_identifier(
                        self._data, self._data.wiserhub.hotwater.id, "hot_water"
                    ),
                )
            },
            "manufacturer": MANUFACTURER,
            "model": HOT_WATER.title(),
            **get_hub_via_device_info(self._data),
        }


class _WiserSmartPlugSelect(WiserSelectEntity):
    """Map translated smart-plug option keys to hub API values."""

    _option_values: dict[str, str]
    _options_attribute: str
    _value_attribute: str
    _setter: str

    def __init__(self, data, smartplug_id: int) -> None:
        """Resolve the plug using its stable physical device ID."""
        self._device_id = smartplug_id
        super().__init__(data)
        self._device = data.wiserhub.devices.smartplugs.get_by_id(smartplug_id)
        self._options = getattr(self._device, self._options_attribute)
        self._schedule = self._device.schedule

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh the plug, its supported options, and schedule."""
        self._device = self._data.wiserhub.devices.smartplugs.get_by_id(self._device_id)
        self._options = getattr(self._device, self._options_attribute)
        self._schedule = self._device.schedule
        self.async_write_ha_state()

    @property
    def options(self) -> list[str]:
        """Return translatable keys for the options advertised by the plug."""
        return [
            key for key, raw in self._option_values.items() if raw in self._options
        ]

    @property
    def current_option(self) -> str | None:
        """Translate the hub-reported value into a stable state key."""
        value = getattr(self._device, self._value_attribute)
        return next(
            (key for key, raw in self._option_values.items() if raw == value), None
        )

    @hub_error_handler
    async def async_select_option(self, option: str) -> None:
        """Send the API value, accepting legacy raw service-call options."""
        value = self._option_values.get(option, option)
        if value not in self._option_values.values() or value not in self._options:
            # Unsupported option: HA supplies its native select validation message.
            raise HomeAssistantError(
                translation_domain="select",
                translation_key="not_valid_option",
                translation_placeholders={
                    "option": str(option),
                    "entity_id": str(getattr(self, "entity_id", "")),
                    "options": ", ".join(self.options),
                },
            )
        if await getattr(self._device, self._setter)(value) is False:
            # The Wiser hub rejected the device update; do not report success.
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_update_rejected",
            )
        await self.async_force_update()


class WiserSmartPlugModeSelect(_WiserSmartPlugSelect, WiserScheduleEntity):
    """Select the plug's operating mode with translated option labels."""

    _attr_translation_key = "smartplug_mode"
    _option_values = {"auto": "Auto", "manual": "Manual"}
    _options_attribute = "available_modes"
    _value_attribute = "mode"
    _setter = "set_mode"


class WiserPowerTagCModeSelect(WiserSelectEntity, WiserScheduleEntity):
    def __init__(self, data, powertag_c_id) -> None:
        """Initialize the sensor."""
        self._device_id = powertag_c_id
        super().__init__(data)
        self._device = self._data.wiserhub.devices.power_tags_c.get_by_id(
            self._device_id
        )
        self._options = self._device.available_modes
        self._schedule = self._device.schedule

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.power_tags_c.get_by_id(
            self._device_id
        )
        self._schedule = self._device.schedule
        self.async_write_ha_state()


class _WiserTranslatedLightSelect(WiserSelectEntity):
    """Translate stable option keys while keeping hub commands in API format."""

    _option_values: dict[str, str]
    _value_attribute: str
    _setter: str

    def __init__(self, coordinator) -> None:
        """Add a translated channel placeholder when a channel label is needed."""
        super().__init__(coordinator)
        self._attr_translation_key, self._attr_translation_placeholders = (
            get_light_translation_context(
                coordinator, self._device, self._attr_translation_key
            )
        )

    @property
    def options(self) -> list[str]:
        """Return translatable keys for the options supported by this light."""
        return [
            key for key, value in self._option_values.items() if value in self._options
        ]

    @property
    def current_option(self) -> str | None:
        """Map the hub-reported value to its stable translation key."""
        value = getattr(self._device, self._value_attribute)
        return next(
            (key for key, raw in self._option_values.items() if raw == value), None
        )

    @hub_error_handler
    async def async_select_option(self, option: str) -> None:
        """Send the API value, accepting legacy raw values from service calls."""
        value = self._option_values.get(option, option)
        if value not in self._option_values.values() or value not in self._options:
            # Unsupported option: HA supplies its native select validation message.
            raise HomeAssistantError(
                translation_domain="select",
                translation_key="not_valid_option",
                translation_placeholders={
                    "option": str(option),
                    "entity_id": str(getattr(self, "entity_id", "")),
                    "options": ", ".join(self.options),
                },
            )
        if await getattr(self._device, self._setter)(value) is False:
            # The Wiser hub rejected the device update; do not report success.
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_update_rejected",
            )
        await self.async_force_update()


class WiserLightModeSelect(_WiserTranslatedLightSelect, WiserScheduleEntity):
    """Select a channel's operating mode using translated option labels."""

    _attr_translation_key = "light_mode"
    _option_values = {"auto": "Auto", "manual": "Manual"}
    _value_attribute = "mode"
    _setter = "set_mode"

    def __init__(self, data, light_id) -> None:
        """Initialize the sensor."""
        # light_id is the unique per-channel id; resolve the light through it and
        # derive the (possibly shared) physical device id from the light object,
        # so device grouping still works for multi-gang dimmers.
        self._light_id = light_id
        self._device = data.wiserhub.devices.lights.get_by_light_id(light_id)
        self._device_id = self._device.id
        super().__init__(data)
        self._options = self._device.available_modes
        self._schedule = self._device.schedule

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.lights.get_by_light_id(
            self._light_id
        )
        self._schedule = self._device.schedule
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return unique ID of device"""
        return get_unique_id(
            self._data, self._device.product_type, "mode-select", self._light_id
        )


class WiserShutterModeSelect(WiserSelectEntity, WiserScheduleEntity):
    def __init__(self, data, shutter_id) -> None:
        """Initialize the sensor."""
        self._device_id = shutter_id
        super().__init__(data)
        self._device = self._data.wiserhub.devices.shutters.get_by_id(self._device_id)
        self._options = self._device.available_modes
        self._schedule = self._device.schedule

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.shutters.get_by_id(self._device_id)
        self._schedule = self._device.schedule
        self.async_write_ha_state()


class WiserLightPowerOnBehaviourSelect(_WiserTranslatedLightSelect):
    """Configure translated power-on behaviour for a light channel."""

    _option_values = {
        "last_brightness": "LastOnBrightness",
        "specified_brightness": "LevelPercent",
    }
    _value_attribute = "power_on_behaviour"
    _setter = "set_power_on_behaviour"

    _attr_translation_key = "power_on_behavior"

    def __init__(self, data, light_id) -> None:
        """Initialize the sensor."""
        # See WiserLightModeSelect: resolve by the unique per-channel light_id.
        self._light_id = light_id
        self._device = data.wiserhub.devices.lights.get_by_light_id(light_id)
        self._device_id = self._device.id
        super().__init__(data)
        self._options = self._device.available_power_on_behaviour

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.lights.get_by_light_id(
            self._light_id
        )
        self._options = self._device.available_power_on_behaviour
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return unique ID of device."""
        return get_unique_id(
            self._data,
            self._device.product_type,
            "power_on_behaviour_select",
            self._light_id,
        )


class WiserLightLedIndicatorSelect(_WiserTranslatedLightSelect):
    """Configure translated LED indicator behaviour for a light channel."""

    _option_values = {
        "reverse_with_load": "ReverseWithLoad",
        "consistent_with_load": "ConsistentWithLoad",
        "always_on": "AlwaysOn",
        "always_off": "AlwaysOff",
        "off_after_2s": "OffAfter2s",
    }
    _value_attribute = "led_indicator"
    _setter = "set_led_indicator"

    _attr_translation_key = "led_indicator"

    def __init__(self, data, light_id) -> None:
        """Initialize the sensor."""
        # See WiserLightModeSelect: resolve by the unique per-channel light_id.
        self._light_id = light_id
        self._device = data.wiserhub.devices.lights.get_by_light_id(light_id)
        self._device_id = self._device.id
        super().__init__(data)
        self._options = self._device.available_led_indicator

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.lights.get_by_light_id(
            self._light_id
        )
        self._options = self._device.available_led_indicator
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return unique ID of device."""
        return get_unique_id(
            self._data,
            self._device.product_type,
            "led-indicator",
            self._light_id,
        )


class WiserLightOutputModeSelect(_WiserTranslatedLightSelect):
    """Configure the output mode of one dimmer channel."""

    _option_values = {"auto": "Auto", "rl_led": "RL_LED"}
    _value_attribute = "output_mode"
    _setter = "set_output_mode"

    _attr_translation_key = "output_mode"

    def __init__(self, data, light_id: int) -> None:
        """Resolve the light by channel ID, retaining physical device grouping."""
        self._light_id = light_id
        self._device = data.wiserhub.devices.lights.get_by_light_id(light_id)
        self._device_id = self._device.id
        super().__init__(data)
        self._options = self._device.available_output_mode

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh the selected channel and its supported output modes."""
        self._device = self._data.wiserhub.devices.lights.get_by_light_id(
            self._light_id
        )
        self._options = self._device.available_output_mode
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a stable ID for this channel's output-mode selector."""
        return get_unique_id(
            self._data, self._device.product_type, "output_mode", self._light_id
        )


class WiserSmartPlugLedIndicatorSelect(_WiserSmartPlugSelect):
    """Configure a supported plug's LED indicator using translated options."""

    _attr_translation_key = "smartplug_led_indicator"
    _option_values = {
        "reverse_with_load": "ReverseWithLoad",
        "consistent_with_load": "ConsistentWithLoad",
        "always_on": "AlwaysOn",
        "always_off": "AlwaysOff",
    }
    _options_attribute = "available_led_indicator"
    _value_attribute = "led_indicator"
    _setter = "set_led_indicator"

    @property
    def unique_id(self):
        """Keep the original stable physical-device identifier for this select."""
        return get_unique_id(
            self._data, self._device.product_type, "led-indicator", self._device_id
        )


class WiserHeatingActuatorOutputTypeSelect(WiserSelectEntity):
    """Configure a compatible actuator's output type with translated labels."""

    _attr_translation_key = "heating_actuator_output_type"
    _attr_entity_category = EntityCategory.CONFIG
    _option_values = {"relay": "Relay", "pilot_wire": "FilPilote"}

    def __init__(self, data, heating_actuator_id: int) -> None:
        """Resolve the actuator by its stable physical device ID."""
        self._heating_actuator_id = heating_actuator_id
        self._device = data.wiserhub.devices.heating_actuators.get_by_id(
            heating_actuator_id
        )
        self._device_id = self._device.id
        super().__init__(data)
        self._options = self._device.available_output_type

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh the actuator and the output types supported by its API."""
        self._device = self._data.wiserhub.devices.heating_actuators.get_by_id(
            self._heating_actuator_id
        )
        self._options = self._device.available_output_type
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Preserve the original per-device output-type identifier."""
        return get_unique_id(
            self._data, self._device.product_type, "output-type", self._heating_actuator_id
        )

    @property
    def options(self) -> list[str]:
        """Return translated option keys for the actuator's advertised types."""
        return [key for key, raw in self._option_values.items() if raw in self._options]

    @property
    def current_option(self) -> str | None:
        """Map the reported API type to a stable translation key."""
        value = self._device.output_type
        return next(
            (key for key, raw in self._option_values.items() if raw == value), None
        )

    @hub_error_handler
    async def async_select_option(self, option: str) -> None:
        """Set the output type, also accepting the original API option values."""
        value = self._option_values.get(option, option)
        if value not in self._option_values.values() or value not in self._options:
            # Unsupported option: HA supplies its native select validation message.
            raise HomeAssistantError(
                translation_domain="select",
                translation_key="not_valid_option",
                translation_placeholders={
                    "option": str(option),
                    "entity_id": str(getattr(self, "entity_id", "")),
                    "options": ", ".join(self.options),
                },
            )
        if await self._device.set_output_type(value) is False:
            # The Wiser hub rejected the heating-actuator output-type update.
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_update_rejected",
            )
        await self.async_force_update()
