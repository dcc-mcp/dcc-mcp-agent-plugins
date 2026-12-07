from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.shared_skill_links import identity, implementation, inspect, link_one


class SharedSkillLinksTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.home = Path(self.directory.name)
        self.canonical = self.home / ".agents/skills/dcc-cua"
        self.canonical.mkdir(parents=True)
        (self.canonical / "SKILL.md").write_text('---\nname: dcc-cua\nmetadata:\n  dcc-mcp:\n    version: "1.2.3"\n---\nnew', encoding="utf-8")
        self.alias = self.home / ".workbuddy/skills/dcc-cua"

    def test_both_agents_read_one_updated_source(self):
        for agent in ("workbuddy", "codex"):
            self.assertEqual(link_one(self.home, agent, "dcc-cua")["state"], "linked")
        (self.canonical / "SKILL.md").write_text("updated", encoding="utf-8")
        report = inspect(self.home, ["workbuddy", "codex"], ["dcc-cua"])
        self.assertTrue(all(entry["shared"] and not entry["drift"] for entry in report["entries"]))
        self.assertEqual(self.alias.joinpath("SKILL.md").read_text(), "updated")
        self.assertEqual(link_one(self.home, "workbuddy", "dcc-cua")["state"], "already_shared")

    def test_migration_retains_the_old_copy_and_reports_drift(self):
        self.alias.mkdir(parents=True)
        old = self.alias / "SKILL.md"
        old.write_text("old version", encoding="utf-8")
        self.assertTrue(inspect(self.home, ["workbuddy"], ["dcc-cua"])["entries"][0]["drift"])
        with self.assertRaisesRegex(ValueError, "preserved"):
            link_one(self.home, "workbuddy", "dcc-cua")
        result = link_one(self.home, "workbuddy", "dcc-cua", migrate=True)
        self.assertEqual(Path(result["backup"], "SKILL.md").read_text(), "old version")
        self.assertEqual(identity(self.alias)["sha256"], identity(self.canonical)["sha256"])

    def test_link_failure_preserves_private_copy(self):
        self.alias.mkdir(parents=True)
        self.alias.joinpath("SKILL.md").write_text("private", encoding="utf-8")
        with patch.object(implementation, "directory_link", side_effect=OSError("denied")):
            with self.assertRaises(OSError):
                link_one(self.home, "workbuddy", "dcc-cua", migrate=True)
        self.assertEqual(self.alias.joinpath("SKILL.md").read_text(), "private")

    def test_equal_version_labels_do_not_hide_different_bytes(self):
        self.alias.mkdir(parents=True)
        self.alias.joinpath("SKILL.md").write_text(
            self.canonical.joinpath("SKILL.md").read_text() + "\nlocal change",
            encoding="utf-8",
        )
        row = inspect(self.home, ["workbuddy"], ["dcc-cua"])["entries"][0]
        self.assertEqual(row["canonical"]["version"], row["installed"]["version"])
        self.assertTrue(row["drift"])
        self.assertFalse(row["shared"])

    def test_unknown_targets_cannot_escape_managed_directories(self):
        with self.assertRaises(ValueError):
            link_one(self.home, "../outside", "dcc-cua")
        with self.assertRaises(ValueError):
            link_one(self.home, "workbuddy", "../outside")

    def test_failed_publish_restores_the_private_copy(self):
        self.alias.mkdir(parents=True)
        self.alias.joinpath("SKILL.md").write_text("private", encoding="utf-8")
        rename = Path.rename

        def reject_staged(path, target):
            if path.name.endswith(".link"):
                raise OSError("publish failed")
            return rename(path, target)

        with patch.object(Path, "rename", reject_staged):
            with self.assertRaisesRegex(OSError, "publish failed"):
                link_one(self.home, "workbuddy", "dcc-cua", migrate=True)
        self.assertEqual(self.alias.joinpath("SKILL.md").read_text(), "private")


if __name__ == "__main__":
    unittest.main()
