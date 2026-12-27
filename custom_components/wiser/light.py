"""Support for Wiser lights via Wiser Hub"""

import asyncio
import logging

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ColorMode,
    LightEntity,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DATA, DOMAIN, MANUFACTURER_SCHNEIDER
from .entity import WiserEntityMixin, add_wiser_entities
from .helpers import (
    get_device_name,
    get_hub_via_device_info,
    get_identifier,
    get_light_entity_name,
    get_schedule_change_date,
    get_unique_id,
    hub_error_handler,
    normalize_wiser_attributes,
)
from .schedules import WiserScheduleEntity

MANUFACTURER = MANUFACTURER_SCHNEIDER

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, config_entry, async_add_entities):
    """Add the Wiser System Switch entities."""
    data = hass.data[DOMAIN][config_entry.entry_id][DATA]

    wiser_lights = []
    if data.wiserhub.devices.lights:
        _LOGGER.debug("Setting up light entities")
        for light in data.wiserhub.devices.lights.all:
            # Key entities by the unique per-channel light_id, not light.id:
            # multi-gang dimmers (2GANG/DIMMER/2) share one device id across
            # their channels, and get_by_id() then returns a list, crashing setup.
            if light.is_dimmable:
                wiser_lights.append(WiserDimmableLight(data, light.light_id))
            else:
                wiser_lights.append(WiserLight(data, light.light_id))
        add_wiser_entities(data, "light", async_add_entities, wiser_lights, True)


