"""Connection settings shared by Wiser setup and polling."""

import re
from collections.abc import Mapping
from typing import Any

from .const import CONF_HTTPS_FINGERPRINT, CONF_REQUIRE_HTTPS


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
