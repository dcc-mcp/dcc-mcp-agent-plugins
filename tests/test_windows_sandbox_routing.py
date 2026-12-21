"""Contract test for the public dcc-mcp Skill routing entry point."""

import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins/dcc-mcp/skills/dcc-mcp/SKILL.md"


class WindowsSandboxRoutingTests(unittest.TestCase):
    def test_explicit_sandbox_is_unavailable_before_live_routes(self):
        guide = SKILL.read_text(encoding="utf-8")
        routing = guide.split("## Explicit Windows Sandbox Blender smoke", 1)[1]
        sandbox, live = routing.split(
            "<!-- BEGIN GENERATED PRODUCT DISCOVERY ROUTING -->", 1
        )
        for clause in (
            "before any live-host discovery",
            "fixed `blender-smoke`",
            "official sandbox route is unavailable",
            "do not fall back to a live Blender instance",
            "arbitrary tools, scripts, commands, or user-provided",
            "must not fall through to live-host routing",
            "without an\nexplicit Windows Sandbox requirement continue",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, sandbox)
        self.assertIn("## Released Product and Application UI Routing", live)
