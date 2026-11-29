"""Rollback contracts for replacing a complete backpack snapshot."""

from __future__ import annotations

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
