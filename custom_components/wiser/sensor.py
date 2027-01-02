"""
Sensor Platform Device for Wiser System.

https://github.com/asantaga/wiserHomeAssistantPlatform
Angelosantagata@gmail.com

"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import math

from aioWiserHeatAPI.const import TEXT_OFF, TEXT_ON, TEXT_UNKNOWN

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorStateClass,
    SensorEntity,
)
from homeassistant.const import (
    ATTR_BATTERY_LEVEL,
    EntityCategory,
    EntityStateAttribute,
    LIGHT_LUX,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfPower,
    UnitOfEnergy,
    UnitOfPressure,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from aioWiserHeatAPI.wiserhub import TEMP_MINIMUM, TEMP_OFF

from .circuit_state import (
    heating_channel_context,
    heating_channel_is_available,
    heating_channel_output_state,
    hot_water_output_state,
)
from .const import (
    CONF_DIAGNOSTIC_SENSORS,
    CONF_EQUIPMENT_SENSORS,
    CONF_OPENTHERM_SENSORS,
    DATA,
    DOMAIN,
    HOT_WATER,
    MANUFACTURER,
    SIGNAL_STRENGTH_ICONS,
    VERSION,
)
from .entity import WiserEntityMixin
from .helpers import (
    active_wiser_rooms,
    get_device_area_info,
    get_device_name,
    get_hub_device_info,
    get_hub_via_device_info,
    get_identifier,
    get_physical_entity_unique_id,
    get_room_entity_unique_id,
    get_schedule_change_date,
    get_unique_id,
    normalize_wiser_attributes,
    normalize_wiser_enum,
    room_has_climate,
    schedule_setpoint_room_ids,
)
from .opentherm import (
    OPENTHERM_BINARY_SENSOR_KEYS,
    OPENTHERM_DERIVED_SENSOR_KEYS,
    OPENTHERM_DIAGNOSTIC_SENSOR_KEYS,
    OPENTHERM_SENSOR_DEPENDENCIES,
    OPENTHERM_SENSOR_PATHS,
    detected_opentherm_sensor_keys,
    opentherm_sensor_value,
    opentherm_sensor_is_enabled,
    relative_modulation_level as _relative_modulation_level,
)
from .opentherm_detection import opentherm_is_detected
from .optional_entities import sync_optional_entities, track_optional_entities
from .tariffs import (
    TARIFF_SENSOR_KEYS,
    reported_tariff_sensor_keys,
    tariff_currency,
    tariff_hardware_supported,
    tariff_price_unit,
    tariff_schedule_data,
)
from .temperature import room_target_temperature

_LOGGER = logging.getLogger(__name__)

# Numeric Zigbee reception sensors created for every physical device.
DEVICE_RECEPTION_SENSOR_TYPES = ("signal_strength", "link_quality")

ON_OFF_STATES = {
    TEXT_ON: STATE_ON,
    TEXT_OFF: STATE_OFF,
}


def _battery_data_is_reported(device) -> bool:
    """Return whether the hub supplied usable battery data for a device."""
    battery = getattr(device, "battery", None)
    if battery is None:
        return False
    return (
        getattr(battery, "voltage", None) is not None
        or getattr(battery, "level", TEXT_UNKNOWN)
        not in (None, "", TEXT_UNKNOWN)
    )


def _is_button_panel(device) -> bool:
    """Return whether an API object represents a wireless button panel.

    A combined Schneider dimmer/button panel inherits the physical device's
    ``DimmableLight`` product type, so product_type cannot identify this API
    view reliably.
    """
    return hasattr(device, "number_of_gangs") and hasattr(device, "events")


OPENTHERM_TEMPERATURE_SENSOR_KEYS = frozenset(
    {
        "ch_flow_active_lower_setpoint",
        "ch_flow_active_upper_setpoint",
        "ch1_flow_setpoint",
        "ch2_flow_setpoint",
        "hw_flow_setpoint",
        "room_setpoint",
        "room_temperature",
        "ch_flow_temperature",
        "ch_return_temperature",
        "delta_t",
        "boiler_exhaust_temperature",
        "hw_temperature",
        "boiler_ch_setpoint",
        "boiler_ch_setpoint_lower_bound",
        "boiler_ch_setpoint_upper_bound",
        "boiler_hw_setpoint",
        "boiler_hw_setpoint_lower_bound",
        "boiler_hw_setpoint_upper_bound",
    }
)
OPENTHERM_MEASUREMENT_SENSOR_KEYS = OPENTHERM_TEMPERATURE_SENSOR_KEYS | {
    "ch_pressure_bar",
    "maximum_capacity_kw",
    "estimated_boiler_output",
    "minimum_modulation_level",
    "relative_modulation_level",
    "hw_flow_rate",
}


def _selected_room_scheduled_setpoint_sensors(data, selected_room_ids):
    """Create scheduled setpoint sensors for selected rooms without climate."""
    selected_room_ids = {str(room_id) for room_id in selected_room_ids or ()}
    return [
        WiserRoomScheduledSetpointSensor(data, room.id)
        for room in active_wiser_rooms(data, schedule_only_room_ids=selected_room_ids)
        if str(room.id) in selected_room_ids and not room_has_climate(room)
    ]


def _external_temperature_delta_sensors(hass, config_entry, data):
    """Keep configured diagnostics even while a room cannot use feedback."""
    from homeassistant.helpers import entity_registry as er

    sensors = []
    for room in active_wiser_rooms(data):
        controller = data.external_room_control
        registry = er.async_get(hass)
        entity_id = registry.async_get_entity_id(
            "sensor",
            DOMAIN,
            get_room_entity_unique_id(data, room.id, "temperature_delta"),
        )
        entry = registry.async_get(entity_id) if entity_id else None
        owned_entry = entry is not None and entry.config_entry_id == config_entry.entry_id
        if controller.temperature_sensor_entity_id(room.id):
            if owned_entry and entry.disabled_by == er.RegistryEntryDisabler.INTEGRATION:
                registry.async_update_entity(entity_id, disabled_by=None)
            sensors.append(WiserExternalTemperatureDeltaSensor(data, room.id))
        elif owned_entry and entry.disabled_by is None:
            # Keep the registry entry across option reloads. Deleting it while
            # its restored state exists can expose a registry-less Sensor row.
            # Only reverse our own disablement when the source is reassigned.
            registry.async_update_entity(
                entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
            )
            # HA 2026.7 leaves restored states in place when an entry is disabled.
            state = hass.states.get(entity_id)
            if state is not None and state.attributes.get(
                EntityStateAttribute.RESTORED
            ):
                hass.states.async_remove(entity_id)
    return sensors


def _tariff_sensors(hass, config_entry, data):
    """Discover tariffs on supported hardware and disable old Gen 1 entries."""
    sensors = [WiserTariffSensor(data, key) for key in TARIFF_SENSOR_KEYS]
    if not tariff_hardware_supported(data.wiserhub.system):
        sync_optional_entities(hass, config_entry, sensors, "sensor", lambda _: False)
        return []

    track_optional_entities(
        hass, config_entry, data, sensors, "sensor",
        group="tariff",
        capability_key=lambda entity: f"tariff.{entity._tariff_key}",
        detect=lambda: {f"tariff.{key}" for key in reported_tariff_sensor_keys(data)},
    )
    return sensors


async def async_setup_entry(hass: HomeAssistant, config_entry, async_add_entities):
    """Initialize the entry."""
    data = hass.data[DOMAIN][config_entry.entry_id][DATA]  # Get Handler
    wiser_sensors = []
    equipment_sensors_enabled = config_entry.options.get(
        CONF_EQUIPMENT_SENSORS, False
    )

    # Add signal sensors for all devices
    _LOGGER.debug("Setting up Device sensors")

    # Add hub wifi signal sensor
    wiser_sensors.append(WiserDeviceSignalSensor(data, 0, "Controller"))
    wiser_sensors.append(WiserHubWifiSignalSensor(data))
    diagnostic_sensors_enabled = config_entry.options.get(
        CONF_DIAGNOSTIC_SENSORS, False
    )
    _sync_diagnostic_entity_registry(
        hass, config_entry, data, diagnostic_sensors_enabled
    )
    wiser_sensors.extend(
        _hub_diagnostic_sensors(data, diagnostic_sensors_enabled)
    )
    if data.wiserhub.devices:
        # Multi-gang dimmers (2GANG/DIMMER/2) expose one _WiserLight per channel
        # but share a single physical device id. Signal strength is a property of
        # that physical device, so emit one signal sensor per device id — two
        # channels would otherwise collide on unique_id and the second be dropped.
        signal_sensor_device_ids = set()
        battery_sensor_device_ids = set()
        for device in data.wiserhub.devices.all:
            if not getattr(device, "has_physical_device", True):
                continue
            if device.id not in signal_sensor_device_ids:
                signal_sensor_device_ids.add(device.id)
                wiser_sensors.append(
                    WiserDeviceSignalSensor(data, device.id, device.product_type)
                )
                wiser_sensors.extend(
                    WiserDeviceReceptionSensor(data, device.id, reception_type)
                    for reception_type in DEVICE_RECEPTION_SENSOR_TYPES
                )
                if device.product_type == "UnderFloorHeating":
                    wiser_sensors.append(
                        WiserLTSTempSensor(
                            data, device.id, sensor_type="ufh_measured_temp"
                        )
                    )
            if (
                hasattr(device, "battery")
                and device.id not in battery_sensor_device_ids
                and (
                    not _is_button_panel(device)
                    or _battery_data_is_reported(device)
                )
            ):
                battery_sensor_device_ids.add(device.id)
                wiser_sensors.append(
                    WiserBatterySensor(
                        data,
                        device.id,
                        sensor_type="Battery",
                        device=device,
                    )
                )

            # Add threshold temp sensors
            if hasattr(device, "threshold_sensors"):
                for threshold_sensor in getattr(device, "threshold_sensors"):
                    if threshold_sensor.quantity == "Temperature":
                        wiser_sensors.append(
                            WiserThresholdTempSensor(
                                data, device.id, "threshold_temp", threshold_sensor.id
                            )
                        )
                    elif threshold_sensor.quantity == "Humidity":
                        wiser_sensors.append(
                            WiserThresholdHumiditySensor(
                                data,
                                device.id,
                                "threshold_humidity",
                                threshold_sensor.id,
                            )
                        )
                    elif threshold_sensor.quantity == "LightLevel":
                        wiser_sensors.append(
                            WiserThresholdLightLevelSensor(
                                data,
                                device.id,
                                "threshold_lightlevel",
                                threshold_sensor.id,
                            )
                        )

    # Add cloud status sensor
    _LOGGER.debug("Setting up Cloud sensor")
    wiser_sensors.append(WiserSystemCloudSensor(data, sensor_type="Cloud"))

    wiser_sensors.extend(_tariff_sensors(hass, config_entry, data))

    # Add operation sensor
    _LOGGER.debug("Setting up Heating Operation Mode sensor")
    wiser_sensors.append(
        WiserSystemOperationModeSensor(data, sensor_type="Heating Operation Mode")
    )

    # Add heating circuit sensor
    if data.wiserhub.heating_channels:
        _LOGGER.debug("Setting up Heating Circuit sensors")
        for heating_channel in data.wiserhub.heating_channels.all:
            wiser_sensors.append(
                WiserSystemCircuitState(data, heating_channel.id, sensor_type="Heating")
            )
        # Add heating channels demand
        for channel in data.wiserhub.heating_channels.all:
            _LOGGER.debug("Setting up Heating Demand LTS sensors")
            wiser_sensors.append(WiserLTSDemandSensor(data, channel.id, "heating"))

    # Add enabled OpenTherm sensors. Flow and return temperatures retain their
    # historical default; every additional attribute is opt-in.
    if opentherm_is_detected(config_entry, data.wiserhub.system.opentherm):
        _LOGGER.debug("Setting up Opentherm sensors")
        opentherm = data.wiserhub.system.opentherm
        configured_sensors = config_entry.options.get(CONF_OPENTHERM_SENSORS)

        if opentherm_sensor_is_enabled(configured_sensors, "ch_flow_temperature"):
            wiser_sensors.append(
                WiserLTSOpenthermSensor(data, 0, sensor_type="opentherm_flow_temp")
            )
        if opentherm_sensor_is_enabled(configured_sensors, "ch_return_temperature"):
            wiser_sensors.append(
                WiserLTSOpenthermSensor(
                    data, 0, sensor_type="opentherm_return_temp"
                )
            )
        existing_sensor_keys = {
            "ch_flow_temperature",
            "ch_return_temperature",
        }
        if opentherm_sensor_is_enabled(configured_sensors, "flame_statistics"):
            wiser_sensors.append(WiserOpenThermFlameStatisticsSensor(data))
        if (
            opentherm_sensor_is_enabled(configured_sensors, "delta_t")
            and opentherm_sensor_is_enabled(
                configured_sensors, "ch_flow_temperature"
            )
            and opentherm_sensor_is_enabled(
                configured_sensors, "ch_return_temperature"
            )
        ):
            wiser_sensors.append(WiserOpenThermAttributeSensor(data, "delta_t"))
        if (
            opentherm_sensor_is_enabled(
                configured_sensors, "estimated_boiler_output"
            )
            and all(
                opentherm_sensor_is_enabled(configured_sensors, dependency)
                for dependency in OPENTHERM_SENSOR_DEPENDENCIES[
                    "estimated_boiler_output"
                ]
            )
        ):
            wiser_sensors.append(
                WiserOpenThermAttributeSensor(data, "estimated_boiler_output")
            )
        wiser_sensors.extend(
            WiserOpenThermAttributeSensor(data, key)
            for key in detected_opentherm_sensor_keys(opentherm)
            if key not in existing_sensor_keys
            and key not in OPENTHERM_BINARY_SENSOR_KEYS
            and key not in OPENTHERM_DERIVED_SENSOR_KEYS
            and opentherm_sensor_is_enabled(configured_sensors, key)
        )

    # Add hot water sensors if supported on hub
    if data.wiserhub.hotwater:
        _LOGGER.debug("Setting up Hot Water sensors")
        wiser_sensors.extend(
            [
                WiserSystemCircuitState(data, sensor_type="Hot Water"),
                WiserSystemHotWaterPreset(data, sensor_type="Hot Water Operation Mode"),
            ]
        )
    # Add hotwater demand
    if data.wiserhub.hotwater:
        _LOGGER.debug("Setting up HW sensorr")
        wiser_sensors.append(WiserLTSDemandSensor(data, 0, "hotwater"))

    # Add power sensors for smartplugs
    if data.wiserhub.devices.smartplugs:
        _LOGGER.debug("Setting up Smart Plug power sensors")
        for smartplug in data.wiserhub.devices.smartplugs.all:
            # Hub V2 equipment telemetry
            if smartplug.equipment is not None:
                if equipment_sensors_enabled:
                    wiser_sensors.append(WiserEquipmentSensor(data, smartplug.id))
                wiser_sensors.extend(
                    [
                        WiserLTSPowerSensor(
                            data,
                            smartplug.id,
                            sensor_type="Power",
                            name="Power",
                            legacy_name="Equipment Power",
                        ),
                        WiserLTSPowerSensor(
                            data,
                            smartplug.id,
                            sensor_type="Energy",
                            name="Total Energy",
                            legacy_name="Equipment Total Energy",
                        ),
                        WiserCurrentVoltageSensor(
                            data, smartplug.id, sensor_type="Current"
                        ),
                    ]
                )
            else:
                # Hub V1 features
                wiser_sensors.extend(
                    [
                        WiserSmartplugPower(
                            data, smartplug.id, sensor_type="Power"
                        ),
                        WiserSmartplugPower(
                            data, smartplug.id, sensor_type="Total Power"
                        ),
                    ]
                )


    # Add EV charger electrical telemetry. EVSE devices are published by the
    # Gen 2 hub as Equipment records rather than as SmartPlug records.
    evse_collection = getattr(data.wiserhub.devices, "evse", None)
    if evse_collection:
        _LOGGER.debug("Setting up EV charger power sensors")
        for evse in evse_collection.all:
            if equipment_sensors_enabled:
                wiser_sensors.append(WiserEquipmentSensor(data, evse.id))
            wiser_sensors.extend(
                [
                    WiserLTSPowerSensor(
                        data, evse.id, sensor_type="Power", name="Power"
                    ),
                    WiserLTSPowerSensor(
                        data,
                        evse.id,
                        sensor_type="Energy",
                        name="Total Energy",
                    ),
                    WiserCurrentVoltageSensor(
                        data, evse.id, sensor_type="Voltage"
                    ),
                    WiserCurrentVoltageSensor(
                        data, evse.id, sensor_type="Current"
                    ),
                ]
            )

    # Add power sensors for PTE (v2Hub)
    if data.wiserhub.devices.power_tags:
        for power_tag in data.wiserhub.devices.power_tags.all:
            wiser_sensors.extend(
                [
                    WiserLTSPowerSensor(
                        data, power_tag.id, sensor_type="Power", name="Power"
                    ),
                    WiserLTSPowerSensor(
                        data,
                        power_tag.id,
                        sensor_type="Energy",
                        name="Energy Delivered",
                    ),
                    WiserLTSPowerSensor(
                        data,
                        power_tag.id,
                        sensor_type="EnergyReceived",
                        name="Energy Received",
                    ),
                    WiserCurrentVoltageSensor(
                        data, power_tag.id, sensor_type="Voltage"
                    ),
                    WiserCurrentVoltageSensor(
                        data, power_tag.id, sensor_type="Current"
                    ),
                ]
            )
            wiser_sensors.extend(_power_tag_phase_sensors(data, power_tag))
            # Add an equipment sensor for PowerTags
            if equipment_sensors_enabled and power_tag.equipment is not None:
                wiser_sensors.append(WiserEquipmentSensor(data, power_tag.id))

    # Add equipment sensors for PowerTag Control devices
    if equipment_sensors_enabled and data.wiserhub.devices.power_tags_c:
        for power_tag_control in data.wiserhub.devices.power_tags_c.all:
            if power_tag_control.equipment is not None:
                wiser_sensors.append(
                    WiserEquipmentSensor(data, power_tag_control.id)
                )

    # Add equipment records which are not represented by a supported device
    # collection. Linked records already received a sensor above.
    if equipment_sensors_enabled:
        equipment_collection = getattr(data.wiserhub.devices, "equipments", None)
        linked_equipment_ids = {
            getattr(equipment, "id", None)
            for device in data.wiserhub.devices.all
            if (equipment := getattr(device, "equipment", None)) is not None
        }
        for equipment in getattr(equipment_collection, "all", ()):
            if equipment.id not in linked_equipment_ids:
                wiser_sensors.append(
                    WiserEquipmentSensor(
                        data,
                        equipment.device_id,
                        equipment_id=equipment.id,
                    )
                )

    # Add LTS sensors - for room temp and target temp
    _LOGGER.debug("Setting up LTS sensors")
    for room in active_wiser_rooms(data):
        if room.devices:
            wiser_sensors.extend(
                [
                    WiserLTSTempSensor(data, room.id, sensor_type="current_temp"),
                    WiserLTSTempSensor(
                        data, room.id, sensor_type="current_target_temp"
                    ),
                    WiserLTSDemandSensor(data, room.id, "room"),
                ]
            )

            if room.roomstat_id:
                wiser_sensors.append(WiserLTSHumiditySensor(data, room.roomstat_id))

    wiser_sensors.extend(
        _selected_room_scheduled_setpoint_sensors(
            data, schedule_setpoint_room_ids(config_entry.options)
        )
    )
    wiser_sensors.extend(_external_temperature_delta_sensors(hass, config_entry, data))

    # Add smoke-alarm sensors
    for device in data.wiserhub.devices.smokealarms.all:
        wiser_sensors.extend(
            [
                WiserLTSTempSensor(
                    data,
                    device.id,
                    sensor_type="smokealarm_temp",
                ),
                WiserSmokeAlarmReportCountSensor(data, device.id),
            ]
        )

    # Add temp sensors for ITRVs
    _LOGGER.debug("Setting up smartvalve remperature sensors")
    wiser_sensors.extend(
        WiserLTSTempSensor(
            data,
            device.id,
            sensor_type="smartvalve_temp",
        )
        for device in data.wiserhub.devices.smartvalves.all
    )


    # Add LTS sensors - for room Power and Energy for heating actuators
    if data.wiserhub.devices.heating_actuators:
        _LOGGER.debug("Setting up Heating Actuator LTS sensors")
        for heating_actuator in data.wiserhub.devices.heating_actuators.all:
            # Hub V2 equipment telemetry
            if heating_actuator.equipment is not None:
                if equipment_sensors_enabled:
                    wiser_sensors.append(
                        WiserEquipmentSensor(data, heating_actuator.id)
                    )

                wiser_sensors.extend(
                    [
                        WiserLTSPowerSensor(
                            data,
                            heating_actuator.id,
                            sensor_type="Power",
                            name="Power",
                            legacy_name="Equipment Power",
                        ),
                        WiserLTSPowerSensor(
                            data,
                            heating_actuator.id,
                            sensor_type="Energy",
                            name="Total Energy",
                            legacy_name="Equipment Total Energy",
                        ),
                    ]
                )
            else:
                # Hub V1 features
                wiser_sensors.extend(
                [
                    WiserLTSPowerSensor(data, heating_actuator.id, sensor_type="Power"),
                    WiserLTSPowerSensor(
                        data, heating_actuator.id, sensor_type="Energy"
                    ),
                ]
            ) 
        # Add a sensor floor temperature
            if (
                heating_actuator.floor_temperature_sensor
                and heating_actuator.floor_temperature_sensor.sensor_type
                != "Not_Fitted"
            ):
                _LOGGER.debug(f"Adding floor temp sensor for id {heating_actuator.id}")
                wiser_sensors.append(
                    WiserLTSTempSensor(
                        data, heating_actuator.id, sensor_type="floor_current_temp"
                    )
                )
    # Weather sensors are supported on generation 2+ hubs with shutters.
    # Some coordinator-compatible data objects (including older integrations)
    # do not expose hub_version. Treat those as first-generation hubs, which
    # do not support shutter weather sensors.
    if getattr(data, "hub_version", 1) > 1 and data.wiserhub.devices.shutters.all:
        wiser_sensors.extend(
            [
                WiserLTSWeatherSensor(data, 0, sensor_type="temperature"),
                WiserLTSWeatherSensor(
                    data, 0, sensor_type="next_day_2pm_temperature"
                ),
            ]
        )
    async_add_entities(wiser_sensors, True)


class WiserSensor(WiserEntityMixin, CoordinatorEntity, SensorEntity):
    """Definition of a Wiser sensor."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator,
        device_id=0,
        sensor_type="",
        ancillary_sensor_id: int = 0,
        translation_key: str | None = None,
        translation_placeholders: dict[str, str] | None = None,
        use_device_class_name: bool = False,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._data = coordinator
        self._device = None
        self._device_id = device_id
        self._ancillary_sensor_id = ancillary_sensor_id
        self._device_name = None
        self._sensor_type = sensor_type
        translation_key = translation_key or {
            "Cloud": "cloud",
            "Heating Operation Mode": "heating_operation_mode",
            "Heating": "heating",
            "Hot Water": "hot_water",
            "Hot Water Operation Mode": "hot_water_operation_mode",
            # The V1 API calls its cumulative energy value "Total Power".
            "Total Power": "total_energy",
        }.get(sensor_type)
        if translation_key:
            self._attr_translation_key = translation_key
            if translation_placeholders:
                self._attr_translation_placeholders = translation_placeholders
        elif not use_device_class_name and sensor_type not in {
            "Battery",
            "Current",
            "Power",
            "Voltage",
            "threshold_humidity",
            "threshold_lightlevel",
            "threshold_temp",
        }:
            # Keep API-provided labels only when there is no translated or
            # device-class name for the entity.
            self._attr_name = sensor_type
        self._state = None
        self._room = self._data.wiserhub.rooms.get_by_device_id(self._device_id)
        _LOGGER.debug(
            f"{self._data.wiserhub.system.name} {self._sensor_type} {'in room ' + self._room.name if self._room else ''} initialise"  # noqa: E501
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug(f"{self._sensor_type} device update requested")

    @property
    def state(self):
        """Return the state of the sensor."""
        _LOGGER.debug("%s device state requested", self._sensor_type)
        return self._state

    @property
    def native_value(self):
        """Return the native value of this entity"""
        return self._state

    @property
    def unique_id(self):
        """Return uniqueid."""
        return get_unique_id(self._data, "sensor", self._sensor_type, self._device_id)

    @property
    def device_info(self):
        """Return device specific attributes."""
        return get_hub_device_info(self._data)


class WiserBatterySensor(WiserSensor):
    """Definition of a Wiser device battery sensor."""

    _attr_translation_key = "battery"

    def __init__(
        self,
        data,
        device_id=0,
        sensor_type="",
        device=None,
    ) -> None:
        """Initialise the battery sensor."""
        super().__init__(data, device_id, sensor_type)
        self._device_product_type = getattr(device, "product_type", None)
        self._device_firmware_version = getattr(device, "firmware_version", None)
        self._set_device(
            device if device is not None else self._get_battery_device()
        )
        self._state = self._get_battery_state()

    def _set_device(self, device) -> None:
        """Store the current device while retaining its registry metadata."""
        self._device = device
        if device is not None:
            self._device_product_type = getattr(
                device, "product_type", self._device_product_type
            )
            self._device_firmware_version = getattr(
                device, "firmware_version", self._device_firmware_version
            )

    def _get_battery_device(self):
        """Return the battery-capable API object for this physical device.

        Some Schneider devices are represented by both ButtonPanel and Light
        objects with the same device ID. A global ID lookup can therefore
        return the light object, which has no battery property.
        """
        for device in self._data.wiserhub.devices.all:
            if device.id != self._device_id or not hasattr(device, "battery"):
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
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._set_device(self._get_battery_device())
        self._state = self._get_battery_state()
        self.async_write_ha_state()

    def _get_battery_state(self) -> int | str:
        # TODO: Move this into api
        battery = getattr(self._device, "battery", None)
        if battery is None:
            return 0
        percent = getattr(battery, "percent", None)
        if percent is not None:
            return percent
        if getattr(battery, "voltage", None) is None:
            # This device does not provide battery voltage.  Calc % from level text
            levels = {"normal": 100, "twothirds": 66, "onethird": 33, "low": 10}
            level = getattr(battery, "level", TEXT_UNKNOWN)
            return levels.get(str(level or TEXT_UNKNOWN).lower(), 0)
        return 0

    @property
    def available(self) -> bool:
        """Return True if entity is available."""
        return _battery_data_is_reported(self._device)

    @property
    def device_class(self):
        """Return the class of the sensor."""
        return SensorDeviceClass.BATTERY

    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT

    @property
    def native_unit_of_measurement(self):
        """Return the unit of measurement of this entity."""
        return PERCENTAGE

    @property
    def extra_state_attributes(self):
        """Return the state attributes of the battery."""
        battery = getattr(self._device, "battery", None)
        if battery is None:
            return {}
        return normalize_wiser_attributes({
            "battery_voltage": getattr(battery, "voltage", None),
            ATTR_BATTERY_LEVEL: getattr(battery, "level", TEXT_UNKNOWN),
        })

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            "manufacturer": MANUFACTURER,
            "model": self._device_product_type,
            "sw_version": self._device_firmware_version,
            **get_device_area_info(self._data, self._device_id),
            **get_hub_via_device_info(self._data),
        }


