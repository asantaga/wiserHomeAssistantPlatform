"""
Switch  Platform Device for Wiser Rooms.

https://github.com/asantaga/wiserHomeAssistantPlatform
Angelosantagata@gmail.com
"""

import asyncio
import datetime as dt
import logging
import voluptuous as vol

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DATA,
    DOMAIN,
    HOT_WATER,
    MANUFACTURER,
    MANUFACTURER_SCHNEIDER,
)
from .entity import WiserEntityMixin, add_wiser_entities
from .helpers import (
    active_wiser_rooms,
    get_device_name,
    get_hub_device_info,
    get_hub_via_device_info,
    get_identifier,
    get_light_translation_context,
    get_physical_entity_unique_id,
    get_room_entity_unique_id,
    get_schedule_change_date,
    get_unique_id,
    hub_error_handler,
    normalize_wiser_attributes,
)
from .shutter_comfort import SHUTTER_COMFORT_KEYS, sync_shutter_comfort_entities
from .smart_schedules import overview_schedule_attributes
from custom_components.wiser.schedules import WiserScheduleEntity

_LOGGER = logging.getLogger(__name__)

ATTR_PLUG_MODE = "plug_mode"
ATTR_HOTWATER_MODE = "hotwater_mode"

SET_PLUG_MODE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_ENTITY_ID): cv.entity_id,
        vol.Required(ATTR_PLUG_MODE, default="Auto"): vol.Coerce(str),
    }
)

WISER_SWITCHES = [
    {
        "name": "Valve Protection",
        "key": "valve_protection_enabled",
        "icon": "mdi:snowflake-alert",
        "type": "system",
    },
    {
        "name": "Eco Mode",
        "key": "eco_mode_enabled",
        "icon": "mdi:leaf",
        "type": "system",
    },
    {
        "name": "Away Mode Affects Hot Water",
        "key": "away_mode_affects_hotwater",
        "icon": "mdi:water",
        "type": "system",
    },
    {
        "name": "Comfort Mode",
        "key": "comfort_mode_enabled",
        "icon": "mdi:sofa",
        "type": "system",
    },
    {
        "name": "Away Mode",
        "key": "away_mode_enabled",
        "icon": "mdi:beach",
        "type": "system",
    },
    {
        "name": "Daylight Saving",
        "key": "automatic_daylight_saving_enabled",
        "icon": "mdi:clock-time-one",
        "type": "system",
    },
    {
        "name": "Summer Comfort Enabled",
        "key": "summer_comfort_enabled",
        "icon": "mdi:sofa",
        "type": "system",
    },
    {
        "name": "Window Detection",
        "key": "window_detection_active",
        "icon": "mdi:window-closed",
        "type": "room",
    },
    {
        "name": "Include In Summer Comfort",
        "key": "include_in_summer_comfort",
        "icon": "mdi:sofa",
        "type": "room",
    },
    {
        "name": "Device Lock",
        "key": "device_lock_enabled",
        "icon": "mdi:lock",
        "type": "device",
    },
    {
        "name": "Identify",
        "key": "identify",
        "icon": "mdi:alarm-light",
        "type": "device",
    },
    {
        "name": "Seasonal Comfort Enabled",
        "key": "seasonal_comfort_enabled",
        "icon": "mdi:sofa",
        "type": "system",
    },
]


def _room_supports_passive_mode(room) -> bool:
    """Return whether a room has a heating device passive mode can control."""
    # Radiator rooms expose SmartValveIds, while UFH rooms expose an
    # UnderFloorHeatingId instead.  Both are controlled through the same room
    # target-temperature API used by passive mode.
    return (
        room.number_of_smartvalves > 0
        or room.underfloor_heating_id is not None
    )


def _remove_disabled_passive_mode_entities(hass: HomeAssistant, data) -> None:
    """Remove room Passive Mode entities when the automation is disabled."""
    if data.passive_mode_enabled:
        return

    entity_registry = er.async_get(hass)
    for room in active_wiser_rooms(data):
        entity_id = entity_registry.async_get_entity_id(
            "switch",
            DOMAIN,
            get_room_entity_unique_id(
                data,
                room.id,
                "switch_passive_mode",
            ),
        )
        if entity_id is not None:
            entity_registry.async_remove(entity_id)


def _migrate_comfort_mode_entity_ids(hass, config_entry, entities) -> None:
    """Rename the two historical comfort ID suffixes without recreating entities."""
    suffixes = {
        "summer_comfort_enabled": "summer_comfort",
        "seasonal_comfort_enabled": "seasonal_comfort",
    }
    registry = er.async_get(hass)
    for entity in entities:
        suffix = suffixes.get(getattr(entity, "_attr_translation_key", None))
        if suffix is None:
            continue
        entity_id = registry.async_get_entity_id("switch", DOMAIN, entity.unique_id)
        entry = registry.async_get(entity_id) if entity_id else None
        if entry is None or entry.config_entry_id != config_entry.entry_id:
            continue
        for old_suffix in (f"{suffix}_enabled", suffix):
            if not entity_id.endswith((f".{old_suffix}", f"_{old_suffix}")):
                continue
            new_entity_id = f"{entity_id[:-len(old_suffix)]}{suffix}_mode"
            if registry.async_get(new_entity_id) is not None:
                _LOGGER.warning(
                    "Cannot rename %s to %s: the target entity ID already exists",
                    entity_id, new_entity_id,
                )
                break
            registry.async_update_entity(entity_id, new_entity_id=new_entity_id)
            break


