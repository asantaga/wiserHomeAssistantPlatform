"""Binary sensors."""

import logging

from aioWiserHeatAPI.const import TEXT_UNKNOWN

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .circuit_state import (
    heating_channel_context,
    heating_channel_is_available,
    heating_channel_output_state,
    hot_water_output_state,
    output_state_is_on,
)
from .const import (
    CONF_OPENTHERM_SENSORS,
    DATA,
    DOMAIN,
    HOT_WATER,
    MANUFACTURER,
    ROOM,
)
from .entity import WiserEntityMixin
from .helpers import (
    active_wiser_rooms,
    get_device_name,
    get_hub_device_info,
    get_hub_via_device_info,
    get_identifier,
    get_legacy_unique_id,
    get_light_binary_sensor_unique_id,
    get_light_translation_context,
    get_physical_entity_unique_id,
    get_room_entity_unique_id,
    get_unique_id,
    get_uuid_unique_id,
    normalize_wiser_attributes,
)
from .optional_entities import sync_optional_entities
from .shutter_comfort import sync_shutter_comfort_entities
from .opentherm import (
    OPENTHERM_BINARY_SENSOR_KEYS,
    OPENTHERM_DIAGNOSTIC_SENSOR_KEYS,
    OPENTHERM_SLAVE_STATUS_BITS,
    detected_opentherm_sensor_keys,
    opentherm_sensor_value,
    opentherm_sensor_is_enabled,
)
from .opentherm_detection import opentherm_is_detected

_LOGGER = logging.getLogger(__name__)

SUMMER_DISCOMFORT_PREVENTION = "Summer Discomfort Prevention"
SUMMER_COMFORT_AVAILABLE = "Summer Comfort Available"
RMB_FOLLOW_SMART = "RMB Follow Smart"
PCM_DEVICE_LIMIT_REACHED = "PCM Device Limit Reached"
PCM_ONLINE = "PCM Online"
CAN_ACTIVATE_PCM = "Can Activate PCM"
SUMMER_COMFORT_BINARY_SENSOR_TYPES = (
    SUMMER_DISCOMFORT_PREVENTION,
    SUMMER_COMFORT_AVAILABLE,
)
CIRCUIT_HEATING = "heating"
CIRCUIT_HOT_WATER = "hot_water"


def _entity_translation_key(name: str) -> str:
    """Return the stable translation key for a fixed Wiser entity label."""
    return name.lower().replace(" ", "_")


def _supports_v2_system_property(data, property_name: str) -> bool:
    """Return whether the hub supplies a second-generation system property."""
    if data.hub_version < 2:
        return False
    return getattr(data.wiserhub.system, property_name, None) is not None


def _supports_summer_discomfort_prevention(data) -> bool:
    """Return whether the hub supplies summer-discomfort data."""
    return _supports_v2_system_property(
        data, "summer_discomfort_prevention"
    )


def _supports_summer_comfort_available(data) -> bool:
    """Return whether the hub supplies summer-comfort availability data."""
    return _supports_v2_system_property(
        data, "summer_comfort_available"
    )


def _supports_pcm_binary_sensor(data) -> bool:
    """Return whether the hub supplies PCM system data."""
    if data.hub_version < 2:
        return False
    return getattr(data.wiserhub.system, "pcm_version", TEXT_UNKNOWN) not in (
        None,
        TEXT_UNKNOWN,
    )

def _supports_rmb_follow_smart(data) -> bool:
    """Return whether the hub supplies RMB follow smart data."""
    if data.hub_version < 2:
        return False
    return getattr(data.wiserhub.system, "rmb_follow_smart", None) is not None
    

def _requires_v2_entity_cleanup(data) -> bool:
    """Return whether the hub is definitively unable to support V2 entities."""
    return data.hub_version < 2


