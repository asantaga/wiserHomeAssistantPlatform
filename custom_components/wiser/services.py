# Initialise global services
import asyncio
from functools import partial
import logging
import os
from pathlib import Path

import voluptuous as vol
from aioWiserHeatAPI.exceptions import (
    WiserHubAuthenticationError,
    WiserHubConnectionError,
    WiserHubResponseError,
)
from .const import (
    ATTR_FILENAME,
    ATTR_HUB,
    ATTR_OPENTHERM_ENDPOINT,
    ATTR_OPENTHERM_PARAM,
    ATTR_OPENTHERM_PARAM_VALUE,
    ATTR_OPENTHERM_TEMPERATURE,
    ATTR_OPENTHERM_REQUEST_ID,
    ATTR_SCHEDULE,
    ATTR_SCHEDULE_ID,
    ATTR_SCHEDULE_NAME,
    ATTR_TIME_PERIOD,
    ATTR_TO_ENTITY_ID,
    CONF_OPENTHERM_COMMAND_RETRIES,
    DATA,
    DEFAULT_BOOST_TEMP_TIME,
    DEFAULT_OPENTHERM_COMMAND_RETRIES,
    DOMAIN,
    EVENT_OPENTHERM_COMMAND_FAILED,
    WISER_SERVICES,
)
from .coordinator import WiserHubRESTError
from .helpers import (
    get_config_entry_id_by_name,
    get_identifier,
    get_instance_count,
    is_wiser_config_id,
)
from .opentherm import (
    async_set_parameter,
    opentherm_api_parameter,
    opentherm_parameter_feedback,
    opentherm_parameter_matches,
    parse_parameter_value,
)
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_MODE,
)
from homeassistant.core import HomeAssistant, callback, ServiceCall
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
    UnknownUser,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.translation import async_get_translations

_LOGGER = logging.getLogger(__name__)

OPENTHERM_CONFIRMATION_WINDOW = 90


def _resolve_schedule_path(config_dir: str, filename: str) -> str:
    """Resolve a schedule filename within Wiser's private schedule directory."""
    if not filename:
        raise ServiceValidationError("Specify a Wiser schedule filename.")

    try:
        schedule_dir = Path(config_dir).resolve() / "wiser" / "schedules"
        path = (schedule_dir / filename).resolve()
    except (OSError, RuntimeError, ValueError):
        raise ServiceValidationError("Invalid Wiser schedule filename.") from None

    if schedule_dir not in path.parents:
        raise ServiceValidationError(
            "Schedule files must be inside the Home Assistant wiser/schedules directory."
        )
    return str(path)


async def _async_require_hotwater_control(hass, context, instance) -> None:
    """Apply control permissions to the hot-water device on the selected hub."""
    if not context.user_id:
        return
    user = await hass.auth.async_get_user(context.user_id)
    if user is None:
        raise UnknownUser(context=context)
    if user.is_admin:
        return

    hotwater = instance.wiserhub.hotwater
    identifier = (DOMAIN, get_identifier(instance, hotwater.id, "hot_water"))
    config_entry_id = instance.config_entry.entry_id
    device_registry = dr.async_get(hass)
    # Remove the fallback once the minimum supported Home Assistant is 2026.8.0.
    get_by_identifier = getattr(
        device_registry, "async_get_device_by_identifier", None
    )
    if get_by_identifier:
        device = get_by_identifier(identifier, config_entry_id)
    else:
        device = device_registry.async_get_device(identifiers={identifier})
    if device is not None and any(
        entry.platform == DOMAIN
        and entry.config_entry_id == config_entry_id
        and entry.domain in {"climate", "select", "switch"}
        and user.permissions.check_entity(entry.entity_id, POLICY_CONTROL)
        for entry in er.async_entries_for_device(er.async_get(hass), device.id)
    ):
        return
    raise Unauthorized(context=context, permission=POLICY_CONTROL)


