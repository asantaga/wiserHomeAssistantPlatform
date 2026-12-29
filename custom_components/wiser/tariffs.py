"""Currency labels and read-only tariff data shared by sensors and the frontend."""

from datetime import UTC, datetime
import math
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


TARIFF_CURRENCY_OPTION = "tariff_currency"
TARIFF_PRICE_KEYS = {
    "daily_average": "daily_average",
    "daily_average_100_multiplier": "daily_averagex100",
    "current_price": "current_price",
    "current_price_100_multiplier": "current_pricex100",
}
TARIFF_SENSOR_KEYS = (*TARIFF_PRICE_KEYS, "forecast", "current_day")


def tariff_hardware_supported(system):
    """Rule out Gen 1 and let reported data establish support on other hubs."""
    return getattr(system, "hardware_generation", None) != 1


def normalize_tariff_currency(value):
    """Normalize an optional three-letter currency code without converting prices."""
    if not isinstance(value, str):
        return None
    value = value.strip().upper()
    return value if re.fullmatch(r"[A-Z]{3}", value) else None


def tariff_currency(data, hass=None):
    """Use the hub override, falling back to Home Assistant's current currency."""
    override = normalize_tariff_currency(getattr(data, "tariff_currency_override", None))
    hass = hass or getattr(data, "hass", None)
    return override or normalize_tariff_currency(
        getattr(getattr(hass, "config", None), "currency", None)
    )


def tariff_price_unit(currency, multiplier=1):
    """Label original prices and their x100 presentation without changing values."""
    if not currency:
        return None
    if multiplier == 100:
        # x100 is not necessarily a minor currency unit (for example, JPY).
        return {"EUR": "ct/kWh", "GBP": "p/kWh", "USD": "¢/kWh"}.get(
            currency, f"{currency}/100 kWh"
        )
    return f"{currency}/kWh"


def _price(value):
    """Keep finite numeric prices, including zero and negative values."""
    return (
        value if isinstance(value, (int, float))
        and not isinstance(value, bool) and math.isfinite(value) else None
    )


def _zone(name):
    """Resolve an IANA timezone, leaving unknown hub identifiers unavailable."""
    try:
        return ZoneInfo(name) if isinstance(name, str) else None
    except (ValueError, ZoneInfoNotFoundError, OSError):
        return None


def _resolve_timezones(display_name, hub_name):
    """Load zoneinfo files in the executor, retaining safe fallbacks."""
    display_zone = _zone(display_name) or UTC
    return display_zone, _zone(hub_name) or display_zone


async def async_prepare_tariff_timezones(data):
    """Resolve changed timezone identifiers before publishing coordinator data.

    Retain both successful and invalid lookups on this coordinator so synchronous
    sensor and websocket readers never access zoneinfo files.
    """
    names = (
        getattr(data.hass.config, "time_zone", None),
        getattr(data.wiserhub.system, "timezone_identifier", None),
    )
    if getattr(data, "_tariff_timezone_names", None) == names:
        return
    zones = await data.hass.async_add_executor_job(_resolve_timezones, *names)
    data._tariff_timezones = zones
    data._tariff_timezone_names = names


def parse_hub_timestamp(value, timezone, *, to_utc=False):
    """Parse a hub timestamp, rejecting nonexistent local wall times."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone)
            # Do not silently turn a nonexistent DST wall time into another time.
            if parsed.astimezone(UTC).astimezone(timezone).replace(tzinfo=None) != parsed.replace(tzinfo=None):
                return None
        return parsed.astimezone(UTC) if to_utc else parsed
    except (ValueError, OverflowError):
        return None


def _intervals(collection, timezone):
    """Serialize valid intervals without mutating the API's data structures."""
    output = []
    for interval in getattr(collection, "all", collection) or ():
        start = parse_hub_timestamp(getattr(interval, "begin", None), timezone, to_utc=True)
        end = parse_hub_timestamp(getattr(interval, "end", None), timezone, to_utc=True)
        price = _price(getattr(interval, "price", None))
        if start is None or end is None or end <= start or price is None:
            continue
        item = {"from": start.isoformat(), "to": end.isoformat(), "price": price}
        if (identifier := getattr(interval, "id", None)) is not None:
            item["id"] = identifier
        output.append(item)
    return sorted(output, key=lambda item: item["from"])


def tariff_schedule_data(data, hass=None):
    """Return a read-only, hub-scoped tariff snapshot for sensors and schedules."""
    hass = hass or getattr(data, "hass", None)
    display_zone, hub_zone = getattr(data, "_tariff_timezones", (UTC, UTC))
    system = data.wiserhub.system
    energy = None
    if tariff_hardware_supported(system):
        tariffs = getattr(data.wiserhub, "tariffs", None)
        energy = getattr(tariffs, "energy_tariff", None)
    currency = tariff_currency(data, hass)
    output = {
        "hub": system.name,
        "currency": currency,
        "unit": tariff_price_unit(currency),
        "time_zone": getattr(display_zone, "key", "UTC"),
        **{key: _price(getattr(energy, attribute, None))
           for key, attribute in TARIFF_PRICE_KEYS.items()},
        "current_day": _intervals(getattr(energy, "current_day", None), hub_zone),
        "forecast": _intervals(getattr(energy, "forecast", None), hub_zone),
    }
    output["available"] = bool(
        getattr(data, "last_update_success", True)
        and (any(output[key] is not None for key in TARIFF_PRICE_KEYS)
             or output["current_day"] or output["forecast"])
    )
    return output


def reported_tariff_sensor_keys(data):
    """Discover metrics from real data, not the API's empty placeholder objects."""
    snapshot = tariff_schedule_data(data)
    if not snapshot["available"]:
        return set()
    reported = {key for key in TARIFF_PRICE_KEYS if snapshot[key] is not None}
    reported.update(key for key in ("forecast", "current_day") if snapshot[key])
    return reported
