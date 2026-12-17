"""Constants  for Wiser Platform.

https://github.com/asantaga/wiserHomeAssistantPlatform
Angelosantagata@gmail.com

"""

from enum import StrEnum
import json
from pathlib import Path

# Keep the manifest as the single source of truth for the integration version.
VERSION = json.loads(Path(__file__).with_name("manifest.json").read_text("utf-8"))[
    "version"
]
DOMAIN = "wiser"
CONF_LEGACY_NAMING = "legacy_naming"
DATA_WISER_CONFIG = "wiser_config"
URL_BASE = "/wiser"
CONF_LOAD_DASHBOARD_CARDS = "load_dashboard_cards"
CONF_PRE_CACHE_RESOURCE_IMAGES = "pre_cache_resource_images"
CONF_SHOW_WISER_SIDEBAR = "show_wiser_sidebar"
CONF_WISER_CLIMATE_CONTROLS = "wiser_climate_controls"
CONF_OPTIONAL_ENTITY_SUPPORT = "optional_entity_support"
CONF_KNOWN_CAPABILITIES = "known_capabilities"
WISER_CLIMATE_CONTROLS_MIN_HA_VERSION = (2026, 7)
CONF_WISER_PANEL_CONFIG = "wiser_panel_config"
CONF_WISER_ROOM_NAMES = "wiser_room_names"


def _load_card_manifest():
    """Load the shared card registry used by packaging and runtime setup."""
    try:
        registry = json.loads(
            (Path(__file__).parent / "frontend/cards.json").read_text("utf-8")
        )
        return registry.get("cards", []) if isinstance(registry, dict) else registry
    except FileNotFoundError:
        # Keep setup resilient if an incomplete installation omits the registry.
        return []


CARD_MANIFEST = _load_card_manifest()


WISER_PLATFORMS = [
    "binary_sensor",
    "climate",
    "sensor",
    "switch",
    "select",
    "button",
    "number",
    "light",
    "cover",
    "water_heater",
    "update",
]
DATA = "data"
UPDATE_TRACK = "update_track"
UPDATE_LISTENER = "update_listener"
MIN_SCAN_INTERVAL = 10
CUSTOM_DATA_STORE = "/.storage/wiser_custom_data"

# Hub
MANUFACTURER = "Drayton Wiser"
MANUFACTURER_SCHNEIDER = "Schneider Electric"
ENTITY_PREFIX = "Wiser"
ROOM = "Room"
HOT_WATER = "Hot Water"

# Notifications
NOTIFICATION_ID = "wiser_notification"
NOTIFICATION_TITLE = "Wiser Component Setup"


class HWCycleModes(StrEnum):
    """HW cycle modes for HW climate automation."""

    CONTINUOUS = "Continuous"
    ONCE = "Once"


# Default Values
DEFAULT_BOOST_TEMP = 2
DEFAULT_BOOST_TEMP_TIME = 60
DEFAULT_SCAN_INTERVAL = 30
DEFAULT_SETPOINT_MODE = "normal"
DEFAULT_PASSIVE_TEMP_INCREMENT = 0.5
PASSIVE_TYPE_INTERNAL = "internal"
PASSIVE_TYPE_EXTERNAL = "external"
DEFAULT_PASSIVE_TYPE = PASSIVE_TYPE_INTERNAL
CONTROL_STRATEGY_MODULATING = "modulating"
CONTROL_STRATEGY_TEMPERATURE_LIMITER = "temperature_limiter"
CONTROL_STRATEGIES = [
    CONTROL_STRATEGY_MODULATING,
    CONTROL_STRATEGY_TEMPERATURE_LIMITER,
]
DEFAULT_PASSIVE_CONTROL_STRATEGY = CONTROL_STRATEGY_MODULATING
DEFAULT_HW_AUTO_MODE = HWCycleModes.CONTINUOUS
DEFAULT_HW_HEAT_MODE = HWCycleModes.CONTINUOUS
DEFAULT_HW_BOOST_MODE = HWCycleModes.CONTINUOUS
HW_CLIMATE_MIN_TEMP = 10
HW_CLIMATE_MAX_TEMP = 80

