"""Contract checks for released CLI guidance and the optional approval workflow."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_ROOT = ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-mcp"
CHEATSHEET = SKILL_ROOT / "references" / "CLI_CHEATSHEET.md"
SKILL = SKILL_ROOT / "SKILL.md"
WORKFLOW = SKILL_ROOT / "references" / "MULTI_STEP_APPROVAL_WORKFLOW.md"


class ReleasedCliGuidanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cheatsheet = CHEATSHEET.read_text(encoding="utf-8")

    def test_direct_discovery_separates_method_not_found_from_zero_tools(self) -> None:
        self.assertIn("### Direct discovery on released CLI 0.23.4", self.cheatsheet)
        self.assertIn("discovery_mcp_url", self.cheatsheet)
        self.assertIn("-32601", self.cheatsheet)
        self.assertIn("an empty or zero-tool result", self.cheatsheet)
        self.assertIn("CLI #34", self.cheatsheet)
        self.assertIn("unreleased", self.cheatsheet)

    def test_gateway_workaround_and_stats_are_scoped(self) -> None:
        self.assertIn("temporary workaround", self.cheatsheet)
        self.assertIn("--require-gateway --agent-session-id <task-id>", self.cheatsheet)
        self.assertIn("stats_coverage", self.cheatsheet)
        self.assertIn("excluded from Gateway stats", self.cheatsheet)

    def test_ordered_batch_contract_matches_the_released_flag(self) -> None:
        self.assertIn("dccmcp call --batch --steps '<json-array>'", self.cheatsheet)
        self.assertIn("--json-file", self.cheatsheet)
        self.assertIn("Gateway REST route", self.cheatsheet)
        self.assertIn("postcondition readback", self.cheatsheet)

    def test_common_errors_cover_method_not_found(self) -> None:
        self.assertIn("| `-32601 Method not found` on `search`/`describe` |", self.cheatsheet)


class ApprovalWorkflowGuidanceTests(unittest.TestCase):
    def test_workflow_reference_is_linked_from_the_skill(self) -> None:
        skill = SKILL.read_text(encoding="utf-8")
        self.assertIn(
            "[Multi-step approval workflow (preview)](references/MULTI_STEP_APPROVAL_WORKFLOW.md)",
            skill,
        )

    def test_workflow_keeps_authority_boundaries(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        normalized = " ".join(text.split())
        self.assertIn("preview", text.lower())
        self.assertIn("provider=dcc-cua runtime=<version> pid=<exact-pid> hwnd=<exact-hwnd>", text)
        self.assertIn("DCC Buddy is observability only", text)
        self.assertIn("Desktop or CueMesh owns task and approval identity", text)
        self.assertIn("DCC-CUA #520", text)
        self.assertIn("not packaged PC8 acceptance evidence", normalized)

    def test_workflow_requires_one_approval_and_original_session_readback(self) -> None:
        normalized = " ".join(WORKFLOW.read_text(encoding="utf-8").split())
        for phrase in (
            "same authorized instance and document",
            "same instance/document is registered and ready",
            "One approval yields one dependent mutation",
            "immutable FileRef evidence separate",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, normalized)

    def test_workflow_never_synthesizes_identifiers_or_launches_a_replacement(self) -> None:
        normalized = " ".join(WORKFLOW.read_text(encoding="utf-8").split())
        self.assertIn("Never synthesize or substitute one for another", normalized)
        self.assertIn("do not launch a replacement DCC", normalized)
        self.assertIn("do not install or start the daemon", normalized)

    def test_workflow_guards_against_replay_after_a_lost_result(self) -> None:
        normalized = " ".join(WORKFLOW.read_text(encoding="utf-8").split())
        for phrase in (
            "Treat an interrupted or lost response as result unknown, never as failure",
            "the DCC may already have applied the change, and the original request may still be running",
            "A client-side timeout or disconnect does not prove cancellation",
            "cancelling work in Maya requires the running task to acknowledge the cancel",
            "The original request has terminated and cannot write again",
            "Confirm through the host/task API that the in-flight task actually stopped",
            "Do not retry while the original request could still complete",
            "The target state is read back in the original session",
            "Apply the step again only after both the terminated-request check and the",
            "stop and pause for the authoritative Desktop/CueMesh owner",
            "never replay on a fresh session or task ID",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, normalized)


class ReleaseBoundaryTests(unittest.TestCase):
    def test_released_and_candidate_versions_are_not_presented_as_released(self) -> None:
        normalized = " ".join(WORKFLOW.read_text(encoding="utf-8").split())
        self.assertIn("Released `dcc-buddy` 0.2.2", normalized)
        self.assertIn("not a tested end-to-end desktop approval run", normalized)


class FreeFirstRoutingGuidanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = SKILL.read_text(encoding="utf-8")

    def test_skill_defines_free_first_defaults_and_explicit_override(self) -> None:
        for phrase in (
            "### Free and open-source first default routing",
            "**Explicit-host override (hard rule)**",
            "**Truthful availability gate**",
            "**Graceful disclosure**",
            "always route directly to that host",
            "confirm with the user before switching when ambiguous",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.skill)

    def test_skill_marks_non_live_open_source_hosts_truthfully(self) -> None:
        for phrase in (
            "`photocraft` (experimental)",
            "`filmcraft` (experimental)",
            "`effectcraft` (design notes)",
            "`deckcraft`",
            "`material-maker` (released; no catalog auto-install)",
            "`lightcraft` (outside pinned catalog; verify live)",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.skill)
        for commercial in (
            "`photoshop`",
            "`aftereffects`",
            "`maya`",
            "`3dsmax`",
            "`nuke`",
            "`substance3d_painter`",
            "`substance3d_designer`",
            "`premiere`",
            "`illustrator`",
        ):
            with self.subTest(commercial=commercial):
                self.assertIn(commercial, self.skill)


if __name__ == "__main__":
    unittest.main()