def _disable_unsupported_v2_entities(
    hass: HomeAssistant, config_entry_id: str, data, sensor_types
) -> None:
    """Disable V2-only registry entries while preserving their IDs and history."""
    registry = er.async_get(hass)
    legacy_hub_name = data.wiserhub.system.name.replace("WiserHeat", "HeatHub")
    for sensor_type in sensor_types:
        unique_id = get_uuid_unique_id(
            get_legacy_unique_id(
                data,
                "sensor",
                sensor_type,
                f"{legacy_hub_name} {sensor_type}",
            )
        )
        entity_id = registry.async_get_entity_id("binary_sensor", DOMAIN, unique_id)
        if entity_id is not None:
            entry = registry.async_get(entity_id)
            if (
                entry
                and entry.config_entry_id == config_entry_id
                and entry.disabled_by is None
            ):
                registry.async_update_entity(
                    entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
                )


def _supports_energy_management_property(data, key):
    """Distinguish actual reported flags from the API's false defaults."""
    if data.hub_version < 2:
        return False
    raw = getattr(data.wiserhub, "raw_hub_data", None)
    if isinstance(raw, dict):
        domain = raw.get("Domain")
        system = domain.get("System") if isinstance(domain, dict) else None
        if not isinstance(system, dict):
            return False
        raw_key = {
            "pcm_device_limit_reached": "PCMDeviceLimitReached",
            "pcm_online": "PCMOnline",
            "can_activate_pcm": "CanActivatePCM",
            "rmb_follow_smart": "RMBFollowSmart",
        }[key]
        return isinstance(system.get(raw_key), bool)
    # Compatibility with API versions that do not expose a raw snapshot.
    if key.startswith("pcm_") or key == "can_activate_pcm":
        return _supports_pcm_binary_sensor(data) and _supports_v2_system_property(data, key)
    return _supports_rmb_follow_smart(data)


def _energy_management_binary_sensors(hass, config_entry, data):
    """Keep optional entities registered and enable newly reported capabilities."""
    entities = [
        WiserPCMDeviceLimitReached(data, 0, PCM_DEVICE_LIMIT_REACHED),
        WiserPCMOnline(data, 0, PCM_ONLINE),
        WiserCanActivatePCM(data, 0, CAN_ACTIVATE_PCM),
        WiserRMBFollowSmart(data, 0, RMB_FOLLOW_SMART),
    ]
    supported = set()

    @callback
    def sync_support():
        if getattr(data, "last_update_success", True):
            supported.update(
                entity._attr_translation_key for entity in entities
                if _supports_energy_management_property(data, entity._attr_translation_key)
            )
        sync_optional_entities(
            hass, config_entry, entities, "binary_sensor",
            lambda entity: entity._attr_translation_key in supported,
            remember_support=True,
        )

    sync_support()

    @callback
    def enable_new_capabilities():
        if not getattr(data, "last_update_success", True):
            return
        if any(
            entity._attr_translation_key not in supported
            and _supports_energy_management_property(data, entity._attr_translation_key)
            for entity in entities
        ):
            sync_support()

    config_entry.async_on_unload(data.async_add_listener(enable_new_capabilities))
    return entities


