"""Wiser Data Update Coordinator."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging

from aioWiserHeatAPI.wiserhub import (
    TEMP_MAXIMUM,
    TEMP_MINIMUM,
    WiserAPI,
    WiserHubAuthenticationError,
    WiserHubConnectionError,
    WiserHubRESTError,
)

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .connection import https_api_options
from .demo_data import DEMO_ENTRY_FLAG
from .demo_hub import DEMO_LISTEN_HOST, DemoHub
from .const import (
    CONF_AUTOMATIONS_HW_AUTO_MODE,
    CONF_AUTOMATIONS_HW_BOOST_MODE,
    CONF_AUTOMATIONS_HW_CLIMATE,
    CONF_AUTOMATIONS_HW_HEAT_MODE,
    CONF_AUTOMATIONS_HW_SENSOR_ENTITY_ID,
    CONF_AUTOMATIONS_PASSIVE,
    CONF_PASSIVE_ROOM_STRATEGIES,
    CONF_PASSIVE_DISABLE_WHEN_AWAY,
    CONF_TEMPERATURE_INCREMENT,
    CONF_AUTOMATIONS_HW_CLIMATE_EXPERIMENTAL,
    CONF_HEATING_BOOST_TEMP,
    CONF_HEATING_BOOST_TIME,
    CONF_HW_BOOST_TIME,
    CONF_LEGACY_NAMING,
    CONF_OPENTHERM_EVER_CONNECTED,
    CONF_RESTORE_MANUAL_TEMP_OPTION,
    CONF_SETPOINT_MODE,
    CONF_WISER_CLIMATE_CONTROLS,
    CUSTOM_DATA_STORE,
    DEFAULT_BOOST_TEMP,
    DEFAULT_BOOST_TEMP_TIME,
    DEFAULT_HW_AUTO_MODE,
    DEFAULT_HW_BOOST_MODE,
    DEFAULT_HW_HEAT_MODE,
    DEFAULT_PASSIVE_TEMP_INCREMENT,
    CONTROL_STRATEGIES,
    DEFAULT_PASSIVE_CONTROL_STRATEGY,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SETPOINT_MODE,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)
from .external_room_control import ExternalRoomControlController
from .tariffs import async_prepare_tariff_timezones

_LOGGER = logging.getLogger(__name__)


@dataclass
class WiserSettings:
    """Class to hold settings."""

    minimum_temp: float
    maximum_temp: float
    boost_temp: float
    boost_time: int
    hw_boost_time: int
    setpoint_mode: str
    enable_moments: bool
    enable_lts_sensors: bool
    enable_hw_climate: bool
    previous_target_temp_option: str
    hw_auto_mode: str
    hw_heat_mode: str
    hw_sensor_entity_id: str
    hw_target_temperature: float


@dataclass
class WiserData:
    """Class to hold Wiser data."""

    # settings: WiserSettings = field(init=False, default_factory=dict)
    data: dict


class WiserUpdateCoordinator(DataUpdateCoordinator):
    """Wiser hub data update coordinator."""

    config_entry: ConfigEntry

    def __init__(
        self, hass: HomeAssistant, config_entry: ConfigEntry, *, demo: DemoHub | None = None
    ) -> None:
        """Initialize data update coordinator."""
        self.scan_interval = config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN} ({config_entry.unique_id})",
            update_method=self.async_update_data,
            update_interval=timedelta(
                seconds=self.scan_interval
                if self.scan_interval > MIN_SCAN_INTERVAL
                else MIN_SCAN_INTERVAL
            ),
        )

        self.hub_version = 0
        self.last_update_time = datetime.now()
        self.last_update_status = ""
        self.hub_update_lock = asyncio.Lock()
        self.minimum_temp = TEMP_MINIMUM
        self.maximum_temp = TEMP_MAXIMUM

        self.legacy_naming = config_entry.options.get(CONF_LEGACY_NAMING, True)
        self.tariff_currency_override = config_entry.options.get("tariff_currency")
        self.wiser_climate_controls = config_entry.options.get(
            CONF_WISER_CLIMATE_CONTROLS, True
        )

        # Main option params
        self.boost_temp = config_entry.options.get(
            CONF_HEATING_BOOST_TEMP, DEFAULT_BOOST_TEMP
        )
        self.boost_time = config_entry.options.get(
            CONF_HEATING_BOOST_TIME, DEFAULT_BOOST_TEMP_TIME
        )
        self.hw_boost_time = config_entry.options.get(
            CONF_HW_BOOST_TIME, DEFAULT_BOOST_TEMP_TIME
        )
        self.setpoint_mode = config_entry.options.get(
            CONF_SETPOINT_MODE, DEFAULT_SETPOINT_MODE
        )
        self.previous_target_temp_option = config_entry.options.get(
            CONF_RESTORE_MANUAL_TEMP_OPTION, "Schedule"
        )

        # Passive Mode Automation option params
        passive_options = config_entry.options.get(CONF_AUTOMATIONS_PASSIVE, {})
        self.passive_mode_enabled = bool(
            passive_options.get(CONF_AUTOMATIONS_PASSIVE, False)
        )
        configured_room_strategies = passive_options.get(
            CONF_PASSIVE_ROOM_STRATEGIES, {}
        )
        self.passive_room_strategies = (
            {
                str(room_id): strategy
                for room_id, strategy in configured_room_strategies.items()
                if strategy in CONTROL_STRATEGIES
            }
            if isinstance(configured_room_strategies, dict)
            else {}
        )
        self.passive_temperature_increment = passive_options.get(
            CONF_TEMPERATURE_INCREMENT, DEFAULT_PASSIVE_TEMP_INCREMENT
        )

        # External Room Control and Passive schedule runtime controller
        self.external_room_control = ExternalRoomControlController(
            hass, config_entry, self
        )

        # HW Climate Automation
        self.hw_sensor_entity_id = config_entry.options.get(
            CONF_AUTOMATIONS_HW_CLIMATE, {}
        ).get(CONF_AUTOMATIONS_HW_SENSOR_ENTITY_ID)
        self.enable_hw_climate = config_entry.options.get(
            CONF_AUTOMATIONS_HW_CLIMATE, {}
        ).get(CONF_AUTOMATIONS_HW_CLIMATE, False)
        self.hw_auto_mode = config_entry.options.get(
            CONF_AUTOMATIONS_HW_CLIMATE, {}
        ).get(CONF_AUTOMATIONS_HW_AUTO_MODE, DEFAULT_HW_AUTO_MODE)
        self.hw_heat_mode = config_entry.options.get(
            CONF_AUTOMATIONS_HW_CLIMATE, {}
        ).get(CONF_AUTOMATIONS_HW_HEAT_MODE, DEFAULT_HW_HEAT_MODE)
        self.hw_boost_mode = config_entry.options.get(
            CONF_AUTOMATIONS_HW_CLIMATE, {}
        ).get(CONF_AUTOMATIONS_HW_BOOST_MODE, DEFAULT_HW_BOOST_MODE)
        self.hw_climate_experimental_mode = config_entry.options.get(
            CONF_AUTOMATIONS_HW_CLIMATE, {}
        ).get(CONF_AUTOMATIONS_HW_CLIMATE_EXPERIMENTAL, False)

        self.is_demo = config_entry.data.get(DEMO_ENTRY_FLAG) is True
        if self.is_demo:
            if demo is None or demo.port is None:
                raise ValueError("Demo entry requires a running loopback simulator")
            self.wiserhub = WiserAPI(
                host=DEMO_LISTEN_HOST,
                port=demo.port,
                secret=demo.secret,
                extra_config_file=demo.extra_config_file,
                enable_automations=self.passive_mode_enabled,
            )
        else:
            self.wiserhub = WiserAPI(
                host=config_entry.data[CONF_HOST],
                port=config_entry.data.get(CONF_PORT, 80),
                secret=str(config_entry.data[CONF_PASSWORD]).strip(),
                extra_config_file=hass.config.config_dir + CUSTOM_DATA_STORE,
                enable_automations=self.passive_mode_enabled,
                **https_api_options(config_entry.data),
            )

        # Initialise api parameters
        self.wiserhub.api_parameters.opentherm_ever_connected = config_entry.data.get(
            CONF_OPENTHERM_EVER_CONNECTED, False
        )
        self.wiserhub.api_parameters.stored_manual_target_temperature_alt_source = (
            self.previous_target_temp_option
        )
        self.wiserhub.api_parameters.passive_mode_increment = (
            self.passive_temperature_increment
        )
        self.wiserhub.api_parameters.passive_mode_disable_when_away = bool(
            passive_options.get(CONF_PASSIVE_DISABLE_WHEN_AWAY, False)
        )
        self.wiserhub.api_parameters.passive_mode_temperature_limiter_provider = (
            self.external_room_control.uses_temperature_limiter
        )
        self.wiserhub.api_parameters.passive_mode_lower_temp_provider = (
            self.external_room_control.passive_lower_temperature
        )
        self.wiserhub.api_parameters.passive_mode_upper_temp_provider = (
            self.external_room_control.passive_upper_temperature
        )

        self.wiserhub.api_parameters.boost_temp_delta = self.boost_temp

        # HW climate mode
        self.wiserhub.api_parameters.hw_climate_mode = self.enable_hw_climate

    def passive_room_strategy(self, room_id) -> str:
        """Return the Passive Mode strategy for an externally controlled room."""
        scheduled = self.external_room_control.scheduled_passive_control(room_id)
        if scheduled is not None:
            return scheduled["strategy"]
        return self.passive_room_strategies.get(
            str(room_id), DEFAULT_PASSIVE_CONTROL_STRATEGY
        )

    @callback
    def async_publish_hub_update(self) -> None:
        """Refresh subscribed panels after the coordinator sets availability."""
        async_dispatcher_send(
            self.hass, "wiser_update_received", self.wiserhub.system.name
        )

    async def async_cancel_passive_overrides(self, room) -> None:
        """Confirm cancellation without running heating control during readback."""
        # Both API heating control and the integration's scheduled Passive
        # writes share this lock so neither can reapply the override mid-cancel.
        async with self.hub_update_lock:
            if not await room.cancel_overrides():
                message = "Could not confirm that Wiser cancelled the room override."
                try:
                    snapshot = await self.wiserhub.get_hub_data()
                except (
                    WiserHubConnectionError,
                    WiserHubAuthenticationError,
                    WiserHubRESTError,
                ) as err:
                    raise HomeAssistantError(message) from err
                domain = snapshot.get("Domain") if isinstance(snapshot, dict) else None
                rooms = domain.get("Room") if isinstance(domain, dict) else None
                if not isinstance(rooms, list):
                    rooms = []
                reported = next(
                    (
                        entry for entry in rooms
                        if isinstance(entry, dict) and entry.get("id") == room.id
                    ),
                    None,
                )
                if reported is None or reported.get("OverrideType") != "None":
                    raise HomeAssistantError(message)
            await self.external_room_control.async_cancel_passive_lower_override(room.id)
            await self.external_room_control.async_cancel_upper_override(room.id)

    async def async_update_data(self) -> WiserData:
        """Update data from hub."""
        try:
            self.last_update_status = "Failed"
            async with self.hub_update_lock:
                await self.wiserhub.read_hub_data()
            await async_prepare_tariff_timezones(self)
            self.hub_version = self.wiserhub.system.hardware_generation
            self.last_update_time = datetime.now()
            self.last_update_status = "Success"

            _LOGGER.info("Hub update completed for %s", self.wiserhub.system.name)

            try:
                await self.external_room_control.async_update()
            except asyncio.CancelledError:
                raise
            except Exception as ex:  # pylint: disable=broad-except  # noqa: BLE001
                _LOGGER.error("External Room Control update failed: %s", ex)

        except (
            WiserHubConnectionError,
            WiserHubAuthenticationError,
            WiserHubRESTError,
        ) as ex:
            _LOGGER.warning(
                "Error fetching wiser (%s) data. %s",
                f"{DOMAIN}-{self.config_entry.data.get(CONF_NAME)}",
                ex,
            )
            raise UpdateFailed(str(ex)) from ex
        except asyncio.CancelledError:
            raise
        except Exception as ex:  # pylint: disable=broad-except  # noqa: BLE001
            _LOGGER.error(
                "Unknown error fetching wiser (%s) data. %s.  Please report this error to the integration owner",
                f"{DOMAIN}-{self.config_entry.data.get(CONF_NAME)}",
                ex,
            )
            raise UpdateFailed(str(ex)) from ex
        else:
            return True