class WiserSmokeAlarmReportCountSensor(WiserSensor):
    """Diagnostic count of reports received from a smoke alarm."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:counter"

    def __init__(self, data, device_id=0) -> None:
        """Initialize the report-count sensor."""
        super().__init__(
            data,
            device_id,
            "report_count",
            translation_key="report_count",
        )
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self._state = self._device.report_count

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh the report count."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self._state = self._device.report_count
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a name-independent unique ID."""
        return get_physical_entity_unique_id(
            self._data,
            "sensor",
            self._device_id,
            "report_count",
        )

    @property
    def device_info(self):
        """Attach the entity to its physical smoke-alarm device."""
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            "manufacturer": MANUFACTURER,
            "model": self._device.product_type,
            "sw_version": self._device.firmware_version,
            **get_device_area_info(self._data, self._device_id),
            **get_hub_via_device_info(self._data),
        }


def _wiser_state_key(value):
    """Expose stable enum keys; HA owns the displayed text and unknown state."""
    if value is None or value == TEXT_UNKNOWN:
        return None
    return normalize_wiser_enum(value)


class WiserDeviceSignalSensor(WiserSensor):
    """Definition of Wiser Device Sensor."""

    _attr_translation_key = "signal"

    def __init__(self, data, device_id=0, sensor_type="") -> None:
        """Initialise the device sensor."""
        super().__init__(data, device_id, sensor_type, translation_key="signal")
        if self._device_id == 0:
            self._device = self._data.wiserhub.system
        else:
            self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self._state = _wiser_state_key(self._device.signal.displayed_signal_strength)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        if self._device_id == 0:
            self._device = self._data.wiserhub.system
        else:
            self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self._state = _wiser_state_key(self._device.signal.displayed_signal_strength)
        self.async_write_ha_state()

    async def async_update(self) -> None:
        """Fetch new state data for the sensor."""
        await super().async_update()

    @property
    def native_unit_of_measurement(self):
        """Return the native uom"""
        return None

    @property
    def device_info(self):
        """Return device specific attributes."""
        if self._device_id == 0:
            return get_hub_device_info(self._data)
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            "manufacturer": MANUFACTURER,
            "model": self._device.product_type,
            "sw_version": self._device.firmware_version,
            **get_device_area_info(self._data, self._device_id),
            **get_hub_via_device_info(self._data),
        }

    @property
    def icon(self):
        """Return icon for signal strength."""
        try:
            return SIGNAL_STRENGTH_ICONS[self._device.signal.displayed_signal_strength]
        except KeyError:
            # Handle anything else as no signal
            return SIGNAL_STRENGTH_ICONS["NoSignal"]

    @property
    def extra_state_attributes(self):
        """Return device state attributes."""
        attrs = {}

        # Generic attributes
        attrs["vendor"] = MANUFACTURER
        attrs["product_type"] = self._device.product_type
        attrs["model_identifier"] = self._device.model
        attrs["firmware"] = self._device.firmware_version

        # Zigbee Data
        attrs["node_id"] = self._device.node_id
        attrs["zigbee_channel"] = self._data.wiserhub.system.zigbee.network_channel
        attrs["displayed_signal_strength"] = (
            self._device.signal.displayed_signal_strength
        )
        attrs["uuid"] = self._device.uuid
        attrs["type"] = self._device.type_comm

        # For non controller device
        if self._device_id != 0:
            attrs["product_model"] = self._device.product_model
            attrs["product_identifier"] = self._device.product_identifier
            attrs["serial_number"] = self._device.serial_number
            attrs["hub_route"] = "direct"

            if self._device.signal.device_reception_rssi is not None:
                attrs["device_reception_RSSI"] = (
                    self._device.signal.device_reception_rssi
                )
                attrs["device_reception_LQI"] = self._device.signal.device_reception_lqi
                attrs["device_reception_percent"] = (
                    self._device.signal.device_signal_strength
                )

            if self._device.signal.controller_reception_rssi is not None:
                attrs["controller_reception_RSSI"] = (
                    self._device.signal.controller_reception_rssi
                )
                attrs["controller_reception_LQI"] = (
                    self._device.signal.controller_reception_lqi
                )
                attrs["controller_reception_percent"] = (
                    self._device.signal.controller_signal_strength
                )

            if self._device.parent_node_id > 0:
                attrs["parent_node_id"] = self._device.parent_node_id
                attrs["hub_route"] = "repeater"
                attrs["repeater"] = (
                    get_device_name(
                        self._data,
                        self._data.wiserhub.devices.get_by_node_id(
                            self._device.parent_node_id
                        ).id,
                    )
                    if self._data.wiserhub.devices.get_by_node_id(
                        self._device.parent_node_id
                    )
                    else None
                )
        else:
            # Show Wifi info
            attrs["wifi_strength"] = self._device.signal.controller_reception_rssi
            attrs["wifi_strength_percent"] = (
                self._device.signal.controller_signal_strength
            )
            attrs["wifi_SSID"] = self._device.network.ssid
            attrs["wifi_IP"] = self._device.network.ip_address

            # Show integration and api version info
            attrs["api_version"] = self._data.wiserhub.version
            attrs["integration_version"] = VERSION

            # Show status info if exists
            if self._data.wiserhub.status:
                attrs["uptime"] = self._data.wiserhub.status.uptime
                attrs["last_reset_reason"] = (
                    self._data.wiserhub.status.last_reset_reason
                )

            attrs["hardware_generation"] = self._data.hub_version

            # Hub V2 features

            # summer comfort
            if self._data.hub_version == 2:
                attrs["summer_comfort_enabled"] = self._device.summer_comfort_enabled
                attrs["indoor_discomfort_temperature"] = (
                    self._device.indoor_discomfort_temperature
                )
                attrs["outdoor_discomfort_temperature"] = (
                    self._device.outdoor_discomfort_temperature
                )
                attrs["summer_comfort_available"] = (
                    self._device.summer_comfort_available
                )
                attrs["summer_discomfort_prevention"] = (
                    self._device.summer_discomfort_prevention
                )
                attrs["pcm_version"] = self._device.pcm_version
                attrs["pcm_status"] = self._device.pcm_status
                attrs["pcm_device_limit_reached"] = (
                    self._device.pcm_device_limit_reached
                )
                attrs["can_activate_pcm"] = self._device.can_activate_pcm
                attrs["pcm_online"] = self._device.pcm_online
                attrs["wec_version"] = self._device.wec_version
                attrs["wes_status_available"] = self._device.wes_status_available
                attrs["rmb_follow_smart"] = self._device.rmb_follow_smart

        # Other
        device = self._data.wiserhub.devices.get_by_id(self._device_id)

        if device and device.id != 0:
            attrs["device_id"] = device.id

        if self._sensor_type == "RoomStat":
            attrs["humidity"] = self._data.wiserhub.devices.roomstats.get_by_id(
                self._device_id
            ).current_humidity

        if self._sensor_type in [
            "iTRV",
            "RoomStat",
            "HeatingActuator",
            "UnderFloorHeating",
        ]:
            attrs["temperature"] = self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).current_temperature

        if self._sensor_type == "HeatingActuator":
            attrs["target_temperature"] = self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).current_target_temperature
            attrs["output_type"] = self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).output_type

        if self._sensor_type == "SmokeAlarmDevice":
            attrs["led_brightness"] = self._device.led_brightness
            attrs["alarm_sound_mode"] = self._device.alarm_sound_mode
            attrs["alarm_sound_level"] = self._device.alarm_sound_level
            attrs["life_time"] = self._device.life_time
            attrs["hush_duration"] = self._device.hush_duration

        if self._sensor_type == "WindowDoorSensor":
            attrs["name"] = self._device.name
            attrs["active"] = self._device.active
            attrs["type"] = self._device.type
            attrs["enable_notification"] = self._device.enable_notification
            attrs["interacts_with_room_climate"] = (
                self._device.interacts_with_room_climate
            )

        return normalize_wiser_attributes(attrs)