async def async_setup_entry(hass: HomeAssistant, config_entry, async_add_entities):
    """Add the Wiser System Switch entities."""
    data = hass.data[DOMAIN][config_entry.entry_id][DATA]  # Get Handler

    _remove_disabled_passive_mode_entities(hass, data)

    # Add Defined Switches
    wiser_switches = []
    for switch in WISER_SWITCHES:
        if switch["type"] == "room":
            for room in [
                room for room in active_wiser_rooms(data) if len(room.devices) > 0
            ]:
                if getattr(room, switch["key"]) is not None:
                    wiser_switches.append(
                        WiserRoomSwitch(
                            data, switch["name"], switch["key"], switch["icon"], room.id
                        )
                    )
        elif (
            switch["type"] == "system"
            # System capabilities vary by hub/library version. Treat a missing
            # property as unsupported. Keep shutter modes registered so their
            # IDs survive while the shared capability guard disables them.
            and (
                getattr(data.wiserhub.system, switch["key"], None) is not None
                or (switch["key"] in SHUTTER_COMFORT_KEYS and data.hub_version >= 2)
            )
        ):
            wiser_switches.append(
                WiserSystemSwitch(data, switch["name"], switch["key"], switch["icon"])
            )

        elif switch["type"] == "device":
            # Multi-gang dimmers (2GANG/DIMMER/2) expose one _WiserLight per
            # channel but share a single physical device id. Device Lock and
            # Identify act on that physical device, so emit one switch per device
            # id — the second channel would otherwise collide on unique_id.
            seen_device_ids = set()
            for device in [
                device
                for device in data.wiserhub.devices.all
                if hasattr(device, switch["key"])
                and getattr(device, "has_physical_device", True)
            ]:
                if device.id in seen_device_ids:
                    continue
                seen_device_ids.add(device.id)
                wiser_switches.append(
                    WiserDeviceSwitch(
                        data,
                        switch["name"],
                        switch["key"],
                        switch["icon"],
                        device.id,
                        device=device,
                    )
                )

    # Add Lights (if any)
    for light in data.wiserhub.devices.lights.all:
        # Key by the unique per-channel light_id, not light.id: multi-gang
        # dimmers (2GANG/DIMMER/2) share one device id across their channels,
        # so the second channel's switch would collide on unique_id.
        wiser_switches.extend(
            [WiserLightAwayActionSwitch(data, light.light_id, f"Wiser {light.name}")]
        )

    # Add Shutters (if any)
    shutters = data.wiserhub.devices.shutters.all
    for shutter in shutters:
        wiser_switches.extend(
            [WiserShutterAwayActionSwitch(data, shutter.id, f"Wiser {shutter.name}")]
        )
        if data.hub_version == 2:
            wiser_switches.append(
                WiserShutterSummerComfortSwitch(
                    data, shutter.id, f"Wiser {shutter.name}"
                )
            )
        # Seasonal comfort is only available on generation 2+ hubs with
        # shutters whose API model supports the setting.
        if data.hub_version >= 2 and shutters and hasattr(
            shutter, "respect_seasonal_comfort"
        ) and callable(
            getattr(shutter, "set_respect_seasonal_comfort", None)
        ):
            wiser_switches.append(
                WiserShutterSeasonalComfortSwitch(
                    data, shutter.id, f"Wiser {shutter.name}"
                )
            )

    # Add SmartPlugs (if any)
    for plug in data.wiserhub.devices.smartplugs.all:
        wiser_switches.extend(
            [
                WiserSmartPlugSwitch(data, plug.id, f"Wiser {plug.name}"),
                WiserSmartPlugAwayActionSwitch(data, plug.id, f"Wiser {plug.name}"),
            ]
        )

    # Add PTCs
    for ptc in data.wiserhub.devices.power_tags_c.all:
        wiser_switches.extend(
            [
                WiserSmartPlugSwitch(data, ptc.id, f"Wiser {ptc.name}"),
                WiserSmartPlugAwayActionSwitch(data, ptc.id, f"Wiser {ptc.name}"),
            ]
        )

    # EV chargers use the hub's Equipment control states rather than the
    # SmartPlug RequestOutput command.
    evse_collection = getattr(data.wiserhub.devices, "evse", None)
    if evse_collection:
        for evse in evse_collection.all:
            if {"selfManagement", "consumptionForceOff"}.issubset(
                evse.available_control_states
            ):
                wiser_switches.append(WiserEVSESwitch(data, evse.id))

    # Add threshold sensor interacts with room climate switch
    for device in data.wiserhub.devices.all:
        if hasattr(device, "interacts_with_room_climate"):
            wiser_switches.extend(
                [
                    WiserInteractsRoomClimateSwitch(
                        data,
                        device.id,
                        f"Wiser {device.name}",
                        is_threshold=False,
                    ),
                ]
            )
        if hasattr(device, "threshold_sensors"):
            for threshold_sensor in getattr(device, "threshold_sensors"):
                wiser_switches.extend(
                    [
                        WiserInteractsRoomClimateSwitch(
                            data,
                            device.id,
                            f"Wiser {device.name}",
                            is_threshold=True,
                            ancillary_sensor_id=threshold_sensor.id,
                            ancillary_sensor_type=threshold_sensor.quantity,
                        ),
                    ]
                )

    # Both control types use Wiser's native per-room Passive Mode. External
    # control changes only how assigned climate devices follow that room.
    if data.passive_mode_enabled:
        for room in active_wiser_rooms(data):
            if _room_supports_passive_mode(room) or (
                data.external_room_control.is_enabled(room.id)
            ):
                wiser_switches.append(
                    WiserPassiveModeSwitch(
                        hass, data, room.id, f"Wiser Passive Mode {room.name}"
                    )
                )

    # Add hw climate switches
    if data.enable_hw_climate and not data.hw_climate_experimental_mode:
        wiser_switches.append(WiserHWClimateManualHeatSwitch(data, 0, "Manual Heat"))

    # Add hot water on/off switch (non hw-climate mode only)
    if data.wiserhub.hotwater and not data.enable_hw_climate:
        wiser_switches.append(WiserHotWaterSwitch(data, 0, "Hot Water"))

    _migrate_comfort_mode_entity_ids(hass, config_entry, wiser_switches)
    sync_shutter_comfort_entities(
        hass, config_entry, data, wiser_switches, "switch"
    )
    add_wiser_entities(data, "switch", async_add_entities, wiser_switches)

    return True


