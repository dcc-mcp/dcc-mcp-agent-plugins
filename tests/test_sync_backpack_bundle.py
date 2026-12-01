"""Rollback contracts for replacing a complete backpack snapshot."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import sync_backpack_bundle as updater


class ReplaceBundleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.bundle = Path(self.directory.name) / "bundle"
        self.bundle.mkdir()
        (self.bundle / "old.txt").write_bytes(b"original")
        self.expected = {"scripts/run.py": b"updated", "source.json": b"manifest"}
        self.bundle_patch = patch.object(updater, "BUNDLE", self.bundle)
        self.bundle_patch.start()
        self.addCleanup(self.bundle_patch.stop)

    def test_replaces_the_complete_bundle(self) -> None:
        updater.replace_bundle(self.expected)
        self.assertEqual(updater.local_files(), self.expected)
        self.assertEqual(list(self.bundle.parent.glob("dcc-backpack-stage-*")), [])

    def test_replaces_an_explicit_bundle_with_a_custom_stage_prefix(self) -> None:
        other = Path(self.directory.name) / "other"
        other.mkdir()
        (other / "old.txt").write_bytes(b"other")
        updater.replace_bundle(
            self.expected,
            bundle=other,
            prefix="shared-stage-",
        )
        self.assertEqual(updater.local_files(other), self.expected)
        self.assertEqual(list(other.parent.glob("shared-stage-*")), [])

    def test_restores_original_after_backup_rename_is_interrupted(self) -> None:
        replace = Path.replace

        def interrupt_after_backup(path: Path, target: Path) -> Path:
            result = replace(path, target)
            if path == self.bundle:
                raise KeyboardInterrupt
            return result

        with patch.object(Path, "replace", interrupt_after_backup):
            with self.assertRaises(KeyboardInterrupt):
                updater.replace_bundle(self.expected)
        self.assertEqual(updater.local_files(), {"old.txt": b"original"})

    def test_preserves_original_when_backup_rename_fails(self) -> None:
        replace = Path.replace

        def fail_backup(path: Path, target: Path) -> Path:
            if path == self.bundle:
                raise OSError("backup rename failed")
            return replace(path, target)

        with patch.object(Path, "replace", fail_backup):
            with self.assertRaises(OSError):
                updater.replace_bundle(self.expected)
        self.assertEqual(updater.local_files(), {"old.txt": b"original"})

    def test_restores_original_when_snapshot_rename_fails(self) -> None:
        replace = Path.replace

        def fail_snapshot(path: Path, target: Path) -> Path:
            if path.name == "snapshot":
                raise OSError("snapshot rename failed")
            return replace(path, target)

        with patch.object(Path, "replace", fail_snapshot):
            with self.assertRaises(OSError):
                updater.replace_bundle(self.expected)
        self.assertEqual(updater.local_files(), {"old.txt": b"original"})

    def test_restores_original_after_snapshot_rename_is_interrupted(self) -> None:
        replace = Path.replace

        def interrupt_after_snapshot(path: Path, target: Path) -> Path:
            result = replace(path, target)
            if path.name == "snapshot":
                raise KeyboardInterrupt
            return result

        with patch.object(Path, "replace", interrupt_after_snapshot):
            with self.assertRaises(KeyboardInterrupt):
                updater.replace_bundle(self.expected)
        self.assertEqual(updater.local_files(), {"old.txt": b"original"})

    def test_post_write_failure_restores_original(self) -> None:
        with patch.object(updater, "local_files", return_value={}):
            with self.assertRaisesRegex(ValueError, "post-write"):
                updater.replace_bundle(self.expected)
        self.assertEqual(updater.local_files(), {"old.txt": b"original"})

    def test_first_install_failure_restores_absence(self) -> None:
        (self.bundle / "old.txt").unlink()
        self.bundle.rmdir()
        with patch.object(updater, "local_files", return_value={}):
            with self.assertRaisesRegex(ValueError, "post-write"):
                updater.replace_bundle(self.expected)
        self.assertFalse(self.bundle.exists())

    def test_failed_restore_retains_and_reports_the_original_backup(self) -> None:
        replace = Path.replace
        for failure in (OSError("restore denied"), KeyboardInterrupt()):
            with self.subTest(failure=type(failure).__name__):
                def fail_restore(path: Path, target: Path) -> Path:
                    if path.name == "previous":
                        raise failure
                    return replace(path, target)

                with patch.object(Path, "replace", fail_restore):
                    with patch.object(updater, "local_files", return_value={}):
                        with self.assertRaisesRegex(OSError, "recovery directory retained") as error:
                            updater.replace_bundle(self.expected)
                backups = list(self.bundle.parent.glob("dcc-backpack-stage-*/previous"))
                self.assertEqual(len(backups), 1)
                backup = backups[0]
                self.assertEqual((backup / "old.txt").read_bytes(), b"original")
                self.assertIn(str(backup.parent), str(error.exception))
                self.assertIs(error.exception.__cause__, failure)
                backup.replace(self.bundle)
                updater.rmtree(backup.parent)

    def test_failed_replacement_cleanup_retains_the_original_backup(self) -> None:
        rmtree = updater.rmtree

        def fail_bundle_cleanup(path: Path) -> None:
            if path == self.bundle:
                raise OSError("replacement cleanup denied")
            rmtree(path)

        with patch.object(updater, "rmtree", fail_bundle_cleanup):
            with patch.object(updater, "local_files", return_value={}):
                with self.assertRaisesRegex(OSError, "recovery directory retained"):
                    updater.replace_bundle(self.expected)
        backups = list(self.bundle.parent.glob("dcc-backpack-stage-*/previous"))
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / "old.txt").read_bytes(), b"original")


class SnapshotOverrideTests(unittest.TestCase):
    def setUp(self) -> None:
        self.override = updater.DOWNSTREAM_OVERRIDE.read_bytes().replace(b"\r\n", b"\n")
        self.upstream = b"upstream checkpoint plan\n"
        self.source = {
            "LICENSE": b"license",
            "scripts/run.py": b"runner",
            "references/rebuild.md": b"guide",
        }

    def test_snapshot_without_an_upstream_plan_keeps_the_unpatched_source(self) -> None:
        with patch.object(updater, "source_files", return_value=dict(self.source)):
            result = updater.snapshot("a" * 40)
        self.assertEqual(
            set(result),
            {*self.source, updater.MANIFEST},
        )
        self.assertNotIn("downstream_override", json.loads(result[updater.MANIFEST]))

    def test_unrelated_upstream_plan_change_stops_the_pin(self) -> None:
        source = {
            **self.source,
            "scripts/checkpoint_plan.py": self.upstream,
        }
        with patch.object(updater, "source_files", return_value=source):
            with self.assertRaisesRegex(ValueError, "rebase the downstream override"):
                updater.snapshot("a" * 40)

    def test_upstream_fixed_plan_drops_the_downstream_override(self) -> None:
        fixed = b"upstream fixed checkpoint plan\n"
        source = {**self.source, "scripts/checkpoint_plan.py": fixed}
        digest = hashlib.sha256(fixed).hexdigest()
        with patch.object(updater, "source_files", return_value=source), patch.object(
            updater, "UPSTREAM_FIXED_SHA256", digest
        ):
            result = updater.snapshot("a" * 40)
        manifest = json.loads(result[updater.MANIFEST])
        self.assertEqual(result["scripts/checkpoint_plan.py"], fixed)
        self.assertNotIn("downstream_override", manifest)
        self.assertEqual(manifest["sha256"]["scripts/checkpoint_plan.py"], digest)

    def test_known_upstream_base_gets_the_documented_override(self) -> None:
        source = {
            **self.source,
            "scripts/checkpoint_plan.py": b"known upstream base\n",
        }
        with patch.object(updater, "source_files", return_value=source), patch.object(
            updater, "UPSTREAM_OVERRIDE_SHA256", hashlib.sha256(source["scripts/checkpoint_plan.py"]).hexdigest()
        ):
            result = updater.snapshot("a" * 40)
        manifest = json.loads(result[updater.MANIFEST])
        self.assertEqual(result["scripts/checkpoint_plan.py"], self.override)
        self.assertEqual(
            manifest["sha256"]["scripts/checkpoint_plan.py"],
            hashlib.sha256(self.override).hexdigest(),
        )