# Read only these fields. Network also contains sensitive station metadata.
# On Gen 1 firmware 3.18.3, each plain check count records successes.
# Its failure count advances independently. Sum them within one sample.
_HUB_FAILURE_KEYS = {
    "InternalPing_Count": "InternalPingFailed_Count",
    "ExternalPing_Count": "ExternalPingFailed_Count",
    "DnsResolutionTest_Count": "DnsResolutionTestFailed_Count",
}
_HEALTH_PATH = ("Network", "HealthCheckStats")
_TCP_PATH = ("Network", "TcpStats_SinceBoot")
_HUB_DIAGNOSTICS = {
    "InternalPingSuccess_Count": (
        "hub_successful_internal_pings", (*_HEALTH_PATH, "InternalPing_Count"),
    ),
    "ExternalPingSuccess_Count": (
        "hub_successful_external_pings", (*_HEALTH_PATH, "ExternalPing_Count"),
    ),
    "DnsResolutionTestSuccess_Count": (
        "hub_successful_dns_checks", (*_HEALTH_PATH, "DnsResolutionTest_Count"),
    ),
    "SegmentsSent_Count": (
        "hub_tcp_segments_sent", (*_TCP_PATH, "SegmentsSent_Count"),
    ),
    "SegmentRetransmissions_Count": (
        "hub_tcp_retransmissions", (*_TCP_PATH, "SegmentRetransmissions_Count"),
    ),
    "freeHeap": (
        "hub_free_heap_memory", ("Status", "freeHeap"),
    ),
    "lowestFreeHeap": (
        "hub_lowest_free_heap_memory", ("Status", "lowestFreeHeap"),
    ),
    "ReconnectionFix_Count": (
        "hub_wifi_reconnection_fixes", (*_HEALTH_PATH, "ReconnectionFix_Count"),
    ),
    "HealthCheckStackRecovery_Count": (
        "hub_network_stack_recoveries", (*_HEALTH_PATH, "HealthCheckStackRecovery_Count"),
    ),
    "WifiStateApNotFound_Count": (
        "hub_wifi_ap_not_found", (*_HEALTH_PATH, "WifiStateApNotFound_Count"),
    ),
    "WifiStateAuthFail_Count": (
        "hub_wifi_authentication_failures", (*_HEALTH_PATH, "WifiStateAuthFail_Count"),
    ),
    "WifiStateAssocFail_Count": (
        "hub_wifi_association_failures", (*_HEALTH_PATH, "WifiStateAssocFail_Count"),
    ),
    "WifiStateLinkLoss_Count": (
        "hub_wifi_link_losses", (*_HEALTH_PATH, "WifiStateLinkLoss_Count"),
    ),
    "StationTransitionToDisconnected_Count": (
        "hub_wifi_disconnections", (*_HEALTH_PATH, "StationTransitionToDisconnected_Count"),
    ),
    "StationTransitionToConnected_Count": (
        "hub_wifi_connections", (*_HEALTH_PATH, "StationTransitionToConnected_Count"),
    ),
    "CloudConnectionDrop_Count": (
        "hub_cloud_connection_drops", (*_HEALTH_PATH, "CloudConnectionDrop_Count"),
    ),
    "InternalPing_Count": (
        "hub_internal_ping_checks", (*_HEALTH_PATH, "InternalPing_Count"),
    ),
    "ExternalPing_Count": (
        "hub_external_ping_checks", (*_HEALTH_PATH, "ExternalPing_Count"),
    ),
    "DnsResolutionTest_Count": (
        "hub_dns_checks", (*_HEALTH_PATH, "DnsResolutionTest_Count"),
    ),
    "InternalPingFailed_Count": (
        "hub_internal_ping_failures", (*_HEALTH_PATH, "InternalPingFailed_Count"),
    ),
    "ExternalPingFailed_Count": (
        "hub_external_ping_failures", (*_HEALTH_PATH, "ExternalPingFailed_Count"),
    ),
    "DnsResolutionTestFailed_Count": (
        "hub_dns_test_failures", (*_HEALTH_PATH, "DnsResolutionTestFailed_Count"),
    ),
    "StackRespawns_Count": (
        "hub_tcp_stack_restarts", (*_TCP_PATH, "StackRespawns_Count"),
    ),
    "SocketTimeouts_Count": (
        "hub_tcp_socket_timeouts", (*_TCP_PATH, "SocketTimeouts_Count"),
    ),
    "Channel": (
        "hub_wifi_channel", ("Network", "Station", "Channel"),
    ),
    "uptime": (
        "hub_uptime", ("Status", "uptime"),
    ),
    "lastResetReason": (
        "hub_last_reset_reason", ("Status", "lastResetReason"),
    ),
}


