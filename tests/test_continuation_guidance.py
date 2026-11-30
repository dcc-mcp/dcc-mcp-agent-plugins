"""Continuation identity contract for the public DCC-MCP Skill."""

from __future__ import annotations

import unittest
from pathlib import Path

from scripts.product_discovery import load_product_catalog
from scripts.sync_product_discovery import OPENAI_INTERFACE, rendered_outputs


ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-mcp" / "SKILL.md"
GUIDE = SKILL.parent / "references" / "CONTINUATION.md"
UI = SKILL.parent / "references" / "UI_WORKFLOWS.md"
CLI = SKILL.parent / "references" / "CLI_CHEATSHEET.md"
ZERO = SKILL.parent / "references" / "ZERO_INSTANCES_CLI.md"


def normalized(path: Path) -> str:
    return " ".join(path.read_text(encoding="utf-8").lower().split())


class ContinuationGuidanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = load_product_catalog()

    def test_skill_resumes_exact_authorized_target(self) -> None:
        skill = normalized(SKILL)
        self.assertIn(
            "request to continue or resume existing work carries the previously authorized instance and application document/scene",
            skill,
        )
        self.assertIn("reattach to that exact target", skill)
        self.assertIn("verify the document/scene before further mutation", skill)

    def test_cli_and_mcp_identity_are_distinct_and_recoverable(self) -> None:
        guide = normalized(GUIDE)
        self.assertIn("run `dccmcp list`", guide)
        self.assertIn("read the exact instance-qualified inventory or resource", guide)
        self.assertIn("os process id", guide)
        self.assertIn("native window handle", guide)
        self.assertIn("dcc-mcp instance id", guide)
        self.assertIn("dcc-cua ui `session_id`", guide)
        self.assertIn("stats or agent session id", guide)
        self.assertIn("none of these values is interchangeable", guide)

    def test_zero_registry_is_not_process_existence(self) -> None:
        for path in (SKILL, UI, CLI, ZERO, GUIDE):
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                document = normalized(path)
                self.assertIn("zero", document)
                self.assertIn("closed", document)
        self.assertIn("eight running `maya.exe` processes with zero registry rows", normalized(SKILL))
        self.assertIn("diagnose the adapter", normalized(UI))
        self.assertIn(
            "if the user explicitly requests an independent new task, do not reattach the prior target",
            normalized(ZERO),
        )
        self.assertIn(
            "reattach that exact authorized process/document",
            normalized(ZERO),
        )
        self.assertIn(
            "for a continuation, diagnose the adapter and reattach the same authorized process/document",
            normalized(SKILL),
        )
        self.assertIn(
            "for a continuation, diagnose and reattach the authorized target before setup",
            normalized(SKILL),
        )
        self.assertIn(
            "for a continuation, diagnose and reattach the authorized target",
            normalized(CLI),
        )

    def test_no_fabricated_identifiers_and_new_tasks_remain_allowed(self) -> None:
        guide = normalized(GUIDE)
        self.assertIn("never synthesize", guide)
        self.assertIn("do not use a title, display name, process count, or stats session", guide)
        self.assertIn("explicitly requests an independent new task", guide)
        self.assertIn("new instance or document", guide)

    def test_generated_prompt_and_product_contract_expose_continuation(self) -> None:
        route = self.catalog["ui_routing"]["continuation_contract"]
        self.assertIn(
            "zero live registry rows prove only that no matching adapter row was found",
            route,
        )
        self.assertIn(
            "an explicit independent new task may use a new instance or document",
            route,
        )
        outputs = rendered_outputs(self.catalog)
        prompt = outputs[OPENAI_INTERFACE]
        self.assertIn("A continuation reattaches the same authorized process/document", prompt)
        self.assertIn("Stats and UI session IDs are not OS process identities", prompt)
        self.assertIn("Never synthesize identifiers", prompt)


if __name__ == "__main__":
    unittest.main()
