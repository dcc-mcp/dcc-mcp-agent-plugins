"""Behavioral first-run contract: compose evidence without inventing readiness."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "plugins/dcc-mcp/skills/dcc-mcp/scripts"
sys.path.insert(0, str(SCRIPTS))
SPEC = importlib.util.spec_from_file_location(
    "first_run_report", SCRIPTS / "first_run_report.py"
)
REPORT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REPORT)
# Keep a handle to the real fetch helper: setUp patches the module attribute,
# so response-shape tests must call the original to exercise production code.
REAL_FETCH = REPORT.fetch_skill_release


def decision(**changes):
    return {
        "schema_version": 1,
        "dcc_type": "blender",
        "live_instances": 0,
        "package_installation": "unknown",
        "registry_registration": "absent",
        "direct_readiness": "unknown",
        **changes,
    }


def manifest(**changes):
    return {
        "version": "1",
        "hosts": [
            {
                "id": "blender",
                "license": "open_source",
                "self_provision": True,
                "pinned_version": "5.1.1",
                "install_channels": ["linux"],
                **changes,
            }
        ],
    }


def update(**source_changes):
    return {
        "schema_version": "dcc-mcp.update-inspection.v1",
        "component": "dcc-mcp-cli",
        "read_only": True,
        "dry_run": True,
        "channel": "stable",
        "versions": {
            "installed": {
                "version": "0.20.25",
                "source": "package_manager_record",
                "reason": None,
            },
            "runtime": {
                "version": "0.20.44",
                "source": "executing_cli_build",
                "reason": None,
            },
            "bundled_core": {
                "version": "0.20.44",
                "source": "cli_workspace_build",
                "reason": None,
            },
        },
        "latest_version": "0.20.45",
        "version_status": "update_available",
        "source": {
            "provider": "official_github_release",
            "url": REPORT.RELEASE_API,
            "checked_at_unix_secs": 100,
            "cache_age_secs": 0,
            "ttl_secs": 86400,
            "offline": False,
            "reason": None,
            "refresh_error": None,
            **source_changes,
        },
    }


class FirstRunReportTests(unittest.TestCase):
    def setUp(self):
        self.products = {"products": [{"id": "blender"}], "application_routes": []}
        for target, value in (
            ("shutil.which", None),
            ("platform.system", "Linux"),
            ("time.time", 100),
            ("platform.machine", "x86_64"),
            ("app_path_cache.get_path", None),
        ):
            mock = patch(f"first_run_report.{target}", return_value=value)
            # Register the dynamically loaded module so mocks address exactly it.
            sys.modules["first_run_report"] = REPORT
            mock.start()
            self.addCleanup(mock.stop)
        # Keep tests hermetic: default to no fetched catalog; individual tests
        # override this to exercise the first-run fetch and count backfill.
        fetch_mock = patch("first_run_report.fetch_skill_release", return_value=None)
        fetch_mock.start()
        self.addCleanup(fetch_mock.stop)

    def report(self, **kwargs):
        return REPORT.build_report(products=self.products, **kwargs)

    def test_missing_cli_does_not_install_launch_probe_or_query(self):
        with patch(
            "subprocess.run", side_effect=AssertionError("unexpected execution")
        ):
            result = self.report()
        self.assertEqual("missing", result["cli"]["availability"])
        self.assertIsNone(result["cli"]["runtime_version"])
        self.assertEqual([], result["automatic_actions"])
        self.assertEqual("unknown", result["applications"][0]["category"])

    def test_found_cli_is_not_a_verified_version_or_healthy_runtime(self):
        REPORT.shutil.which.return_value = "/private/home/bin/dccmcp"
        result = self.report()
        self.assertEqual("found", result["cli"]["availability"])
        self.assertEqual("unknown", result["cli"]["version_status"])
        self.assertEqual("unknown", result["applications"][0]["healthy"])
        self.assertNotIn("/private/home", json.dumps(result))

    def test_disconnected_registry_keeps_unknown_instead_of_zero_success(self):
        result = self.report(
            decisions=[decision(live_instances=None, registry_registration="unknown")]
        )
        row = result["applications"][0]
        self.assertEqual("unknown", row["registered"])
        self.assertEqual("unknown", row["adapter_installed"])
        self.assertEqual("unknown", row["category"])

    def test_zero_registration_is_not_missing_installation(self):
        row = self.report(decisions=[decision()])["applications"][0]
        self.assertEqual("absent", row["registered"])
        self.assertEqual("unknown", row["adapter_installed"])
        self.assertEqual("not_checked", row["callable"])

    def test_ready_instance_is_available_for_discovery_not_a_successful_call(self):
        row = self.report(
            decisions=[
                decision(
                    live_instances=1,
                    registry_registration="present",
                    direct_readiness="ready",
                )
            ]
        )["applications"][0]
        self.assertEqual("available_for_discovery", row["category"])
        self.assertEqual("not_checked", row["callable"])
        self.assertEqual("not_verified", row["real_host_effect"])
        self.assertEqual("unknown", row["adapter_installed"])

    def test_contradictory_or_missing_instance_counts_cannot_claim_ready(self):
        for count in (0, None, "1", True, -1):
            with self.subTest(count=count):
                data = decision(
                    live_instances=count,
                    registry_registration="present",
                    direct_readiness="ready",
                )
                row = self.report(decisions=[data])["applications"][0]
                self.assertEqual("unknown", row["registered"])
                self.assertEqual("unknown", row["healthy"])
                self.assertEqual("unknown", row["category"])
        data.pop("live_instances")
        self.assertEqual(
            "unknown", self.report(decisions=[data])["applications"][0]["category"]
        )

    def test_decision_cannot_attest_package_installation_or_stale_registration(self):
        for state in ("installed", "absent", "planned"):
            row = self.report(
                decisions=[
                    decision(
                        package_installation=state,
                        registry_registration="stale",
                        direct_readiness="ready",
                    )
                ]
            )["applications"][0]
            self.assertEqual("unknown", row["adapter_installed"])
            self.assertEqual("unknown", row["registered"])
            self.assertEqual("unknown", row["healthy"])

    def test_registered_not_ready_needs_configuration(self):
        row = self.report(
            decisions=[
                decision(
                    live_instances=1,
                    registry_registration="present",
                    direct_readiness="not_ready",
                )
            ]
        )["applications"][0]
        self.assertEqual("configuration_needed", row["category"])
        self.assertEqual("not_ready", row["healthy"])

    def test_host_presence_is_not_adapter_registration(self):
        host = {
            "read_only": True,
            "hosts": [
                {
                    "id": "blender",
                    "status": "available",
                    "version": "5.1.1",
                    "executable": "/private/project/blender",
                    "hint": "secret-token",
                    "warning": "private-project",
                }
            ],
        }
        result = self.report(host_report=host)
        row = result["applications"][0]
        self.assertEqual("configuration_needed", row["category"])
        self.assertEqual("5.1.1", row["host_version"])
        self.assertEqual("unknown", row["registered"])
        for secret in ("/private/", "secret-token", "private-project"):
            self.assertNotIn(secret, json.dumps(result))

    def test_cached_path_is_separate_and_never_claims_installed(self):
        REPORT.app_path_cache.get_path.return_value = {
            "path": "/private/a",
            "stale": False,
        }
        row = self.report()["applications"][0]
        self.assertEqual("present", row["cached_path"])
        self.assertEqual("configuration_needed", row["category"])
        self.assertEqual("unknown", row["host_probe"])

    def test_stale_or_unreadable_cache_is_not_software_absence(self):
        for cached in ({"stale": True}, ValueError("/private/cache")):
            with self.subTest(cached=cached):
                if isinstance(cached, Exception):
                    REPORT.app_path_cache.get_path.side_effect = cached
                else:
                    REPORT.app_path_cache.get_path.return_value = cached
                row = self.report()["applications"][0]
                self.assertEqual("unknown", row["host_probe"])
                self.assertEqual("unknown", row["category"])

    def test_official_manifest_offers_platform_pinned_open_source_install(self):
        row = self.report(host_manifest=manifest())["applications"][0]
        self.assertEqual("install_available", row["category"])
        self.assertEqual(
            {"status": "available", "version": "5.1.1", "requires_consent": True},
            row["host_install"],
        )
        self.assertEqual("unknown", row["host_probe"])

    def test_commercial_wrong_platform_unpinned_and_disabled_never_offer_install(self):
        for changes in (
            {"license": "commercial"},
            {"install_channels": ["windows"]},
            {"pinned_version": None},
            {"self_provision": False},
        ):
            with self.subTest(changes=changes):
                row = self.report(host_manifest=manifest(**changes))["applications"][0]
                self.assertEqual("not_established", row["host_install"]["status"])
                self.assertEqual("unknown", row["category"])

    def test_unmatched_host_identity_is_explicit_and_not_fuzzy_joined(self):
        self.products = {"products": [{"id": "substance3d_painter"}]}
        report = self.report(
            host_report={
                "read_only": True,
                "hosts": [
                    {
                        "id": "substance",
                        "display_name": "Adobe Substance 3D Painter",
                        "status": "available",
                    }
                ],
            }
        )
        rows = {row["identity"]["row_id"]: row for row in report["applications"]}
        self.assertIsNone(rows["substance"]["product"])
        self.assertEqual("substance", rows["substance"]["identity"]["host_id"])
        self.assertIsNone(rows["substance"]["identity"]["dcc_type"])
        self.assertEqual("unknown", rows["substance3d_painter"]["host_probe"])

    def test_existing_host_wins_over_install_offer(self):
        row = self.report(
            host_manifest=manifest(),
            host_report={
                "read_only": True,
                "hosts": [
                    {"id": "blender", "status": "version_mismatch", "version": "4.0.2"}
                ],
            },
        )["applications"][0]
        self.assertEqual("configuration_needed", row["category"])
        self.assertEqual("4.0.2", row["host_version"])

    def test_new_verified_cli_report_preserves_installed_and_running_discrepancy(self):
        result = self.report(update_report=update())["cli"]
        self.assertEqual("0.20.25", result["installed_version"])
        self.assertEqual("0.20.44", result["runtime_version"])
        self.assertEqual("update_available", result["version_status"])

    def test_offline_stale_failed_and_incomplete_reports_never_mean_latest(self):
        for changes in (
            {"offline": True},
            {"cache_age_secs": 86400},
            {"refresh_error": "network_unavailable"},
            {"checked_at_unix_secs": None},
            {"ttl_secs": True},
            {"reason": "unverified"},
            {"checked_at_unix_secs": 101},
            {"provider": "gateway_update_cache"},
            {"url": "https://unverified.example/latest"},
        ):
            with self.subTest(changes=changes):
                data = update(**changes)
                data["version_status"] = "up_to_date"
                result = self.report(update_report=data)["cli"]
                self.assertEqual("unknown", result["version_status"])
                self.assertEqual("0.20.44", result["runtime_version"])

    def test_contradictory_update_status_or_unobserved_version_is_unknown(self):
        data = update()
        data["version_status"] = "up_to_date"
        self.assertEqual(
            "unknown", self.report(update_report=data)["cli"]["version_status"]
        )
        for changes in ({"source": "unavailable"}, {"reason": "runtime_not_observed"}):
            data = update()
            data["versions"]["runtime"].update(changes)
            result = self.report(update_report=data)["cli"]
            self.assertIsNone(result["runtime_version"])
            self.assertEqual("unknown", result["version_status"])

    def test_matching_stable_versions_and_prerelease_uncertainty(self):
        for latest, status in (
            ("0.20.44", "up_to_date"),
            ("0.20.43", "ahead_of_channel"),
            ("0.20.45-rc.1", "unknown"),
        ):
            data = update()
            data.update(latest_version=latest, version_status=status)
            self.assertEqual(
                status, self.report(update_report=data)["cli"]["version_status"]
            )

    def test_elapsed_time_invalidates_a_previously_fresh_file(self):
        REPORT.time.time.return_value = 86500
        result = self.report(update_report=update())["cli"]
        self.assertEqual("unknown", result["version_status"])
        self.assertEqual(86400, result["cache_age_secs"])

    def test_remote_scope_cannot_project_local_host_cache_or_install_channels(self):
        REPORT.app_path_cache.get_path.side_effect = AssertionError("read local cache")
        for kwargs in (
            {},
            {"host_manifest": manifest()},
            {"host_report": {"read_only": True, "hosts": []}},
        ):
            with (
                self.subTest(kwargs=kwargs),
                self.assertRaisesRegex(ValueError, "remote"),
            ):
                self.report(runtime_scope="remote", **kwargs)
        REPORT.app_path_cache.get_path.assert_not_called()

    def test_remote_scope_cannot_import_local_registry(self):
        with self.assertRaisesRegex(ValueError, "remote"):
            self.report(runtime_scope="remote", decisions=[decision()])

    def test_malformed_and_duplicate_evidence_fail_closed(self):
        examples = (
            {"decisions": [decision(schema_version=2)]},
            {"decisions": [decision(schema_version=True)]},
            {"decisions": [decision(), decision()]},
            {"decisions": [decision(dcc_type="../../private")]},
            {"host_report": {"hosts": []}},
            {"host_manifest": {"version": "999", "hosts": []}},
            {"host_report": {"read_only": True, "hosts": [{"id": "blender"}] * 2}},
            {"update_report": {"schema_version": "unknown"}},
        )
        for kwargs in examples:
            with (
                self.subTest(kwargs=kwargs),
                self.assertRaises((ValueError, TypeError)),
            ):
                self.report(**kwargs)

    def test_returned_next_action_is_never_executed_or_echoed(self):
        data = decision(
            next_action={
                "command": ["sh", "-c", "secret-command"],
                "requires_consent": False,
            }
        )
        result = self.report(decisions=[data])
        self.assertNotIn("secret-command", json.dumps(result))

    def test_bounded_file_input_and_public_error(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "private-path.json"
            path.write_bytes(b" " * (REPORT.MAX_BYTES + 1))
            with self.assertRaisesRegex(ValueError, "1 MiB"):
                REPORT.read_object(path)
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "first_run_report.py"),
                    "--host-report",
                    str(path),
                    "--offline",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(2, proc.returncode)
            self.assertEqual(
                "invalid_or_unavailable_evidence", json.loads(proc.stdout)["error"]
            )
            self.assertNotIn(directory, proc.stdout + proc.stderr)

    def test_first_run_guidance_routes_reuse_and_issue_consent(self):
        references = SCRIPTS.parent / "references"
        skill = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")
        first = (references / "FIRST_RUN.md").read_text(encoding="utf-8")
        update_doc = (references / "UPDATE_INSPECTION.md").read_text(encoding="utf-8")
        issue = (references / "SOFTWARE_REQUEST.md").read_text(encoding="utf-8")
        self.assertIn("host doctor", first)
        self.assertIn("host install", first)
        self.assertIn("startup can\nactivate", first)
        self.assertIn("not `host`, `list`, or `dcc-types`", first)
        self.assertIn("source of truth", skill)
        self.assertIn("offline fallback", skill)
        self.assertIn("skill.update_recommended", first)
        self.assertIn("Check Installed Skill Freshness", update_doc)
        self.assertIn("catalog.latest_checked", first)
        self.assertIn("remote", skill)
        self.assertIn('"requires_user_confirmation": true', issue)
        self.assertIn("not\na Finding v1", issue)
        self.assertIn("exact title and issue/comment body", issue)

    def test_read_skill_version_parses_frontmatter_without_pyyaml(self):
        with TemporaryDirectory() as directory:
            skill_md = Path(directory) / "SKILL.md"
            skill_md.write_text(
                "---\n"
                "name: dcc-mcp\n"
                "metadata:\n"
                "  dcc-mcp:\n"
                '    version: "0.19.139"\n'
                "---\n# Body\n",
                encoding="utf-8",
            )
            self.assertEqual("0.19.139", REPORT.read_skill_version(skill_md))
            skill_md.write_text("# Missing frontmatter\n", encoding="utf-8")
            self.assertIsNone(REPORT.read_skill_version(skill_md))
            self.assertIsNone(REPORT.read_skill_version(Path(directory) / "absent.md"))

    def test_skill_freshness_compares_version_and_product_count_against_release(self):
        products = {
            "products": [{"id": "blender"}],
            "application_routes": [{"id": "obs"}],
            "sources": {"released_cli": {"dcc_types": ["blender", "obs"]}},
        }
        release_catalog = {
            "version": "0.19.140",
            "products": [{"id": "blender"}],
            "application_routes": [{"id": "obs"}],
            "released_product_source": {"reported_total": 2, "dcc_types": ["blender", "obs"]},
        }
        current = REPORT.build_report(
            products=products,
            skill_version="0.19.140",
            skill_release=release_catalog,
        )["skill"]
        self.assertEqual("up_to_date", current["version_status"])
        self.assertEqual("matches", current["product_count_status"])
        self.assertEqual("current", current["freshness"])
        self.assertFalse(current["update_recommended"])
        self.assertIsNone(current["update_prompt"])

        stale_version = REPORT.build_report(
            products=products,
            skill_version="0.19.139",
            skill_release=release_catalog,
        )["skill"]
        self.assertEqual("update_available", stale_version["version_status"])
        self.assertEqual("stale", stale_version["freshness"])
        self.assertTrue(stale_version["update_recommended"])
        self.assertIn("0.19.139", stale_version["update_prompt"])
        self.assertIn("0.19.140", stale_version["update_prompt"])

        stale_count_release = {
            **release_catalog,
            "released_product_source": {
                "reported_total": 3,
                "dcc_types": ["blender", "obs", "cascadeur"],
            },
        }
        stale_counts = REPORT.build_report(
            products=products,
            skill_version="0.19.140",
            skill_release=stale_count_release,
        )["skill"]
        self.assertEqual("up_to_date", stale_counts["version_status"])
        self.assertEqual("mismatch", stale_counts["product_count_status"])
        self.assertEqual("stale", stale_counts["freshness"])
        self.assertTrue(stale_counts["update_recommended"])
        self.assertIn("released_types=2", stale_counts["update_prompt"])
        self.assertIn("released_types=3", stale_counts["update_prompt"])

    def test_skill_release_supports_github_tag_shape_and_rejects_offline_claims(self):
        github_release = {"tag_name": "v0.19.140"}
        stale = self.report(skill_version="0.19.139", skill_release=github_release)["skill"]
        self.assertEqual("update_available", stale["version_status"])
        self.assertEqual("unknown", stale["product_count_status"])
        self.assertTrue(stale["update_recommended"])

        partial = self.report(skill_version="0.19.140", skill_release=github_release)["skill"]
        self.assertEqual("up_to_date", partial["version_status"])
        self.assertEqual("unknown", partial["freshness"])
        self.assertEqual("latest_release_product_count_missing", partial["reason"])
        self.assertFalse(partial["update_recommended"])

        offline = self.report(
            skill_version="0.19.140",
            skill_release={"version": "0.19.140", "offline": True},
        )["skill"]
        self.assertEqual("unknown", offline["version_status"])
        self.assertEqual("unknown", offline["freshness"])
        self.assertFalse(offline["update_recommended"])

    def test_live_dcc_types_and_list_are_source_of_truth_over_bundled_fallback(self):
        fallback = self.report()
        self.assertEqual("bundled_skill_fallback", fallback["product_catalog"]["source_of_truth"])
        self.assertEqual("bundled_skill_snapshot", fallback["applications"][0]["catalog"])

        live_dcc_types = {
            "total": 2,
            "dcc_types": [
                {"dcc_type": "blender", "adapters": []},
                {"dcc_type": "cascadeur", "adapters": []},
            ],
            "catalog": {"source": "live"},
        }
        live_list = {
            "total": 1,
            "instances": [{"dcc_type": "plasticity"}],
        }
        live_report = self.report(
            dcc_types_report=live_dcc_types,
            live_list_report=live_list,
        )
        self.assertEqual("live_cli_dcc_types", live_report["product_catalog"]["source_of_truth"])
        self.assertEqual("live", live_report["product_catalog"]["cli_catalog_source"])
        self.assertEqual(2, live_report["product_catalog"]["live_types_count"])
        rows = {row["identity"]["row_id"]: row for row in live_report["applications"]}
        self.assertEqual("cascadeur", rows["cascadeur"]["product"])
        self.assertEqual("cascadeur", rows["cascadeur"]["identity"]["dcc_type"])
        self.assertEqual("live_cli_catalog", rows["cascadeur"]["catalog"])
        self.assertEqual("plasticity", rows["plasticity"]["product"])
        self.assertEqual("live_instance_inventory", rows["plasticity"]["catalog"])
        diff = live_report["skill"]["live_catalog_diff"]
        self.assertFalse(diff["matches"])
        self.assertEqual(["cascadeur"], diff["added_in_live"])

    def test_malformed_skill_release_and_dcc_types_fail_closed(self):
        for kwargs in (
            {"skill_release": {}},
            {"skill_release": {"version": "not-a-version"}},
            {"dcc_types_report": {"dcc_types": "not-a-list"}},
            {"dcc_types_report": {"total": 2, "dcc_types": [{"dcc_type": "blender"}]}},
            {"dcc_types_report": {"dcc_types": [{"dcc_type": "blender"}, {"dcc_type": "blender"}]}},
            {"live_list_report": {"instances": [{"dcc_type": "../bad"}]}},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises((ValueError, TypeError)):
                self.report(**kwargs)

    def test_cli_accepts_skill_release_dcc_types_and_live_list_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            skill_md = root / "SKILL.md"
            skill_md.write_text(
                '---\nname: dcc-mcp\nmetadata:\n  dcc-mcp:\n    version: "0.19.139"\n---\n',
                encoding="utf-8",
            )
            release_path = root / "release.json"
            release_path.write_text(
                json.dumps(
                    {
                        "version": "0.19.140",
                        "products": [{"id": "blender"}],
                        "application_routes": [],
                        "released_product_source": {"reported_total": 51},
                    }
                ),
                encoding="utf-8",
            )
            dcc_types_path = root / "dcc-types.json"
            dcc_types_path.write_text(
                json.dumps(
                    {
                        "total": 1,
                        "dcc_types": [{"dcc_type": "cascadeur", "adapters": []}],
                        "catalog": {"source": "live"},
                    }
                ),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "first_run_report.py"),
                    "--skill-md",
                    str(skill_md),
                    "--skill-release",
                    str(release_path),
                    "--dcc-types",
                    str(dcc_types_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, proc.returncode, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["skill"]["update_recommended"])
            self.assertEqual("0.19.139", payload["skill"]["installed_version"])
            self.assertEqual("live_cli_dcc_types", payload["product_catalog"]["source_of_truth"])
            rows = {row["identity"]["row_id"]: row for row in payload["applications"]}
            self.assertEqual("live_cli_catalog", rows["cascadeur"]["catalog"])

    def test_first_run_fetches_catalog_and_detects_stale_skill_without_release_file(self):
        """NACK P2: first run must check freshness on its own, with product counts."""
        catalog = {
            "version": "0.19.140",
            "products": [{"id": "blender"}],
            "application_routes": [{"id": "obs"}],
            "released_product_source": {"reported_total": 50, "dcc_types": ["blender", "obs"]},
        }
        REPORT.fetch_skill_release.return_value = catalog
        result = self.report(skill_version="0.19.139")
        skill = result["skill"]
        self.assertEqual("update_available", skill["version_status"])
        self.assertEqual("mismatch", skill["product_count_status"])
        self.assertEqual("stale", skill["freshness"])
        self.assertTrue(skill["update_recommended"])
        self.assertIn("released_types=2", skill["update_prompt"])
        REPORT.fetch_skill_release.assert_called_once_with(REPORT.SKILL_CATALOG_URL)

    def test_fetch_failure_or_offline_never_claims_current(self):
        """NACK P2: an unavailable catalog is absent evidence, never 'current'."""
        for fetched in (None, {}, []):
            with self.subTest(fetched=fetched):
                REPORT.fetch_skill_release.return_value = fetched
                skill = self.report(skill_version="0.19.139")["skill"]
                self.assertEqual("unknown", skill["version_status"])
                self.assertFalse(skill["update_recommended"])
                self.assertEqual("skill_release_not_supplied", skill["reason"])

        # Offline CLI flag suppresses the fetch entirely.
        REPORT.fetch_skill_release.reset_mock()
        skill = self.report(skill_version="0.19.139", fetch_release=False)["skill"]
        self.assertFalse(skill["update_recommended"])
        REPORT.fetch_skill_release.assert_not_called()

    def test_versionless_catalog_response_keeps_report_instead_of_exiting_two(self):
        """NACK P2: a JSON object without a version is absent evidence, not an error."""
        with TemporaryDirectory() as directory:
            skill_md = Path(directory) / "SKILL.md"
            skill_md.write_text(
                '---\nname: dcc-mcp\nmetadata:\n  dcc-mcp:\n    version: "0.19.139"\n---\n',
                encoding="utf-8",
            )
            catalog_file = Path(directory) / "catalog.json"
            catalog_file.write_text(
                json.dumps({"message": "catalog temporarily unavailable"}),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "first_run_report.py"),
                    "--skill-md",
                    str(skill_md),
                    "--skill-catalog-url",
                    catalog_file.as_uri(),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(0, proc.returncode, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual("dcc-mcp.first-run.v1", payload["schema_version"])
        self.assertFalse(payload["skill"]["update_recommended"])
        self.assertEqual("skill_release_not_supplied", payload["skill"]["reason"])

    def test_fetch_skips_oversized_and_malformed_catalog(self):
        """NACK P2: fetch helper rejects oversized/malformed bodies safely."""
        bad = b" " * (REPORT.MAX_BYTES + 1)
        with patch.object(REPORT.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__ = lambda self: self
            urlopen.return_value.__exit__ = lambda *args: None
            urlopen.return_value.read = lambda size: bad
            self.assertIsNone(REAL_FETCH())
        with patch.object(REPORT.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__ = lambda self: self
            urlopen.return_value.__exit__ = lambda *args: None
            urlopen.return_value.read = lambda size: b"{not json"
            self.assertIsNone(REAL_FETCH())

    def test_fetch_treats_incomplete_read_as_absent_evidence(self):
        """NACK P2: a truncated HTTP response degrades to no evidence."""
        import http.client

        with patch.object(REPORT.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.__enter__ = lambda self: self
            urlopen.return_value.__exit__ = lambda *args: None
            urlopen.return_value.read = lambda size: (_ for _ in ()).throw(
                http.client.IncompleteRead(b"partial")
            )
            self.assertIsNone(REAL_FETCH())

    def test_unorderable_catalog_version_cannot_override_stable_release(self):
        """NACK P2: an unparsable fetched version must not supersede a valid one."""
        explicit = {
            "tag_name": "v0.19.141",
            "released_cli_types_count": 51,
        }
        REPORT.fetch_skill_release.return_value = {
            "version": "0.19.141.1",
            "released_product_source": {"reported_total": 999},
        }
        result = self.report(skill_version="0.19.141", skill_release=explicit)["skill"]
        self.assertEqual("0.19.141", result["latest_version"])
        self.assertEqual(51, result["latest_products"]["released_cli_types_count"])

    def test_version_only_release_gets_product_counts_backfilled(self):
        """NACK P2: same version with changed product count must still prompt."""
        github_release = {"tag_name": "v0.19.140"}
        catalog = {
            "version": "0.19.140",
            "released_product_source": {"reported_total": 50},
        }
        REPORT.fetch_skill_release.return_value = catalog
        # Bundled snapshot has 1 released type; the 50-type release count must
        # be backfilled and flagged as a mismatch.
        self.products = {
            "products": [{"id": "blender"}],
            "application_routes": [],
            "sources": {"released_cli": {"dcc_types": ["blender"]}},
        }
        stale = self.report(
            skill_version="0.19.140", skill_release=github_release
        )["skill"]
        self.assertEqual("up_to_date", stale["version_status"])
        self.assertEqual("mismatch", stale["product_count_status"])
        self.assertEqual("stale", stale["freshness"])
        self.assertTrue(stale["update_recommended"])
        self.assertIn("released_types=50", stale["update_prompt"])

    def test_same_version_changed_product_count_prompts_via_fetch(self):
        """NACK P2: same Skill version but a changed product count must prompt."""
        REPORT.fetch_skill_release.return_value = {
            "version": "0.19.140",
            "products": [{"id": "blender"}],
            "application_routes": [],
            "released_product_source": {"reported_total": 50},
        }
        self.products = {
            "products": [{"id": "blender"}],
            "application_routes": [],
            "sources": {"released_cli": {"dcc_types": ["blender"]}},
        }
        stale = self.report(skill_version="0.19.140")["skill"]
        self.assertEqual("up_to_date", stale["version_status"])
        self.assertEqual("mismatch", stale["product_count_status"])
        self.assertEqual("stale", stale["freshness"])
        self.assertTrue(stale["update_recommended"])
        self.assertIn("released_types=50", stale["update_prompt"])

    def test_catalog_counts_are_only_merged_within_the_same_release(self):
        """NACK P2: old/new/missing catalogs must not mix with an explicit release."""
        github_release = {"tag_name": "v0.19.140"}
        self.products = {
            "products": [{"id": "blender"}],
            "application_routes": [],
            "sources": {"released_cli": {"dcc_types": ["blender"]}},
        }

        # An older catalog must not downgrade a newer explicit release (false positive).
        REPORT.fetch_skill_release.return_value = {
            "version": "0.19.127",
            "released_product_source": {"reported_total": 18},
        }
        same = self.report(
            skill_version="0.19.140", skill_release=github_release
        )["skill"]
        self.assertEqual("up_to_date", same["version_status"])
        self.assertEqual("unknown", same["product_count_status"])
        self.assertFalse(same["update_recommended"])

        # A newer official catalog supersedes a stale explicit release (no miss):
        # the newer release version and its 50-type count must both win.
        REPORT.fetch_skill_release.return_value = {
            "version": "0.19.140",
            "released_product_source": {"reported_total": 50},
        }
        newer = self.report(
            skill_version="0.19.140",
            skill_release={
                "version": "0.19.139",
                "released_cli_types_count": 1,
            },
        )["skill"]
        self.assertEqual("up_to_date", newer["version_status"])
        self.assertEqual("0.19.140", newer["latest_version"])
        self.assertEqual("mismatch", newer["product_count_status"])
        self.assertTrue(newer["update_recommended"])
        self.assertIn("released_types=50", newer["update_prompt"])

        # A version-less catalog must not contaminate the explicit release.
        REPORT.fetch_skill_release.return_value = {
            "message": "catalog unavailable",
            "released_product_source": {"reported_total": 18},
        }
        no_version = self.report(
            skill_version="0.19.140", skill_release=github_release
        )["skill"]
        self.assertEqual("up_to_date", no_version["version_status"])
        self.assertFalse(no_version["update_recommended"])

    def test_explicit_release_count_is_not_overridden_by_backfilled_array(self):
        """NACK P2: an explicit count wins over a same-version array length."""
        self.products = {
            "products": [{"id": "blender"}, {"id": "obs"}],
            "application_routes": [],
            "sources": {"released_cli": {"dcc_types": ["blender", "obs"]}},
        }
        REPORT.fetch_skill_release.return_value = {
            "version": "0.19.140",
            "products": [{"id": "blender"}],
            "released_cli_types_count": 19,
            "released_product_source": {
                "dcc_types": ["blender", "obs", "cascadeur"],
            },
        }
        stale = self.report(skill_version="0.19.140")["skill"]
        self.assertEqual("up_to_date", stale["version_status"])
        self.assertEqual("mismatch", stale["product_count_status"])
        self.assertIn("released_types=19", stale["update_prompt"])
        self.assertNotIn("released_types=3", stale["update_prompt"])

    def test_explicit_nested_count_wins_over_same_version_pages_catalog(self):
        """NACK P2: sources.released_cli.reported_total must not be overwritten."""
        self.products = {
            "products": [{"id": "blender"}],
            "application_routes": [],
            "sources": {"released_cli": {"dcc_types": ["blender"]}},
        }
        # Explicit release uses the nested CLI source shape (51); the fetched
        # official Pages catalog uses released_product_source (50).
        explicit = {
            "tag_name": "v0.19.141",
            "sources": {"released_cli": {"reported_total": 51}},
        }
        REPORT.fetch_skill_release.return_value = {
            "version": "0.19.141",
            "released_product_source": {"reported_total": 50},
        }
        result = self.report(skill_version="0.19.141", skill_release=explicit)["skill"]
        self.assertEqual("0.19.141", result["latest_version"])
        self.assertEqual(51, result["latest_products"]["released_cli_types_count"])
        self.assertEqual("mismatch", result["product_count_status"])
        self.assertEqual("stale", result["freshness"])
        self.assertTrue(result["update_recommended"])
        self.assertIn("released_types=51", result["update_prompt"])
        self.assertNotIn("released_types=50", result["update_prompt"])

    def test_offline_catalog_cannot_backfill_counts_or_claim_freshness(self):
        """NACK P2: an offline supplement is absent evidence, not fresh counts."""
        self.products = {
            "products": [{"id": "blender"}],
            "application_routes": [],
            "sources": {"released_cli": {"dcc_types": ["blender"]}},
        }
        REPORT.fetch_skill_release.return_value = {
            "version": "0.19.141",
            "released_product_source": {"reported_total": 51},
            "offline": True,
        }
        result = self.report(
            skill_version="0.19.141", skill_release={"tag_name": "v0.19.141"}
        )["skill"]
        self.assertEqual("0.19.141", result["latest_version"])
        self.assertIsNone(result["latest_products"]["released_cli_types_count"])
        self.assertEqual("unknown", result["product_count_status"])
        self.assertFalse(result["update_recommended"])
        self.assertEqual("latest_release_product_count_missing", result["reason"])

    def test_first_run_freshness_check_runs_through_cli_entrypoint(self):
        """NACK P2: the documented first-run entry point prompts without a file."""
        catalog = {
            "version": "0.19.140",
            "products": [{"id": "blender"}],
            "application_routes": [{"id": "obs"}],
            "released_product_source": {"reported_total": 50, "dcc_types": ["blender", "obs"]},
        }
        with TemporaryDirectory() as directory:
            skill_md = Path(directory) / "SKILL.md"
            skill_md.write_text(
                '---\nname: dcc-mcp\nmetadata:\n  dcc-mcp:\n    version: "0.19.139"\n---\n',
                encoding="utf-8",
            )
            catalog_file = Path(directory) / "catalog.json"
            catalog_file.write_text(json.dumps(catalog), encoding="utf-8")
            # Keep this test hermetic: use the file URL catalog instead of the
            # public endpoint so the subprocess never touches the network.
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "first_run_report.py"),
                    "--skill-md",
                    str(skill_md),
                    "--skill-catalog-url",
                    catalog_file.as_uri(),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(0, proc.returncode, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual("update_available", payload["skill"]["version_status"])
        self.assertEqual("stale", payload["skill"]["freshness"])
        self.assertTrue(payload["skill"]["update_recommended"])
        self.assertEqual("mismatch", payload["skill"]["product_count_status"])

    def test_live_remote_catalog_is_source_of_truth_with_count_and_diff(self):
        """NACK P2: CLI 0.23.3 online `source=remote, latest_checked=true` is live."""
        live_dcc_types = {
            "total": 2,
            "dcc_types": [
                {"dcc_type": "blender", "adapters": []},
                {"dcc_type": "cascadeur", "adapters": []},
            ],
            "catalog": {
                "source": "remote",
                "latest_checked": True,
                "sha256": "abc123",
            },
        }
        report = self.report(
            dcc_types_report=live_dcc_types,
            live_list_report={"total": 0, "instances": []},
        )
        catalog = report["product_catalog"]
        self.assertEqual("live_cli_dcc_types", catalog["source_of_truth"])
        self.assertEqual("remote", catalog["cli_catalog_source"])
        self.assertEqual(2, catalog["live_types_count"])
        diff = report["skill"]["live_catalog_diff"]
        self.assertEqual(2, diff["live_count"])
        self.assertEqual(1, diff["bundled_count"])
        self.assertEqual(["cascadeur"], diff["added_in_live"])
        self.assertFalse(diff["matches"])
        rows = {row["identity"]["row_id"]: row for row in report["applications"]}
        self.assertEqual("live_cli_catalog", rows["cascadeur"]["catalog"])

    def test_remote_without_fresh_check_or_offline_flag_is_not_live(self):
        """NACK P2: a stale/unchecked remote source is not live evidence."""
        dcc_types = {
            "total": 1,
            "dcc_types": [{"dcc_type": "blender", "adapters": []}],
        }
        for changes in (
            {"catalog": {"source": "remote"}},
            {"catalog": {"source": "remote", "latest_checked": False}},
            {"catalog": {"source": "remote", "latest_checked": True}, "offline": True},
        ):
            with self.subTest(changes=changes):
                report = self.report(dcc_types_report={**dcc_types, **changes})
                self.assertEqual(
                    "offline_cli_catalog", report["product_catalog"]["source_of_truth"]
                )
                self.assertIsNone(report["product_catalog"]["live_types_count"])
                self.assertIsNone(report["skill"]["live_catalog_diff"])

    def test_offline_dcc_types_is_not_a_live_source_of_truth(self):
        """NACK P2: CLI 0.23.3 offline cache must not be labelled live."""
        for source in ("cache", "bundled", "remote", "explicit"):
            with self.subTest(source=source):
                report = self.report(
                    dcc_types_report={
                        "total": 1,
                        "dcc_types": [{"dcc_type": "blender"}],
                        "catalog": {"source": source},
                    }
                )
                self.assertEqual(
                    "offline_cli_catalog", report["product_catalog"]["source_of_truth"]
                )
                self.assertEqual(
                    "offline_cli_catalog", report["applications"][0]["catalog"]
                )
                self.assertNotEqual(
                    "live_cli_catalog", report["applications"][0]["catalog"]
                )
                self.assertIsNone(
                    report["skill"]["live_catalog_diff"],
                    "offline catalog must not be compared as live",
                )

        # An explicit offline flag downgrades a reported 'live' source.
        report = self.report(
            dcc_types_report={
                "total": 1,
                "dcc_types": [{"dcc_type": "blender"}],
                "catalog": {"source": "live"},
                "offline": True,
            }
        )
        self.assertEqual("offline_cli_catalog", report["product_catalog"]["source_of_truth"])

    def test_empty_live_list_is_not_a_supported_product_source(self):
        """NACK P2: an empty instance inventory cannot define support."""
        report = self.report(live_list_report={"total": 0, "instances": []})
        self.assertEqual(
            "bundled_skill_fallback", report["product_catalog"]["source_of_truth"]
        )
        self.assertEqual("bundled_skill_snapshot", report["applications"][0]["catalog"])

        # Even with instances, the inventory only marks runtime status, not support.
        report = self.report(
            live_list_report={"total": 1, "instances": [{"dcc_type": "plasticity"}]}
        )
        self.assertEqual(
            "bundled_skill_fallback", report["product_catalog"]["source_of_truth"]
        )
        rows = {row["identity"]["row_id"]: row for row in report["applications"]}
        self.assertEqual("live_instance_inventory", rows["plasticity"]["catalog"])


if __name__ == "__main__":
    unittest.main()