def _sync_diagnostic_entity_registry(hass, config_entry, data, enabled):
    """Bulk enable/disable hub diagnostic entities to match the option."""
    diagnostic_unique_ids = {
        get_unique_id(data, "sensor", f"hub_diagnostic_{key}", 0)
        for key in _HUB_DIAGNOSTICS
    }
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        if entry.domain != "sensor" or entry.unique_id not in diagnostic_unique_ids:
            continue
        if enabled and entry.disabled_by == er.RegistryEntryDisabler.INTEGRATION:
            registry.async_update_entity(entry.entity_id, disabled_by=None)
        elif not enabled and entry.disabled_by is None:
            registry.async_update_entity(
                entry.entity_id,
                disabled_by=er.RegistryEntryDisabler.INTEGRATION,
            )


def _hub_diagnostic_sensors(data, enabled=False) -> list[WiserHubDiagnosticSensor]:
    """Register optional network diagnostics only for first-generation hubs."""
    if getattr(data, "hub_version", None) != 1:
        return []
    return [
        WiserHubDiagnosticSensor(data, key, enabled=enabled)
        for key in _HUB_DIAGNOSTICS
    ]


class WiserHubDiagnosticSensor(WiserSensor):
    """Read one diagnostic from the existing coordinator snapshot."""

    # Use SensorEntity.state so Home Assistant converts the native value
    # (e.g. uptime seconds) to the user's chosen unit, instead of
    # WiserSensor.state returning the raw value.
    state = SensorEntity.state

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, data, key: str, enabled: bool = False) -> None:
        """Keep the existing per-hub unique ID independent of translated names."""
        self._attr_entity_registry_enabled_default = enabled
        self._key = key
        name, self._path = _HUB_DIAGNOSTICS[key]
        super().__init__(
            data, sensor_type=f"hub_diagnostic_{key}", translation_key=name
        )
        if key.endswith("_Count"):
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        elif key in ("freeHeap", "lowestFreeHeap"):
            self._attr_device_class = SensorDeviceClass.DATA_SIZE
            self._attr_native_unit_of_measurement = UnitOfInformation.BYTES
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif key == "uptime":
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = UnitOfTime.SECONDS
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._state = self._read_field()

    def _read_field(self) -> int | str | None:
        """Preserve zero and distinguish missing fields from failed checks."""
        parent = getattr(self._data.wiserhub, "raw_hub_data", None)
        for part in self._path[:-1]:
            if not isinstance(parent, dict):
                return None
            parent = parent.get(part)
        if not isinstance(parent, dict):
            return None
        value = parent.get(self._path[-1])
        if self._key == "lastResetReason":
            return value if isinstance(value, str) and 0 < len(value) < 128 else None
        if type(value) is not int or value < 0:
            return None
        if self._key in _HUB_FAILURE_KEYS:
            failed = parent.get(_HUB_FAILURE_KEYS[self._key])
            return value + failed if type(failed) is int and failed >= 0 else None
        if self._key == "Channel" and not 1 <= value <= 14:
            return None
        return value

    @callback
    def _handle_coordinator_update(self) -> None:
        """Read the latest sample before publishing the new state."""
        self._state = self._read_field()
        self.async_write_ha_state()


class WiserHubWifiSignalSensor(WiserSensor):
    """Numeric Wi-Fi signal strength reported by the HeatHub."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, data) -> None:
        """Initialise the hub's Wi-Fi measurement."""
        super().__init__(
            data,
            sensor_type="wifi_signal_strength",
            use_device_class_name=True,
        )
        self._state = self._read_signal_strength()

    def _read_signal_strength(self) -> int | None:
        """Return Wi-Fi RSSI, treating the API's zero fallback as missing."""
        signal = getattr(self._data.wiserhub.system, "signal", None)
        return getattr(signal, "controller_reception_rssi", None) or None

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh Wi-Fi RSSI from the current hub object."""
        super()._handle_coordinator_update()
        self._state = self._read_signal_strength()
        self.async_write_ha_state()


class WiserDeviceReceptionSensor(WiserSensor):
    """Numeric Zigbee reception measurement for a physical device.

    Exposes the hub's view of a device's link (controller reception RSSI or
    LQI) as a plottable value alongside the text Signal sensor.
    """

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, data, device_id: int, reception_type: str) -> None:
        """Initialise the reception sensor."""
        super().__init__(
            data, device_id, reception_type,
            translation_key=None if reception_type == "signal_strength" else reception_type,
            use_device_class_name=reception_type == "signal_strength",
        )
        if reception_type == "signal_strength":
            self._attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
            self._attr_native_unit_of_measurement = (
                SIGNAL_STRENGTH_DECIBELS_MILLIWATT
            )
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self._state = self._read_reception_value()

    def _read_reception_value(self) -> int | None:
        """Return the current reception value reported by the hub.

        The API reports 0 for both RSSI and LQI when the hub has no
        controller reception data for a device. A Zigbee RSSI of exactly
        0 dBm is not physically plausible, so treat it as missing rather
        than recording a perfect reading in long-term statistics.
        """
        signal = getattr(self._device, "signal", None)
        if signal is None:
            return None
        rssi = signal.controller_reception_rssi
        if not rssi:
            return None
        if self._sensor_type == "signal_strength":
            return rssi
        return signal.controller_reception_lqi

    @property
    def available(self) -> bool:
        """Return False once the hub no longer reports the device."""
        return super().available and self._device is not None

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh the reception value."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self._state = self._read_reception_value()
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a name-independent unique ID."""
        return get_physical_entity_unique_id(
            self._data,
            "sensor",
            self._device_id,
            self._sensor_type,
        )

    @property
    def device_info(self):
        """Attach the entity to its physical device."""
        return {
            "name": get_device_name(self._data, self._device_id),
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
            "manufacturer": MANUFACTURER,
            "model": self._device.product_type,
            "sw_version": self._device.firmware_version,
            **get_device_area_info(self._data, self._device_id),
            **get_hub_via_device_info(self._data),
        }


class WiserSystemHotWaterPreset(WiserSensor):
    """Hotwater preset sensor"""

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.hotwater
        if self._device.is_boosted:
            self._state = "boost"
        elif self._device.is_override:
            self._state = "override"
        elif self._device.is_away_mode:
            self._state = "away_mode"
        else:
            self._state = "auto" if self._device.mode == "Auto" else "manual"
        self.async_write_ha_state()

    async def async_update(self) -> None:
        """Fetch new state data for the sensor."""
        await super().async_update()

    @property
    def extra_state_attributes(self):
        """Keep boost duration numeric instead of embedding it in a state label."""
        hotwater = self._data.wiserhub.hotwater
        return normalize_wiser_attributes({
            "boost_time_remaining": (
                hotwater.boost_time_remaining if hotwater.is_boosted else 0
            ) if hotwater is not None else None
        })

    @property
    def icon(self):
        """Return icon."""
        return "mdi:water-boiler"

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


