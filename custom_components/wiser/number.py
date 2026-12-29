"""Wiser temperature and light configuration numbers."""

from __future__ import annotations

import asyncio
import logging

from .const import DATA, DOMAIN
from .entity import WiserEntityMixin, add_wiser_entities
from .helpers import (
    get_device_name,
    get_hub_device_info,
    get_hub_via_device_info,
    get_identifier,
    get_light_translation_context,
    get_physical_entity_unique_id,
    get_unique_id,
    hub_error_handler,
)
from .shutter_comfort import sync_shutter_comfort_entities

from aioWiserHeatAPI.wiserhub import TEMP_MINIMUM, TEMP_MAXIMUM

from awesomeversion import AwesomeVersion
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant, callback
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import CoordinatorEntity

HA_VERSION_OBJ = AwesomeVersion(HA_VERSION)
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, config_entry, async_add_entities):
    """Set up Wiser climate device."""
    data = hass.data[DOMAIN][config_entry.entry_id][DATA]  # Get Handler
    wiser_numbers = []

    _LOGGER.debug("Setting up Away Mode setpoint setter")
    wiser_numbers.extend(
        [WiserAwayModeTempNumber(data, "Away Mode Target Temperature")]
    )

    # add discomfort indoor and outdoor temperatures
    _LOGGER.debug(" v2 hub Setting up Discomfort temperatures setter")
    if data.wiserhub.system.hardware_generation >= 2:
        wiser_numbers.extend(
            [
                WiserDiscomfortIndoorTempNumber(data, "Indoor Discomfort Temperature"),
                WiserDiscomfortOutdoorTempNumber(
                    data, "Outdoor Discomfort Temperature"
                ),
            ]
        )

    # Add min, max and offset for any heating actuator floor temp sensors
    for heating_actuator in [
        heating_actuator
        for heating_actuator in data.wiserhub.devices.heating_actuators.all
        if heating_actuator.floor_temperature_sensor
        and heating_actuator.floor_temperature_sensor.sensor_type != "Not_Fitted"
    ]:
        wiser_numbers.extend(
            [
                WiserFloorTempSensorNumber(
                    data, heating_actuator, "temperature_offset"
                ),
            ],
        )

    # Add power on level for v2 hub
    if data.wiserhub.devices.lights.count > 0:
        for light in data.wiserhub.devices.lights.all:
            if (
                light.is_dimmable
                and light.is_power_on_behaviour_supported
            ):
                wiser_numbers.extend(
                    [WiserPowerOnLevelNumber(data, light.light_id)]
                )

    sync_shutter_comfort_entities(
        hass, config_entry, data, wiser_numbers, "number"
    )
    add_wiser_entities(data, "number", async_add_entities, wiser_numbers)


class WiserAwayModeTempNumber(WiserEntityMixin, CoordinatorEntity, NumberEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "away_mode_target_temperature"

    def __init__(self, coordinator, name) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._name = name
        self._value = self._data.wiserhub.system.away_mode_target_temperature

        # Support prior to 2022.7.0 Versions without deprecation warning
        if HA_VERSION_OBJ < "2022.7.0":
            self._attr_min_value = self.native_min_value
            self._attr_max_value = self.native_max_value
            self._attr_value = self._data.wiserhub.system.away_mode_target_temperature
            self.set_value = self.set_native_value

        _LOGGER.debug(f"{self._data.wiserhub.system.name} {self._name} initialise")

    async def async_force_update(self, delay: int = 0):
        _LOGGER.debug(f"Hub update initiated by {self._name}")
        if delay:
            await asyncio.sleep(delay)
        await self._data.async_refresh()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._name} updating")
        self._value = self._data.wiserhub.system.away_mode_target_temperature
        # Support prior to 2022.7.0 Versions without deprecation warning
        if hasattr(self, "_attr_value"):
            self._attr_value = self._data.wiserhub.system.away_mode_target_temperature

        self.async_write_ha_state()

    @property
    def native_min_value(self) -> float:
        """Return the minimum value."""
        return TEMP_MINIMUM

    @property
    def native_max_value(self) -> float:
        """Return the maximum value."""
        return TEMP_MAXIMUM

    @property
    def native_step(self) -> float:
        return 0.5

    @property
    def mode(self) -> NumberMode:
        """Return the mode of the entity."""
        return NumberMode.AUTO

    @property
    def icon(self):
        """Icon for device"""
        return "mdi:thermometer-low"

    @property
    def unique_id(self):
        legacy_name = get_device_name(self._data, 0, self._name)
        return get_unique_id(self._data, "system", "number", legacy_name)

    @property
    def device_info(self):
        """Return device specific attributes."""
        return get_hub_device_info(self._data)

    @property
    def native_value(self):
        """Return device value"""
        return self._value

    @hub_error_handler
    async def async_set_native_value(self, value: float) -> None:
        """Set new value."""
        _LOGGER.debug(f"Setting {self._name} to {value}C")
        await self._data.wiserhub.system.set_away_mode_target_temperature(value)
        await self.async_force_update()


