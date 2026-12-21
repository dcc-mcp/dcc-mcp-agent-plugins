"""Contract tests for the public dcc-mcp Skill routing entry point."""

import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins/dcc-mcp/skills/dcc-mcp/SKILL.md"


class WindowsSandboxRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        guide = SKILL.read_text(encoding="utf-8")
        routing = guide.split("## Explicit Windows Sandbox Blender smoke", 1)[1]
        cls.sandbox, cls.live = routing.split(
            "<!-- BEGIN GENERATED PRODUCT DISCOVERY ROUTING -->", 1
        )

    def test_sandbox_is_separate_from_normal_blender_route(self):
        self.assertIn("before any live-host discovery", self.sandbox)
        self.assertIn("在 Windows 沙盒跑 Blender 冒烟检查", self.sandbox)
        self.assertIn("continue through the normal routing below.", self.sandbox)
        self.assertIn("do not fall back to live Blender", self.sandbox)
        self.assertIn("## Released Product and Application UI Routing", self.live)

    def test_preview_and_unbound_runtime_are_rejected_before_doctor(self):
        admit, run = self.sandbox.split("2. On that same admitted service", 1)
        doctor, start = run.split("3. Only if", 1)
        for clause in (
            "already-mounted",
            "trusted host registration",
            "verified **public release**",
            "SHA256-verified distribution",
            "GitHub attestation",
            "public `refs/tags/v…`",
            "source commit",
            "PR artifact, branch build, candidate-only tag",
            "report `unavailable` without calling",
            "auto-download or install",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, admit)
        self.assertIn("sandbox_doctor({})", doctor)
        self.assertIn("preset_enabled", doctor)
        self.assertIn("discovery-only requests", doctor)
        self.assertNotIn("sandbox_start", doctor)
        self.assertIn('sandbox_start({"preset":"blender-smoke"})', start)
        self.assertIn("process-owned", start)
        self.assertIn("Start acceptance is not success", start)
