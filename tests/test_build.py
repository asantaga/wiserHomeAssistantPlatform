"""Test automatic card source selection and integration packaging."""

import importlib.util
from io import StringIO
import json
from pathlib import Path
import sys
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_card_releases import FETCH, release, CARD_MANIFEST, CARD_REPOSITORIES

SPEC = importlib.util.spec_from_file_location(
    "wiser_build", Path(__file__).resolve().parents[1] / "scripts/build.py"
)
BUILD = importlib.util.module_from_spec(SPEC)
with patch.dict(sys.modules, {"fetch_card_releases": FETCH}):
    SPEC.loader.exec_module(BUILD)


class BuildTest(unittest.TestCase):
    def frontend_projects(self):
        """Create local build scripts without pre-existing bundles."""
        for definition in CARD_MANIFEST:
            project = self.root / definition["repository"].rsplit("/", 1)[-1]
            (project / "scripts").mkdir(parents=True)
            (project / "package.json").write_text("{}")
            (project / "scripts/build.mjs").write_text("// build entry point")

    def test_rebuilds_every_frontend_for_channel_and_packages_new_bundles(self):
        """Channel-specific direct builds supply every packaged frontend."""
        self.frontend_projects()

        def run(command, *, cwd, check):
            """Emulate a frontend writing its registered output."""
            for definition in CARD_MANIFEST:
                if cwd.name == definition["repository"].rsplit("/", 1)[-1]:
                    path = cwd / "dist" / definition["filename"]
                    path.parent.mkdir(exist_ok=True)
                    path.write_bytes(self.payloads[definition["id"]])

        for channel, flag in (("dev", "--dev"), ("stable", "--release")):
            with self.subTest(channel=channel), patch.object(
                BUILD.shutil, "which", return_value="/tools/node"
            ), patch.object(BUILD.subprocess, "run", side_effect=run) as runner, patch.object(
                FETCH, "list_releases", side_effect=AssertionError("Must use rebuilt assets")
            ):
                report = BUILD.build(
                    self.source, self.output, self.root, channel,
                    build_frontend=True, use_installed_api=True,
                )
            expected = [["/tools/node", "scripts/build.mjs", flag] for _ in CARD_MANIFEST]
            self.assertEqual([call.args[0] for call in runner.call_args_list], expected)
            for call in runner.call_args_list:
                self.assertTrue(call.kwargs["check"])
            self.assertTrue(all(item["source"] == "local" for item in report))
            with ZipFile(self.output) as archive:
                for definition in CARD_MANIFEST:
                    self.assertEqual(
                        archive.read(f"frontend/{definition['filename']}"),
                        self.payloads[definition["id"]],
                    )

    def test_frontend_preflight_checks_all_repositories_before_building(self):
        """Missing scripts fail before any dev versions advance."""
        self.frontend_projects()
        project = self.root / CARD_MANIFEST[-1]["repository"].rsplit("/", 1)[-1]
        (project / "scripts/build.mjs").unlink()
        with patch.object(BUILD.subprocess, "run") as runner:
            with self.assertRaisesRegex(ValueError, "Missing frontend build script"):
                BUILD.build(
                    self.source, self.output, self.root, "dev",
                    build_frontend=True, use_installed_api=True,
                )
        runner.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_frontend_failure_preserves_previous_package(self):
        """A failed frontend cannot replace a working integration package."""
        self.frontend_projects()
        for card in self.payloads:
            self.local(card)
        self.build()
        previous = self.output.read_bytes()
        with patch.object(BUILD.shutil, "which", return_value="/tools/node"), patch.object(
            BUILD.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "node")
        ), self.assertRaises(subprocess.CalledProcessError):
            BUILD.build(
                self.source, self.output, self.root, "dev",
                build_frontend=True, use_installed_api=True,
            )
        self.assertEqual(self.output.read_bytes(), previous)
        self.assertTrue(BUILD.matches_previous_build(self.output.with_suffix(""), self.output))

    def test_frontend_success_without_bundle_does_not_download_a_release(self):
        """Direct builds must produce their registered asset locally."""
        self.frontend_projects()
        with patch.object(BUILD.shutil, "which", return_value="/tools/node"), patch.object(
            BUILD.subprocess, "run"
        ), patch.object(FETCH, "list_releases") as releases:
            with self.assertRaisesRegex(ValueError, "did not produce"):
                BUILD.build(
                    self.source, self.output, self.root, "dev",
                    build_frontend=True, use_installed_api=True,
                )
        releases.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_frontend_rebuild_rejects_published_or_omitted_frontends(self):
        """Conflicting frontend source choices fail before commands run."""
        for options in ({"release": True}, {"without_frontend": True}):
            with self.subTest(options=options), patch.object(BUILD.subprocess, "run") as runner:
                with self.assertRaisesRegex(ValueError, "--build-frontend"):
                    BUILD.build(
                        self.source, self.output, self.root, "dev",
                        build_frontend=True, **options,
                    )
                runner.assert_not_called()

    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "integration"
        frontend = self.source / "frontend"
        frontend.mkdir(parents=True)
        self.output = self.root / "dist/wiser.zip"
        self.output.parent.mkdir()
        (self.output.parent / "panel-config-release.json").write_text("obsolete")
        self.payloads = {
            "schedule": b'customElements.define("wiser-schedule-card",class{});customElements.define("wiser-schedules-panel",class{})',
            "zigbee": b'customElements.define("wiser-zigbee-card",class{});customElements.define("wiser-zigbee-panel",class{})',
            "rooms": (
                b'customElements.define("wiser-controls-card",class{});'
                b'customElements.define("wiser-controls-panel",class{})'
            ),
            "hub": b'customElements.define("wiser-hub-panel",class{})',
            "notifications": b'customElements.define("wiser-notifications-panel",class{})',
        }
        (frontend / "cards.json").write_text(
            json.dumps({"schema_version": 1, "cards": CARD_MANIFEST}),
            encoding="utf-8",
        )
        (self.source / "manifest.json").write_text(
            json.dumps(
                {
                    "domain": "wiser",
                    "requirements": ["aioWiserHeatAPI==1.7.7"],
                    "version": "4.0.0-rc2",
                }
            ),
            encoding="utf-8",
        )
        for definition in CARD_MANIFEST:
            (frontend / definition["filename"]).write_bytes(b"old tracked bundle")
        (frontend / "__pycache__").mkdir()
        (frontend / "__pycache__/old.pyc").touch()

    def local(self, card):
        definition = next(item for item in CARD_MANIFEST if item["id"] == card)
        path = (
            self.root
            / definition["repository"].rsplit("/", 1)[-1]
            / "dist"
            / definition["filename"]
        )
        path.parent.mkdir(parents=True)
        path.write_bytes(self.payloads[card])
        return path

    def build(self):
        return BUILD.build(
            self.source,
            self.output,
            self.root,
            "dev",
            CARD_REPOSITORIES,
            use_installed_api=True,
        )

    def filename(self, card):
        return next(
            item["filename"] for item in CARD_MANIFEST if item["id"] == card
        )

    def packaged_manifest(self):
        with ZipFile(self.output) as archive:
            return json.loads(archive.read("manifest.json"))

    def test_latest_api_prerelease_uses_newest_non_yanked_version(self):
        response = StringIO(json.dumps({"releases": {
            "1.7.7": [{"yanked": False}],
            "1.7.8b1": [{"yanked": False}],
            "1.7.9b1": [{"yanked": True}],
            "not-a-version": [{"yanked": False}],
        }}))
        with patch.object(BUILD, "urlopen", return_value=response):
            selected = BUILD.latest_api_prerelease(BUILD.Version("1.7.7"))

        self.assertEqual(selected, BUILD.Version("1.7.8b1"))

    def test_latest_api_prerelease_falls_back_when_pypi_is_unavailable(self):
        with patch.object(BUILD, "urlopen", side_effect=OSError("offline")):
            selected = BUILD.latest_api_prerelease(BUILD.Version("1.7.7"))

        self.assertIsNone(selected)

    def test_local_dev_build_uses_whichever_api_is_installed(self):
        api_root = self.root / "aioWiserHeatAPI"
        api_root.mkdir()
        (api_root / "setup.py").touch()

        with patch.object(FETCH, "list_releases", return_value=[]):
            self.build()

        self.assertEqual(
            self.packaged_manifest()["requirements"],
            [],
        )
        self.assertEqual(
            json.loads((self.source / "manifest.json").read_text())["requirements"],
            ["aioWiserHeatAPI==1.7.7"],
        )
        with ZipFile(self.output) as archive:
            self.assertFalse(
                any(name.startswith("vendor/") for name in archive.namelist())
            )

    def test_local_stable_build_uses_whichever_api_is_installed(self):
        with patch.object(FETCH, "list_releases", return_value=[]):
            BUILD.build(
                self.source,
                self.output,
                self.root,
                "stable",
                CARD_REPOSITORIES,
                use_installed_api=True,
            )

        self.assertEqual(
            self.packaged_manifest()["requirements"],
            [],
        )

    def test_dev_build_prefers_published_api_prerelease(self):
        with patch.object(FETCH, "list_releases", return_value=[]), patch.object(
            BUILD, "latest_api_prerelease", return_value=BUILD.Version("1.7.8b1")
        ):
            BUILD.build(
                self.source,
                self.output,
                self.root,
                "dev",
                CARD_REPOSITORIES,
            )

        self.assertEqual(
            self.packaged_manifest()["requirements"],
            ["aioWiserHeatAPI==1.7.8b1"],
        )
        with ZipFile(self.output) as archive:
            self.assertFalse(
                any(name.startswith("vendor/") for name in archive.namelist())
            )

    def test_dev_build_falls_back_to_released_api_pin(self):
        with patch.object(FETCH, "list_releases", return_value=[]), patch.object(
            BUILD, "latest_api_prerelease", return_value=None
        ):
            BUILD.build(
                self.source,
                self.output,
                self.root,
                "dev",
                CARD_REPOSITORIES,
            )

        self.assertEqual(
            self.packaged_manifest()["requirements"],
            ["aioWiserHeatAPI==1.7.7"],
        )

    def test_dev_build_accepts_beta_pin_and_selects_newer_prerelease(self):
        path = self.source / "manifest.json"
        manifest = json.loads(path.read_text())
        manifest["requirements"] = ["aioWiserHeatAPI==1.7.12b0"]
        path.write_text(json.dumps(manifest))
        original = path.read_bytes()
        for explicit_release in (False, True):
            for selected in (None, BUILD.Version("1.7.12b1")):
                with self.subTest(release=explicit_release, selected=selected):
                    with patch.object(FETCH, "list_releases", return_value=[]), patch.object(
                        BUILD, "latest_api_prerelease", return_value=selected
                    ) as lookup:
                        BUILD.build(
                            self.source, self.output, self.root, "dev",
                            CARD_REPOSITORIES, release=explicit_release,
                        )
                    lookup.assert_called_once_with(BUILD.Version("1.7.12b0"))
                    self.assertEqual(
                        self.packaged_manifest()["requirements"],
                        [f"aioWiserHeatAPI=={selected or '1.7.12b0'}"],
                    )
                    self.assertEqual(path.read_bytes(), original)

    def test_installed_api_skips_beta_pin_validation_and_pypi(self):
        path = self.source / "manifest.json"
        manifest = json.loads(path.read_text())
        manifest["requirements"] = ["aioWiserHeatAPI==1.7.12b0", "other==1.0"]
        path.write_text(json.dumps(manifest))
        original = path.read_bytes()
        for channel in ("dev", "stable"):
            with self.subTest(channel=channel):
                with patch.object(FETCH, "list_releases", return_value=[]), patch.object(
                    BUILD, "api_requirement"
                ) as validate, patch.object(BUILD, "urlopen") as pypi:
                    BUILD.build(
                        self.source, self.output, self.root, channel,
                        CARD_REPOSITORIES, use_installed_api=True,
                    )
                validate.assert_not_called()
                pypi.assert_not_called()
                self.assertEqual(self.packaged_manifest()["requirements"], ["other==1.0"])
                self.assertEqual(path.read_bytes(), original)

    def test_stable_build_still_rejects_beta_api_pin(self):
        path = self.source / "manifest.json"
        manifest = json.loads(path.read_text())
        manifest["requirements"] = ["aioWiserHeatAPI==1.7.12b0"]
        path.write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "Expected a stable"):
            BUILD.build(
                self.source, self.output, self.root, "stable", CARD_REPOSITORIES
            )
        self.assertFalse(self.output.exists())

    def test_release_build_rejects_installed_api_flag(self):
        with self.assertRaisesRegex(
            ValueError, "--use-installed-api cannot be combined with --release"
        ):
            BUILD.build(
                self.source,
                self.output,
                self.root,
                "dev",
                CARD_REPOSITORIES,
                release=True,
                use_installed_api=True,
            )

        self.assertFalse(self.output.exists())

    def test_stable_release_build_keeps_released_api_pin(self):
        with patch.object(FETCH, "list_releases", return_value=[]), patch.object(
            BUILD, "latest_api_prerelease"
        ) as prerelease:
            BUILD.build(
                self.source,
                self.output,
                self.root,
                "stable",
                CARD_REPOSITORIES,
                release=True,
            )

        self.assertEqual(
            self.packaged_manifest()["requirements"],
            ["aioWiserHeatAPI==1.7.7"],
        )
        prerelease.assert_not_called()

    def test_local_bundles_win_without_network_and_tracked_files_are_untouched(self):
        for card in self.payloads:
            self.local(card)
        with patch.object(FETCH, "list_releases") as releases:
            report = self.build()
        releases.assert_not_called()
        self.assertEqual(
            [r["source"] for r in report], ["local"] * len(CARD_MANIFEST)
        )
        with ZipFile(self.output) as archive:
            for card, payload in self.payloads.items():
                filename = self.filename(card)
                self.assertEqual(archive.read(f"frontend/{filename}"), payload)
                self.assertEqual(
                    (
                        self.output.with_suffix("") / f"frontend/{filename}"
                    ).read_bytes(),
                    payload,
                )
                self.assertEqual(
                    (self.source / f"frontend/{filename}").read_bytes(),
                    b"old tracked bundle",
                )
            self.assertEqual(json.loads(archive.read("frontend/card-releases.json")), report)
            self.assertEqual(
                json.loads(archive.read("frontend/cards.json")),
                {"schema_version": 1, "cards": CARD_MANIFEST},
            )
            self.assertFalse(any("__pycache__" in name for name in archive.namelist()))
        self.assertFalse(
            (self.output.with_suffix("") / "frontend/__pycache__").exists()
        )
        self.assertFalse((self.output.parent / "panel-config-release.json").exists())

    def test_build_replaces_the_previous_unpacked_directory(self):
        for card in self.payloads:
            self.local(card)
        directory_output = self.output.with_suffix("")
        obsolete = self.source / "obsolete.txt"
        obsolete.write_text("old build")
        self.build()
        self.assertTrue((directory_output / "obsolete.txt").is_file())
        obsolete.unlink()

        self.build()

        self.assertFalse((directory_output / "obsolete.txt").exists())
        self.assertEqual(
            json.loads((directory_output / "frontend/card-releases.json").read_text()),
            json.loads((self.output.parent / "card-releases.json").read_text()),
        )

    def test_rebuild_ignores_finder_metadata_in_archive_and_unpacked_output(self):
        """Finder metadata cannot block replacement with current frontend builds."""
        bundles = {card: self.local(card) for card in self.payloads}
        self.build()
        directory = self.output.with_suffix("")
        (directory / "frontend/.DS_Store").write_bytes(b"Finder metadata")
        with ZipFile(self.output, "a") as archive:
            archive.writestr(".DS_Store", b"old Finder metadata")
        updated = self.payloads["zigbee"] + b"// rebuilt frontend"
        bundles["zigbee"].write_bytes(updated)

        self.build()

        with ZipFile(self.output) as archive:
            self.assertEqual(archive.read(f"frontend/{self.filename('zigbee')}"), updated)
            self.assertFalse(any(Path(name).name == ".DS_Store" for name in archive.namelist()))
        self.assertEqual((directory / "frontend" / self.filename("zigbee")).read_bytes(), updated)

    def test_build_preserves_files_added_to_the_unpacked_directory(self):
        for card in self.payloads:
            self.local(card)
        self.build()
        original_archive = self.output.read_bytes()
        added_file = self.output.with_suffix("") / "keep.txt"
        added_file.write_text("unrelated data")

        with self.assertRaisesRegex(ValueError, "does not match the previous build"):
            self.build()

        self.assertEqual(added_file.read_text(), "unrelated data")
        self.assertEqual(self.output.read_bytes(), original_archive)

    def test_build_accepts_an_extensionless_archive_path(self):
        for card in self.payloads:
            self.local(card)
        self.output = self.output.with_suffix("")

        self.build()

        self.assertEqual(self.packaged_manifest()["domain"], "wiser")
        self.assertTrue((self.output.with_suffix(".unpacked") / "manifest.json").is_file())

    def test_missing_local_bundle_falls_back_independently(self):
        self.local("zigbee")
        self.local("rooms")
        self.local("hub")
        self.local("notifications")
        with patch.object(FETCH, "list_releases", return_value=[release("v1", "2026", card="schedule")]) as releases, patch.object(FETCH, "download_asset", return_value=(self.payloads["schedule"], "sha256:test")):
            report = self.build()
        releases.assert_called_once_with(CARD_REPOSITORIES["schedule"])
        self.assertEqual(
            [r["source"] for r in report],
            ["release", "local", "local", "local", "local"],
        )

    def test_without_frontend_keeps_registry_and_omits_every_bundle(self):
        for card in self.payloads:
            self.local(card)
        (self.source / "frontend/wiser-rooms-card.js").write_bytes(
            b"old legacy bundle"
        )
        with patch.object(FETCH, "list_releases") as releases:
            report = BUILD.build(
                self.source,
                self.output,
                self.root,
                "dev",
                CARD_REPOSITORIES,
                without_frontend=True,
                use_installed_api=True,
            )

        releases.assert_not_called()
        self.assertEqual(
            [item["source"] for item in report],
            ["omitted"] * len(CARD_MANIFEST),
        )
        with ZipFile(self.output) as archive:
            names = archive.namelist()
            for definition in CARD_MANIFEST:
                self.assertNotIn(f"frontend/{definition['filename']}", names)
            self.assertNotIn("frontend/wiser-rooms-card.js", names)
            self.assertEqual(
                json.loads(archive.read("frontend/cards.json")),
                {"schema_version": 1, "cards": CARD_MANIFEST},
            )

    def test_no_local_bundles_downloads_all_releases(self):
        with patch.object(FETCH, "list_releases", side_effect=[
            [release("v1", "2026", card="schedule")],
            [release("v2", "2026", card="zigbee")],
            [release("v3", "2026", card="rooms")],
            [release("v4", "2026", card="hub")],
            [release("v5", "2026", card="notifications")],
        ]), patch.object(FETCH, "download_asset", side_effect=[
            (self.payloads["schedule"], "sha256:schedule"),
            (self.payloads["zigbee"], "sha256:zigbee"),
            (self.payloads["rooms"], "sha256:rooms"),
            (self.payloads["hub"], "sha256:hub"),
            (self.payloads["notifications"], "sha256:notifications"),
        ]):
            report = self.build()
        self.assertEqual(
            [r["source"] for r in report], ["release"] * len(CARD_MANIFEST)
        )
        with ZipFile(self.output) as archive:
            for card, payload in self.payloads.items():
                self.assertEqual(
                    archive.read(f"frontend/{self.filename(card)}"), payload
                )

    def test_bundled_registry_adds_an_unknown_card_and_repository(self):
        for card in self.payloads:
            self.local(card)
        definition = {
            "id": "metering", "name": "Electricity",
            "filename": "wiser-electricity-card.js", "repository": "example/monitoring",
            "component": "wiser-electricity-card", "panel": "wiser-electricity-panel",
        }
        manifest = [*CARD_MANIFEST, definition]
        (self.source / "frontend/cards.json").write_text(
            json.dumps({"schema_version": 1, "cards": manifest})
        )
        bundle = self.root / "monitoring/dist/wiser-electricity-card.js"
        bundle.parent.mkdir(parents=True)
        bundle.write_bytes(b"customElements.define('wiser-electricity-card',class{});customElements.define('wiser-electricity-panel',class{})")
        with patch.object(FETCH, "list_releases") as releases:
            report = BUILD.build(
                self.source,
                self.output,
                self.root,
                "dev",
                use_installed_api=True,
            )
        releases.assert_not_called()
        self.assertEqual(report[-1]["repository"], "example/monitoring")
        with ZipFile(self.output) as archive:
            self.assertEqual(
                json.loads(archive.read("frontend/cards.json")),
                {"schema_version": 1, "cards": manifest},
            )
            self.assertEqual(archive.read("frontend/wiser-electricity-card.js"), bundle.read_bytes())

    def test_build_rejects_bundle_using_removed_settings_endpoint(self):
        self.local("schedule").write_bytes(self.payloads["schedule"] + b';const api="wiser/anything_panel/configure";')
        with self.assertRaisesRegex(ValueError, "generic settings API"):
            self.build()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.output.with_suffix("").exists())

    def test_failed_fallback_omits_only_the_unavailable_bundle(self):
        self.local("schedule")
        self.local("rooms")
        self.local("hub")
        self.local("notifications")
        self.output.write_bytes(b"previous package")
        with patch.object(FETCH, "list_releases", side_effect=ValueError("unavailable")):
            report = self.build()
        self.assertEqual(
            [record["source"] for record in report],
            ["local", "unavailable", "local", "local", "local"],
        )
        self.assertEqual(report[1]["error"], "unavailable")
        with ZipFile(self.output) as archive:
            self.assertNotIn("frontend/wiser-zigbee-card.js", archive.namelist())
            self.assertEqual(
                archive.read("frontend/wiser-schedule-card.js"),
                self.payloads["schedule"],
            )
            self.assertEqual(
                archive.read("frontend/wiser-controls-card.js"),
                self.payloads["rooms"],
            )
            self.assertEqual(
                json.loads(archive.read("frontend/cards.json")),
                {"schema_version": 1, "cards": CARD_MANIFEST},
            )

    def test_invalid_local_bundle_fails_instead_of_using_old_tracked_card(self):
        self.local("schedule").write_bytes(b"wiser-schedule-card without panel")
        with patch.object(FETCH, "list_releases") as releases:
            with self.assertRaisesRegex(ValueError, "does not include the sidebar panel"):
                self.build()
        releases.assert_not_called()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.output.with_suffix("").exists())

    def test_release_builds_ignore_local_bundles_for_both_channels(self):
        for card in self.payloads:
            self.local(card)
        for channel, explicit_release in (("dev", True), ("stable", True), ("stable", False)):
            with self.subTest(channel=channel, explicit_release=explicit_release):
                with patch.object(FETCH, "list_releases", side_effect=[
                    [release("v1", "2026", card="schedule")],
                    [release("v2", "2026", card="zigbee")],
                    [release("v3", "2026", card="rooms")],
                    [release("v4", "2026", card="hub")],
                    [release("v5", "2026", card="notifications")],
                ]), patch.object(FETCH, "download_asset", side_effect=[
                    (self.payloads["schedule"], "sha256:schedule"),
                    (self.payloads["zigbee"], "sha256:zigbee"),
                    (
                        b'customElements.define("wiser-controls-card",class{});'
                        b'customElements.define("wiser-controls-panel",class{})',
                        "sha256:rooms",
                    ),
                    (self.payloads["hub"], "sha256:hub"),
                    (
                        self.payloads["notifications"],
                        "sha256:notifications",
                    ),
                ]) as download, patch.object(
                    BUILD, "latest_api_prerelease", return_value=None
                ):
                    report = BUILD.build(
                        self.source, self.output, self.root, channel,
                        CARD_REPOSITORIES, release=explicit_release,
                    )
                self.assertEqual(download.call_count, len(CARD_MANIFEST))
                self.assertEqual(
                    [r["source"] for r in report],
                    ["release"] * len(CARD_MANIFEST),
                )
                with ZipFile(self.output) as archive:
                    self.assertEqual(
                        archive.read("frontend/wiser-zigbee-card.js"),
                        self.payloads["zigbee"],
                    )
                    self.assertEqual(
                        json.loads(archive.read("frontend/cards.json")),
                        {"schema_version": 1, "cards": CARD_MANIFEST},
                    )
                    self.assertEqual(
                        archive.read("frontend/wiser-controls-card.js"),
                        self.payloads["rooms"],
                    )

    def test_stable_build_omits_an_unavailable_published_bundle(self):
        with patch.object(FETCH, "list_releases", side_effect=[
            [release("v1", "2026", card="schedule")],
            ValueError("repository unavailable"),
            [release("v3", "2026", card="rooms")],
            [release("v4", "2026", card="hub")],
            [release("v5", "2026", card="notifications")],
        ]), patch.object(FETCH, "download_asset", side_effect=[
            (self.payloads["schedule"], "sha256:schedule"),
            (self.payloads["rooms"], "sha256:rooms"),
            (self.payloads["hub"], "sha256:hub"),
            (self.payloads["notifications"], "sha256:notifications"),
        ]):
            report = BUILD.build(
                self.source, self.output, self.root, "stable", CARD_REPOSITORIES,
            )

        self.assertEqual(
            [record["source"] for record in report],
            ["release", "unavailable", "release", "release", "release"],
        )
        with ZipFile(self.output) as archive:
            self.assertIn("frontend/wiser-schedule-card.js", archive.namelist())
            self.assertNotIn("frontend/wiser-zigbee-card.js", archive.namelist())
            self.assertIn("frontend/wiser-controls-card.js", archive.namelist())
            self.assertIn("frontend/wiser-hub-panel.js", archive.namelist())
            self.assertEqual(
                json.loads(archive.read("frontend/cards.json")),
                {"schema_version": 1, "cards": CARD_MANIFEST},
            )

    def test_release_failure_omits_bundles_without_falling_back_to_local(self):
        for card in self.payloads:
            self.local(card)
        with patch.object(
            FETCH, "list_releases", side_effect=ValueError("unavailable")
        ), patch.object(
            BUILD, "latest_api_prerelease", return_value=None
        ):
            report = BUILD.build(
                self.source, self.output, self.root, "dev",
                CARD_REPOSITORIES, release=True,
            )
        self.assertTrue(self.output.exists())
        self.assertTrue(all(item["source"] == "unavailable" for item in report))