# Setpoint Modes
SETPOINT_MODE_BOOST = "boost"
SETPOINT_MODE_BOOST_AUTO = "boost auto mode only"

# Custom Configs
CONF_ADDITIONAL_SENSORS = "additional_sensors"
CONF_AUTOMATIONS_PASSIVE = "automations_passive_mode"
CONF_AUTOMATIONS_PASSIVE_TYPE = "passive_type"
CONF_PASSIVE_DISABLE_WHEN_AWAY = "disable_when_away"
CONF_PASSIVE_ROOM_STRATEGIES = "room_strategies"
CONF_TEMPERATURE_INCREMENT = "temperature_increment"
CONF_LEGACY_PASSIVE_TEMP_INCREMENT = "passive_mode_temperature_increments"
CONF_CONTROL_STRATEGY = "control_strategy"
CONF_AUTOMATIONS_EXTERNAL_PASSIVE = "automations_external_passive_mode"
CONF_AUTOMATIONS_EXTERNAL_ROOM_CONTROL = "automations_external_room_control"
CONF_EXTERNAL_ROOM_CONTROL_ASSIGNMENTS = "external_room_control_assignments"
CONF_EXTERNAL_TEMPERATURE_SENSOR_ASSIGNMENTS = (
    "external_temperature_sensor_assignments"
)
CONF_EXTERNAL_TEMPERATURE_TOLERANCE = "external_temperature_tolerance"
CONF_EXTERNAL_TEMPERATURE_BOOST_DURATION = "external_temperature_boost_duration"
CONF_EXTERNAL_TEMPERATURE_BOOST_MODE = "external_temperature_boost_mode"
CONF_EXTERNAL_TEMPERATURE_FIXED_BOOST = "external_temperature_fixed_boost"
CONF_EXTERNAL_TEMPERATURE_PROPORTIONAL_MULTIPLIER = (
    "external_temperature_proportional_multiplier"
)
CONF_EXTERNAL_TEMPERATURE_MAX_BOOST = "external_temperature_max_boost"
CONF_EXTERNAL_TEMPERATURE_STALE_MINUTES = "external_temperature_stale_minutes"
EXTERNAL_TEMPERATURE_BOOST_FIXED = "fixed"
EXTERNAL_TEMPERATURE_BOOST_PROPORTIONAL = "proportional"
DEFAULT_EXTERNAL_TEMPERATURE_TOLERANCE = 0.5
DEFAULT_EXTERNAL_TEMPERATURE_BOOST_DURATION = 60
DEFAULT_EXTERNAL_TEMPERATURE_FIXED_BOOST = 1.0
DEFAULT_EXTERNAL_TEMPERATURE_PROPORTIONAL_MULTIPLIER = 1.5
DEFAULT_EXTERNAL_TEMPERATURE_MAX_BOOST = 5.0
DEFAULT_EXTERNAL_TEMPERATURE_STALE_MINUTES = 30
CONF_HEATING_BOOST_TEMP = "heating_boost_temp"
CONF_HEATING_BOOST_TIME = "heating_boost_time"
CONF_HW_BOOST_TIME = "hotwater_boost_time"
CONF_SETPOINT_MODE = "setpoint_mode"
CONF_HOSTNAME = "hostname"
CONF_REQUIRE_HTTPS = "require_https"
CONF_HTTPS_FINGERPRINT = "https_fingerprint"
CONF_RESTORE_MANUAL_TEMP_OPTION = "restore_manual_temp_option"
CONF_AUTOMATIONS_HW_CLIMATE = "automations_hw_climate"
CONF_AUTOMATIONS_HW_CLIMATE_EXPERIMENTAL = "experimental_mode"
CONF_AUTOMATIONS_HW_AUTO_MODE = "hotwater_auto_mode"
CONF_AUTOMATIONS_HW_CLIMATE = "hotwater_climate"
CONF_AUTOMATIONS_HW_HEAT_MODE = "hotwater_heat_mode"
CONF_AUTOMATIONS_HW_BOOST_MODE = "hotwater_boost_mode"
CONF_AUTOMATIONS_HW_SENSOR_ENTITY_ID = "hotwater_sensor_entity_id"
CONF_DEPRECATED_HW_TARGET_TEMP = "hotwater_target_temperature"
CONF_OPENTHERM_EVER_CONNECTED = "opentherm_ever_connected"
CONF_OPENTHERM_HOT_WATER_CAPABLE = "opentherm_hot_water_capable"
CONF_OPENTHERM_COMMAND_RETRIES = "opentherm_command_retries"
CONF_OPENTHERM_SENSORS = "opentherm_sensors"
CONF_OPENTHERM_HOT_WATER_CONTROL = "opentherm_hot_water_control"
CONF_OPENTHERM_HOT_WATER_MANUAL_TEMP = "opentherm_hot_water_manual_temperature"
CONF_OPENTHERM_HOT_WATER_SENSOR_ENTITY_ID = (
    "opentherm_hot_water_sensor_entity_id"
)
CONF_OPENTHERM_HOT_WATER_PRESETS = "opentherm_hot_water_presets"
CONF_EQUIPMENT_SENSORS = "equipment_sensors"
OPENTHERM_HOT_WATER_SCHEDULE = "opentherm_hot_water_schedule"