async def async_setup_services(hass: HomeAssistant, data):
    GET_SCHEDULE_SCHEMA = vol.Schema(
        {
            vol.Required(ATTR_ENTITY_ID): cv.entity_ids,
            vol.Optional(ATTR_FILENAME, default=""): vol.Coerce(str),
        }
    )

    SET_SCHEDULE_SCHEMA = vol.Schema(
        {
            vol.Required(ATTR_ENTITY_ID): cv.entity_ids,
            vol.Required(ATTR_FILENAME): vol.Coerce(str),
        }
    )

    SET_SCHEDULE_FROM_DATA_SCHEMA = vol.Schema(
        {
            vol.Required(ATTR_ENTITY_ID): cv.entity_ids,
            vol.Required(ATTR_SCHEDULE): cv.template,
        }
    )

    COPY_SCHEDULE_SCHEMA = vol.Schema(
        {
            vol.Required(ATTR_ENTITY_ID): cv.entity_id,
            vol.Required(ATTR_TO_ENTITY_ID): cv.entity_ids,
        }
    )

    ASSIGN_SCHEDULE_SCHEMA = vol.Schema(
        {
            vol.Optional(ATTR_ENTITY_ID): cv.entity_id,
            vol.Optional(ATTR_SCHEDULE_ID): vol.Coerce(int),
            vol.Optional(ATTR_SCHEDULE_NAME): vol.Coerce(str),
            vol.Required(ATTR_TO_ENTITY_ID): cv.entity_ids,
        }
    )

    SET_DEVICE_MODE_SCHEMA = vol.Schema(
        {
            vol.Required(ATTR_ENTITY_ID): cv.entity_ids,
            vol.Required(ATTR_MODE): vol.Coerce(str),
        }
    )

    BOOST_HOTWATER_SCHEMA = vol.Schema(
        {
            vol.Optional(ATTR_TIME_PERIOD, default=DEFAULT_BOOST_TEMP_TIME): vol.Coerce(
                int
            ),
            vol.Optional(ATTR_HUB, default=""): vol.Coerce(str),
        }
    )

    SEND_OPENTHERM_COMMAND_SCHEMA = vol.Schema(
        {
            vol.Optional(ATTR_OPENTHERM_ENDPOINT, default=""): vol.Coerce(str),
            vol.Required(ATTR_OPENTHERM_PARAM): vol.Coerce(str),
            # ``parameter_value`` remains available for existing YAML callers.
            # The action UI uses the friendlier Celsius ``temperature`` field.
            vol.Exclusive(ATTR_OPENTHERM_PARAM_VALUE, "opentherm_value"): vol.Any(
                str, bool, int, float
            ),
            vol.Exclusive(ATTR_OPENTHERM_TEMPERATURE, "opentherm_value"): vol.Coerce(
                float
            ),
            # Optional caller token used to correlate asynchronous confirmation
            # failures without coupling Wiser to any consuming integration.
            vol.Optional(ATTR_OPENTHERM_REQUEST_ID): vol.Coerce(str),
            vol.Optional(ATTR_HUB, default=""): vol.Coerce(str),
        }
    )

    def get_entity_from_entity_id(entity: str):
        """Get wiser entity from entity_id"""
        domain = entity.split(".", 1)[0]
        entity_comp = hass.data.get("entity_components", {}).get(domain)
        if entity_comp:
            return entity_comp.get_entity(entity)
        return None

    async def get_schedule(service_call):
        """Handle the service call."""
        entity_ids = service_call.data[ATTR_ENTITY_ID]
        for entity_id in entity_ids:
            filename = service_call.data[ATTR_FILENAME] or (
                f"schedule_{entity_id.split('.', 1)[1]}.yaml"
            )
            entity = get_entity_from_entity_id(entity_id)
            if entity:
                if hasattr(entity, "get_schedule"):
                    filename = await hass.async_add_executor_job(
                        _resolve_schedule_path, hass.config.config_dir, filename
                    )
                    file_dir = os.path.dirname(filename)
                    try:
                        await hass.async_add_executor_job(
                            partial(os.makedirs, file_dir, exist_ok=True)
                        )
                    except OSError:
                        raise HomeAssistantError(
                            "Unable to create the Wiser schedule directory."
                        ) from None
                    fn = getattr(entity, "get_schedule")
                    await fn(filename)
                else:
                    _LOGGER.error(
                        f"Cannot save schedule from entity {entity_id}.  Please see wiki for entities to choose"
                    )
            else:
                _LOGGER.error(
                    f"Invalid entity. {entity_id} does not exist in this integration"
                )

    async def set_schedule(service_call):
        """Handle the service call."""
        entity_ids = service_call.data[ATTR_ENTITY_ID]
        filename = await hass.async_add_executor_job(
            _resolve_schedule_path,
            hass.config.config_dir,
            service_call.data[ATTR_FILENAME],
        )
        for entity_id in entity_ids:
            entity = get_entity_from_entity_id(entity_id)
            if entity:
                if hasattr(entity, "set_schedule"):
                    fn = getattr(entity, "set_schedule")
                    await fn(filename)
                else:
                    _LOGGER.error(
                        f"Cannot set schedule for entity {entity_id}.  Please see wiki for entities to choose"
                    )
            else:
                _LOGGER.error(
                    f"Invalid entity. {entity_id} does not exist in this integration"
                )

    @callback
    async def set_schedule_from_data(service_call: ServiceCall):
        """Handle the service call."""
        schedule = service_call.data[ATTR_SCHEDULE]
        schedule.hass = hass

        entity_ids = service_call.data[ATTR_ENTITY_ID]
        for entity_id in entity_ids:
            entity = get_entity_from_entity_id(entity_id)
            if entity:
                if hasattr(entity, "set_schedule_from_data"):
                    fn = getattr(entity, "set_schedule_from_data")
                    await fn(schedule.async_render(parse_result=False))
                else:
                    _LOGGER.error(
                        f"Cannot set schedule for entity {entity_id}.  Please see wiki for entities to choose"
                    )
            else:
                _LOGGER.error(
                    f"Invalid entity. {entity_id} does not exist in this integration"
                )

    @callback
    async def copy_schedule(service_call):
        """Handle the service call"""
        entity_id = service_call.data[ATTR_ENTITY_ID]
        to_entity_ids = service_call.data[ATTR_TO_ENTITY_ID]
        for to_entity_id in to_entity_ids:
            from_entity = get_entity_from_entity_id(entity_id)
            to_entity = get_entity_from_entity_id(to_entity_id)

            if from_entity and to_entity:
                # Check from entity is a schedule entity
                if hasattr(from_entity, "copy_schedule"):
                    fn = getattr(from_entity, "copy_schedule")
                    await fn(to_entity)
                else:
                    _LOGGER.error(
                        f"Cannot copy schedule from entity {from_entity.name}.  Please see wiki for entities to choose"
                    )
            else:
                from_entity_id_text = entity_id if not from_entity else ""
                to_entity_id_text = to_entity_id if not to_entity else ""
                and_text = " and " if not from_entity and not to_entity else ""
                _LOGGER.error(
                    f"Invalid entity - {from_entity_id_text}{and_text}{to_entity_id_text} does not exist in this integration"  # noqa=E501
                )
            return False

    @callback
    async def assign_schedule(service_call):
        """Handle the service call"""
        entity_id = service_call.data.get(ATTR_ENTITY_ID)
        schedule_id = service_call.data.get(ATTR_SCHEDULE_ID)
        schedule_name = service_call.data.get(ATTR_SCHEDULE_NAME)
        to_entity_ids = service_call.data[ATTR_TO_ENTITY_ID]

        if entity_id is not None:
            # Assign schedule from this entity to another
            for to_entity_id in to_entity_ids:
                from_entity = get_entity_from_entity_id(entity_id)
                to_entity = get_entity_from_entity_id(to_entity_id)

                if from_entity and to_entity:
                    if hasattr(from_entity, "assign_schedule_to_another_entity"):
                        fn = getattr(from_entity, "assign_schedule_to_another_entity")
                        await fn(to_entity)
                    else:
                        _LOGGER.error(
                            f"Cannot assign schedule from entity {from_entity.name}. Please see wiki for entities to choose"  # noqa=E501
                        )
                else:
                    from_entity_id_text = entity_id if not from_entity else ""
                    to_entity_id_text = to_entity_id if not to_entity else ""
                    and_text = " and " if not from_entity and not to_entity else ""
                    _LOGGER.error(
                        f"Invalid entity - {from_entity_id_text}{and_text}{to_entity_id_text} does not exist in this integration"  # noqa=E501
                    )
        elif schedule_id is not None:
            # Assign scheduel with id to this entity
            for to_entity_id in to_entity_ids:
                to_entity = get_entity_from_entity_id(to_entity_id)
                if to_entity:
                    if hasattr(to_entity, "assign_schedule_by_id_or_name"):
                        fn = getattr(to_entity, "assign_schedule_by_id_or_name")
                        await fn(schedule_id, None)
                    else:
                        _LOGGER.error(
                            f"Cannot assign schedule to entity {to_entity.name}. Please see wiki for entities to choose"
                        )
        elif schedule_name is not None:
            # Assign schedule with name to this entity
            for to_entity_id in to_entity_ids:
                to_entity = get_entity_from_entity_id(to_entity_id)
                if to_entity:
                    if hasattr(to_entity, "assign_schedule_by_id_or_name"):
                        fn = getattr(to_entity, "assign_schedule_by_id_or_name")
                        await fn(None, schedule_name)
                    else:
                        _LOGGER.error(
                            f"Cannot assign schedule to entity {to_entity.name}. Please see wiki for entities to choose"
                        )
        else:
            # Create default schedule and assign to entity
            for to_entity_id in to_entity_ids:
                entity = get_entity_from_entity_id(to_entity_id)
                if hasattr(entity, "create_schedule"):
                    fn = getattr(entity, "create_schedule")
                    await fn()
                else:
                    _LOGGER.error(
                        f"Cannot assign schedule to entity {to_entity.name}.  Please see wiki for entities to choose"
                    )

    @callback
    async def set_device_mode(service_call):
        """Handle the service call."""
        entity_ids = service_call.data[ATTR_ENTITY_ID]
        mode = service_call.data[ATTR_MODE]
        if user_id := service_call.context.user_id:
            user = await hass.auth.async_get_user(user_id)
            if user is None:
                raise UnknownUser(context=service_call.context)
            if not user.is_admin:
                for entity_id in entity_ids:
                    if not user.permissions.check_entity(entity_id, POLICY_CONTROL):
                        raise Unauthorized(
                            context=service_call.context,
                            entity_id=entity_id,
                            permission=POLICY_CONTROL,
                        )
        for entity_id in entity_ids:
            entity = get_entity_from_entity_id(entity_id)
            if entity:
                if hasattr(entity, "async_set_mode"):
                    if mode.lower() in [option.lower() for option in entity.options]:
                        fn = getattr(entity, "async_set_mode")
                        await fn(mode)
                    else:
                        _LOGGER.error(
                            f"{mode} is not a valid mode for this device.  Options are {entity.options}"
                        )
                else:
                    _LOGGER.error(
                        f"Cannot set mode for entity {entity_id}.  Please see wiki for entities to choose"
                    )
            else:
                _LOGGER.error(
                    f"Invalid entity. {entity_id} does not exist in this integration"
                )

    @callback
    async def async_boost_hotwater(service_call):
        time_period = service_call.data[ATTR_TIME_PERIOD]
        hub = service_call.data[ATTR_HUB]
        instance = data

        if hub:
            config_entry_id = (
                hub
                if is_wiser_config_id(hass, hub)
                else get_config_entry_id_by_name(hass, hub)
            )
            hub_data = hass.data[DOMAIN].get(config_entry_id, {})
            instance = hub_data.get(DATA)
            if instance is None:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="opentherm_hub_not_loaded",  # The specified Wiser hub is not loaded.
                )
        elif get_instance_count(hass) > 1:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="opentherm_hub_required",  # Multiple hubs: select one explicitly.
            )

        # If hub has hotwater functionality, call boost
        if instance.wiserhub.hotwater:
            await _async_require_hotwater_control(hass, service_call.context, instance)
            if time_period > 0:
                _LOGGER.info(f"Boosting Hot Water for {time_period}m")
                await instance.wiserhub.hotwater.boost(time_period)
            else:
                _LOGGER.info("Cancelling Hot Water boost")
                await instance.wiserhub.hotwater.cancel_overrides()
            await instance.async_refresh()
        else:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="hot_water_not_supported",  # This hub has no hot-water functionality.
            )

    async def async_set_opentherm_parameter(service_call):
        """Handle an administrator's low-level OpenTherm write."""
        endpoint = service_call.data[ATTR_OPENTHERM_ENDPOINT]
        param = opentherm_api_parameter(
            service_call.data[ATTR_OPENTHERM_PARAM]
        )
        if ATTR_OPENTHERM_TEMPERATURE in service_call.data:
            # The Wiser API represents temperatures in tenths of a degree.
            value = round(service_call.data[ATTR_OPENTHERM_TEMPERATURE] * 10)
        elif ATTR_OPENTHERM_PARAM_VALUE in service_call.data:
            value = service_call.data[ATTR_OPENTHERM_PARAM_VALUE]
        else:
            raise _opentherm_validation_error("opentherm_temperature_required")
        request_id = service_call.data.get(ATTR_OPENTHERM_REQUEST_ID)
        hub = service_call.data[ATTR_HUB]
        instance = data

        if hub:
            config_entry_id = (
                hub
                if is_wiser_config_id(hass, hub)
                else get_config_entry_id_by_name(hass, hub)
            )
            if not config_entry_id:
                raise _opentherm_validation_error("opentherm_hub_not_found")
            instance = hass.data[DOMAIN].get(config_entry_id, {}).get(DATA)
            if instance is None:
                raise _opentherm_validation_error("opentherm_hub_not_loaded")
        elif get_instance_count(hass) > 1:
            raise _opentherm_validation_error("opentherm_hub_required")

        await async_write_opentherm_parameter(
            hass,
            instance,
            endpoint,
            param,
            value,
            request_id=request_id,
            context=service_call.context,
        )

    async_register_admin_service(
        hass,
        DOMAIN,
        WISER_SERVICES["SERVICE_GET_SCHEDULE"],
        get_schedule,
        schema=GET_SCHEDULE_SCHEMA,
    )

    async_register_admin_service(
        hass,
        DOMAIN,
        WISER_SERVICES["SERVICE_SET_SCHEDULE"],
        set_schedule,
        schema=SET_SCHEDULE_SCHEMA,
    )

    # A shared schedule can change devices beyond the requested entity.
    async_register_admin_service(
        hass,
        DOMAIN,
        WISER_SERVICES["SERVICE_SET_SCHEDULE_FROM_DATA"],
        set_schedule_from_data,
        schema=SET_SCHEDULE_FROM_DATA_SCHEMA,
    )

    async_register_admin_service(
        hass,
        DOMAIN,
        WISER_SERVICES["SERVICE_COPY_SCHEDULE"],
        copy_schedule,
        schema=COPY_SCHEDULE_SCHEMA,
    )

    async_register_admin_service(
        hass,
        DOMAIN,
        WISER_SERVICES["SERVICE_ASSIGN_SCHEDULE"],
        assign_schedule,
        schema=ASSIGN_SCHEDULE_SCHEMA,
    )

    hass.services.async_register(
        DOMAIN,
        WISER_SERVICES["SERVICE_SET_DEVICE_MODE"],
        set_device_mode,
        schema=SET_DEVICE_MODE_SCHEMA,
    )

    if data.wiserhub.hotwater:
        hass.services.async_register(
            DOMAIN,
            WISER_SERVICES["SERVICE_BOOST_HOTWATER"],
            async_boost_hotwater,
            schema=BOOST_HOTWATER_SCHEMA,
        )

    async_register_admin_service(
        hass,
        DOMAIN,
        WISER_SERVICES["SERVICE_SEND_OPENTHERM_COMMAND"],
        async_set_opentherm_parameter,
        schema=SEND_OPENTHERM_COMMAND_SCHEMA,
    )