async def async_setup_entry(hass: HomeAssistant, config_entry, async_add_entities):
    """Set up Wiser climate device."""
    data = hass.data[DOMAIN][config_entry.entry_id][DATA]  # Get Handler

    binary_sensors = []

    opentherm = getattr(data.wiserhub.system, "opentherm", None)
    if opentherm_is_detected(config_entry, opentherm):
        configured_sensors = config_entry.options.get(CONF_OPENTHERM_SENSORS)
        binary_sensors.extend(
            WiserOpenThermAttributeBinarySensor(data, key)
            for key in detected_opentherm_sensor_keys(opentherm)
            if key in OPENTHERM_BINARY_SENSOR_KEYS
            and (
                opentherm_sensor_is_enabled(configured_sensors, key)
                or (
                    key == "flame_active"
                    and opentherm_sensor_is_enabled(
                        configured_sensors, "flame_statistics"
                    )
                )
            )
        )

    if _supports_summer_discomfort_prevention(data):
        binary_sensors.append(
            WiserSummerDiscomfortPrevention(
                data, 0, SUMMER_DISCOMFORT_PREVENTION
            )
        )

    if _supports_summer_comfort_available(data):
        binary_sensors.append(
            WiserSummerComfortAvailable(data, 0, SUMMER_COMFORT_AVAILABLE)
        )

    binary_sensors.extend(_energy_management_binary_sensors(hass, config_entry, data))
    # Heating and hot water circuit running sensors
    if data.wiserhub.heating_channels:
        for heating_channel in data.wiserhub.heating_channels.all:
            binary_sensors.append(
                WiserCircuitActiveBinarySensor(
                    data, CIRCUIT_HEATING, heating_channel.id
                )
            )
    if data.wiserhub.hotwater:
        binary_sensors.append(
            WiserCircuitActiveBinarySensor(data, CIRCUIT_HOT_WATER)
        )

    if _requires_v2_entity_cleanup(data):
        _disable_unsupported_v2_entities(
            hass,
            config_entry.entry_id,
            data,
            SUMMER_COMFORT_BINARY_SENSOR_TYPES,
        )

    # Smoke alarm sensors
    for device in data.wiserhub.devices.smokealarms.all:
        binary_sensors.extend(
            [
                WiserSmokeAlarm(data, device.id, "Smoke Alarm"),
                WiserHeatAlarm(data, device.id, "Heat Alarm"),
                WiserTamperAlarm(data, device.id, "Tamper Alarm"),
                WiserFaultWarning(data, device.id, "Fault Warning"),
                WiserRemoteAlarm(data, device.id, "Remote Alarm"),
                WiserBatteryDefect(data, device.id, "Battery Defect"),
                WiserACMains(data, device.id, "AC Mains"),
                WiserTestMode(data, device.id, "Test Mode"),
                WiserHushMode(data, device.id, "Hush Mode"),
            ]
        )

    # Equipments sensors
    for device in data.wiserhub.devices.all:
        if hasattr(device, "equipment") and device.equipment:
            binary_sensors.extend(
                [
                    WiserEquipment(data, device.id, "Controllable", "equipment"),
                    WiserEquipment(data, device.id, "PCM Mode", "equipment"),
                ]
            )

    # Room binary sensors
    for room in active_wiser_rooms(data):
        binary_sensors.extend(
            [
                WiserRoomWindow(data, room.id, "Window Detection Active"),
#                WiserRoomWindow(data, room.id, "Window State"),
            ]
        )

    # Light sensors
    for device in data.wiserhub.devices.lights.all:
        # Key by the unique per-channel light_id, not device.id: multi-gang
        # dimmers (2GANG/DIMMER/2) share one device id across their channels,
        # so the second channel's sensors would collide on unique_id and be
        # dropped.
        binary_sensors.extend(
            [
                WiserStateIsDimmable(data, device.light_id, "Is Dimmable"),
                WiserStateIsDimmable(
                    data, device.light_id, "Is LED Indicator Supported"
                ),
                WiserStateIsDimmable(
                    data, device.light_id, "Is Output Mode Supported"
                ),
                WiserStateIsDimmable(
                    data, device.light_id, "Is Power On Behaviour Supported"
                ),
            ]
        )

    # Shutter binary sensors
    for device in data.wiserhub.devices.shutters.all:
        binary_sensors.extend(
            [
                WiserStateIsTiltSupported(data, device.id, "Is Tilt Supported"),
                WiserStateIsOpen(data, device.id, "Is Open"),
                WiserStateIsClosed(data, device.id, "Is Closed"),
            ]
        )

    # Binary sensors active
    for device in data.wiserhub.devices.binary_sensor.all:
        binary_sensors.extend(
            [
                #BaseBinarySensor(data, device.id, "Active"),
                WiserStateActive(data, device.id, "Active"),
            ]
        )

    sync_shutter_comfort_entities(
        hass, config_entry, data, binary_sensors, "binary_sensor"
    )
    async_add_entities(binary_sensors, True)