class WiserLight(WiserEntityMixin, CoordinatorEntity, LightEntity, WiserScheduleEntity):
    """WiserLight ClientEntity Object."""

    _attr_has_entity_name = True
    _attr_translation_key = "light"

    def __init__(self, coordinator, light_id) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        # light_id is the unique per-channel id; resolve the light through it and
        # derive the (possibly shared) physical device id from the light object,
        # so device grouping still works for multi-gang dimmers.
        self._light_id = light_id
        self._device = self._data.wiserhub.devices.lights.get_by_light_id(
            self._light_id
        )
        self._device_id = self._device.id
        # A light is the device's main feature. Keep only a user-supplied
        # channel suffix for multi-gang devices and let HA supply device context.
        self._attr_name = get_light_entity_name(coordinator, self._device, "") or None
        self._schedule = self._device.schedule
        # Optimistic state: a just-sent command is reflected in the UI at once
        # and held only until the follow-up refresh returns real hub data.
        # None means "no command pending, use the device's own state".
        self._optimistic_is_on = None
        self._optimistic_percentage = None
        # Bumped on every command. A command's delayed cleanup only clears the
        # optimistic state if it is still the latest, so rapid toggles don't let
        # an earlier command wipe a newer command's value.
        self._optimistic_gen = 0
        self._confirmation_task = None
        _LOGGER.debug("%s light %s initialise", self._data.wiserhub.system.name, light_id)

    async def async_force_update(self, delay: int = 0):
        _LOGGER.debug(f"Hub update initiated by {self.name}")
        if delay:
            await asyncio.sleep(delay)
        await self._data.async_refresh()

    @hub_error_handler
    async def _async_confirm_command(self, gen: int) -> None:
        """Refresh the hub after it has had time to apply a light command."""
        try:
            # Some hubs acknowledge the REST command before its Zigbee result is
            # visible in hub data.  Keep the optimistic state through one stale
            # read and try once more instead of reverting until the next scan.
            for _attempt in range(2):
                if gen != self._optimistic_gen:
                    return
                await self.async_force_update(2)
                if gen != self._optimistic_gen or (
                    self._optimistic_is_on is None
                    and self._optimistic_percentage is None
                ):
                    return
        finally:
            # A newer command owns the optimistic state.  Its confirmation task
            # will clear that state after the hub has processed the newer value.
            # If both confirmation reads remained stale, return to the real hub
            # state rather than leaving an optimistic value indefinitely.
            if gen == self._optimistic_gen:
                self._clear_optimistic_state()

    @callback
    def _schedule_command_confirmation(self, gen: int) -> None:
        """Confirm a command without delaying the Home Assistant service call."""
        # A newer command makes the previous confirmation obsolete. Cancelling
        # it also avoids an unnecessary full hub refresh after a rapid toggle.
        if self._confirmation_task is not None:
            self._confirmation_task.cancel()
        self._confirmation_task = self.hass.async_create_task(
            self._async_confirm_command(gen),
            f"Wiser light command confirmation: {self.entity_id}",
        )

    async def async_will_remove_from_hass(self) -> None:
        """Cancel delayed confirmation when Home Assistant removes the entity."""
        # Invalidate the task before cancellation so its finally block cannot
        # write state for an entity that is being unloaded.
        self._optimistic_gen += 1
        if self._confirmation_task is not None:
            self._confirmation_task.cancel()
            self._confirmation_task = None
        await super().async_will_remove_from_hass()

    @callback
    def _handle_coordinator_update(self) -> None:
        _LOGGER.debug(f"{self.name} updating")
        self._device = self._data.wiserhub.devices.lights.get_by_light_id(
            self._light_id
        )
        self._schedule = self._device.schedule
        # Once the hub confirms the on/off command, drop the optimistic override
        # so the real state takes over seamlessly. Clearing on a match never
        # changes what is shown, so a slow hub can't revert the UI to the
        # pre-command value between the command and its confirmation.
        if (
            self._optimistic_is_on is not None
            and self._device.is_on == self._optimistic_is_on
        ):
            self._optimistic_is_on = None
        if (
            self._optimistic_percentage is not None
            and self._device.current_percentage == self._optimistic_percentage
        ):
            self._optimistic_percentage = None
        self.async_write_ha_state()

    @property
    def supported_color_modes(self):
        """Return supported color modes."""
        return {ColorMode.ONOFF}

    @property
    def color_mode(self):
        """Return color mode."""
        return ColorMode.ONOFF

    @property
    def is_on(self):
        """Return the boolean response if the node is on."""
        if self._optimistic_is_on is not None:
            return self._optimistic_is_on
        return self._device.is_on

    @property
    def icon(self):
        """Return icon."""
        if self._device.mode == "Auto":
            return "mdi:lightbulb-auto" if self.is_on else "mdi:lightbulb-auto-outline"
        else:
            return "mdi:lightbulb" if self.is_on else "mdi:lightbulb-outline"

    @property
    def unique_id(self):
        # Base the unique_id on the unique light_id (not the name) so the
        # channels of a multi-gang dimmer never collide.
        return get_unique_id(self._data, "device", "light", self._light_id)

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            "manufacturer": MANUFACTURER,
            "model": self._data.wiserhub.devices.get_by_id(self._device_id).model,
            "sw_version": self._device.firmware_version,
            **get_hub_via_device_info(self._data),
        }

    @property
    def extra_state_attributes(self):
        """Return state attributes."""
        attrs = {}
        # Room
        if self._data.wiserhub.rooms.get_by_id(self._device.room_id) is not None:
            attrs["room"] = self._data.wiserhub.rooms.get_by_id(
                self._device.room_id
            ).name
        else:
            attrs["room"] = None

        # Identification
        attrs["name"] = self._device.name
        attrs["model"] = self._device.model
        attrs["product_type"] = self._device.product_type
        attrs["product_identifier"] = self._device.product_identifier
        attrs["product_model"] = self._device.product_model
        attrs["serial_number"] = self._device.serial_number
        attrs["firmware"] = self._device.firmware_version

        # Zigbee uuid
        attrs["type"] = self._device.type_comm
        attrs["uuid"] = self._device.uuid
        attrs["endpoint"] = self._device.endpoint

        attrs["device_id"] = self._device_id

        # Settings
        attrs["is_dimmable"] = self._device.is_dimmable
        attrs["mode"] = self._device.mode
        attrs["away_mode_action"] = self._device.away_mode_action

        # Command State
        attrs["control_source"] = self._device.control_source

        # Status
        attrs["current_state"] = self._device.current_state
        attrs["target_state"] = self._device.target_state

        # added by LGO
        # Hub V2  new features

        if self._device.is_output_mode_supported:
            attrs["is_output_mode_supported"] = self._device.is_output_mode_supported
            attrs["output_mode"] = self._device.output_mode

        # Older released APIs expose these only on dimmable lights.
        for attribute in ("target_percentage", "manual_level", "scheduled_percentage"):
            if hasattr(self._device, attribute):
                attrs[attribute] = getattr(self._device, attribute)

        # end added by LGO

        # Schedule
        attrs["schedule_id"] = self._device.schedule_id
        if self._device.schedule:
            attrs["schedule_name"] = self._device.schedule.name
            attrs["next_day_change"] = get_schedule_change_date(self._device.schedule.next.datetime)
            attrs["next_schedule_change"] = str(self._device.schedule.next.time)
            attrs["next_schedule_datetime"] = str(self._device.schedule.next.datetime)
            attrs["next_schedule_state"] = self._device.schedule.next.setting

        return normalize_wiser_attributes(attrs)

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn light on."""
        self._optimistic_gen += 1
        gen = self._optimistic_gen
        self._optimistic_is_on = True
        percentage = None
        if ATTR_BRIGHTNESS in kwargs:
            percentage = round((int(kwargs[ATTR_BRIGHTNESS]) / 255) * 100)
            self._optimistic_percentage = percentage
        self.async_write_ha_state()

        try:
            if percentage is not None:
                _LOGGER.debug(f"Setting brightness of {self.name} to {percentage}%")
                await self._device.set_current_percentage(percentage)
            else:
                _LOGGER.debug(f"Turning on {self.name}")
                await self._device.turn_on()
        except Exception:
            if gen == self._optimistic_gen:
                self._clear_optimistic_state()
            raise

        # The hub applies its Zigbee command asynchronously.  Refresh after the
        # existing two-second settling period, but do not hold open the HA
        # service call while waiting for state confirmation.
        self._schedule_command_confirmation(gen)
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn light off."""
        self._optimistic_gen += 1
        gen = self._optimistic_gen
        self._optimistic_is_on = False
        self._optimistic_percentage = None
        self.async_write_ha_state()

        try:
            _LOGGER.debug(f"Turning off {self.name}")
            await self._device.turn_off()
        except Exception:
            if gen == self._optimistic_gen:
                self._clear_optimistic_state()
            raise

        self._schedule_command_confirmation(gen)
        return True

    @callback
    def _clear_optimistic_state(self) -> None:
        """Drop the optimistic override so the real hub state is shown again."""
        self._optimistic_is_on = None
        self._optimistic_percentage = None
        self.async_write_ha_state()