class WiserSystemCircuitState(WiserSensor):
    """Definition of a Hotwater/Heating circuit state sensor."""

    def __init__(self, data, device_id=0, sensor_type="") -> None:
        super().__init__(data, device_id, sensor_type)
        if sensor_type == "Heating" and len(data.wiserhub.heating_channels.all) > 1:
            self._attr_translation_key = "heating_channel"
            self._attr_translation_placeholders = {"channel": str(device_id)}

    def _circuit(self):
        """Return the current circuit without retaining removed API objects."""
        if self._sensor_type == "Heating":
            channels = self._data.wiserhub.heating_channels
            return channels.get_by_id(self._device_id) if channels else None
        return self._data.wiserhub.hotwater

    @property
    def available(self):
        """Require a reported circuit and live OpenTherm data when used."""
        if not super().available:
            return False
        circuit = self._circuit()
        if self._sensor_type != "Heating":
            return circuit is not None
        return heating_channel_is_available(
            circuit, **heating_channel_context(self._data)
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._device = self._circuit()
        if self._sensor_type == "Heating":
            raw_state = heating_channel_output_state(
                self._device, **heating_channel_context(self._data)
            )
        else:
            raw_state = hot_water_output_state(self._device)
        self._state = ON_OFF_STATES.get(raw_state)
        self.async_write_ha_state()

    @property
    def icon(self):
        """Return icon."""
        if self._sensor_type == "Heating":
            if self._state == STATE_OFF:
                return "mdi:radiator-disabled"
            return "mdi:radiator"

        # Hot water circuit
        if self._state == STATE_OFF:
            return "mdi:fire-off"
        return "mdi:fire"

    @property
    def extra_state_attributes(self):
        """Return additional info."""
        attrs = {}
        circuit = self._circuit()
        if circuit is None:
            return normalize_wiser_attributes(attrs)
        if self._sensor_type == "Heating":
            heating_channel = circuit
            attrs["heating_channel_name"] = heating_channel.name
            attrs["percentage_demand"] = (
                heating_channel.percentage_demand
            )
            attrs["room_ids"] = heating_channel.room_ids
            attrs["is_smartvalve_preventing_demand"] = (
                heating_channel.is_smart_valve_preventing_demand
            )
            system = getattr(self._data.wiserhub, "system", None)
            opentherm = getattr(system, "opentherm", None)
            operational_data = getattr(opentherm, "operational_data", None)
            if (
                getattr(opentherm, "connection_status", None) == "Connected"
                and operational_data is not None
            ):
                attrs["ch_flow_temperature"] = operational_data.ch_flow_temperature
                attrs["ch_pressure_bar"] = operational_data.ch_pressure_bar
                attrs["ch_return_temperature"] = (
                    operational_data.ch_return_temperature
                )
                attrs["relative_modulation_level"] = _relative_modulation_level(
                    opentherm
                )
                attrs["hw_temperature"] = operational_data.hw_temperature
        else:
            hw = circuit
            # If boosted show boost end time
            if hw.is_boosted:
                attrs["boost_end"] = hw.boost_end_time
            attrs["boost_time_remaining"] = int(hw.boost_time_remaining / 60)
            attrs["away_mode_supressed"] = hw.away_mode_suppressed
            attrs["is_away_mode"] = hw.is_away_mode
            attrs["is_boosted"] = hw.is_boosted
            attrs["is_override"] = hw.is_override

            if hw.schedule:
                attrs["schedule_id"] = hw.schedule.id
                attrs["schedule_name"] = hw.schedule.name
                attrs["next_day_change"] = get_schedule_change_date(hw.schedule.next.datetime)
                attrs["next_schedule_change"] = str(hw.schedule.next.time)
                attrs["next_schedule_datetime"] = str(hw.schedule.next.datetime)
                attrs["next_schedule_state"] = hw.schedule.next.setting
        return normalize_wiser_attributes(attrs)

    @property
    def device_info(self):
        """Return device specific attributes."""
        if self._sensor_type == "Heating":
            return super().device_info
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


class WiserSystemCloudSensor(WiserSensor):
    """Sensor to display the status of the Wiser Cloud."""

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._state = _wiser_state_key(self._data.wiserhub.system.cloud.connection_status)
        self.async_write_ha_state()

    @property
    def icon(self):
        """Return icon."""
        if self._state == "connected":
            return "mdi:cloud-check"
        return "mdi:cloud-alert"


class WiserSystemOperationModeSensor(WiserSensor):
    """Sensor for the Wiser Operation Mode (Away/Normal etc)."""

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._state = self.mode
        self.async_write_ha_state()

    @property
    def mode(self):
        """Return mode."""
        return (
            "away_mode" if self._data.wiserhub.system.is_away_mode_enabled else "normal"
        )

    @property
    def icon(self):
        """Return icon."""
        return "mdi:check" if self.mode == "normal" else "mdi:alert"

    @property
    def extra_state_attributes(self):
        """Return the device state attributes."""
        attrs = {}
        attrs["last_updated"] = self._data.last_update_time
        attrs["minutes_since_last_update"] = int(
            (datetime.now() - self._data.last_update_time).total_seconds() / 60
        )
        attrs["last_update_status"] = self._data.last_update_status
        return normalize_wiser_attributes(attrs)


def _equipment_rms_voltage(power) -> int | float | None:
    """Read RMS voltage from either form of the API accessor."""
    voltage = power.rms_voltage
    return voltage() if callable(voltage) else voltage


class WiserCurrentVoltageSensor(WiserSensor):
    """Sensor for voltage of equipment devices"""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, data, device_id, sensor_type="") -> None:
        super().__init__(data, device_id, sensor_type)
        self._device = data.wiserhub.devices.get_by_id(device_id)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self.async_write_ha_state()

    @property
    def device_class(self):
        """Return sensor device class"""
        if self._sensor_type == "Voltage":
            return SensorDeviceClass.VOLTAGE
        if self._sensor_type == "Current":
            return SensorDeviceClass.CURRENT

    @property
    def icon(self):
        """Return icon."""
        return "mdi:lightning-bolt-circle"

    @property
    def state(self) -> float | None:
        """Return the state of the entity."""
        if self._sensor_type == "Voltage":
            return _equipment_rms_voltage(self._device.equipment.power)
        if self._sensor_type == "Current":
            return self._device.equipment.power.rms_current

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit this state is expressed in."""
        if self._sensor_type == "Voltage":
            return UnitOfElectricPotential.VOLT
        if self._sensor_type == "Current":
            return UnitOfElectricCurrent.AMPERE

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


def _power_tag_phase_sensors(data, power_tag) -> list[WiserPowerTagPhaseSensor]:
    """Add optional phase telemetry only for three-phase PowerTags."""
    equipment = power_tag.equipment
    if equipment is None or equipment.number_of_phases != "Three":
        return []
    # Existing voltage/current sensors already represent phase A. The existing
    # power sensor reports total power, so expose phase A power separately.
    return [
        WiserPowerTagPhaseSensor(data, power_tag.id, quantity, phase)
        for phase in ("A", "B", "C")
        for quantity in ("power", "voltage", "current")
        if phase != "A" or quantity == "power"
    ]


class WiserPowerTagPhaseSensor(WiserSensor):
    """Optional instantaneous electrical measurement for one PowerTag phase."""

    _attr_entity_registry_enabled_default = False
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, data, device_id: int, quantity: str, phase: str) -> None:
        """Keep phase identity independent of the device's display name."""
        super().__init__(
            data,
            device_id,
            sensor_type=f"{quantity} phase {phase}",
            translation_key=f"phase_{quantity}",
            translation_placeholders={"phase": phase},
        )
        self._quantity = quantity
        self._phase = phase
        self._attr_device_class, self._attr_native_unit_of_measurement = {
            "power": (SensorDeviceClass.POWER, UnitOfPower.WATT),
            "voltage": (SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT),
            "current": (SensorDeviceClass.CURRENT, UnitOfElectricCurrent.AMPERE),
        }[quantity]

    @property
    def unique_id(self):
        """Return a stable ID for this device, measurement and phase."""
        return get_physical_entity_unique_id(
            self._data,
            "sensor",
            self._device_id,
            f"{self._quantity}_phase_{self._phase.lower()}",
        )

    @property
    def native_value(self) -> int | float | None:
        """Read live telemetry, preserving zero and missing measurements."""
        device = self._data.wiserhub.devices.get_by_id(self._device_id)
        equipment = getattr(device, "equipment", None)
        power = getattr(equipment, "power", None)
        if power is None or equipment.number_of_phases != "Three":
            return None
        accessor = {
            "power": "active_power",
            "voltage": "rms_voltage",
            "current": "rms_current",
        }[self._quantity]
        if self._phase != "A":
            accessor += f"_ph_{self._phase.lower()}"
        value = getattr(power, accessor, None)
        return value() if callable(value) else value

    @property
    def state(self):
        """Expose the live native measurement through the legacy sensor base."""
        return self.native_value

    @callback
    def _handle_coordinator_update(self) -> None:
        """Write updated telemetry after a hub refresh."""
        self.async_write_ha_state()

    @property
    def device_info(self):
        """Attach phase measurements to the existing physical PowerTag."""
        return {
            "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
        }


class WiserSmartplugPower(WiserSensor):
    """Sensor for the power of a Wiser SmartPlug."""

    def __init__(self, data, device_id, sensor_type="") -> None:
        """Initialise the operation mode sensor."""
        super().__init__(data, device_id, sensor_type)
        self._device = data.wiserhub.devices.smartplugs.get_by_id(device_id)
        self._last_delivered_power = 0

    @property
    def unique_id(self):
        """Return a stable ID across device and room renames."""
        entity_type = "power" if self._sensor_type == "Power" else "energy"
        return get_physical_entity_unique_id(
            self._data, "sensor", self._device_id, entity_type
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._device = self._data.wiserhub.devices.smartplugs.get_by_id(self._device_id)
        if self._sensor_type == "Power":
            self._state = self._device.instantaneous_power
        else:
            # Fix for api/hub returning 0 value in some situations causing issues with energy
            # monitoring showing high usage
            # Issue 223
            if self._device.delivered_power is not None:
                self._state = round(self._device.delivered_power / 1000, 2)
                self._last_delivered_power = round(
                    self._device.delivered_power / 1000, 2
                )

            else:
                self._state = self._last_delivered_power or STATE_UNKNOWN
        self.async_write_ha_state()

    @property
    def icon(self):
        """Return icon."""
        return "mdi:lightning-bolt-circle"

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
    def device_class(self):
        if self._sensor_type == "Power":
            return SensorDeviceClass.POWER
        return SensorDeviceClass.ENERGY

    @property
    def state_class(self):
        if self._sensor_type == "Power":
            return SensorStateClass.MEASUREMENT
        return SensorStateClass.TOTAL_INCREASING

    @property
    def native_value(self) -> float:
        """Return the state of the entity."""
        return self._state

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit this state is expressed in."""
        if self._sensor_type == "Power":
            return UnitOfPower.WATT
        return UnitOfEnergy.KILO_WATT_HOUR


class WiserExternalTemperatureDeltaSensor(
    WiserEntityMixin, CoordinatorEntity, SensorEntity
):
    """External feedback minus the hub's original measured room temperature."""

    _attr_has_entity_name = True
    _attr_translation_key = "temperature_delta"
    _attr_icon = "mdi:delta"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_device_class = SensorDeviceClass.TEMPERATURE_DELTA
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    def __init__(self, data, room_id: int) -> None:
        """Keep the room identity independent of its assigned source."""
        super().__init__(data)
        self._data = data
        self._room_id = room_id

    @property
    def unique_id(self):
        """Retain history when the room or source is renamed or reassigned."""
        return get_room_entity_unique_id(
            self._data, self._room_id, "temperature_delta"
        )

    @property
    def native_value(self):
        """Subtract Celsius measurements, leaving delta conversion to HA."""
        controller = self._data.external_room_control
        external = controller.external_temperature(self._room_id)
        room = self._data.wiserhub.rooms.get_by_id(self._room_id)
        wiser = getattr(room, "current_temperature", None)
        if external is None or isinstance(wiser, bool):
            return None
        try:
            wiser = float(wiser)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(wiser):
            return None
        return round(external - wiser, 2)

    @property
    def available(self):
        """Require a successful hub refresh and both usable measurements."""
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self):
        """Identify the measurement source and the difference direction."""
        return normalize_wiser_attributes({
            "external_temperature_sensor": (
                self._data.external_room_control.temperature_sensor_entity_id(
                    self._room_id
                )
            ),
            "difference_direction": "external_minus_wiser",
        })

    @property
    def device_info(self):
        """Attach the diagnostic to the existing logical room device."""
        return {
            "name": get_device_name(self._data, self._room_id, "room"),
            "identifiers": {
                (DOMAIN, get_identifier(self._data, self._room_id, "room"))
            },
            "manufacturer": MANUFACTURER,
            "model": "Room",
            **get_hub_via_device_info(self._data),
        }

    async def async_added_to_hass(self) -> None:
        """Update on source changes as well as hub refreshes and source expiry."""
        from homeassistant.helpers.event import (
            async_track_state_change_event,
            async_track_time_interval,
        )

        await super().async_added_to_hass()
        source = self._data.external_room_control.temperature_sensor_entity_id(
            self._room_id
        )
        if source:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, [source], self._async_source_updated
                )
            )
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._async_source_updated, timedelta(seconds=30)
            )
        )

    @callback
    def _async_source_updated(self, _event=None):
        """Publish source changes and expire stale values without a hub event."""
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self):
        """Publish the latest Wiser measurement and hub availability."""
        self.async_write_ha_state()