class BaseBinarySensor(WiserEntityMixin, CoordinatorEntity, BinarySensorEntity):
    """Base binary sensor class."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator, device_id=0, sensor_type="", device_data_key: str = ""
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._device = self._data.wiserhub.devices.get_by_id(device_id)
        self._device_id = device_id
        self._device_name = None
        self._sensor_type = sensor_type
        self._attr_translation_key = _entity_translation_key(sensor_type)
        self._device_data_key = device_data_key

        _LOGGER.info(
            f"{self._data.wiserhub.system.name} {self._sensor_type} initialise"
        )

        if device_data_key and hasattr(self._device, device_data_key):
            self._state = getattr(
                getattr(self._device, device_data_key),
                self._sensor_type.replace(" ", "_").lower(),
            )
        else:
            self._state = getattr(
                self._device, self._sensor_type.replace(" ", "_").lower()
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._sensor_type} device update requested")
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        if self._device_data_key and hasattr(self._device, self._device_data_key):
            self._state = getattr(
                getattr(self._device, self._device_data_key),
                self._sensor_type.replace(" ", "_").lower(),
            )
        else:
            self._state = getattr(
                self._device, self._sensor_type.replace(" ", "_").lower()
            )

        self.async_write_ha_state()

    @property
    def is_on(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self):
        """Return a name-independent unique ID."""
        return get_physical_entity_unique_id(
            self._data, "binary_sensor", self._device_id, self._sensor_type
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


class WiserOpenThermAttributeBinarySensor(
    WiserEntityMixin, CoordinatorEntity, BinarySensorEntity
):
    """An opt-in boolean OpenTherm attribute."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, sensor_key) -> None:
        super().__init__(coordinator)
        self._data = coordinator
        self._sensor_key = sensor_key
        self._state = None
        try:
            value = opentherm_sensor_value(
                self._data.wiserhub.system.opentherm, self._sensor_key
            )
            self._state = value if isinstance(value, bool) else None
        except (AttributeError, KeyError, TypeError):
            pass
        self._attr_translation_key = sensor_key
        if sensor_key in OPENTHERM_DIAGNOSTIC_SENSOR_KEYS:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if sensor_key in OPENTHERM_SLAVE_STATUS_BITS:
            self._attr_device_class = (
                BinarySensorDeviceClass.PROBLEM
                if sensor_key in {"boiler_fault", "diagnostic_event"}
                else BinarySensorDeviceClass.RUNNING
            )

    @property
    def available(self):
        # Keep the entity during outages without exposing stale boiler state.
        opentherm = self._data.wiserhub.system.opentherm
        return (
            super().available
            and opentherm is not None
            and opentherm.enabled
            and opentherm.connection_status == "Connected"
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        try:
            value = opentherm_sensor_value(
                self._data.wiserhub.system.opentherm, self._sensor_key
            )
            self._state = value if isinstance(value, bool) else None
        except (AttributeError, KeyError, TypeError):
            self._state = None
        self.async_write_ha_state()

    @property
    def is_on(self):
        return self._state

    @property
    def unique_id(self):
        return get_unique_id(
            self._data,
            "binary_sensor",
            f"opentherm_{self._sensor_key}",
            0,
        )

    @property
    def device_info(self):
        return get_hub_device_info(self._data)

    @property
    def icon(self):
        return "mdi:toggle-switch"


class SystemBinarySensor(WiserEntityMixin, CoordinatorEntity, BinarySensorEntity):
    """Base binary sensor class."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, device_id=0, sensor_type="") -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._device_name = None
        self._sensor_type = sensor_type
        self._attr_translation_key = _entity_translation_key(sensor_type)
        self._state = getattr(
            self._data.wiserhub.system,
            getattr(
                self,
                "_state_attribute",
                self._sensor_type.replace(" ", "_").lower(),
            ),
            None,
        )
        _LOGGER.debug(
            f"{self._data.wiserhub.system.name} {self._sensor_type} initialise"
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._sensor_type} device update requested")
        self._state = getattr(
            self._data.wiserhub.system,
            getattr(
                self,
                "_state_attribute",
                self._sensor_type.replace(" ", "_").lower(),
            ),
            None,
        )
        self.async_write_ha_state()

    @property
    def available(self):
        """Missing system readings are unavailable, rather than unknown."""
        return super().available and self._state is not None

    @property
    def is_on(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self):
        """Return uniqueid."""
        # Keep the historical "sensor" ID component for registry continuity
        # and compatibility with _disable_unsupported_v2_entities.
        legacy_hub_name = self._data.wiserhub.system.name.replace(
            "WiserHeat", "HeatHub"
        )
        legacy_name = f"{legacy_hub_name} {self._sensor_type}"
        return get_unique_id(
            self._data, "sensor", self._sensor_type, legacy_name
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return get_hub_device_info(self._data)


class RoomBinarySensor(WiserEntityMixin, CoordinatorEntity, BinarySensorEntity):
    """Base binary sensor class."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, room_id=0, sensor_type="") -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._room_id = room_id
        self._room = self._data.wiserhub.rooms.get_by_id(self._room_id)
        self._room_name = None
        self._sensor_type = sensor_type
        self._attr_translation_key = _entity_translation_key(sensor_type)
        self._state = getattr(self._room, self._sensor_type.replace(" ", "_").lower())
        _LOGGER.debug(
            f"{self._data.wiserhub.system.name} {self._sensor_type} initialise"
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._sensor_type} device update requested")
        self._room = self._data.wiserhub.rooms.get_by_id(self._room_id)
        self._state = getattr(self._room, self._sensor_type.replace(" ", "_").lower())
        self.async_write_ha_state()

    @property
    def is_on(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self):
        """Return uniqueid."""
        return get_room_entity_unique_id(
            self._data,
            self._room_id,
            f"binary_sensor_{self._attr_translation_key}",
        )

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._room_id, "room"),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._room_id, "room"))},
            "manufacturer": MANUFACTURER,
            "model": ROOM,
            "suggested_area": self._room.name,
            **get_hub_via_device_info(self._data),
        }


