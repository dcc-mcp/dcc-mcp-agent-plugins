"""Contracts for synchronizing the cross-DCC model-quality skill."""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import sync_model_quality_skill as updater


class SourceContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = {
            "LICENSE": b"license",
            "SKILL.md": b"""---\nname: dcc-model-quality\nlicense: MIT\nmetadata:\n  dcc-mcp:\n    dcc: multi\n    version: "1.0.0"\n---\n\n# Model quality\n""",
            "references/host-tools.md": b"host tools",
            "scripts/check_obj.py": b"portable auditor",
        }

    def test_required_payload_is_explicit(self) -> None:
        updater.validate_source_contract(self.source)
        for path in updater.REQUIRED:
            with self.subTest(path=path):
                source = dict(self.source)
                source.pop(path)
                with self.assertRaises(ValueError) as raised:
                    updater.validate_source_contract(source)
                self.assertIn(path, str(raised.exception))

    def test_unreviewed_upstream_file_fails_closed(self) -> None:
        source = {**self.source, "references/new-guide.md": b"unexpected"}
        with self.assertRaisesRegex(ValueError, "unreviewed.*new-guide"):
            updater.validate_source_contract(source)

    def test_snapshot_preserves_upstream_hashes_and_projects_canonical_metadata(
        self,
    ) -> None:
        commit = "a" * 40
        with (
            patch.object(updater, "source_files", return_value=dict(self.source)),
            patch.object(updater, "plugin_version", return_value="0.19.134"),
        ):
            result = updater.snapshot(commit)

        skill = result["SKILL.md"].decode("utf-8")
        self.assertIn("license: MIT-0", skill)
        self.assertIn('version: "0.19.134"', skill)
        self.assertIn("# Model quality", skill)
        self.assertEqual(
            result[updater.INTERFACE], updater.OPENAI_INTERFACE.encode("utf-8")
        )
        self.assertEqual(result["LICENSE"], updater.MIT0_LICENSE)

        manifest = json.loads(result[updater.MANIFEST])
        self.assertEqual(manifest["commit"], commit)
        self.assertEqual(
            manifest["projection"]["LICENSE"],
            "bundled upstream license -> MIT-0",
        )
        self.assertEqual(manifest["projection"]["SKILL.md.license"], "MIT -> MIT-0")
        self.assertEqual(
            manifest["upstream_sha256"]["SKILL.md"],
            hashlib.sha256(self.source["SKILL.md"]).hexdigest(),
        )
        for path, content in result.items():
            if path != updater.MANIFEST:
                self.assertEqual(
                    manifest["sha256"][path],
                    hashlib.sha256(content).hexdigest(),
                )

    def test_projected_license_is_mit0_without_an_attribution_condition(
        self,
    ) -> None:
        license_text = updater.MIT0_LICENSE.decode("utf-8")
        self.assertTrue(license_text.startswith("MIT No Attribution\n"))
        self.assertIn('THE SOFTWARE IS PROVIDED "AS IS"', license_text)
        self.assertNotIn("The above copyright notice", license_text)

    def test_skill_projection_requires_one_version_field(self) -> None:
        with self.assertRaisesRegex(ValueError, "one metadata.dcc-mcp.version"):
            updater.project_skill_md(
                b"---\nname: no-version\nlicense: MIT\n---\n", "0.19.134"
            )

    def test_skill_projection_requires_supported_license(self) -> None:
        with self.assertRaisesRegex(ValueError, "one supported license"):
            updater.project_skill_md(
                b'---\nname: model\nmetadata:\n  dcc-mcp:\n    version: "1.0.0"\n---\n',
                "0.19.134",
            )

    def test_upstream_interface_metadata_is_preserved_when_present(self) -> None:
        interface = b"""interface:\n  display_name: "Model Quality"\n  short_description: "Audit models"\n  default_prompt: "Use $dcc-model-quality"\n"""
        source = {**self.source, updater.INTERFACE: interface}
        with (
            patch.object(updater, "source_files", return_value=source),
            patch.object(updater, "plugin_version", return_value="0.19.134"),
        ):
            result = updater.snapshot("c" * 40)
        self.assertEqual(result[updater.INTERFACE], interface)
        manifest = json.loads(result[updater.MANIFEST])
        self.assertNotIn(updater.INTERFACE, manifest["projection"])
        self.assertIn(updater.INTERFACE, manifest["upstream_sha256"])

    def test_incomplete_upstream_interface_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "default_prompt"):
            updater.validate_interface(
                b"interface:\n  display_name: Model Quality\n  short_description: Audit models\n"
            )

    def test_atomic_replacement_accepts_a_scoped_destination(self) -> None:
        with TemporaryDirectory() as directory:
            destination = Path(directory) / "skill"
            destination.mkdir()
            (destination / "old.txt").write_bytes(b"old")
            updater.replace_bundle({"SKILL.md": b"new"}, bundle=destination)
            self.assertEqual(updater.local_files(destination), {"SKILL.md": b"new"})
            self.assertEqual(
                list(destination.parent.glob("dcc-model-quality-stage-*")), []
            )

    def test_repair_update_skips_the_intentionally_stale_post_bump_snapshot(
        self,
    ) -> None:
        commit = "b" * 40
        expected = {"SKILL.md": b"projected"}
        with (
            patch.object(
                sys,
                "argv",
                [
                    "sync_model_quality_skill.py",
                    "--update",
                    commit,
                    "--require-main",
                    "--repair",
                ],
            ),
            patch.object(updater, "local_files", return_value={"stale": b"snapshot"}),
            patch.object(updater, "snapshot", return_value=expected) as snapshot,
            patch.object(updater, "replace_bundle") as replace,
            patch("builtins.print"),
        ):
            self.assertEqual(updater.main(), 0)
        snapshot.assert_called_once_with(commit, require_main=True)
        replace.assert_called_once_with(expected)


if __name__ == "__main__":
    unittest.main()