def _opentherm_validation_error(key, **placeholders):
    """Use HA metadata for translated UI errors and English diagnostics."""
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders={
            name: str(value) for name, value in placeholders.items()
        },
    )


async def async_write_opentherm_parameter(
    hass, instance, endpoint, param, value, *, request_id, context
) -> None:
    """Write an authorized OpenTherm command and verify the hub response."""

    async def localized_message(key, fallback, **placeholders):
        """Render an integration exception string in the HA language."""
        try:
            translations = await async_get_translations(
                hass,
                hass.config.language,
                "exceptions",
                integrations={DOMAIN},
            )
            template = translations.get(
                f"component.{DOMAIN}.exceptions.{key}.message", fallback
            )
            return template.format(**placeholders)
        except (KeyError, ValueError):
            return fallback.format(**placeholders)

    if not instance.wiserhub.system.opentherm:
        raise _opentherm_validation_error("opentherm_not_supported")
    config_entry = instance.config_entry
    max_retries = config_entry.options.get(
        CONF_OPENTHERM_COMMAND_RETRIES, DEFAULT_OPENTHERM_COMMAND_RETRIES
    )
    lock = getattr(instance, "_opentherm_write_lock", None)
    if lock is None:
        lock = instance._opentherm_write_lock = asyncio.Lock()

    revision = getattr(instance, "_opentherm_write_revision", 0) + 1
    instance._opentherm_write_revision = revision
    previous_verification = getattr(
        instance, "_opentherm_verification_task", None
    )
    if previous_verification is not None:
        previous_verification.cancel()
        instance._opentherm_verification_task = None

    async def write_parameter():
        try:
            await async_set_parameter(
                instance.wiserhub.system, endpoint, param, value
            )
        except ValueError as err:
            raise _opentherm_validation_error(
                "opentherm_invalid_parameter", error=err
            ) from err
        except (
            WiserHubRESTError,
            WiserHubConnectionError,
            WiserHubResponseError,
            WiserHubAuthenticationError,
        ) as err:
            raise _opentherm_validation_error(
                "opentherm_write_failed", parameter=param, error=err
            ) from err

    async def verify_on_next_update():
        update_received = asyncio.Event()
        remove_listener = instance.async_add_listener(update_received.set)
        retries_attempted = 0
        retry_error = None
        notification_id = (
            f"wiser_opentherm_"
            f"{getattr(instance.wiserhub.system, 'name', 'hub')}_{param}"
        )
        deadline = (
            asyncio.get_running_loop().time() + OPENTHERM_CONFIRMATION_WINDOW
        )

        async def dismiss_previous_failure():
            """Remove a stale warning after a later confirmed command."""
            await hass.services.async_call(
                "persistent_notification",
                "dismiss",
                {
                    "notification_id": notification_id
                },
                blocking=False,
            )

        async def report_failure_if_still_mismatched():
            """Report only a mismatch that survives the full window."""
            if (
                instance._opentherm_write_revision != revision
                or instance.last_update_status != "Success"
                or opentherm_parameter_matches(
                    instance.wiserhub.system, endpoint, param, value
                )
                is not False
            ):
                return

            reported = opentherm_parameter_feedback(
                instance.wiserhub.system, endpoint, param
            )
            requested = parse_parameter_value(value) / 10
            if retry_error is None:
                _LOGGER.warning(
                    "OpenTherm parameter %s still does not match after %s "
                    "retries: requested=%s reported=%s",
                    param,
                    retries_attempted,
                    requested,
                    reported,
                )
                message = await localized_message(
                    "opentherm_confirmation_failed",
                    "OpenTherm parameter {parameter} did not remain at "
                    "{requested} °C after the final "
                    "{window}-second confirmation window. Wiser reports "
                    "{reported} °C. No further retry will be sent.",
                    parameter=param,
                    requested=f"{requested:g}",
                    window=OPENTHERM_CONFIRMATION_WINDOW,
                    reported=f"{reported:g}",
                )
            else:
                _LOGGER.warning(
                    "Unable to retry OpenTherm parameter %s: %s; "
                    "requested=%s reported=%s",
                    param,
                    retry_error,
                    requested,
                    reported,
                )
                message = await localized_message(
                    "opentherm_retry_failed",
                    "OpenTherm parameter {parameter} did not remain at "
                    "{requested} °C, and its retry could not be sent: "
                    "{error}. Wiser reports {reported} °C. No further "
                    "retry will be sent.",
                    parameter=param,
                    requested=f"{requested:g}",
                    error=retry_error,
                    reported=f"{reported:g}",
                )
            title = await localized_message(
                "opentherm_notification_title", "Wiser OpenTherm command"
            )
            event_data = {
                "request_id": request_id,
                "endpoint": endpoint,
                "parameter": param,
                "requested": requested,
                "reported": reported,
            }
            if retry_error is not None:
                event_data["error"] = str(retry_error)
            hass.bus.async_fire(
                EVENT_OPENTHERM_COMMAND_FAILED,
                event_data,
                context=context,
            )
            await hass.services.async_call(
                "persistent_notification",
                "create",
                {
                    "title": title,
                    "message": message,
                    "notification_id": notification_id,
                },
                blocking=False,
            )

        try:
            while True:
                remaining = deadline - asyncio.get_running_loop().time()
                timed_out = remaining <= 0
                if remaining <= 0:
                    _LOGGER.debug(
                        "OpenTherm confirmation window expired for parameter %s",
                        param,
                    )
                else:
                    try:
                        await asyncio.wait_for(update_received.wait(), remaining)
                    except asyncio.TimeoutError:
                        timed_out = True
                        _LOGGER.debug(
                            "OpenTherm confirmation window expired for parameter %s",
                            param,
                        )

                if not timed_out:
                    update_received.clear()
                if instance._opentherm_write_revision != revision:
                    return
                if instance.last_update_status != "Success":
                    if timed_out:
                        return
                    continue

                matches = opentherm_parameter_matches(
                    instance.wiserhub.system, endpoint, param, value
                )
                if matches is None:
                    return
                if matches:
                    if retries_attempted or timed_out:
                        await dismiss_previous_failure()
                        return
                    continue

                # Let each retry settle before acting on another mismatch.
                if not timed_out and (retries_attempted or max_retries == 0):
                    continue
                if retries_attempted >= max_retries:
                    await report_failure_if_still_mismatched()
                    return

                async with lock:
                    if instance._opentherm_write_revision != revision:
                        return
                    retries_attempted += 1
                    _LOGGER.warning(
                        "OpenTherm parameter %s did not match after writing; "
                        "retry %s of %s",
                        param,
                        retries_attempted,
                        max_retries,
                    )
                    try:
                        await write_parameter()
                    except HomeAssistantError as err:
                        # This verifier runs after the service call has
                        # returned, so surface a failed retry through the
                        # same event and notification as a rejected value.
                        # Keep the transport detail machine-readable in the
                        # event and notification. The translated wrapper is
                        # intended for the original foreground action only.
                        retry_error = err.__cause__ or err
                        if retries_attempted < max_retries:
                            deadline = (
                                asyncio.get_running_loop().time()
                                + OPENTHERM_CONFIRMATION_WINDOW
                            )
                        continue
                    retry_error = None
                    # Give the retry its own complete confirmation window.
                    # Time spent confirming the original write must not
                    # shorten the period in which the retry may settle.
                    deadline = (
                        asyncio.get_running_loop().time()
                        + OPENTHERM_CONFIRMATION_WINDOW
                    )
                    # Do not let the refresh initiated by the retry count as
                    # independent confirmation that the boiler rejected it.
                    remove_listener()
                    await instance.async_refresh()
                    update_received = asyncio.Event()
                    remove_listener = instance.async_add_listener(
                        update_received.set
                    )
        finally:
            remove_listener()
            if (
                getattr(instance, "_opentherm_verification_task", None)
                is asyncio.current_task()
            ):
                instance._opentherm_verification_task = None

    # Keep each initial write atomic per hub. A later command increments
    # the revision and cancels this command's pending confirmation.
    async with lock:
        await write_parameter()
        await instance.async_refresh()

        matches = opentherm_parameter_matches(
            instance.wiserhub.system, endpoint, param, value
        )
        if matches is not None:
            instance._opentherm_verification_task = (
                config_entry.async_create_background_task(
                    hass,
                    verify_on_next_update(),
                    f"Wiser OpenTherm confirmation: {param}",
                    eager_start=False,
                )
            )
