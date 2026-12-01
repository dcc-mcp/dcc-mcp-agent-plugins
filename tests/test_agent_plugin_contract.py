from __future__ import annotations

import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CONTRACT = ROOT / "plugins" / "dcc-mcp" / "agent-plugin.json"
PLUGIN = ROOT / "plugins" / "dcc-mcp" / "plugin.json"
PRODUCTS = ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-mcp" / "references" / "PRODUCTS.json"


class AgentPluginContractTests(unittest.TestCase):
    def test_contract_declares_the_standalone_cli_boundary(self) -> None:
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        plugin = json.loads(PLUGIN.read_text(encoding="utf-8"))
        products = json.loads(PRODUCTS.read_text(encoding="utf-8"))

        self.assertEqual("1", contract["schema_version"])
        self.assertEqual("dcc-mcp", contract["id"])
        self.assertEqual(plugin["version"], contract["version"])
        self.assertEqual("dccmcp-cli", contract["runtime"]["kind"])
        self.assertEqual(
            products["sources"]["released_cli"]["version"],
            contract["runtime"]["minimum_cli"],
        )
        self.assertEqual(
            {"streamable-http", "rest"},
            set(contract["runtime"]["transports"]),
        )
        command = contract["commands"][0]
        self.assertEqual("dccmcp", command["name"])
        self.assertIn("dcc-mcp-cli", command["compatibility_aliases"])
        self.assertEqual({"dccmcp", "dcc-mcp-cli"}, set(contract["permissions"]["process"]))

    def test_cua_skill_uses_the_standalone_forwarding_contract(self) -> None:
        skill = (ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-cua" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("dccmcp cua -- manifest", skill)
        self.assertIn("dccmcp cua -- ping", skill)
        self.assertIn("dccmcp cua -- host-ensure", skill)
        self.assertNotIn("components status dcc-cua", skill)
        self.assertNotIn("components ensure dcc-cua", skill)

    def test_cua_skill_preserves_exact_continuation_identity(self) -> None:
        source = (ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-cua" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        metadata = source.split("---", 2)[1].lower()
        skill = " ".join(source.lower().split())
        for trigger in (
            "default general dcc-cua",
            "browser",
            "form",
            "independent background",
            "complex and dependent workflow",
            "existing live process",
            "continuing",
        ):
            with self.subTest(trigger=trigger):
                self.assertIn(trigger, " ".join(metadata.split()))
        self.assertIn(
            "previously authorized os process and application document or scene",
            skill,
        )
        self.assertIn("a zero session-registry count proves only", skill)
        self.assertIn("does not prove that the application or its window is absent", skill)
        self.assertIn("do not launch a replacement", skill)
        self.assertIn("explicitly requested independent new task", skill)