DEFAULT_OPENTHERM_HOT_WATER_MANUAL_TEMP = 45.0
DEFAULT_OPENTHERM_COMMAND_RETRIES = 1
MAX_OPENTHERM_COMMAND_RETRIES = 5
DEFAULT_OPENTHERM_HOT_WATER_PRESET_TEMP = 55.0
MAX_OPENTHERM_HOT_WATER_PRESETS = 10
OPENTHERM_HOT_WATER_DEFAULT_BOOSTS = (15, 30, 45)
CONF_SCHEDULE_SETPOINT_ROOMS = "schedule_setpoint_rooms"

# Custom Attributes
ATTR_OPENTHERM_ENDPOINT = "endpoint"
ATTR_OPENTHERM_PARAM = "parameter"
ATTR_OPENTHERM_PARAM_VALUE = "parameter_value"
ATTR_OPENTHERM_TEMPERATURE = "temperature"
ATTR_OPENTHERM_REQUEST_ID = "request_id"
ATTR_HUB = "hub"
ATTR_TIME_PERIOD = "time_period"
ATTR_FILENAME = "filename"
ATTR_TO_ENTITY_ID = "to_entity_id"
ATTR_SCHEDULE_ID = "schedule_id"
ATTR_SCHEDULE_NAME = "schedule_name"
ATTR_SCHEDULE = "schedule"

# Events
EVENT_OPENTHERM_COMMAND_FAILED = "wiser_opentherm_command_failed"


# Signal icons
SIGNAL_STRENGTH_ICONS = {
    "Online": "mdi:wifi-strength-4",
    "NoSignal": "mdi:wifi-strength-alert-outline",
    "Poor": "mdi:wifi-strength-1",
    "Medium": "mdi:wifi-strength-2",
    "Good": "mdi:wifi-strength-3",
    "VeryGood": "mdi:wifi-strength-4",
}

WISER_SERVICES = {
    "SERVICE_BOOST_HEATING": "boost_heating",
    "SERVICE_BOOST_HOTWATER": "boost_hotwater",
    "SERVICE_ASSIGN_SCHEDULE": "assign_schedule",
    "SERVICE_COPY_SCHEDULE": "copy_schedule",
    "SERVICE_GET_SCHEDULE": "get_schedule",
    "SERVICE_SET_SCHEDULE": "set_schedule",
    "SERVICE_SET_SCHEDULE_FROM_DATA": "set_schedule_from_string",
    "SERVICE_SET_DEVICE_MODE": "set_device_mode",
    "SERVICE_SEND_OPENTHERM_COMMAND": "set_opentherm_parameter",
}

WISER_BOOST_PRESETS = {
    "Boost 30m": 30,
    "Boost 1h": 60,
    "Boost 2h": 120,
    "Boost 3h": 180,
}

WISER_SETPOINT_MODES = {
    "Normal": "Normal",
    "Boost": "Boost",
    "BoostAuto": "Boost in auto mode only",
}

WISER_RESTORE_TEMP_DEFAULT_OPTIONS = ["Current", "Scheduled", "Minimum"]