class WiserRoomScheduledSetpointSensor(WiserSensor):
    """Scheduled setpoint reported for a Wiser room without climate control."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_translation_key = "current_schedule_temperature"

    def __init__(self, data, room_id: int) -> None:
        """Initialize the scheduled setpoint sensor."""
        super().__init__(
            data,
            room_id,
            "Current Schedule Temperature",
            translation_key="current_schedule_temperature",
        )
        self._update_state()

    def _update_state(self) -> None:
        """Read the current ScheduledSetPoint value from the room."""
        room = self._data.wiserhub.rooms.get_by_id(self._device_id)
        self._state = room.scheduled_target_temperature if room else None

    @property
    def unique_id(self):
        """Return a stable ID when the room is renamed."""
        return get_room_entity_unique_id(
            self._data, self._device_id, "current_schedule_temperature"
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch the latest scheduled setpoint."""
        super()._handle_coordinator_update()
        self._update_state()
        self.async_write_ha_state()

    @property
    def device_info(self):
        """Attach the entity to its Wiser room device."""
        room = self._data.wiserhub.rooms.get_by_id(self._device_id)
        return {
            "name": get_device_name(self._data, self._device_id, "room"),
            "identifiers": {
                (DOMAIN, get_identifier(self._data, self._device_id, "room"))
            },
            "manufacturer": MANUFACTURER,
            "model": "Room",
            "suggested_area": room.name,
            **get_hub_via_device_info(self._data),
        }


class WiserTariffSensor(WiserSensor):
    """Expose energy tariff summaries and interval schedules."""

    def __init__(self, data, tariff_key: str) -> None:
        super().__init__(
            data,
            0,
            f"Energy Tariff {tariff_key.replace('_', ' ').title()}",
            translation_key=f"energy_tariff_{tariff_key}",
        )
        self._tariff_key = tariff_key
        self._update_state()

    @property
    def unique_id(self):
        return get_unique_id(
            self._data, "sensor", f"energy_tariff_{self._tariff_key}", 0
        )

    @property
    def available(self):
        """Keep discovered sensors through outages without reporting Unknown."""
        return super().available and self._state is not None

    @property
    def native_unit_of_measurement(self):
        """Use HA currency (or the override), without converting hub prices."""
        if self._tariff_key in ("forecast", "current_day"):
            return None  # The interval-count unit is translated in the catalogue.
        multiplier = 100 if self._tariff_key.endswith("100_multiplier") else 1
        return tariff_price_unit(tariff_currency(self._data), multiplier)

    @property
    def state_class(self):
        """Only current prices represent a measurement at the current time."""
        if self._tariff_key in ("current_price", "current_price_100_multiplier"):
            return SensorStateClass.MEASUREMENT
        return None

    def _update_state(self) -> None:
        snapshot = tariff_schedule_data(self._data)
        if self._tariff_key in ("forecast", "current_day"):
            intervals = snapshot[self._tariff_key]
            self._state = len(intervals) if snapshot["available"] and intervals else None
            self._attr_extra_state_attributes = {
                "intervals": intervals,
                "currency": snapshot["currency"],
                "price_unit": snapshot["unit"],
            }
        else:
            self._state = snapshot[self._tariff_key]
            self._attr_extra_state_attributes = {
                "currency": snapshot["currency"],
                "price_multiplier": 100 if self._tariff_key.endswith("100_multiplier") else 1,
            }

    @callback
    def _handle_coordinator_update(self) -> None:
        super()._handle_coordinator_update()
        self._update_state()
        self.async_write_ha_state()


class WiserLTSTempSensor(WiserSensor):
    """Sensor for long term stats for room temp and target temp"""

    def __init__(
        self, data, device_id, sensor_type="", ancillary_sensor_id: int = 0
    ) -> None:
        """Initialise the operation mode sensor."""
        self._lts_sensor_type = sensor_type
        if sensor_type == "current_temp":
            super().__init__(
                data,
                device_id,
                f"LTS Temperature {data.wiserhub.rooms.get_by_id(device_id).name}",
                use_device_class_name=True,
            )
        elif sensor_type == "floor_current_temp":
            sensor_name = (
                data.wiserhub.rooms.get_by_id(
                    data.wiserhub.devices.get_by_id(device_id).room_id
                ).name
                if data.wiserhub.devices.get_by_id(device_id).room_id
                else data.wiserhub.devices.get_by_id(device_id).name
            )
            super().__init__(
                data,
                device_id,
                f"LTS Floor Temperature {sensor_name}",
                translation_key="floor_temperature",
            )
        elif sensor_type == "smokealarm_temp":
            device = data.wiserhub.devices.get_by_id(device_id)
            if device.room_id and (
                room := data.wiserhub.rooms.get_by_id(device.room_id)
            ):
                name = f"{room.name} {device.name}  Temperature"
            else:
                name = f"{device.name} {device_id} Temperature"
            super().__init__(
                data,
                device_id,
                name,
                use_device_class_name=True,
            )
        # Added LTS Temperature sensor by LGO44 202512    
        elif sensor_type == "smartvalve_temp":
            sensor_name = (
                data.wiserhub.rooms.get_by_id(
                    data.wiserhub.devices.get_by_id(device_id).room_id
                ).name
                if data.wiserhub.devices.get_by_id(device_id).room_id
                else data.wiserhub.devices.get_by_id(device_id).product_model
            )
            super().__init__(
                data,
                device_id,
                f"LTS Temperature iTRV {sensor_name}",
                use_device_class_name=True,
            )
        elif sensor_type == "ufh_measured_temp":
            super().__init__(
                data,
                device_id,
                f"{data.wiserhub.devices.get_by_id(device_id).name} "
                "Measured Temperature",
            )
        elif sensor_type == "threshold_temp":
            super().__init__(
                data,
                device_id,
                "Temperature",
                ancillary_sensor_id,
                use_device_class_name=True,
            )
        else:
            super().__init__(
                data,
                device_id,
                f"LTS Target Temperature {data.wiserhub.rooms.get_by_id(device_id).name}",
                translation_key="target_temperature",
            )

    @property
    def unique_id(self):
        """Return a stable ID when a device or room is renamed."""
        if self._lts_sensor_type in {
            "floor_current_temp",
            "smokealarm_temp",
            "smartvalve_temp",
            "ufh_measured_temp",
        }:
            return get_physical_entity_unique_id(
                self._data,
                "sensor",
                self._device_id,
                self._lts_sensor_type,
            )
        if self._lts_sensor_type in {"current_temp", "current_target_temp"}:
            return get_room_entity_unique_id(
                self._data, self._device_id, self._lts_sensor_type
            )
        return super().unique_id

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        if self._lts_sensor_type == "current_temp":
            self._state = self._data.wiserhub.rooms.get_by_id(
                self._device_id
            ).current_temperature
        elif self._lts_sensor_type == "floor_current_temp":
            self._state = self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).floor_temperature_sensor.measured_temperature
        elif self._lts_sensor_type == "smokealarm_temp":
            self._state = self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).current_temperature
        elif self._lts_sensor_type == "smartvalve_temp":
            self._state = self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).current_temperature    
        elif self._lts_sensor_type == "ufh_measured_temp":
            self._state = self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).current_temperature
        elif self._lts_sensor_type == "threshold_temp":
            for th_sensor in self._data.wiserhub.devices.get_by_id(
                self._device_id
            ).threshold_sensors:
                if th_sensor.id == self._ancillary_sensor_id:
                    self._state = th_sensor.current_value
        else:
            self._state = room_target_temperature(
                self._data.wiserhub.rooms.get_by_id(self._device_id),
                (
                    self._data.wiserhub.system.away_mode_target_temperature
                    if self._data.wiserhub.system.is_away_mode_enabled
                    else TEMP_MINIMUM
                ),
                TEMP_OFF,
                TEMP_MINIMUM,
            )
        self.async_write_ha_state()

    @property
    def device_info(self):
        """Return device specific attributes."""
        if self._lts_sensor_type in [
            "floor_current_temp",
            "smokealarm_temp",
            "threshold_temp",
            "smartvalve_temp",
            "ufh_measured_temp",
        ]:
            return {
                "name": get_device_name(self._data, self._device_id),
                "identifiers": {(DOMAIN, get_identifier(self._data, self._device_id))},
                **get_hub_via_device_info(self._data),
            }
        return {
            "name": get_device_name(self._data, self._device_id, "room"),
            "identifiers": {
                (
                    DOMAIN,
                    get_identifier(self._data, self._device_id, "room"),
                )
            },
            "suggested_area": self._data.wiserhub.rooms.get_by_id(
                self._device_id
            ).name,
            **get_hub_via_device_info(self._data),
        }

    @property
    def icon(self):
        """Return icon for sensor"""
        if self._lts_sensor_type == "hotwater":
            return "mdi:water-boiler"
        if self._lts_sensor_type == "current_temp":
            return "mdi:home-thermometer"
        return "mdi:home-thermometer-outline"

    @property
    def device_class(self):
        return SensorDeviceClass.TEMPERATURE

    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        """Return the state of the entity."""
        return self._state

    @property
    def native_unit_of_measurement(self):
        return UnitOfTemperature.CELSIUS


