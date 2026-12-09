"""Cross-channel coverage for the published DCC Skill suite."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class DistributionCoverageTests(unittest.TestCase):
    def test_documented_install_commands_have_explicit_scope(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        commands = [
            line.strip()
            for line in readme.splitlines()
            if "dcc-mcp-skills install" in line
        ]
        self.assertTrue(commands)
        for command in commands:
            with self.subTest(command=command):
                self.assertIn("--agent", command)
                self.assertIn("--skill", command)

    def test_default_skill_cli_installers_share_the_user_installation(self) -> None:
        manifest = json.loads((ROOT / ".github/distribution.json").read_text(encoding="utf-8"))
        for entry in manifest["agent_installers"]:
            if entry["kind"] == "skills-cli":
                with self.subTest(agent=entry["id"]):
                    self.assertIn("dcc-mcp-skills install", entry["command"])
                    self.assertNotIn("--copy", entry["command"])

    def test_registry_and_release_channels_share_every_canonical_skill(self) -> None:
        expected = {
            "dcc-cua",
            "dcc-mcp",
            "dcc-mcp-creator",
            "dcc-mcp-skills-creator",
            "dcc-model-quality",
            "dcc-tree-workflow",
            "stagecut",
        }
        clawhub = json.loads(
            (ROOT / ".github" / "clawhub-skills.json").read_text(encoding="utf-8")
        )
        smithery = json.loads(
            (ROOT / ".github" / "smithery-skills.json").read_text(encoding="utf-8")
        )
        self.assertEqual({entry["slug"] for entry in clawhub["skills"]}, expected)
        self.assertEqual({entry["slug"] for entry in smithery["skills"]}, expected)

        release = (ROOT / ".github" / "workflows" / "release.yml").read_text(
            encoding="utf-8"
        )
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        skillhub = (ROOT / ".github" / "workflows" / "skillhub.yml").read_text(
            encoding="utf-8"
        )
        for slug in expected:
            with self.subTest(slug=slug):
                self.assertIn(slug, release)
                self.assertIn(f"          - {slug}\n", skillhub)
        self.assertIn("--skill dcc-mcp dcc-model-quality", ci)
        self.assertIn("dcc-model-quality/scripts/check_obj.py", ci)

    def test_model_quality_is_installed_with_its_executable_audit(self) -> None:
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn(
            "python scripts/sync_model_quality_skill.py --check --require-main", ci
        )
        for relative in (
            "agents/openai.yaml",
            "references/host-tools.md",
            "scripts/check_obj.py",
        ):
            self.assertIn(
                f"dcc-model-quality/{relative}",
                ci,
            )


if __name__ == "__main__":
    unittest.main()