class WiserSwitch(WiserEntityMixin, CoordinatorEntity, SwitchEntity):
    """Switch to set the status of the Wiser Operation Mode (Away/Normal)."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, name, key, device_type, icon) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._key = key
        self._icon = icon
        self._name = name
        self._attr_translation_key = {
            "Valve Protection": "valve_protection",
            "Eco Mode": "eco_mode",
            "Away Mode Affects Hot Water": "away_mode_affects_hot_water",
            "Comfort Mode": "comfort_mode",
            "Away Mode": "away_mode",
            "Daylight Saving": "daylight_saving",
            "Summer Comfort Enabled": "summer_comfort_enabled",
            "Seasonal Comfort Enabled": "seasonal_comfort_enabled",
            "Window Detection": "window_detection",
            "Include In Summer Comfort": "include_in_summer_comfort",
            "Device Lock": "device_lock",
            "Identify": "identify",
            "Manual Heat": "manual_heat",
            "Hot Water": "hot_water",
        }.get(name)
        self._is_on = False
        self._type = device_type
        self._away_temperature = None
        _LOGGER.debug(f"{self._data.wiserhub.system.name} {self._name} init")

    async def async_force_update(self, delay: int = 0):
        _LOGGER.debug(f"Hub update initiated by {self._name}")
        if delay:
            await asyncio.sleep(delay)
        await self._data.async_refresh()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._name} switch update requested")

    @property
    def icon(self):
        """Return icon."""
        return self._icon

    @property
    def unique_id(self):
        if self._type == "room":
            entity_key = self._attr_translation_key or self._key
            return get_room_entity_unique_id(
                self._data,
                self._room_id,
                f"switch_{entity_key}",
            )
        legacy_name = get_device_name(self._data, 0, self._name)
        return get_unique_id(self._data, self._type, "switch", legacy_name)

    @property
    def is_on(self):
        """Return true if device is on."""
        return self._is_on

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the device on."""
        raise NotImplementedError

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        raise NotImplementedError


class WiserSystemSwitch(WiserSwitch):
    """Switch to set the status of a system switch"""

    def __init__(self, data, name, key, icon) -> None:
        """Initialize the sensor."""
        super().__init__(data, name, key, "system", icon)
        self._away_temperature = None
        self._is_on = getattr(self._data.wiserhub.system, self._key, None)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._is_on = getattr(self._data.wiserhub.system, self._key, None)
        if self._name == "Away Mode":
            self._away_temperature = (
                self._data.wiserhub.system.away_mode_target_temperature
            )
        self.async_write_ha_state()

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the device on."""

        fn = getattr(self._data.wiserhub.system, "set_" + self._key)
        await fn(True)
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        fn = getattr(self._data.wiserhub.system, "set_" + self._key)
        await fn(False)
        await self.async_force_update()
        return True

    @property
    def device_info(self):
        """Return device specific attributes."""
        return get_hub_device_info(self._data)

    @property
    def extra_state_attributes(self):
        """Return the device state attributes for the attribute card."""
        attrs = {}

        if self._name == "Away Mode":
            attrs["away_mode_temperature"] = self._away_temperature

        if self._name == "Daylight Saving":
            attrs["hub_time"] = self._data.wiserhub.system.hub_time

        return normalize_wiser_attributes(attrs)


class WiserRoomSwitch(WiserSwitch):
    """Switch to set the status of a system switch"""

    def __init__(self, data, name, key, icon, room_id) -> None:
        """Initialize the sensor."""
        self._room_id = room_id
        super().__init__(data, name, key, "room", icon)
        self._room = self._data.wiserhub.rooms.get_by_id(self._room_id)
        self._is_on = getattr(self._room, self._key)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._room = self._data.wiserhub.rooms.get_by_id(self._room_id)
        self._is_on = getattr(self._room, self._key)
        self.async_write_ha_state()

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the device on."""
        fn = getattr(self._room, "set_" + self._key)
        await fn(True)
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        fn = getattr(self._room, "set_" + self._key)
        await fn(False)
        await self.async_force_update()
        return True

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._room_id, "room"),
            "identifiers": {
                (DOMAIN, get_identifier(self._data, self._room_id, "room"))
            },
            "manufacturer": MANUFACTURER,
            "model": "Room",
            "suggested_area": self._room.name,
            **get_hub_via_device_info(self._data),
        }



