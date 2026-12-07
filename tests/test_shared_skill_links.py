from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import os
import io
import json
from contextlib import redirect_stdout

from scripts.shared_skill_links import identity, implementation, inspect, link_one


class SharedSkillLinksTests(unittest.TestCase):
    def setUp(self):
        environment = patch.object(os, "environ", dict(os.environ))
        environment.start()
        self.addCleanup(environment.stop)
        for name in implementation.CONFIG_ENV.values():
            os.environ.pop(name, None)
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

    def test_single_agent_install_populates_canonical_and_links_it(self):
        source = self.home / "package/skills/dcc-cua"
        source.mkdir(parents=True)
        source.joinpath("SKILL.md").write_text(self.canonical.joinpath("SKILL.md").read_text().replace("1.2.3", "1.2.4"))
        implementation.install_shared(self.home, source.parent, ["workbuddy"], ["dcc-cua"])
        self.assertEqual(implementation.skill_version(self.canonical), "1.2.4")
        self.assertEqual(self.alias.resolve(), self.canonical.resolve())
        self.assertEqual(len(list((self.home / ".agents/backups/dcc-mcp/canonical").iterdir())), 1)

    def test_claude_override_is_used_for_detection_and_linking(self):
        custom = self.home / "custom-claude"
        custom.mkdir()
        os.environ["CLAUDE_CONFIG_DIR"] = str(custom)
        implementation.link_one(self.home, "claude-code", "dcc-cua")
        row = implementation.inspect(self.home, ["claude-code"], ["dcc-cua"])["entries"][0]
        self.assertTrue(row["shared"])
        self.assertEqual(Path(row["installed"]["path"]), custom / "skills/dcc-cua")
        self.assertFalse((self.home / ".claude").exists())

    def test_private_relative_link_is_preserved_without_a_dangling_backup(self):
        source = self.home / "private/dcc-cua"
        source.mkdir(parents=True)
        source.joinpath("SKILL.md").write_text("private")
        self.alias.parent.mkdir(parents=True)
        try:
            self.alias.symlink_to(os.path.relpath(source, self.alias.parent), target_is_directory=True)
        except OSError:
            self.skipTest("relative directory symlinks unavailable")
        with self.assertRaisesRegex(ValueError, "relative link preserved"):
            implementation.link_one(self.home, "workbuddy", "dcc-cua", migrate=True)
        self.assertEqual(self.alias.resolve(), source.resolve())

    def test_status_discovers_private_only_skills(self):
        private = self.home / ".workbuddy/skills/dcc-mcp"
        private.mkdir(parents=True)
        private.joinpath("SKILL.md").write_text("private")
        output = io.StringIO()
        with patch("sys.argv", ["shared_skill_links.py", "status", "--home", str(self.home), "--agent", "workbuddy"]), redirect_stdout(output):
            self.assertEqual(implementation.main(), 0)
        report = json.loads(output.getvalue())
        self.assertIn("dcc-mcp", [row["skill"] for row in report["entries"]])


if __name__ == "__main__":
    unittest.main()