class WiserDimmableLight(WiserLight):
    """A Class for an Wiser light entity."""

    @property
    def supported_color_modes(self):
        """Return supported color modes."""
        return {ColorMode.BRIGHTNESS}

    @property
    def color_mode(self):
        """Return color mode."""
        return ColorMode.BRIGHTNESS

    @property
    def brightness(self):
        """Return the brightness of this light between 0..100."""
        percentage = (
            self._optimistic_percentage
            if self._optimistic_percentage is not None
            else self._device.current_percentage
        )
        return round((percentage / 100) * 255)

    @property
    def extra_state_attributes(self):
        """Return state attributes."""
        attrs = super().extra_state_attributes

        # added by LGO
        # Hub V2  new features

        if self._device.is_led_indicator_supported:
            attrs["is_led_indicator_supported"] = (
                self._device.is_led_indicator_supported
            )
            attrs["led_indicator"] = self._device.led_indicator

        if self._device.is_power_on_behaviour_supported:
            attrs["is_power_on_behaviour_supported"] = (
                self._device.is_power_on_behaviour_supported
            )
            attrs["power_on_behaviour"] = self._device.power_on_behaviour
            attrs["power_on_level"] = self._device.power_on_level

        # end added by LGO

        # Settings
        attrs["output_range_min"] = self._device.output_range.minimum
        attrs["output_range_max"] = self._device.output_range.maximum

        # Status
        attrs["current_percentage"] = self._device.current_percentage
        attrs["current_level"] = self._device.current_level
        attrs["override_level"] = self._device.override_level

        # Schedule
        if self._device.schedule:
            del attrs["next_schedule_state"]
            attrs["next_schedule_percentage"] = self._device.schedule.next.setting
        return normalize_wiser_attributes(attrs)