class WiserSmokeAlarm(BaseBinarySensor):
    """Smoke Alarm sensor."""

    _attr_device_class = BinarySensorDeviceClass.SMOKE

    @property
    def extra_state_attributes(self):
        """Return the state attributes of the battery."""
        attrs = {}
        attrs["led_brightness"] = self._device.led_brightness
        attrs["alarm_sound_mode"] = self._device.alarm_sound_mode
        attrs["alarm_sound_level"] = self._device.alarm_sound_level
        attrs["life_time"] = self._device.life_time
        attrs["hush_duration"] = self._device.hush_duration
        return normalize_wiser_attributes(attrs)


class WiserHeatAlarm(BaseBinarySensor):
    """Smoke Alarm sensor."""

    _attr_device_class = BinarySensorDeviceClass.HEAT


class WiserTamperAlarm(BaseBinarySensor):
    """Smoke Alarm sensor."""

    _attr_device_class = BinarySensorDeviceClass.TAMPER


class WiserFaultWarning(BaseBinarySensor):
    """Smoke Alarm sensor."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM


class WiserBatteryDefect(BaseBinarySensor):
    """Smoke Alarm battery defect sensor."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:battery-alert"


class WiserRemoteAlarm(BaseBinarySensor):
    """Smoke Alarm sensor."""


class WiserACMains(BaseBinarySensor):
    """Smoke alarm mains-power status sensor."""

    _attr_device_class = BinarySensorDeviceClass.POWER


class WiserTestMode(BaseBinarySensor):
    """Smoke alarm test-mode status sensor."""

    _attr_icon = "mdi:test-tube"


class WiserHushMode(BaseBinarySensor):
    """Smoke alarm hush-mode status sensor."""

    _attr_icon = "mdi:volume-off"