class WiserDeviceSwitch(WiserSwitch):
    """Switch to set the status of a TRV/Roomstat switch"""

    def __init__(self, data, name, key, icon, device_id, device=None) -> None:
        """Initialize the sensor."""
        self._device_id = device_id
        super().__init__(data, name, key, "device-switch", icon)
        self._device = device or self._data.wiserhub.devices.get_by_id(
            self._device_id
        )
        self._device_product_type = getattr(self._device, "product_type", None)
        self._device_firmware_version = getattr(
            self._device, "firmware_version", None
        )
        self._is_on = getattr(self._device, self._key, False)

    def _get_device(self):
        """Return the matching device object from the latest hub refresh."""
        for device in getattr(self._data.wiserhub.devices, "all", []):
            if device.id != self._device_id or not hasattr(device, self._key):
                continue
            if (
                self._device_product_type is None
                or getattr(device, "product_type", None)
                == self._device_product_type
            ):
                return device
        return None

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._device = self._get_device()
        self._is_on = getattr(self._device, self._key, False)
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Return whether the device is present in the latest hub data."""
        return self._device is not None

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the device on."""
        if self._device is None:
            return False
        fn = getattr(self._device, "set_" + self._key)
        await fn(True)
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        if self._device is None:
            return False
        fn = getattr(self._device, "set_" + self._key)
        await fn(False)
        await self.async_force_update()
        return True

    @property
    def unique_id(self):
        """Return unique Id."""
        return get_unique_id(
            self._data,
            self._device_product_type,
            self._name,
            self._device_id,
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            "manufacturer": MANUFACTURER,
            "model": self._device_product_type,
            "sw_version": self._device_firmware_version,
            **get_hub_via_device_info(self._data),
        }