class WiserOpenThermAttributeSensor(WiserSensor):
    """An opt-in sensor backed by an OpenTherm diagnostic attribute."""

    def __init__(self, data, sensor_key) -> None:
        self._sensor_key = sensor_key
        # Reuse the earlier modulation sensor's unique ID when it is enabled.
        sensor_type = (
            "relative_modulation_level"
            if sensor_key == "relative_modulation_level"
            else f"opentherm_{sensor_key}"
        )
        super().__init__(
            data,
            0,
            sensor_type,
            translation_key=sensor_key,
        )
        if sensor_key in OPENTHERM_DIAGNOSTIC_SENSOR_KEYS:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self):
        # Detection is sticky for registry continuity, but values are available
        # only while the hub reports usable live OpenTherm data.
        opentherm = self._data.wiserhub.system.opentherm
        return (
            super().available
            and opentherm is not None
            and opentherm.enabled
            and (
                self._sensor_key
                in {
                    "connection_status",
                    "coprocessor_update_status",
                    "coprocessor_version",
                }
                or opentherm.connection_status == "Connected"
            )
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        super()._handle_coordinator_update()
        try:
            self._state = opentherm_sensor_value(
                self._data.wiserhub.system.opentherm, self._sensor_key
            )
        except (AttributeError, KeyError, TypeError):
            self._state = None
        if self._sensor_key in {"connection_status", "coprocessor_update_status"}:
            self._state = _wiser_state_key(self._state)
        self.async_write_ha_state()

    @property
    def native_unit_of_measurement(self):
        if self._sensor_key in OPENTHERM_TEMPERATURE_SENSOR_KEYS:
            return UnitOfTemperature.CELSIUS
        if self._sensor_key == "ch_pressure_bar":
            return UnitOfPressure.BAR
        if self._sensor_key in {
            "minimum_modulation_level",
            "relative_modulation_level",
        }:
            return PERCENTAGE
        if self._sensor_key in {"estimated_boiler_output", "maximum_capacity_kw"}:
            return UnitOfPower.KILO_WATT
        if self._sensor_key == "hw_flow_rate":
            return UnitOfVolumeFlowRate.LITERS_PER_MINUTE
        return None

    @property
    def device_class(self):
        if self._sensor_key in OPENTHERM_TEMPERATURE_SENSOR_KEYS:
            return SensorDeviceClass.TEMPERATURE
        if self._sensor_key == "ch_pressure_bar":
            return SensorDeviceClass.PRESSURE
        if self._sensor_key == "hw_flow_rate":
            return SensorDeviceClass.VOLUME_FLOW_RATE
        if self._sensor_key in {"estimated_boiler_output", "maximum_capacity_kw"}:
            return SensorDeviceClass.POWER
        return None

    @property
    def state_class(self):
        if self._sensor_key in OPENTHERM_MEASUREMENT_SENSOR_KEYS:
            return SensorStateClass.MEASUREMENT
        return None

    @property
    def icon(self):
        if self._sensor_key == "delta_t":
            return "mdi:delta"
        if self._sensor_key == "boiler_exhaust_temperature":
            return "mdi:smoke"
        if self._sensor_key == "estimated_boiler_output":
            return "mdi:gas-burner"
        if self._sensor_key == "maximum_capacity_kw":
            return "mdi:gas-burner"
        if self._sensor_key == "coprocessor_version":
            return "mdi:chip"
        if self._sensor_key == "coprocessor_update_status":
            return "mdi:update"
        if self._sensor_key == "minimum_modulation_level":
            return "mdi:percent"
        if self._sensor_key == "relative_modulation_level":
            return "mdi:fire"
        if self._sensor_key == "ch_pressure_bar":
            return "mdi:gauge"
        if self._sensor_key == "hw_flow_rate":
            return "mdi:water-pump"
        if self._sensor_key.endswith("enabled") or self._sensor_key.endswith(
            ("read_write", "transfer_enable")
        ):
            return "mdi:toggle-switch"
        return "mdi:thermometer-water"


class WiserOpenThermFlameStatisticsSensor(WiserSensor):
    """Today's runtime of the OpenTherm flame-active status, from local midnight."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:chart-line"

    def __init__(self, data) -> None:
        super().__init__(
            data,
            0,
            "opentherm_flame_statistics",
            translation_key="flame_statistics",
        )
        self._history_coordinator = None
        self._history_setup_retry = None

    @property
    def available(self):
        return (
            super().available
            and self._history_coordinator is not None
            and self._history_coordinator.last_update_success
        )

    async def async_added_to_hass(self) -> None:
        """Start the daily history calculation after entities are registered."""
        await super().async_added_to_hass()
        await self._async_setup_history()

    async def _async_setup_history(self, _now=None) -> None:
        """Resolve Flame active and initialise Home Assistant's history engine."""
        if self._history_coordinator is not None:
            return

        # These internal helpers are only needed when the opt-in sensor is used.
        from homeassistant.components.history_stats.coordinator import (
            HistoryStatsUpdateCoordinator,
        )
        from homeassistant.components.history_stats.data import HistoryStats
        from homeassistant.helpers import entity_registry as er
        from homeassistant.helpers.event import async_call_later
        from homeassistant.helpers.template import Template

        source_unique_id = get_unique_id(
            self._data,
            "binary_sensor",
            "opentherm_flame_active",
            0,
        )
        source_entity_id = er.async_get(self.hass).async_get_entity_id(
            "binary_sensor", DOMAIN, source_unique_id
        )
        if source_entity_id is None:
            # Platforms are forwarded concurrently, so the binary sensor may
            # finish registration just after this sensor.
            self._history_setup_retry = async_call_later(
                self.hass, 1, self._async_setup_history
            )
            self.async_on_remove(self._history_setup_retry)
            return

        history = HistoryStats(
            self.hass,
            source_entity_id,
            [STATE_ON],
            Template("{{ today_at() }}", self.hass),
            Template("{{ now() }}", self.hass),
            None,
            timedelta(0),
        )
        coordinator = HistoryStatsUpdateCoordinator(
            self.hass,
            history,
            None,
            "Wiser OpenTherm flame statistics",
        )
        await coordinator.async_refresh()
        self._history_coordinator = coordinator
        self.async_on_remove(
            coordinator.async_add_listener(self._handle_history_update)
        )
        self.async_on_remove(coordinator.async_setup_state_listener())
        self._handle_history_update()

    @callback
    def _handle_history_update(self) -> None:
        """Publish flame runtime in hours."""
        state = self._history_coordinator.data
        self._state = (
            None
            if state is None or state.seconds_matched is None
            else state.seconds_matched / 3600
        )
        self.async_write_ha_state()


class WiserLTSOpenthermSensor(WiserSensor):
    """Sensor for long term stats for room temp and target temp"""

    def __init__(self, data, device_id, sensor_type="") -> None:
        """Initialise the operation mode sensor."""
        self._lts_sensor_type = sensor_type
        if sensor_type == "opentherm_flow_temp":
            super().__init__(
                data,
                device_id,
                "LTS Boiler Flow Temperature",
                translation_key="boiler_flow_temperature",
            )
        elif sensor_type == "opentherm_return_temp":
            super().__init__(
                data,
                device_id,
                "LTS Boiler Return Temperature",
                translation_key="boiler_return_temperature",
            )

    @property
    def available(self):
        # Keep the entity during outages without exposing a stale temperature.
        opentherm = self._data.wiserhub.system.opentherm
        return (
            super().available
            and opentherm is not None
            and opentherm.enabled
            and opentherm.connection_status == "Connected"
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        try:
            if self._lts_sensor_type == "opentherm_flow_temp":
                self._state = self._data.wiserhub.system.opentherm.operational_data.ch_flow_temperature
            elif self._lts_sensor_type == "opentherm_return_temp":
                self._state = self._data.wiserhub.system.opentherm.operational_data.ch_return_temperature
        except AttributeError:
            self._state = None
        self.async_write_ha_state()

    @property
    def device_info(self):
        """Return device specific attributes."""
        return get_hub_device_info(self._data)

    @property
    def extra_state_attributes(self):
        """Return additional info."""
        attrs = {}
        if self._lts_sensor_type == "opentherm_flow_temp":
            opentherm = self._data.wiserhub.system.opentherm
            if opentherm is not None:
                for key in OPENTHERM_SENSOR_PATHS:
                    # Flame statistics is calculated by Home Assistant's
                    # history engine; its OpenTherm path only indicates that
                    # the required flame-status bit is available.
                    if key == "flame_statistics":
                        continue
                    try:
                        attrs[key] = opentherm_sensor_value(opentherm, key)
                    except (AttributeError, KeyError, TypeError):
                        continue
        return normalize_wiser_attributes(attrs)

    @property
    def icon(self):
        """Return icon for sensor"""
        return "mdi:thermometer-water"

    @property
    def device_class(self):
        return SensorDeviceClass.TEMPERATURE

    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        """Return the state of the entity."""
        return self._state

    @property
    def native_unit_of_measurement(self):
        if self._state == "Off":
            return None
        return UnitOfTemperature.CELSIUS


class WiserLTSHumiditySensor(WiserSensor):
    """Sensor for long term stats for room temp and target temp"""

    def __init__(
        self, data, device_id, sensor_type="", ancillary_sensor_id: int = 0
    ) -> None:
        """Initialise the LTS Humidity."""
        super().__init__(
            data,
            device_id,
            f"LTS Humidity {data.wiserhub.rooms.get_by_id(data.wiserhub.devices.get_by_id(device_id).room_id).name}",
            use_device_class_name=True,
        )

    @property
    def unique_id(self):
        """Return a room-name-independent humidity sensor ID."""
        return get_physical_entity_unique_id(
            self._data, "sensor", self._device_id, "humidity"
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._state = self._data.wiserhub.devices.get_by_id(
            self._device_id
        ).current_humidity

        # Set humidity to unavailable if no value
        if self._state == 0:
            self._state = STATE_UNAVAILABLE

        self.async_write_ha_state()

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(
                self._data,
                self._data.wiserhub.devices.get_by_id(self._device_id).room_id,
                "room",
            ),
            "identifiers": {
                (
                    DOMAIN,
                    get_identifier(
                        self._data,
                        self._data.wiserhub.devices.get_by_id(self._device_id).room_id,
                        "room",
                    ),
                )
            },
            "manufacturer": MANUFACTURER,
            "model": "Room",
            "suggested_area": self._data.wiserhub.rooms.get_by_id(
                self._data.wiserhub.devices.get_by_id(self._device_id).room_id
            ).name,
            **get_hub_via_device_info(self._data),
        }

    @property
    def icon(self):
        """Return icon for sensor"""
        return "mdi:water-percent"

    @property
    def device_class(self):
        return SensorDeviceClass.HUMIDITY

    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        """Return the state of the entity."""
        return self._state

    @property
    def native_unit_of_measurement(self):
        return "%"


class WiserLTSDemandSensor(WiserSensor):
    """Sensor for long term stats for room temp and target temp"""

    def __init__(self, data, device_id, sensor_type="") -> None:
        """Initialise the operation mode sensor."""
        self._lts_sensor_type = sensor_type
        if self._lts_sensor_type == "heating":
            super().__init__(
                data,
                device_id,
                f"LTS Heating Demand Channel {device_id}",
                translation_key="heating_demand_channel",
                translation_placeholders={"channel": str(device_id)},
            )
        elif self._lts_sensor_type == "hotwater":
            super().__init__(
                data,
                device_id,
                "LTS Hot Water Demand",
                translation_key="hot_water_demand",
            )
        else:
            # Assume room demand
            super().__init__(
                data,
                device_id,
                f"LTS Heating Demand {data.wiserhub.rooms.get_by_id(device_id).name}",
                translation_key="heating_demand",
            )

    @property
    def unique_id(self):
        """Return a stable ID for room demand across room renames."""
        if self._lts_sensor_type == "room":
            return get_room_entity_unique_id(
                self._data, self._device_id, "heating_demand"
            )
        return super().unique_id

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        if self._lts_sensor_type == "heating":
            self._state = self._data.wiserhub.heating_channels.get_by_id(
                self._device_id
            ).percentage_demand
        elif self._lts_sensor_type == "hotwater":
            self._state = 100 if self._data.wiserhub.hotwater.is_heating else 0
        else:
            # Assume room demand
            self._state = self._data.wiserhub.rooms.get_by_id(
                self._device_id
            ).percentage_demand
        self.async_write_ha_state()

    @property
    def device_info(self):
        """Return device specific attributes."""
        if self._lts_sensor_type == "heating":
            return super().device_info
        if self._lts_sensor_type == "hotwater":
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

        return {
            "name": get_device_name(self._data, self._device_id, "room"),
            "identifiers": {
                (DOMAIN, get_identifier(self._data, self._device_id, "room"))
            },
            "manufacturer": MANUFACTURER,
            "model": "Room",
            "suggested_area": self._data.wiserhub.rooms.get_by_id(
                self._device_id
            ).name,
            **get_hub_via_device_info(self._data),
        }

    @property
    def icon(self):
        """Return icon for sensor"""
        if self._lts_sensor_type == "hotwater":
            return "mdi:water-boiler"
        return "mdi:radiator"

    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        """Return the state of the entity."""
        return self._state

    @property
    def native_unit_of_measurement(self):
        return PERCENTAGE


class WiserLTSPowerSensor(WiserSensor):
    """Sensor for long term stats for heating actuators power and energy"""

    def __init__(
        self, data, device_id, sensor_type="", name="", legacy_name=""
    ) -> None:
        """Initialise the operation mode sensor."""
        self._device_id = device_id
        self._lts_sensor_type = sensor_type
        self._device = data.wiserhub.devices.get_by_id(device_id)
        self._sensor_name = name
        if self._device.room_id == 0:
            device_name = self._device.product_type + " " + str(self._device.id)
        else:
            device_name = data.wiserhub.rooms.get_by_id(self._device.room_id).name

        if name:
            unique_id_name = legacy_name or name
            if sensor_type == "Power":
                super().__init__(
                    data,
                    device_id,
                    f"{unique_id_name.title()} ",
                    use_device_class_name=True,
                )
            else:
                super().__init__(
                    data,
                    device_id,
                    f"{unique_id_name.title()} ",
                    translation_key=(
                        "energy_received"
                        if sensor_type == "EnergyReceived"
                        else (
                            "total_energy"
                            if name == "Total Energy"
                            else "energy_delivered"
                        )
                    ),
                )
        elif sensor_type == "Power":
            super().__init__(
                data,
                device_id,
                f"LTS Power {device_name}",
                use_device_class_name=True,
            )
        else:
            super().__init__(
                data,
                device_id,
                f"LTS Energy {device_name}",
                translation_key=(
                    "energy_received"
                    if sensor_type == "EnergyReceived"
                    else "energy_delivered"
                ),
            )

    @property
    def unique_id(self):
        """Return a room-name-independent power or energy sensor ID."""
        entity_type = {
            "Power": "power",
            "Energy": "energy",
            "EnergyReceived": "energy_received",
        }[self._lts_sensor_type]
        return get_physical_entity_unique_id(
            self._data, "sensor", self._device_id, entity_type
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        if self._lts_sensor_type == "Power":
            if (
                self._data.wiserhub.devices.get_by_id(
                    self._device_id
                ).instantaneous_power
                is not None
            ):
                self._state = self._data.wiserhub.devices.get_by_id(
                    self._device_id
                ).instantaneous_power
            else:
                self._state = STATE_UNKNOWN
        elif self._lts_sensor_type == "Energy":
            if (
                self._data.wiserhub.devices.get_by_id(self._device_id).delivered_power
                is not None
            ):
                self._state = round(
                    self._data.wiserhub.devices.get_by_id(
                        self._device_id
                    ).delivered_power
                    / 1000,
                    2,
                )
            else:
                self._state = STATE_UNKNOWN
        elif self._lts_sensor_type == "EnergyReceived":
            if (
                self._data.wiserhub.devices.get_by_id(self._device_id).received_power
                is not None
            ):
                self._state = round(
                    self._data.wiserhub.devices.get_by_id(
                        self._device_id
                    ).received_power
                    / 1000,
                    2,
                )
            else:
                self._state = STATE_UNKNOWN
        self.async_write_ha_state()

    @property
    def device_info(self):
        """Return device specific attributes."""
        return {
            "name": get_device_name(
                self._data,
                self._device_id,
                "device",
            ),
            "identifiers": {
                (
                    DOMAIN,
                    get_identifier(
                        self._data,
                        self._device_id,
                        "device",
                    ),
                )
            },
            "manufacturer": MANUFACTURER,
            **get_hub_via_device_info(self._data),
        }

    @property
    def icon(self):
        """Return icon for sensor"""
        if self._lts_sensor_type == "Power":
            return (
                "mdi:home-lightning-bolt"
                # if self._data.wiserhub.devices.get_by_id(
                #    self._device_id
                # ).instantaneous_power
                # > 0
                # else "mdi:home-lightning-bolt-outline"
            )
        if self._lts_sensor_type == "Energy":
            return "mdi:home-lightning-bolt"
        return "mdi:home-lightning-bolt-outline"

    @property
    def device_class(self):
        if self._lts_sensor_type == "Power":
            return SensorDeviceClass.POWER
        else:
            return SensorDeviceClass.ENERGY

    @property
    def state_class(self):
        if self._lts_sensor_type == "Power":
            return SensorStateClass.MEASUREMENT
        else:
            return SensorStateClass.TOTAL_INCREASING

    @property
    def native_value(self) -> float:
        """Return the state of the entity."""
        return self._state

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit this state is expressed in."""
        if self._lts_sensor_type == "Power":
            return UnitOfPower.WATT
        else:
            return UnitOfEnergy.KILO_WATT_HOUR


class WiserThresholdSensor(WiserSensor):
    """Sensor for threshold devices."""

    def __init__(
        self, data, device_id, sensor_type="", ancillary_sensor_id: int = 0
    ) -> None:
        super().__init__(data, device_id, sensor_type, ancillary_sensor_id)
        self._device = data.wiserhub.devices.get_by_id(device_id)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        self._device = self._data.wiserhub.devices.get_by_id(self._device_id)
        self.async_write_ha_state()

    @property
    def state(self) -> float:
        """Return the state of the entity."""
        for th_sensor in self._data.wiserhub.devices.get_by_id(
            self._device_id
        ).threshold_sensors:
            if th_sensor.id == self._ancillary_sensor_id:
                return th_sensor.current_value
        return TEXT_UNKNOWN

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


class WiserThresholdLightLevelSensor(WiserThresholdSensor):
    """Sensor for light level of threshold devices."""

    @property
    def device_class(self):
        """Return sensor device class."""
        return SensorDeviceClass.ILLUMINANCE

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit this state is expressed in."""
        return LIGHT_LUX


class WiserThresholdTempSensor(WiserThresholdSensor):
    """Sensor for temp of threshold devices."""

    @property
    def device_class(self):
        """Return sensor device class."""
        return SensorDeviceClass.TEMPERATURE

    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit this state is expressed in."""
        return UnitOfTemperature.CELSIUS


class WiserThresholdHumiditySensor(WiserThresholdSensor):
    """Sensor for humidity level of threshold devices."""

    @property
    def device_class(self):
        """Return sensor device class."""
        return SensorDeviceClass.HUMIDITY

    @property
    def state_class(self):
        return SensorStateClass.MEASUREMENT

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit this state is expressed in."""
        return PERCENTAGE

class WiserEquipmentSensor(WiserSensor):
    """Definition of Wiser Equipment Sensor."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset(
        {
            "active_power",
            "energy",
            "energy_delivered",
            "energy_received",
            "rms_current",
            "rms_voltage",
            "total_active_power",
        }
    )

    def __init__(
        self, data, device_id=0, sensor_type="", equipment_id=None
    ) -> None:
        """Initialise the device sensor."""
        super().__init__(
            data, device_id, sensor_type, translation_key="equipment_power"
        )
        self._equipment_id = equipment_id
        self._device = self._get_equipment_device()
        self._state = self.native_value

    def _get_equipment_device(self):
        """Return the physical device associated with this equipment sensor."""
        if self._device_id == 0:
            return self._data.wiserhub.system if self._equipment_id is None else None
        return self._data.wiserhub.devices.get_by_id(self._device_id)

    def _get_equipment(self):
        """Return linked or standalone equipment data."""
        if getattr(self, "_equipment_id", None) is not None:
            collection = getattr(self._data.wiserhub.devices, "equipments", None)
            if collection is None:
                return None
            return collection.get_by_id(self._equipment_id)
        return getattr(self._device, "equipment", None)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        self._device = self._get_equipment_device()
        self._state = self.native_value
        self.async_write_ha_state()

    async def async_update(self) -> None:
        """Fetch new state data for the sensor."""
        await super().async_update()

    @property
    def icon(self):
        """Return icon."""
        return "mdi:home-lightning-bolt"

    @property
    def available(self) -> bool:
        """Return whether equipment data is currently available."""
        return (
            super().available
            and self._get_equipment() is not None
        )

    @property
    def native_value(self) -> float | None:
        """Return the native power value."""
        equipment = self._get_equipment()
        if equipment is None:
            return None

        power = equipment.power
        for value in (
            getattr(power, "total_active_power", None),
            getattr(power, "active_power", None),
            getattr(self._device, "instantaneous_power", None),
        ):
            if value is not None:
                return value

        return None

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the unit this state is expressed in."""
        return UnitOfPower.WATT

    @property
    def unique_id(self):
        """Return a stable ID for linked and standalone equipment."""
        if self._equipment_id is not None:
            return get_unique_id(
                self._data, "sensor", "Equipment", self._equipment_id
            )
        return super().unique_id
        
    @property
    def device_info(self):
        """Return device specific attributes."""
        equipment = self._get_equipment()
        if self._device is None:
            return {
                "name": getattr(equipment, "equipment_name", "Equipment"),
                "identifiers": {
                    (
                        DOMAIN,
                        f"{self._data.wiserhub.system.name} equipment "
                        f"{self._equipment_id}",
                    )
                },
                "manufacturer": MANUFACTURER,
                "model": getattr(equipment, "product_type", None),
                **get_hub_via_device_info(self._data),
            }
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
        """Return device state attributes."""
        equipment = self._get_equipment()
        if equipment is None:
            return {}

        power = equipment.power
        attrs = {
            "product_identifier": getattr(
                self._device, "product_identifier", None
            ),
            "equipment_name": equipment.equipment_name,
            "device_type": equipment.device_type,
            "family": equipment.equipment_family,
            "installation_type": equipment.installation_type,
            "equipment_id": equipment.id,
            "equipment_device_id": equipment.device_id,
            # The shared attribute formatter exposes this key in lowercase.
            "equipment_UUID": equipment.uuid,
            "controllable": equipment.controllable,
            "cloud_managed": equipment.cloud_managed,
            "monitored": equipment.monitored,
            "smart_compatible": equipment.smart_compatible,
            "smart_supported": equipment.smart_supported,
            "can_be_scheduled": equipment.can_be_scheduled,
            "onoff_green_schedule_supported": (
                equipment.onoff_green_schedule_supported
            ),
            "onoff_cost_schedule_supported": equipment.onoff_cost_schedule_supported,
            "functional_control_mode": equipment.functional_control_mode,
            "current_control_mode": equipment.current_control_mode,
            "available_control_states": getattr(
                equipment, "available_control_states", []
            ),
            "overview_schedule_id": getattr(
                equipment, "overview_schedule_id", None
            ),
            "pcm_mode": equipment.pcm_mode,
            "pcm_supported": equipment.pcm_supported,
            "pcm_priority": equipment.pcm_priority,
            "number_of_phases": equipment.number_of_phases,
            "direction": equipment.direction,
            "operating_status": equipment.operating_status,
            "fault_status": equipment.fault_status,
            "load_state_status": equipment.load_state_status,
            "load_state_command_optimized": equipment.load_state_command_optimized,
            "load_shedding_status": equipment.load_shedding_status,
            "load_state_command_prio": equipment.load_state_command_prio,
            "load_setpoint_command_prio": equipment.load_setpoint_command_prio,
            "active_power": power.active_power,
            "total_active_power": power.total_active_power,
        }

        delivered_energy = power.current_summation_delivered
        if delivered_energy is not None:
            attrs["energy"] = round(delivered_energy / 1000, 2)

        # PowerTagE attributes
        if equipment.device_type in ("PTE", "PowerTagE"):
            attrs["grid_limit"] = getattr(self._device, "grid_limit", None)
            # The shared attribute formatter exposes this key in lowercase.
            attrs["grid_limit_Uom"] = getattr(self._device, "grid_limit_uom", None)
            attrs["energy_export"] = getattr(self._device, "energy_export", None)
            attrs["self_consumption"] = getattr(self._device, "self_consumption", None)

            attrs["rms_current"] = power.rms_current
            attrs["rms_voltage"] = _equipment_rms_voltage(power)
            attrs["energy_received"] = power.current_summation_received

        # PowerTagE and SmartPlug attributes
        if equipment.device_type in ("PTE", "PowerTagE", "SmartPlug"):
            attrs["energy_delivered"] = power.current_summation_delivered

        if equipment.device_type == "SmartPlug":
            attrs["stated_power"] = getattr(equipment, "stated_power", None)

        if equipment.device_type == "EVSE":
            attrs["cable_stated_power"] = getattr(
                equipment, "cable_stated_power", None
            )

        return normalize_wiser_attributes(attrs)

class WiserLTSWeatherSensor(WiserSensor):
    """Sensor for long term stats for weather temperature and Next days 2PM temperature"""

    def __init__(self, data, device_id, sensor_type="") -> None:
        """Initialise the operation mode sensor."""
        self._lts_sensor_type = sensor_type
        if sensor_type == "temperature":
            super().__init__(
                data,
                device_id,
                "LTS Weather Temperature",
                translation_key="weather_temperature",
            )
        elif sensor_type == "next_day_2pm_temperature":
            super().__init__(
                data,
                device_id,
                "LTS Weather Next Day 2PM Temperature",
                translation_key="weather_next_day_2pm_temperature",
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Fetch new state data for the sensor."""
        super()._handle_coordinator_update()
        weather = getattr(self._data.wiserhub.system, "weather", None)
        if self._lts_sensor_type == "temperature":
            self._state = getattr(weather, "temperature", None)
        elif self._lts_sensor_type == "next_day_2pm_temperature":
            self._state = getattr(weather, "next_day_2pm_temperature", None)
        self.async_write_ha_state()

    @property
    def device_info(self):
        """Return device specific attributes."""
        return get_hub_device_info(self._data)


    @property
    def icon(self):
        """Return icon for sensor"""
        return "mdi:thermometer-water"

    @property
    def device_class(self):
        return SensorDeviceClass.TEMPERATURE

    @property
    def state_class(self):
        """Keep measurement statistics for current weather, not forecasts."""
        if self._lts_sensor_type == "temperature":
            return SensorStateClass.MEASUREMENT
        return None

    @property
    def native_value(self):
        """Return the state of the entity."""
        return self._state

    @property
    def native_unit_of_measurement(self):
        if self._state == "Off":
            return None
        return UnitOfTemperature.CELSIUS