class WiserFloorTempSensorNumber(WiserEntityMixin, CoordinatorEntity, NumberEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "floor_temperature_offset"

    def __init__(self, coordinator, actuator, device_type) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._actuator = actuator
        self._name = device_type
        self._value = getattr(self._actuator.floor_temperature_sensor, self._name)

        # Support prior to 2022.7.0 Versions without deprecation warning
        if HA_VERSION_OBJ < "2022.7.0":
            self._attr_min_value = self.native_min_value
            self._attr_max_value = self.native_max_value
            self._attr_value = self._data.wiserhub.system.away_mode_target_temperature
            self.set_value = self.set_native_value

        _LOGGER.debug(f"{self._data.wiserhub.system.name} {self._name} initialise")

    async def async_force_update(self, delay: int = 0):
        _LOGGER.debug(f"Hub update initiated by {self._name}")
        if delay:
            await asyncio.sleep(delay)
        await self._data.async_refresh()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._name} updating")
        self._value = getattr(self._actuator.floor_temperature_sensor, self._name)
        # Support prior to 2022.7.0 Versions without deprecation warning
        if hasattr(self, "_attr_value"):
            self._attr_value = getattr(
                self._actuator.floor_temperature_sensor, self._name
            )

        self.async_write_ha_state()

    @property
    def native_min_value(self) -> float:
        """Return the minimum value."""
        return -9

    @property
    def native_max_value(self) -> float:
        """Return the maximum value."""
        return 9

    @property
    def native_step(self) -> float:
        return 1

    @property
    def mode(self) -> NumberMode:
        """Return the mode of the entity."""
        return NumberMode.AUTO

    @property
    def icon(self):
        """Icon for device"""
        return "mdi:thermometer-low"

    @property
    def unique_id(self):
        return get_physical_entity_unique_id(
            self._data,
            "number",
            self._actuator.id,
            "floor_temperature_offset",
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._actuator.id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._actuator.id))},
            **get_hub_via_device_info(self._data),
        }

    @property
    def native_value(self):
        """Return device value"""
        return self._value

    @hub_error_handler
    async def async_set_native_value(self, value: float) -> None:
        """Set new value."""
        _LOGGER.debug(f"Setting {self._name} to {value}C")
        await self._actuator.floor_temperature_sensor.set_temperature_offset(value)
        await self.async_force_update()


class WiserDiscomfortIndoorTempNumber(
    WiserEntityMixin, CoordinatorEntity, NumberEntity
):
    _attr_has_entity_name = True
    _attr_translation_key = "indoor_discomfort_temperature"

    def __init__(self, coordinator, name) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._name = name
        self._value = self._data.wiserhub.system.indoor_discomfort_temperature

        # Support prior to 2022.7.0 Versions without deprecation warning
        if HA_VERSION_OBJ < "2022.7.0":
            self._attr_min_value = self.native_min_value
            self._attr_max_value = self.native_max_value
            self._attr_value = self._data.wiserhub.system.indoor_discomfort_temperature
            self.set_value = self.set_native_value

        _LOGGER.debug(f"{self._data.wiserhub.system.name} {self._name} initialise")

    async def async_force_update(self, delay: int = 0):
        _LOGGER.debug(f"Hub update initiated by {self._name}")
        if delay:
            await asyncio.sleep(delay)
        await self._data.async_refresh()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._name} updating")
        self._value = self._data.wiserhub.system.indoor_discomfort_temperature
        # Support prior to 2022.7.0 Versions without deprecation warning
        if hasattr(self, "_attr_value"):
            self._attr_value = self._data.wiserhub.system.indoor_discomfort_temperature
        self.async_write_ha_state()

    @property
    def native_min_value(self) -> float:
        """Return the minimum value."""
        return 20.0

    @property
    def native_max_value(self) -> float:
        """Return the maximum value."""
        return 30.0

    @property
    def native_step(self) -> float:
        return 0.5

    @property
    def mode(self) -> NumberMode:
        """Return the mode of the entity."""
        return NumberMode.AUTO

    @property
    def icon(self):
        """Icon for device"""
        return "mdi:home-thermometer"

    @property
    def unique_id(self):
        legacy_name = get_device_name(self._data, 0, self._name)
        return get_unique_id(self._data, "system", "number", legacy_name)

    @property
    def device_info(self):
        """Return device specific attributes."""
        return get_hub_device_info(self._data)

    @property
    def native_value(self):
        """Return device value"""
        return self._value

    async def async_set_native_value(self, value: float) -> None:
        """Set new value."""
        _LOGGER.debug(f"Setting {self._name} to {value}C")
        await self._data.wiserhub.system.set_indoor_discomfort_temperature(value)
        await self.async_force_update()