class WiserSmartPlugSwitch(WiserSwitch, WiserScheduleEntity):
    """Plug SwitchEntity Class."""

    _attr_device_class = SwitchDeviceClass.OUTLET

    def __init__(self, data, plugId, name) -> None:
        """Initialize the sensor."""
        self._name = name
        self._device_id = plugId
        super().__init__(data, name, "", "smartplug", "mdi:power-socket-uk")
        # The outlet is the device's main feature; HA supplies its name/state.
        self._attr_translation_key = "outlet"
        self._attr_name = None
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self._schedule = self._device.schedule
        self._is_on = self._device.is_on
        self._optimistic_is_on = None
        self._optimistic_gen = 0
        self._confirmation_task = None

    @hub_error_handler
    async def _async_confirm_command(self, gen: int) -> None:
        """Refresh until the hub reports the accepted smart-plug command."""
        try:
            for _attempt in range(2):
                if gen != self._optimistic_gen:
                    return
                await self.async_force_update(2)
                if gen != self._optimistic_gen or self._optimistic_is_on is None:
                    return
        finally:
            if gen == self._optimistic_gen:
                self._clear_optimistic_state()

    @callback
    def _schedule_command_confirmation(self, gen: int) -> None:
        """Confirm a command without delaying the Home Assistant service call."""
        if self._confirmation_task is not None:
            self._confirmation_task.cancel()
        self._confirmation_task = self.hass.async_create_task(
            self._async_confirm_command(gen),
            f"Wiser smart plug command confirmation: {self.entity_id}",
        )

    async def async_will_remove_from_hass(self) -> None:
        """Cancel delayed confirmation when Home Assistant removes the entity."""
        self._optimistic_gen += 1
        if self._confirmation_task is not None:
            self._confirmation_task.cancel()
            self._confirmation_task = None
        await super().async_will_remove_from_hass()

    @callback
    def _clear_optimistic_state(self) -> None:
        """Return the entity to the latest state reported by the hub."""
        self._optimistic_is_on = None
        self._is_on = self._device.is_on
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self._schedule = self._device.schedule
        if (
            self._optimistic_is_on is None
            or self._device.is_on == self._optimistic_is_on
        ):
            self._is_on = self._device.is_on
            self._optimistic_is_on = None
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a name-independent unique ID."""
        return get_physical_entity_unique_id(
            self._data, "switch", self._device_id, "outlet"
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

    @property
    def extra_state_attributes(self):
        """Return set of device state attributes."""
        attrs = {}
        attrs["control_source"] = self._device.control_source
        attrs["manual_state"] = self._device.manual_state
        attrs["mode"] = self._device.mode
        attrs["name"] = self._device.name
        attrs["output_state"] = "On" if self.is_on else "Off"
        # Switches could be not allocated to room (issue:209)
        if self._data.wiserhub.rooms.get_by_id(self._device.room_id) is not None:
            attrs["room"] = self._data.wiserhub.rooms.get_by_id(
                self._device.room_id
            ).name
        else:
            attrs["room"] = None
        attrs["away_mode_action"] = self._device.away_mode_action
        attrs["scheduled_state"] = self._device.scheduled_state
        attrs["schedule_id"] = self._device.schedule_id
        attrs.update(overview_schedule_attributes(self._data.wiserhub, self._device))
        if self._device.schedule:
            attrs["schedule_name"] = self._device.schedule.name
            attrs["next_day_change"] = get_schedule_change_date(self._device.schedule.next.datetime)
            attrs["next_schedule_change"] = str(self._device.schedule.next.time)
            attrs["next_schedule_datetime"] = str(self._device.schedule.next.datetime)
            attrs["next_schedule_state"] = self._device.schedule.next.setting
        # These smart-schedule fields are absent from older released APIs.
        for attribute in ("next_scheduled_date", "next_scheduled_end_date"):
            if hasattr(self._device, attribute):
                attrs[attribute] = getattr(self._device, attribute)
        return normalize_wiser_attributes(attrs)

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the device on."""
        self._optimistic_gen += 1
        gen = self._optimistic_gen
        self._optimistic_is_on = True
        self._is_on = True
        self.async_write_ha_state()

        try:
            await self._device.turn_on()
        except Exception:
            if gen == self._optimistic_gen:
                self._clear_optimistic_state()
            raise

        self._schedule_command_confirmation(gen)
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        self._optimistic_gen += 1
        gen = self._optimistic_gen
        self._optimistic_is_on = False
        self._is_on = False
        self.async_write_ha_state()

        try:
            await self._device.turn_off()
        except Exception:
            if gen == self._optimistic_gen:
                self._clear_optimistic_state()
            raise

        self._schedule_command_confirmation(gen)
        return True


class WiserEVSESwitch(WiserSwitch):
    """Switch that allows or force-disables EV charging."""

    def __init__(self, data, device_id) -> None:
        self._device_id = device_id
        super().__init__(data, "EV Charger", "", "evse", "mdi:ev-station")
        self._attr_translation_key = "ev_charger"
        self._device = self._data.wiserhub.devices.evse.get_by_id(device_id)
        self._is_on = self._device.is_on

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh state from the latest equipment record."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.evse.get_by_id(self._device_id)
        self._is_on = self._device.is_on
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a stable physical-device entity ID."""
        return get_physical_entity_unique_id(
            self._data, "switch", self._device_id, "ev_charger"
        )

    @property
    def device_info(self):
        """Return EV charger device registry information."""
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            "manufacturer": MANUFACTURER_SCHNEIDER,
            "model": self._device.model,
            "sw_version": self._device.firmware_version,
            **get_hub_via_device_info(self._data),
        }

    @property
    def extra_state_attributes(self):
        """Return the hub's current EVSE control state."""
        return normalize_wiser_attributes({
            "control_state": self._device.control_state,
            **overview_schedule_attributes(self._data.wiserhub, self._device),
        })

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Return charging control to the Wiser system."""
        await self._device.turn_on()
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Force charging consumption off."""
        await self._device.turn_off()
        await self.async_force_update()
        return True


class WiserSmartPlugAwayActionSwitch(WiserSwitch):
    """Plug SwitchEntity Class."""

    def __init__(self, data, plugId, name) -> None:
        """Initialize the sensor."""
        self._name = name
        self._smart_plug_id = plugId
        super().__init__(data, name, "", "smartplug", "mdi:power-socket-uk")
        self._attr_translation_key = "away_mode_turns_off"
        self._smartplug = self._data.wiserhub.devices.get_by_id(self._smart_plug_id)
        self._is_on = True if self._smartplug.away_mode_action == "Off" else False

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._smartplug = self._data.wiserhub.devices.get_by_id(self._smart_plug_id)
        self._is_on = True if self._smartplug.away_mode_action == "Off" else False
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a name-independent unique ID."""
        return get_physical_entity_unique_id(
            self._data,
            "switch",
            self._smart_plug_id,
            "away_mode_turns_off",
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._smart_plug_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._smart_plug_id))},
            "manufacturer": MANUFACTURER,
            "model": self._smartplug.product_type,
            "sw_version": self._smartplug.firmware_version,
            **get_hub_via_device_info(self._data),
        }

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the device on."""
        await self._smartplug.set_away_mode_action("Off")
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        await self._smartplug.set_away_mode_action("NoChange")
        await self.async_force_update()
        return True