class WiserEquipment(BaseBinarySensor):
    """Binary sensor backed by optional equipment data."""

    @property
    def available(self) -> bool:
        """Return whether equipment data is currently available."""
        return (
            super().available
            and self._device is not None
            and getattr(self._device, "equipment", None) is not None
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh state without failing when equipment data is missing."""
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        equipment = getattr(self._device, "equipment", None)
        self._state = (
            getattr(equipment, self._sensor_type.replace(" ", "_").lower())
            if equipment is not None
            else None
        )
        self.async_write_ha_state()


class WiserCircuitActiveBinarySensor(
    WiserEntityMixin, CoordinatorEntity, BinarySensorEntity
):
    """Whether a heating channel or hot water circuit is active.

    Shares its on/off logic with the circuit text sensors in sensor.py.
    """

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator, circuit: str, channel_id: int = 0) -> None:
        """Initialise the circuit sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._circuit_type = circuit
        if circuit == CIRCUIT_HOT_WATER:
            self._circuit_id = self._data.wiserhub.hotwater.id
            self._attr_translation_key = "hot_water_circuit_active"
        else:
            self._circuit_id = channel_id
            if len(self._data.wiserhub.heating_channels.all) > 1:
                self._attr_translation_key = "heating_channel_active"
                self._attr_translation_placeholders = {"channel": str(channel_id)}
            else:
                self._attr_translation_key = "heating_active"
        self._state = self._read_state()

    def _circuit(self) -> object | None:
        """Return the current heating channel or hot water object, if any."""
        if self._circuit_type == CIRCUIT_HOT_WATER:
            return self._data.wiserhub.hotwater
        channels = self._data.wiserhub.heating_channels
        return channels.get_by_id(self._circuit_id) if channels else None

    def _read_state(self) -> bool | None:
        """Return whether the circuit is on, or None when unknown."""
        circuit = self._circuit()
        if circuit is None:
            return None
        if self._circuit_type == CIRCUIT_HOT_WATER:
            return output_state_is_on(hot_water_output_state(circuit))
        return output_state_is_on(
            heating_channel_output_state(
                circuit, **heating_channel_context(self._data)
            )
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh the circuit state."""
        self._state = self._read_state()
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Return False when the hub no longer reports the circuit."""
        if not super().available:
            return False
        circuit = self._circuit()
        if self._circuit_type == CIRCUIT_HOT_WATER:
            return circuit is not None
        return heating_channel_is_available(
            circuit, **heating_channel_context(self._data)
        )

    @property
    def is_on(self) -> bool | None:
        """Return whether the circuit is active."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a stable unique ID for the circuit."""
        entity_type = (
            "hot_water_active"
            if self._circuit_type == CIRCUIT_HOT_WATER
            else "heating_active"
        )
        return get_unique_id(
            self._data, "binary_sensor", entity_type, self._circuit_id
        )

    @property
    def device_info(self) -> dict:
        """Attach heating to the hub and hot water to its own device."""
        if self._circuit_type != CIRCUIT_HOT_WATER:
            return get_hub_device_info(self._data)
        return {
            "name": get_device_name(self._data, self._circuit_id, "Hot Water"),
            "identifiers": {
                (DOMAIN, get_identifier(self._data, self._circuit_id, "hot_water"))
            },
            "manufacturer": MANUFACTURER,
            "model": HOT_WATER.title(),
            **get_hub_via_device_info(self._data),
        }


## binary sensor of System

class WiserSummerDiscomfortPrevention(SystemBinarySensor):
    """Summer Discomfort Prevention sensor."""    
    _attr_device_class = BinarySensorDeviceClass.HEAT

    @property
    def extra_state_attributes(self):
        """Return the state attributes of Summer discomfort prevention."""
        attrs = {}
        attrs["indoor_discomfort_temperature"] = self._data.wiserhub.system.indoor_discomfort_temperature
        attrs["outdoor_discomfort_temperature"] = self._data.wiserhub.system.outdoor_discomfort_temperature
        return normalize_wiser_attributes(attrs)

class WiserSummerComfortAvailable(SystemBinarySensor):
    """Summer Comfort Available sensor."""
    _attr_icon = "mdi:sofa"
    _attr_device_class = BinarySensorDeviceClass.HEAT

class WiserEnergyManagementBinarySensor(SystemBinarySensor):
    """Require a live reported field, rather than an API default false value."""

    @property
    def available(self):
        return super().available and _supports_energy_management_property(
            self._data, self._attr_translation_key
        )


class WiserPCMDeviceLimitReached(WiserEnergyManagementBinarySensor):
    """PCM device limit reached sensor."""
    _attr_device_class = BinarySensorDeviceClass.POWER

    @property
    def extra_state_attributes(self):
        """Return the state attributes of PCM device limit reached sensor."""
        attrs = {}   
        attrs["pcm_version"] = self._data.wiserhub.system.pcm_version
        attrs["pcm_status"] = self._data.wiserhub.system.pcm_status
        attrs["can_activate_pcm"] = self._data.wiserhub.system.can_activate_pcm
        attrs["pcm_online"] = self._data.wiserhub.system.pcm_online                
        return normalize_wiser_attributes(attrs)


class WiserPCMOnline(WiserEnergyManagementBinarySensor):
    """PCM online status sensor."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY


class WiserCanActivatePCM(WiserEnergyManagementBinarySensor):
    """Whether PCM can be activated."""


class WiserRMBFollowSmart(WiserEnergyManagementBinarySensor):
    """RMB Reduce My Bill follow smart sensor."""
    _state_attribute = "rmb_follow_smart"


class WiserStateIsDimmable(BaseBinarySensor):
    """Light IsDimmable sensor."""

    _attr_icon = "mdi:lightbulb-on-40"

    def __init__(self, coordinator, light_id, sensor_type=""):
        """Initialize the sensor."""
        # Resolve by the unique per-channel light_id and take the (possibly
        # shared) physical device id from the light, so multi-gang dimmer
        # channels get distinct names/unique_ids while still grouping under one
        # device. BaseBinarySensor keys name/unique_id on the shared device id.
        self._light = coordinator.wiserhub.devices.lights.get_by_light_id(light_id)
        self._light_id = light_id
        super().__init__(coordinator, self._light.id, sensor_type)
        self._attr_translation_key, self._attr_translation_placeholders = (
            get_light_translation_context(
                coordinator, self._light, _entity_translation_key(sensor_type)
            )
        )

    @property
    def unique_id(self):
        """Return the per-channel light capability sensor unique ID."""
        return get_light_binary_sensor_unique_id(
            self._data, self._light, self._sensor_type
        )


class WiserStateIsTiltSupported(BaseBinarySensor):
    """Shutter Istilt supported  sensor."""


class WiserStateIsOpen(BaseBinarySensor):
    """Light IsDIs Open sensor."""

    _attr_device_class = BinarySensorDeviceClass.OPENING


class WiserStateIsClosed(BaseBinarySensor):
    """Report whether the shutter is closed without reversing opening states."""

    # OPENING defines on as open, whereas this sensor is on when closed.
    _attr_icon = "mdi:window-shutter"


## binary sensor of Room
class WiserRoomWindow(RoomBinarySensor):
    """Wiser window detection enabled state."""

#Windowdoor 
class WiserStateActive(BaseBinarySensor):
    """WindowDoor sensor."""

    @property
    def extra_state_attributes(self):
        """Return the state attributes of WindowDoor sensor."""
        attrs = {}   

        match self._data.wiserhub.devices.binary_sensor.get_by_id(
                self._device_id
            ).product_type:
            case ('WindowDoorSensor'):     
                if self._data.wiserhub.devices.binary_sensor.get_by_id(
                        self._device_id
                    ).type == "Door"  :   
                    attrs["device_class"] = BinarySensorDeviceClass.DOOR
                else:  
                    attrs["device_class"] = BinarySensorDeviceClass.WINDOW

                attrs["type"] = self._data.wiserhub.devices.binary_sensor.get_by_id(
                        self._device_id
                    ).type 
                
        return normalize_wiser_attributes(attrs)