class WiserDiscomfortOutdoorTempNumber(
    WiserEntityMixin, CoordinatorEntity, NumberEntity
):
    _attr_has_entity_name = True
    _attr_translation_key = "outdoor_discomfort_temperature"

    def __init__(self, coordinator, name) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._name = name
        self._value = self._data.wiserhub.system.outdoor_discomfort_temperature

        # Support prior to 2022.7.0 Versions without deprecation warning
        if HA_VERSION_OBJ < "2022.7.0":
            self._attr_min_value = self.native_min_value
            self._attr_max_value = self.native_max_value
            self._attr_value = self._data.wiserhub.system.outdoor_discomfort_temperature
            self.set_value = self.set_native_value

        _LOGGER.debug(f"{self._data.wiserhub.system.name} {self._name} initialise")

    async def async_force_update(self, delay: int = 0):
        _LOGGER.debug(f"Hub update initiated by {self._name}")
        if delay:
            await asyncio.sleep(delay)
        await self._data.async_refresh()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._name} updating")
        self._value = self._data.wiserhub.system.outdoor_discomfort_temperature
        # Support prior to 2022.7.0 Versions without deprecation warning
        if hasattr(self, "_attr_value"):
            self._attr_value = self._data.wiserhub.system.outdoor_discomfort_temperature
        self.async_write_ha_state()

    @property
    def native_min_value(self) -> float:
        """Return the minimum value."""
        return 20.0

    @property
    def native_max_value(self) -> float:
        """Return the maximum value."""
        return 32.0

    @property
    def native_step(self) -> float:
        return 0.5

    @property
    def mode(self) -> NumberMode:
        """Return the mode of the entity."""
        return NumberMode.AUTO

    @property
    def icon(self):
        """Icon for device"""
        return "mdi:home-thermometer"

    @property
    def unique_id(self):
        legacy_name = get_device_name(self._data, 0, self._name)
        return get_unique_id(self._data, "system", "number", legacy_name)

    @property
    def device_info(self):
        """Return device specific attributes."""
        return get_hub_device_info(self._data)

    @property
    def native_value(self):
        """Return device value"""
        return self._value

    async def async_set_native_value(self, value: float) -> None:
        """Set new value."""
        _LOGGER.debug(f"Setting {self._name} to {value}C")
        await self._data.wiserhub.system.set_outdoor_discomfort_temperature(value)
        await self.async_force_update()


class WiserPowerOnLevelNumber(WiserEntityMixin, CoordinatorEntity, NumberEntity):
    """Configure the power-on brightness of one dimmer channel."""

    _attr_has_entity_name = True
    _attr_translation_key = "power_on_level"
    _attr_native_unit_of_measurement = "%"

    def __init__(self, coordinator, light_id) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._light_id = light_id
        self._name = light_id
        self._light = self._data.wiserhub.devices.lights.get_by_light_id(light_id)
        self._device_id = self._light.id
        self._attr_translation_key, self._attr_translation_placeholders = (
            get_light_translation_context(coordinator, self._light, "power_on_level")
        )
        self._value = self._light.power_on_level

        _LOGGER.debug(f"{self._light.name} {self._name} initialise")

    async def async_force_update(self, delay: int = 0):
        _LOGGER.debug(f"Hub update initiated by {self._name}")
        if delay:
            await asyncio.sleep(delay)
        await self._data.async_refresh()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._name} updating")
        self._light = self._data.wiserhub.devices.lights.get_by_light_id(
            self._light_id
        )
        self._value = self._light.power_on_level
        self.async_write_ha_state()

    @property
    def native_min_value(self) -> int:
        """Return the minimum value."""
        return 0

    @property
    def native_max_value(self) -> int:
        """Return the maximum value."""
        return 100

    @property
    def native_step(self) -> float:
        """Use whole percentage steps."""
        return 1

    @property
    def mode(self) -> NumberMode:
        """Return the mode of the entity."""
        return NumberMode.AUTO

    @property
    def unique_id(self):
        """Return a stable per-channel identifier."""
        return get_physical_entity_unique_id(
            self._data,
            "number",
            self._light_id,
            "power_on_level",
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            **get_hub_via_device_info(self._data),
        }

    @property
    def native_value(self):
        """Return device value"""
        return self._value

    @hub_error_handler
    async def async_set_native_value(self, value: float) -> None:
        """Set a whole percentage without sending malformed values to the hub."""
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0 <= value <= 100
            or int(value) != value
        ):
            if (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and not 0 <= value <= 100
            ):
                raise HomeAssistantError(
                    # Value is outside 0–100: reuse HA's native number range error.
                    translation_domain="number",
                    translation_key="out_of_range",
                    translation_placeholders={
                        "value": str(value),
                        "entity_id": str(getattr(self, "entity_id", "")),
                        "min_value": "0",
                        "max_value": "100",
                    },
                )
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="power_on_level_integer_required",  # Whole percentage required, from 0 to 100.
            )
        level = int(value)

        _LOGGER.debug(f"Setting {self._name} to {level}%")
        set_power_on_level = getattr(self._light, "set_power_on_level", None)
        if set_power_on_level is not None:
            result = await set_power_on_level(level)
        else:
            result = await self._light._send_command({"PowerOnLevel": level})

        if result is False:
            # The Wiser API did not confirm the light's power-on level update.
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_update_rejected",
            )
        await self.async_force_update()