class WiserLightAwayActionSwitch(WiserSwitch):
    """Plug SwitchEntity Class."""

    def __init__(self, data, LightId, name) -> None:
        """Initialize the sensor."""
        # LightId is the unique per-channel light_id; resolve the light through
        # it and take the (possibly shared) physical device id for grouping, so
        # the two channels of a multi-gang dimmer get distinct names/unique_ids.
        self._name = name
        self._light_id = LightId
        self._light = data.wiserhub.devices.lights.get_by_light_id(LightId)
        self._device_id = self._light.id
        super().__init__(data, name, "", "light", "mdi:lightbulb-off-outline")
        self._attr_translation_key, self._attr_translation_placeholders = (
            get_light_translation_context(data, self._light, "away_mode_turns_off")
        )
        self._is_on = True if self._light.away_mode_action == "Off" else False

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._light = self._data.wiserhub.devices.lights.get_by_light_id(
            self._light_id
        )
        self._is_on = True if self._light.away_mode_action == "Off" else False
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a name-independent per-channel unique ID."""
        return get_physical_entity_unique_id(
            self._data,
            "switch",
            self._light_id,
            "light_away_mode_turns_off",
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            "manufacturer": MANUFACTURER,
            "model": self._light.product_type,
            "sw_version": self._light.firmware_version,
            **get_hub_via_device_info(self._data),
        }

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the device on."""
        await self._light.set_away_mode_action("Off")
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        await self._light.set_away_mode_action("NoChange")
        await self.async_force_update()
        return True


class WiserShutterAwayActionSwitch(WiserSwitch):
    """Plug SwitchEntity Class."""

    def __init__(self, data, ShutterId, name) -> None:
        """Initialize the sensor."""
        self._name = name
        self._shutter_id = ShutterId
        super().__init__(data, name, "", "shutter", "mdi:window-shutter")
        self._attr_translation_key = "away_mode_closes"
        self._shutter = self._data.wiserhub.devices.get_by_id(self._shutter_id)
        self._is_on = True if self._shutter.away_mode_action == "Close" else False

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._shutter = self._data.wiserhub.devices.get_by_id(self._shutter_id)
        self._is_on = True if self._shutter.away_mode_action == "Close" else False
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a name-independent unique ID."""
        return get_physical_entity_unique_id(
            self._data, "switch", self._shutter_id, "away_mode_closes"
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._shutter_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._shutter_id))},
            "manufacturer": MANUFACTURER,
            "model": self._shutter.product_type,
            "sw_version": self._shutter.firmware_version,
            **get_hub_via_device_info(self._data),
        }

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the device on."""
        await self._shutter.set_away_mode_action("Close")
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        await self._shutter.set_away_mode_action("NoChange")
        await self.async_force_update()
        return True


class WiserPassiveModeSwitch(WiserSwitch):
    """Room Passive Mode SwitchEntity Class."""

    def __init__(self, hass: HomeAssistant, data, room_id, name) -> None:
        """Initialize the sensor."""
        self._name = name
        self._room_id = room_id
        self._hass = hass
        super().__init__(data, name, "", "passive-mode", "mdi:thermostat-box")
        self._attr_translation_key = "passive_mode"
        self._is_on = self._data.wiserhub.rooms.get_by_id(
            self._room_id
        ).passive_mode_enabled

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._is_on = self._data.wiserhub.rooms.get_by_id(
            self._room_id
        ).passive_mode_enabled
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return unique Id."""
        return get_room_entity_unique_id(
            self._data,
            self._room_id,
            "switch_passive_mode",
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._room_id, "room"),
            "identifiers": {
                (DOMAIN, get_identifier(self._data, self._room_id, "room"))
            },
            "suggested_area": self._data.wiserhub.rooms.get_by_id(
                self._room_id
            ).name,
            **get_hub_via_device_info(self._data),
        }


    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the device on."""
        await self._data.wiserhub.rooms.get_by_id(self._room_id).set_passive_mode(True)
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        room = self._data.wiserhub.rooms.get_by_id(self._room_id)
        await room.set_passive_mode(False)
        await room.cancel_overrides()
        await self.async_force_update()
        return True


