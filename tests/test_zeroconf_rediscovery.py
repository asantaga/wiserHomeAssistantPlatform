"""Regression coverage for hub address changes advertised by Zeroconf."""

from ipaddress import ip_address
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock

from test_ui_options import load_functions


class ZeroconfRediscoveryTest(unittest.IsolatedAsyncioTestCase):
    """Exercise discovery and the existing entry reload listener together."""

    def setUp(self):
        """Load production methods with lightweight Home Assistant doubles."""
        self.setup_retry = object()
        namespace = {
            "DOMAIN": "wiser",
            "config_entries": SimpleNamespace(
                ConfigEntryState=SimpleNamespace(SETUP_RETRY=self.setup_retry),
                SOURCE_IGNORE="ignore",
            ),
        }
        for key in (
            "HOST", "PORT", "HOSTNAME", "NAME", "OPTIONAL_ENTITY_SUPPORT",
            "KNOWN_CAPABILITIES", "OPENTHERM_COMMAND_RETRIES",
            "SHOW_WISER_SIDEBAR", "WISER_PANEL_CONFIG",
        ):
            namespace[f"CONF_{key}"] = key.lower()
        namespace["async_update_wiser_panel"] = AsyncMock()
        self.functions = load_functions(
            "config_flow.py",
            {"get_unique_id", "_configured_hub_entry", "async_step_zeroconf"},
            namespace,
        )
        self.listener = load_functions(
            "frontend/entry_updates.py",
            {"integration_reload_settings", "async_handle_entry_update"},
            namespace,
        )
        self.entry = self.make_entry("123456", "192.0.2.1")
        self.entries = [self.entry]
        self.loaded = {"reload_settings": self.listener.integration_reload_settings(self.entry)}

        def update_entry(entry, *, data):
            """Save replacement data as Home Assistant does."""
            entry.data = data

        self.manager = SimpleNamespace(
            async_entries=lambda _domain: self.entries,
            async_update_entry=Mock(side_effect=update_entry),
            async_reload=AsyncMock(),
            async_schedule_reload=Mock(),
        )
        self.hass = SimpleNamespace(
            config_entries=self.manager,
            data={"wiser": {self.entry.entry_id: self.loaded}},
        )
        self.flow = SimpleNamespace(
            hass=self.hass, context={}, discovery_info={},
            async_set_unique_id=AsyncMock(return_value=None),
            async_abort=Mock(side_effect=lambda **kwargs: {"type": "abort", **kwargs}),
            _abort_if_unique_id_configured=Mock(),
            async_step_zeroconf_confirm=AsyncMock(return_value={"type": "form"}),
        )

    def make_entry(self, suffix, host):
        """Create an entry with credentials and unrelated saved preferences."""
        return SimpleNamespace(
            entry_id=suffix, unique_id=f"wiser-WiserHeat{suffix}",
            title="My heating",
            source="user", state="loaded",
            data={"name": f"WiserHeat{suffix}", "host": host, "port": 80,
                  "password": "saved-secret", "require_https": True,
                  "https_fingerprint": "saved-pin"},
            options={"scan_interval": 30, "legacy_naming": False},
        )

    async def discover(
        self, name="WiserHeat123456", host="192.0.2.2", port=80, addresses=None
    ):
        """Advertise a hub through the production discovery method."""
        return await self.functions.async_step_zeroconf(self.flow, SimpleNamespace(
            name=f"{name}._http._tcp.local.", type="_http._tcp.local.",
            hostname=f"{name}.local.", host=host, port=port,
            ip_addresses=[ip_address(address) for address in addresses or [host]],
            addresses=addresses or [host],
        ))

    async def test_changed_host_or_port_preserves_settings_and_reloads_once(self):
        """Only connection coordinates change; the listener requests one reload."""
        original = dict(self.entry.data)
        options = dict(self.entry.options)
        for host, port in (("192.0.2.2", 80), ("192.0.2.2", 8080)):
            with self.subTest(host=host, port=port):
                self.manager.async_update_entry.reset_mock()
                self.manager.async_reload.reset_mock()
                result = await self.discover(host=host, port=port)
                self.assertEqual(result, {"type": "abort", "reason": "already_configured"})
                self.assertEqual(self.entry.data, original | {"host": host, "port": port})
                self.assertEqual(self.entry.options, options)
                self.manager.async_update_entry.assert_called_once()
                self.flow._abort_if_unique_id_configured.assert_not_called()
                await self.listener.async_handle_entry_update(self.hass, self.entry)
                self.manager.async_reload.assert_awaited_once_with(self.entry.entry_id)
                self.loaded["reload_settings"] = self.listener.integration_reload_settings(self.entry)
        self.flow.async_step_zeroconf_confirm.assert_not_awaited()

    async def test_unchanged_advertisement_does_not_update(self):
        """Repeated discovery must not trigger unnecessary reloads."""
        await self.discover(host=self.entry.data["host"])
        self.manager.async_update_entry.assert_not_called()
        self.manager.async_reload.assert_not_awaited()

    async def test_dual_stack_discovery_keeps_advertised_ipv4(self):
        """A saved IPv4 address wins regardless of the order of the A and AAAA records."""
        saved_host = self.entry.data["host"]
        for addresses in (
            ["fd00::1", "192.0.2.2", saved_host],
            ["192.0.2.2", "fd00::1", saved_host],
        ):
            with self.subTest(addresses=addresses):
                await self.discover(host=addresses[0], addresses=addresses)

        self.assertEqual(self.entry.data["host"], saved_host)
        self.manager.async_update_entry.assert_not_called()
        self.manager.async_reload.assert_not_awaited()
        self.manager.async_schedule_reload.assert_not_called()

    async def test_discovery_without_usable_ipv4_preserves_existing_endpoint(self):
        original = dict(self.entry.data)
        for addresses in (["fd00::1"], ["fd00::1", "169.254.1.2", "0.0.0.0"]):
            with self.subTest(addresses=addresses):
                result = await self.discover(host="fd00::1", port=8080, addresses=addresses)
                self.assertEqual(result, {"type": "abort", "reason": "already_configured"})

        self.assertEqual(self.entry.data, original)
        self.manager.async_update_entry.assert_not_called()
        self.manager.async_schedule_reload.assert_not_called()

    async def test_dual_stack_discovery_updates_changed_ipv4_address(self):
        await self.discover(host="fd00::1", addresses=["fd00::1", "192.0.2.2"])

        self.assertEqual(self.entry.data["host"], "192.0.2.2")
        self.manager.async_update_entry.assert_called_once()
        await self.listener.async_handle_entry_update(self.hass, self.entry)
        self.manager.async_reload.assert_awaited_once_with(self.entry.entry_id)
        self.manager.async_schedule_reload.assert_not_called()

    async def test_missing_advertised_port_preserves_saved_port(self):
        self.entry.data["port"] = 8080

        await self.discover(host="192.0.2.2", port=None)

        self.assertEqual(self.entry.data["host"], "192.0.2.2")
        self.assertEqual(self.entry.data["port"], 8080)

    async def test_ignored_hub_stays_ignored(self):
        self.entries.clear()
        self.entry.source = "ignore"
        self.flow.async_set_unique_id.return_value = self.entry

        result = await self.discover()

        self.assertEqual(result, {"type": "abort", "reason": "already_configured"})
        self.manager.async_update_entry.assert_not_called()
        self.flow.async_step_zeroconf_confirm.assert_not_awaited()

    async def test_retrying_entry_recovers_from_saved_ipv6_address(self):
        self.entry.data["host"] = "fd00::1"
        self.entry.state = self.setup_retry
        self.hass.data["wiser"].clear()
        original = dict(self.entry.data)

        for _ in range(2):
            await self.discover(host="fd00::1", addresses=["fd00::1", "192.0.2.2"])

        self.assertEqual(self.entry.data, original | {"host": "192.0.2.2"})
        self.manager.async_update_entry.assert_called_once()
        self.manager.async_schedule_reload.assert_called_once_with(self.entry.entry_id)

    async def test_unique_id_fallback_uses_same_address_selection(self):
        self.entries.clear()
        self.flow.async_set_unique_id.return_value = self.entry

        result = await self.discover(host="fd00::1")
        self.assertEqual(result, {"type": "abort", "reason": "already_configured"})
        self.manager.async_update_entry.assert_not_called()

        await self.discover(host="fd00::1", addresses=["fd00::1", "192.0.2.2"])
        self.assertEqual(self.entry.data["host"], "192.0.2.2")
        self.manager.async_update_entry.assert_called_once()
        self.flow._abort_if_unique_id_configured.assert_not_called()

    async def test_new_hub_discovery_prefills_advertised_ipv4(self):
        result = await self.discover(
            name="WiserHeatABCDEF", host="fd00::1", addresses=["fd00::1", "192.0.2.2"]
        )

        self.assertEqual(result, {"type": "form"})
        self.assertEqual(self.flow.discovery_info["host"], "192.0.2.2")
        self.manager.async_update_entry.assert_not_called()

    async def test_new_hub_discovery_requires_ipv4(self):
        result = await self.discover(name="WiserHeatABCDEF", host="fd00::1")

        self.assertEqual(result, {"type": "abort", "reason": "no_ipv4_address"})
        self.flow.async_step_zeroconf_confirm.assert_not_awaited()
        self.manager.async_update_entry.assert_not_called()

    async def test_stable_identity_wins_over_another_hubs_old_address(self):
        """DHCP reassignment must not overwrite a different hub's entry."""
        other = self.make_entry("ABCDEF", "192.0.2.2")
        self.entries.insert(0, other)
        before = dict(other.data)
        await self.discover(name="WiserHeat123456-4")
        self.manager.async_update_entry.assert_called_once_with(
            self.entry, data=self.entry.data,
        )
        self.assertEqual(other.data, before)
        self.flow.async_set_unique_id.assert_awaited_once_with(self.entry.unique_id)

    async def test_unknown_hub_at_a_known_hubs_old_address_needs_confirmation(self):
        """A different stable identity cannot take over stored credentials."""
        self.assertEqual(
            await self.discover(name="WiserHeatABCDEF", host="192.0.2.1"),
            {"type": "form"},
        )
        self.manager.async_update_entry.assert_not_called()
        self.flow.async_step_zeroconf_confirm.assert_awaited_once()

    async def test_legacy_entry_without_unique_id_can_be_updated(self):
        """Older entries still match by address and retain their credentials."""
        self.entry.unique_id = None
        self.entry.data.pop("name")
        await self.discover(
            host="fd00::1", port=8080, addresses=["fd00::1", "192.0.2.1"]
        )
        self.assertEqual(self.entry.data["host"], "192.0.2.1")
        self.assertEqual(self.entry.data["port"], 8080)
        self.assertEqual(self.entry.data["password"], "saved-secret")
        self.flow.async_step_zeroconf_confirm.assert_not_awaited()

    async def test_non_wiser_service_is_ignored(self):
        """Ignore unrelated network services."""
        result = await self.discover(name="Printer")
        self.assertEqual(result, {"type": "abort", "reason": "not_wiser_hub"})
        self.manager.async_update_entry.assert_not_called()
        self.flow.async_set_unique_id.assert_not_awaited()
