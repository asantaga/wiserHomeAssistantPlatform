"""Remember confirmed optional capabilities for one Wiser hub."""

from collections.abc import Callable

from .const import CONF_KNOWN_CAPABILITIES, CONF_OPTIONAL_ENTITY_SUPPORT


class WiserCapabilityTracker:
    """Observe registered detectors with one listener and persist proven support."""

    def __init__(self, hass, config_entry, coordinator) -> None:
        """Load capability names and any older entity-ID-based support records."""
        self._hass = hass
        self._entry = config_entry
        self._coordinator = coordinator
        self._known = self._stored_strings(CONF_KNOWN_CAPABILITIES)
        self._legacy = self._stored_strings(CONF_OPTIONAL_ENTITY_SUPPORT)
        self._groups = {}
        self._unsubscribe = None

    def _stored_strings(self, key: str) -> set[str]:
        """Read a set without treating malformed metadata as support."""
        value = getattr(self._entry, "data", {}).get(key, [])
        return (
            {item for item in value if isinstance(item, str)}
            if isinstance(value, list) else set()
        )

    def supports(self, capability: str) -> bool:
        """Return whether valid hub data has ever confirmed this capability."""
        return capability in self._known

    def register(
        self,
        group: str,
        detect: Callable[[], set[str]],
        on_change: Callable[[], None],
        legacy_aliases: dict[str, str | None],
    ) -> None:
        """Register a detector and synchronize its consumers before entity setup."""
        self._groups[group] = (detect, on_change)
        for legacy, capability in legacy_aliases.items():
            if legacy in self._legacy:
                # A missing target retires legacy evidence that requires rediscovery.
                if capability is not None:
                    self._known.add(capability)
                self._legacy.remove(legacy)
        if getattr(self._coordinator, "last_update_success", True):
            self._known.update(detect())
        self._persist()
        on_change()
        if self._unsubscribe is None:
            self._unsubscribe = self._coordinator.async_add_listener(self._handle_update)
            self._entry.async_on_unload(self._unsubscribe)

    def _handle_update(self) -> None:
        """Batch newly reported support and notify only affected consumers."""
        if not getattr(self._coordinator, "last_update_success", True):
            return
        # Missing readings after discovery are an outage, not lost capability.
        # Accumulate confirmed support so a temporary outage cannot disable entities.
        observations = []
        new = set()
        for detect, on_change in self._groups.values():
            reported = set(detect())
            observations.append((reported, on_change))
            new.update(reported - self._known)
        if new:
            self._known.update(new)
            self._persist()
            for reported, on_change in observations:
                if reported & new:
                    on_change()

    def _persist(self) -> None:
        """Save discovery facts without overwriting connection or user settings."""
        current = getattr(self._entry, "data", {})
        updated = dict(current)
        if self._known:
            updated[CONF_KNOWN_CAPABILITIES] = sorted(self._known)
        if self._legacy:
            updated[CONF_OPTIONAL_ENTITY_SUPPORT] = sorted(self._legacy)
        else:
            updated.pop(CONF_OPTIONAL_ENTITY_SUPPORT, None)
        if updated != current:
            self._hass.config_entries.async_update_entry(self._entry, data=updated)


def get_capability_tracker(hass, config_entry, coordinator) -> WiserCapabilityTracker:
    """Create the hub's shared tracker when its first optional platform loads."""
    tracker = getattr(coordinator, "optional_capabilities", None)
    if tracker is None:
        tracker = WiserCapabilityTracker(hass, config_entry, coordinator)
        coordinator.optional_capabilities = tracker
    return tracker