class WiserShutterSummerComfortSwitch(WiserSwitch):
    """Shutter Respect Summer Comfort Class."""

    def __init__(self, data, ShutterId, name) -> None:
        """Initialize the sensor."""
        self._name = name
        self._shutter_id = ShutterId
        super().__init__(data, name, "", "shutter", "mdi:sofa")
        self._attr_translation_key = "respect_summer_comfort"
        self._shutter = self._data.wiserhub.devices.get_by_id(self._shutter_id)
        self._is_on = True if self._shutter.respect_summer_comfort == False else False

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._shutter = self._data.wiserhub.devices.get_by_id(self._shutter_id)
        self._is_on = True if self._shutter.respect_summer_comfort == True else False
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a name-independent unique ID."""
        return get_physical_entity_unique_id(
            self._data,
            "switch",
            self._shutter_id,
            "respect_summer_comfort",
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._shutter_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._shutter_id))},
            "manufacturer": MANUFACTURER,
            "model": self._shutter.product_type,
            "sw_version": self._shutter.firmware_version,
            **get_hub_via_device_info(self._data),
        }

    @property
    def extra_state_attributes(self):
        """Return the device state attributes for the attribute card."""
        attrs = {}

        attrs["summer_comfort_lift"] = self._shutter.summer_comfort_lift
        attrs["summer_comfort_tilt"] = self._shutter.summer_comfort_tilt
        return normalize_wiser_attributes(attrs)

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the respect summer comfort on."""
        await self._shutter.set_respect_summer_comfort("true")
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the respect summer comfort off."""
        await self._shutter.set_respect_summer_comfort("false")
        await self.async_force_update()
        return True

class WiserShutterSeasonalComfortSwitch(WiserSwitch):
    """Shutter Respect Seasonal Comfort Class."""

    def __init__(self, data, ShutterId, name) -> None:
        """Initialize the sensor."""
        self._name = name
        self._shutter_id = ShutterId
        super().__init__(data, name, "", "shutter", "mdi:sofa")
        self._attr_translation_key = "respect_seasonal_comfort"
        self._shutter_device_info = {}
        self._set_shutter(self._data.wiserhub.devices.get_by_id(self._shutter_id))

    def _set_shutter(self, shutter) -> None:
        """Refresh state and retain device metadata while the shutter is absent."""
        self._shutter = shutter
        self._is_on = bool(getattr(shutter, "respect_seasonal_comfort", False))
        if shutter is not None:
            self._shutter_device_info = {
                "name": get_device_name(self._data, self._shutter_id),
                "identifiers": {(DOMAIN, get_identifier(self._data, self._shutter_id))},
                "manufacturer": MANUFACTURER,
                "model": shutter.product_type,
                "sw_version": shutter.firmware_version,
                **get_hub_via_device_info(self._data),
            }

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._set_shutter(self._data.wiserhub.devices.get_by_id(self._shutter_id))
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Return whether the hub and this shutter are available."""
        return self._data.last_update_success and self._shutter is not None

    @property
    def unique_id(self):
        """Return a name-independent unique ID."""
        return get_physical_entity_unique_id(
            self._data, "switch", self._shutter_id, "respect_seasonal_comfort"
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return dict(self._shutter_device_info)

    @property
    def extra_state_attributes(self):
        """Return the device state attributes for the attribute card."""
        shutter = self._data.wiserhub.devices.get_by_id(self._shutter_id)
        if shutter is None:
            return {}
        attrs = {}

        for attribute in (
            "summer_comfort_lift",
            "summer_comfort_tilt",
            "respect_seasonal_comfort",
            "room_with_temperature_sensor",
            "use_average_temperature",
            "seasonal_target_lift",
            "facade",
            "seasonal_derogation_utc_timestamp",
        ):
            value = getattr(shutter, attribute, None)
            if value is not None:
                attrs[attribute] = value

        attrs["covering_type"] = getattr(
            shutter, "covering_type", "Unknown"
        )

        temperature_room_id = getattr(
            shutter, "room_with_temperature_sensor", None
        )
        if temperature_room_id not in (None, 0, "", "0"):
            try:
                temperature_room = self._data.wiserhub.rooms.get_by_id(
                    int(temperature_room_id)
                )
            except (TypeError, ValueError):
                temperature_room = None
            if temperature_room is not None:
                attrs["room_temperature_name"] = temperature_room.name
        return normalize_wiser_attributes(attrs)

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the respect seasonal comfort on."""
        shutter = self._data.wiserhub.devices.get_by_id(self._shutter_id)
        if shutter is None:
            return False
        await shutter.set_respect_seasonal_comfort(True)
        await self.async_force_update()
        return True

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the respect seasonal comfort off."""
        shutter = self._data.wiserhub.devices.get_by_id(self._shutter_id)
        if shutter is None:
            return False
        await shutter.set_respect_seasonal_comfort(False)
        await self.async_force_update()
        return True

class WiserInteractsRoomClimateSwitch(WiserSwitch):
    """Shutter Respect Summer Comfort Class."""

    def __init__(
        self,
        data,
        device_id,
        name,
        is_threshold: bool = False,
        ancillary_sensor_id: int = 0,
        ancillary_sensor_type: str | None = None,
    ) -> None:
        """Initialize the sensor."""
        self._name = name
        self._device_id = device_id
        self._is_threshold = is_threshold
        self._ancillary_sensor_id = ancillary_sensor_id
        self._ancillary_sensor_type = ancillary_sensor_type
        super().__init__(data, name, "", "interactsroomclimate", "mdi:sofa")
        if ancillary_sensor_type:
            self._attr_translation_key = {
                "Humidity": "humidity_interacts_with_room_climate",
                "Temperature": "temperature_interacts_with_room_climate",
                "LightLevel": "illuminance_interacts_with_room_climate",
            }.get(ancillary_sensor_type, "sensor_interacts_with_room_climate")
            if self._attr_translation_key == "sensor_interacts_with_room_climate":
                self._attr_translation_placeholders = {
                    "sensor": ancillary_sensor_type.capitalize()
                }
        else:
            self._attr_translation_key = "interacts_with_room_climate"
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a name-independent unique ID."""
        entity_type = "interacts_with_room_climate"
        if self._ancillary_sensor_type:
            entity_type = (
                f"{self._ancillary_sensor_type.lower()}_"
                f"interacts_with_room_climate_{self._ancillary_sensor_id}"
            )
        return get_physical_entity_unique_id(
            self._data, "switch", self._device_id, entity_type
        )

    @property
    def is_on(self) -> bool:
        """Return the state of the entity."""
        if self._is_threshold:
            for th_sensor in self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).threshold_sensors:
                if th_sensor.id == self._ancillary_sensor_id:
                    return th_sensor.interacts_with_room_climate
        else:
            return self._device.interacts_with_room_climate
        return False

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

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn the respect summer comfort on."""
        if self._is_threshold:
            for th_sensor in self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).threshold_sensors:
                if th_sensor.id == self._ancillary_sensor_id:
                    await th_sensor.set_interacts_with_room_climate(True)
                    await self.async_force_update()
                    return True
        else:
            await self._device.set_interacts_with_room_climate(True)
        return False

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn the respect summer comfort off."""
        if self._is_threshold:
            for th_sensor in self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).threshold_sensors:
                if th_sensor.id == self._ancillary_sensor_id:
                    await th_sensor.set_interacts_with_room_climate(False)
                    await self.async_force_update()
                    return True
        else:
            await self._device.set_interacts_with_room_climate(False)
        return False


class WiserHWClimateManualHeatSwitch(WiserSwitch):
    """Class for HW Climate Manual Heating Switch."""

    def __init__(
        self,
        data,
        device_id,
        name,
    ) -> None:
        """Initialize the sensor."""
        self._name = name
        self._device_id = device_id
        self._hotwater = data.wiserhub.hotwater
        super().__init__(data, name, "", "hwclimatemanualheat", "mdi:sofa")

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._hotwater = self._data.wiserhub.hotwater
        self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        """Return the state of the entity."""
        return self._hotwater.manual_heat

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._hotwater.id, "Hot Water"),
            "identifiers": {
                (DOMAIN, get_identifier(self._data, self._hotwater.id, "hot_water"))
            },
            "manufacturer": MANUFACTURER,
            "model": HOT_WATER.title(),
            **get_hub_via_device_info(self._data),
        }

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn on hw climate manual heat."""
        await self._data.wiserhub.hotwater.set_manual_heat(True)
        await self.async_force_update()

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn off hw climate manual heat."""
        await self._data.wiserhub.hotwater.set_manual_heat(False)
        await self.async_force_update()


class WiserHotWaterSwitch(WiserSwitch):
    """Class for Hot Water on/off switch, reflecting the true on/off state."""

    def __init__(
        self,
        data,
        device_id,
        name,
    ) -> None:
        """Initialize the sensor."""
        self._name = name
        self._device_id = device_id
        self._hotwater = data.wiserhub.hotwater
        super().__init__(data, name, "", "hotwater", "mdi:water-boiler")

    @callback
    def _handle_coordinator_update(self) -> None:
        """Async Update to HA."""
        super()._handle_coordinator_update()
        self._hotwater = self._data.wiserhub.hotwater
        self.async_write_ha_state()

    @property
    def is_on(self) -> bool:
        """Return the state of the entity."""
        return self._hotwater.current_state == "On"

    @property
    def extra_state_attributes(self):
        """Expose hot-water boost and assigned schedule details."""
        is_boosted = self._hotwater.is_boosted
        attrs = {
            "is_boosted": is_boosted,
            "schedule_id": self._hotwater.schedule_id,
        }
        if is_boosted and (boost_end := self._hotwater.boost_end_time) is not None:
            attrs["boost_end"] = boost_end.astimezone(dt.UTC)
        if schedule := self._hotwater.schedule:
            attrs["schedule_name"] = schedule.name
            if next_entry := schedule.next:
                attrs["next_day_change"] = get_schedule_change_date(next_entry.datetime)
                attrs["next_schedule_change"] = str(next_entry.time)
                attrs["next_schedule_datetime"] = str(next_entry.datetime)
                attrs["next_schedule_state"] = next_entry.setting
        return normalize_wiser_attributes(attrs)

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._hotwater.id, "Hot Water"),
            "identifiers": {
                (DOMAIN, get_identifier(self._data, self._hotwater.id, "hot_water"))
            },
            "manufacturer": MANUFACTURER,
            "model": HOT_WATER.title(),
            **get_hub_via_device_info(self._data),
        }

    @hub_error_handler
    async def async_turn_on(self, **kwargs):
        """Turn hot water on."""
        await self._data.wiserhub.hotwater.override_state("On")
        await self.async_force_update()

    @hub_error_handler
    async def async_turn_off(self, **kwargs):
        """Turn hot water off."""
        await self._data.wiserhub.hotwater.override_state("Off")
        await self.async_force_update()
