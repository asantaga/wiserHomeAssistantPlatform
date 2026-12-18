"""Connection settings shared by Wiser setup and polling."""

import re
from collections.abc import Mapping
from typing import Any

from aioWiserHeatAPI.const import HUB_GEN2_MIN_HTTPS_VERSION
from awesomeversion import AwesomeVersion
from awesomeversion.exceptions import AwesomeVersionException

from .const import CONF_HTTPS_FINGERPRINT, CONF_REQUIRE_HTTPS


def hub_supports_https(system) -> bool:
    """Check the same hub generation and firmware threshold as the Wiser API."""
    if system is None or system.hardware_generation != 2:
        return False
    firmware = system.active_system_version
    if not isinstance(firmware, str):
        return False
    try:
        return AwesomeVersion(firmware.partition("-")[0]) >= AwesomeVersion(
            HUB_GEN2_MIN_HTTPS_VERSION.version
        )
    except AwesomeVersionException:
        return False


def https_api_options(data: Mapping[str, Any]) -> dict[str, bool | str]:
    """Convert per-hub HTTPS settings to WiserAPI keyword arguments."""
    fingerprint = data.get(CONF_HTTPS_FINGERPRINT, "").strip().lower()
    if fingerprint and not re.fullmatch(
        r"(?:[0-9a-f]{64}|(?:[0-9a-f]{2}:){31}[0-9a-f]{2})", fingerprint
    ):
        raise ValueError("Expected a SHA-256 certificate fingerprint")
    if not data.get(CONF_REQUIRE_HTTPS):
        return {}
    if fingerprint:
        return {"require_https": True, "https_fingerprint": fingerprint.replace(":", "")}
    return {"require_https": True}
