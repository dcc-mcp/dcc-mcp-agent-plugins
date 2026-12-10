from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import os
import io
import json
from contextlib import redirect_stderr, redirect_stdout

from scripts.shared_skill_links import identity, implementation, inspect, link_one


class SharedSkillLinksTests(unittest.TestCase):
    def setUp(self):
        environment = patch.object(os, "environ", dict(os.environ))
        environment.start()
        self.addCleanup(environment.stop)
        for name in implementation.CONFIG_ENV.values():
            os.environ.pop(name, None)
        # CI runners may export XDG_CONFIG_HOME; clear it so every test resolves
        # config dirs inside the disposable HOME. The explicit/unset comparison
        # (test_shared_path_detection_with_xdg_unset_and_explicit) sets its own.
        os.environ.pop("XDG_CONFIG_HOME", None)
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

    def test_stagecut_is_installable_and_in_default_selection(self):
        # stagecut is a published Skill: the CLI must accept it explicitly and
        # an unscoped status must inventory it alongside the other Skills.
        self.assertIn("stagecut", implementation.SKILLS)
        source = self.home / "package/skills/stagecut"
        source.mkdir(parents=True)
        source.joinpath("SKILL.md").write_text(
            '---\nname: stagecut\nmetadata:\n  dcc-mcp:\n    version: "1.2.3"\n---\n',
            encoding="utf-8",
        )
        implementation.install_shared(self.home, source.parent, ["workbuddy"], ["stagecut"])
        self.assertTrue((self.home / ".agents/skills/stagecut/SKILL.md").is_file())
        self.assertEqual(self.alias.parent.joinpath("stagecut").resolve(),
                         (self.home / ".agents/skills/stagecut").resolve())
        report = implementation.inspect(self.home, ["workbuddy"], ["stagecut"])
        self.assertTrue(all(entry["shared"] for entry in report["entries"]))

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

    def _seed_client(self, subdir):
        alias = self.home / subdir / "skills/dcc-cua"
        alias.mkdir(parents=True)
        alias.joinpath("SKILL.md").write_text("private " + subdir, encoding="utf-8")
        return alias

    def test_default_status_is_read_only_and_inspects_every_client(self):
        workbuddy = self._seed_client(".workbuddy")
        codex = self._seed_client(".codex")
        before = {p: p.read_bytes() for p in (workbuddy / "SKILL.md", codex / "SKILL.md", self.canonical / "SKILL.md")}
        output = io.StringIO()
        with patch("sys.argv", ["shared_skill_links.py", "--home", str(self.home)]), redirect_stdout(output):
            self.assertEqual(implementation.main(), 0)
        report = json.loads(output.getvalue())
        self.assertEqual({entry["agent"] for entry in report["entries"]}, {"workbuddy", "codex"})
        self.assertEqual({(item["agent"], item["state"]) for item in report["affected"]},
                         {("workbuddy", "private"), ("codex", "private")})
        self.assertTrue(all(path.read_bytes() == data for path, data in before.items()))

    def test_install_without_explicit_agent_or_skill_is_rejected(self):
        source = self.home / "package/skills/dcc-cua"
        source.mkdir(parents=True)
        source.joinpath("SKILL.md").write_text(self.canonical.joinpath("SKILL.md").read_text(), encoding="utf-8")
        for argv in (["install", "--home", str(self.home), "--source", str(source.parent)],
                     ["install", "--home", str(self.home), "--source", str(source.parent), "--agent", "workbuddy"],
                     ["install", "--home", str(self.home), "--source", str(source.parent), "--skill", "dcc-cua"]):
            with self.subTest(argv=argv):
                with patch("sys.argv", ["shared_skill_links.py", *argv]), redirect_stdout(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        implementation.main()
                self.assertFalse((self.home / ".workbuddy/skills/dcc-cua").exists())

    def test_selected_install_leaves_other_client_and_private_copy_untouched(self):
        # Only codex has a private copy; workbuddy is selected and has no existing Skill.
        other = self._seed_client(".codex")
        source = self.home / "package/skills/dcc-cua"
        source.mkdir(parents=True)
        source.joinpath("SKILL.md").write_text(
            self.canonical.joinpath("SKILL.md").read_text().replace("1.2.3", "1.2.4"), encoding="utf-8")
        argv = ["shared_skill_links.py", "install", "--home", str(self.home), "--source", str(source.parent),
                "--agent", "workbuddy", "--skill", "dcc-cua"]
        output = io.StringIO()
        with patch("sys.argv", argv), redirect_stdout(output):
            self.assertEqual(implementation.main(), 0)
        result = json.loads(output.getvalue())
        self.assertTrue(result["changes"])
        # The private copy at the unselected codex client is reported but not touched.
        self.assertEqual(other.joinpath("SKILL.md").read_text(), "private .codex")
        self.assertEqual(other.joinpath("SKILL.md").read_text(), "private .codex")
        self.assertFalse((self.home / ".codex/skills/dcc-cua").is_symlink())
        self.assertEqual((self.home / ".workbuddy/skills/dcc-cua").resolve(), self.canonical.resolve())
        self.assertEqual(implementation.skill_version(self.canonical), "1.2.4")

    def test_selected_install_preserves_private_copy_without_migration(self):
        selected = self._seed_client(".workbuddy")
        source = self.home / "package/skills/dcc-cua"
        source.mkdir(parents=True)
        source.joinpath("SKILL.md").write_text(
            self.canonical.joinpath("SKILL.md").read_text().replace("1.2.3", "1.2.4"), encoding="utf-8")
        argv = ["shared_skill_links.py", "install", "--home", str(self.home), "--source", str(source.parent),
                "--agent", "workbuddy", "--skill", "dcc-cua"]
        with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "preserved"):
                implementation.main()
        self.assertEqual(selected.joinpath("SKILL.md").read_text(), "private .workbuddy")
        self.assertEqual(implementation.skill_version(self.canonical), "1.2.3")

    def test_preflight_lists_cline_via_its_canonical_install_path(self):
        # Cline reads ~/.agents/skills directly, so a canonical write affects it
        # even without a ~/.cline marker directory.
        source = self.home / "package/skills/dcc-cua"
        source.mkdir(parents=True)
        source.joinpath("SKILL.md").write_text(
            self.canonical.joinpath("SKILL.md").read_text().replace("1.2.3", "1.2.4"), encoding="utf-8")
        errors = io.StringIO()
        argv = ["shared_skill_links.py", "install", "--home", str(self.home), "--source", str(source.parent),
                "--agent", "workbuddy", "--skill", "dcc-cua"]
        with patch("sys.argv", argv), redirect_stdout(io.StringIO()), redirect_stderr(errors):
            self.assertEqual(implementation.main(), 0)
        preflight = json.loads(errors.getvalue())
        states = {(item["agent"], item["state"]) for item in preflight["affected"]}
        self.assertIn(("cline", "shared"), states)
        self.assertEqual(preflight["requested_agents"], ["workbuddy"])

    def test_preflight_ignores_unreadable_unselected_private_copy(self):
        # An unreadable private copy in an unselected client must not block a
        # scoped install: preflight inspects paths only, never file contents.
        other = self._seed_client(".codex")
        unreadable = other / "SKILL.md"
        unreadable.write_bytes(b"\xff\xfe\x00bad-utf8")
        source = self.home / "package/skills/dcc-cua"
        source.mkdir(parents=True)
        source.joinpath("SKILL.md").write_text(
            self.canonical.joinpath("SKILL.md").read_text().replace("1.2.3", "1.2.4"), encoding="utf-8")
        errors = io.StringIO()
        argv = ["shared_skill_links.py", "install", "--home", str(self.home), "--source", str(source.parent),
                "--agent", "workbuddy", "--skill", "dcc-cua"]
        with patch("sys.argv", argv), redirect_stdout(io.StringIO()), redirect_stderr(errors):
            self.assertEqual(implementation.main(), 0)
        preflight = json.loads(errors.getvalue())
        states = {(item["agent"], item["state"]) for item in preflight["affected"]}
        self.assertIn(("codex", "private"), states)
        self.assertEqual(unreadable.read_bytes(), b"\xff\xfe\x00bad-utf8")
        self.assertEqual((self.home / ".workbuddy/skills/dcc-cua").resolve(), self.canonical.resolve())

    def test_first_install_preflight_reports_written_canonical_path(self):
        # Before the first write the canonical directory may not exist, yet the
        # install creates it and Cline reads it directly. It must be reported.
        for child in self.canonical.iterdir():
            child.unlink()
        self.canonical.rmdir()
        source = self.home / "package/skills/dcc-cua"
        source.mkdir(parents=True)
        source.joinpath("SKILL.md").write_text(
            '---\nname: dcc-cua\nmetadata:\n  dcc-mcp:\n    version: "1.2.4"\n---\nnew', encoding="utf-8")
        errors = io.StringIO()
        argv = ["shared_skill_links.py", "install", "--home", str(self.home), "--source", str(source.parent),
                "--agent", "workbuddy", "--skill", "dcc-cua"]
        with patch("sys.argv", argv), redirect_stdout(io.StringIO()), redirect_stderr(errors):
            self.assertEqual(implementation.main(), 0)
        preflight = json.loads(errors.getvalue())
        affected = {(item["agent"], item["state"]) for item in preflight["affected"]}
        self.assertIn(("cline", "shared"), affected)
        self.assertIn(("workbuddy", "missing"), affected)
        self.assertTrue(all(item["will_write"] for item in preflight["affected"]))
        self.assertTrue(self.canonical.joinpath("SKILL.md").is_file())

    def _seed_shared_config_client(self):
        """Seed a private copy at the path Amp and Replit both resolve to.

        Their root depends on XDG_CONFIG_HOME: without it, ~/.config/agents;
        with an override, <XDG_CONFIG_HOME>/agents. Seeding via agent_root
        keeps the fixture correct whether or not a runner exports XDG.
        """
        alias = implementation.agent_root(self.home, "amp") / "skills/dcc-cua"
        alias.mkdir(parents=True)
        alias.joinpath("SKILL.md").write_text("private shared config", encoding="utf-8")
        return alias

    def test_preflight_reports_every_client_sharing_an_install_path(self):
        # Amp and Replit resolve to the same ~/.config/agents/skills directory
        # (or <XDG_CONFIG_HOME>/agents when overridden). Selecting only Amp for
        # a link must still report Replit as affected and about to be written,
        # because the shared directory is replaced.
        alias = self._seed_shared_config_client()
        self.assertEqual(implementation.agent_root(self.home, "amp"),
                         implementation.agent_root(self.home, "replit"))
        affected = implementation.preflight_affected(
            self.home, ["amp"], ["dcc-cua"], writes_canonical=False)
        by_agent = {item["agent"]: item for item in affected}
        self.assertEqual(by_agent["amp"]["state"], "private")
        self.assertEqual(by_agent["replit"]["state"], "private")
        self.assertEqual(by_agent["amp"]["path"], by_agent["replit"]["path"])
        self.assertTrue(by_agent["amp"]["will_write"])
        self.assertTrue(by_agent["replit"]["will_write"])
        self.assertEqual(alias.joinpath("SKILL.md").read_text(), "private shared config")

    def test_first_install_preflight_reports_all_clients_at_shared_path(self):
        # Before the first write the canonical root may not exist, yet the
        # install creates it. Amp and Replit both read the shared config agents
        # directory, so both must be listed as written even without a marker.
        for child in self.canonical.iterdir():
            child.unlink()
        self.canonical.rmdir()
        affected = implementation.preflight_affected(
            self.home, ["amp"], ["dcc-cua"], writes_canonical=True)
        by_agent = {item["agent"]: item for item in affected}
        self.assertEqual(by_agent["amp"]["state"], "missing")
        self.assertEqual(by_agent["replit"]["state"], "missing")
        self.assertTrue(by_agent["amp"]["will_write"])
        self.assertTrue(by_agent["replit"]["will_write"])
        self.assertEqual(by_agent["amp"]["path"], by_agent["replit"]["path"])

    def test_preflight_install_marks_shared_path_clients_as_written(self):
        # An install replaces the canonical root; clients that read a shared
        # private directory via an install from a release must all be reported.
        self._seed_shared_config_client()
        affected = implementation.preflight_affected(
            self.home, ["amp"], ["dcc-cua"], writes_canonical=True)
        by_agent = {item["agent"]: item for item in affected}
        self.assertTrue(by_agent["amp"]["will_write"])
        self.assertTrue(by_agent["replit"]["will_write"])

    def test_status_is_not_a_write_scope_preview(self):
        # The read-only `status` command inventories detected clients only; its
        # affected list omits path-sharing clients and canonical readers, so it
        # must not be presented as a cancellable preview of a write. Confirm
        # that behavior here so no future change mistakes it for a scope gate.
        self._seed_shared_config_client()
        out = io.StringIO()
        with patch("sys.argv", ["shared_skill_links.py", "status", "--home", str(self.home),
                                "--agent", "amp", "--skill", "dcc-cua"]), redirect_stdout(out):
            self.assertEqual(implementation.main(), 0)
        report = json.loads(out.getvalue())
        status_agents = {item["agent"] for item in report["affected"]}
        self.assertIn("amp", status_agents)
        self.assertNotIn("replit", status_agents)
        # The write-time manifest (log, not a consent gate) does include them.
        written = {item["agent"] for item in implementation.preflight_affected(
            self.home, ["amp"], ["dcc-cua"], writes_canonical=False)}
        self.assertIn("replit", written)

    def test_shared_path_detection_with_xdg_unset_and_explicit(self):
        # Control: the shared install path follows XDG_CONFIG_HOME when set and
        # falls back to ~/.config/agents otherwise. Production XDG support and
        # the Amp/Replit assertion must hold in both cases.
        cases = {}
        for label, with_xdg in (("unset", False), ("explicit", True)):
            with self.subTest(xdg=label):
                if with_xdg:
                    os.environ["XDG_CONFIG_HOME"] = str(self.home / "xdg-config")
                else:
                    os.environ.pop("XDG_CONFIG_HOME", None)
                alias = self._seed_shared_config_client()
                expected = (self.home / "xdg-config" / "agents" if with_xdg
                            else self.home / ".config" / "agents")
                self.assertEqual(implementation.agent_root(self.home, "amp"), expected)
                self.assertEqual(implementation.agent_root(self.home, "replit"), expected)
                affected = implementation.preflight_affected(
                    self.home, ["amp"], ["dcc-cua"], writes_canonical=False)
                by_agent = {item["agent"]: item for item in affected}
                self.assertEqual(by_agent["amp"]["state"], "private")
                self.assertEqual(by_agent["replit"]["state"], "private")
                self.assertEqual(Path(by_agent["amp"]["path"]), expected / "skills/dcc-cua")
                self.assertTrue(by_agent["amp"]["will_write"])
                self.assertTrue(by_agent["replit"]["will_write"])
                self.assertEqual(alias.joinpath("SKILL.md").read_text(), "private shared config")
                # Cleaning up lets the two control cases reuse the same fixture home.
                alias.joinpath("SKILL.md").unlink()
                alias.rmdir()
                cases[label] = expected
        self.assertNotEqual(cases["unset"], cases["explicit"])

    def test_partial_migration_of_shared_private_copy_is_rejected(self):
        # Migrating only Amp would replace the private copy Replit also reads.
        # The installer must reject before touching the directory and ask the
        # caller to include every client at that path.
        alias = self._seed_shared_config_client()
        before = alias.joinpath("SKILL.md").read_bytes()
        for command in ("link", "install"):
            with self.subTest(command=command):
                argv = ["shared_skill_links.py", command, "--home", str(self.home),
                        "--agent", "amp", "--skill", "dcc-cua", "--migrate"]
                if command == "install":
                    source = self.home / "package/skills/dcc-cua"
                    source.mkdir(parents=True, exist_ok=True)
                    source.joinpath("SKILL.md").write_text(
                        self.canonical.joinpath("SKILL.md").read_text().replace("1.2.3", "1.2.4"),
                        encoding="utf-8")
                    argv += ["--source", str(source.parent)]
                with patch("sys.argv", argv), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    with self.assertRaisesRegex(ValueError, "unselected clients"):
                        implementation.main()
                self.assertEqual(alias.joinpath("SKILL.md").read_bytes(), before)
                self.assertFalse(list((self.home / ".agents/backups/dcc-mcp/amp").rglob("SKILL.md")))

    def test_complete_migration_of_shared_private_copy_succeeds(self):
        # Selecting both clients at the shared path replaces the private copy
        # once and retains its backup, with both clients linked to canonical.
        alias = self._seed_shared_config_client()
        argv = ["shared_skill_links.py", "link", "--home", str(self.home),
                "--agent", "amp", "--agent", "replit", "--skill", "dcc-cua", "--migrate"]
        output = io.StringIO()
        with patch("sys.argv", argv), redirect_stdout(output), redirect_stderr(io.StringIO()):
            self.assertEqual(implementation.main(), 0)
        self.assertEqual(alias.resolve(), self.canonical.resolve())
        backups = list((self.home / ".agents/backups/dcc-mcp").rglob("SKILL.md"))
        self.assertEqual([p.read_text() for p in backups], ["private shared config"])

    def test_explicit_migration_only_replaces_selected_client(self):
        selected = self._seed_client(".workbuddy")
        other = self._seed_client(".codex")
        output = io.StringIO()
        errors = io.StringIO()
        argv = ["shared_skill_links.py", "link", "--home", str(self.home), "--agent", "workbuddy",
                "--skill", "dcc-cua", "--migrate"]
        with patch("sys.argv", argv), redirect_stdout(output), redirect_stderr(errors):
            self.assertEqual(implementation.main(), 0)
        preflight = json.loads(errors.getvalue())
        self.assertEqual({(item["agent"], item["state"]) for item in preflight["affected"]},
                         {("workbuddy", "private"), ("codex", "private"), ("cline", "shared")})
        self.assertEqual(preflight["requested_agents"], ["workbuddy"])
        self.assertTrue(json.loads(output.getvalue())["changes"])
        self.assertEqual(selected.resolve(), self.canonical.resolve())
        self.assertEqual(other.joinpath("SKILL.md").read_text(), "private .codex")
        backups = list((self.home / ".agents/backups/dcc-mcp/workbuddy").rglob("SKILL.md"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(), "private .workbuddy")


if __name__ == "__main__":
    unittest.main()
