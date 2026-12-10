import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DCC_CUA_SKILL = ROOT / "plugins/dcc-mcp/skills/dcc-cua/SKILL.md"
DCC_CUA_REF = ROOT / "plugins/dcc-mcp/skills/dcc-cua/references/BROWSER_AND_DESKTOP.md"
DCC_MCP_SKILL = ROOT / "plugins/dcc-mcp/skills/dcc-mcp/SKILL.md"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class DesktopSidebarBrowserGuidanceTests(unittest.TestCase):
    def test_dcc_cua_skill_and_browser_reference_route_desktop_sidebar_tabs(
        self,
    ) -> None:
        skill = read(DCC_CUA_SKILL)
        ref = read(DCC_CUA_REF)

        for doc in (skill, ref):
            self.assertIn("DCC_MCP_RUNTIME_SURFACE=desktop_sidebar", doc)
            self.assertIn("DCC_MCP_SIDEBAR_BROWSER=1", doc)
            self.assertIn("sidebar_browser_get_tab_context", doc)
            self.assertIn("sidebar_browser_snapshot", doc)
            self.assertIn("sidebar_browser_request_handoff", doc)
            self.assertIn("explicit `dcc-cua` request", doc)

        self.assertIn("Non-substitution contract", skill)
        self.assertIn("ambient-ui-state", ref)

    def test_dcc_mcp_top_level_router_documents_dcc_buddy_desktop_sidebar_route(
        self,
    ) -> None:
        top_skill = read(DCC_MCP_SKILL)
        self.assertIn("DCC Buddy", top_skill)
        self.assertIn("DCC_MCP_RUNTIME_SURFACE=desktop_sidebar", top_skill)
        self.assertIn("DCC_MCP_SIDEBAR_BROWSER=1", top_skill)
        self.assertIn("sidebar_browser_open", top_skill)
        self.assertIn("sidebar_browser_get_tab_context", top_skill)
        self.assertIn("sidebar_browser_request_handoff", top_skill)
        self.assertIn("explicit `dcc-cua` request", top_skill)

    def test_native_desktop_apps_are_not_routed_to_browser_dom(self) -> None:
        ref = read(DCC_CUA_REF)
        browser_sentence = next(
            line
            for line in ref.splitlines()
            if "browser_dom" in line and line.startswith("Browser work")
        )
        self.assertIn("external Chrome/Edge windows", browser_sentence)
        self.assertIn(
            "native DCC-CUA actions instead of `browser_dom`", browser_sentence
        )
        self.assertNotRegex(
            browser_sentence, r"non-DCC desktop applications.*browser_dom"
        )

    def test_dcc_cua_attestation_and_binding_are_scoped_to_that_route(self) -> None:
        skill = read(DCC_CUA_SKILL)
        attestation = skill.split("## Route attestation", 1)[1].split(
            "## Runtime preflight", 1
        )[0]
        self.assertIn("applies only to the DCC-CUA route", attestation)
        self.assertIn("does not require", attestation)

        execution = skill.split("## Execution order", 1)[1].split(
            "## Default execution", 1
        )[0]
        self.assertIn("These steps govern the DCC-CUA route", execution)
        self.assertIn("without native\nPID/HWND binding", execution)
        self.assertIn("on the DCC-CUA route", execution)
        self.assertIn("On the DCC-CUA route, open one scoped session", execution)

    def test_sidebar_binding_and_provider_are_defined_separately(self) -> None:
        skill = read(DCC_CUA_SKILL)
        sidebar = skill.split("## Browser and non-DCC route", 1)[1].split(
            "## Visual Companion", 1
        )[0]
        self.assertIn("its own binding contract", sidebar)
        self.assertIn("sidebar_browser_*` MCP server", sidebar)
        self.assertIn(
            "exact tab returned by `sidebar_browser_get_tab_context`", sidebar
        )
        self.assertIn("not a native PID/HWND", sidebar)
        self.assertIn(
            "provider attestation and native PID/HWND binding above do not apply",
            sidebar,
        )

        top_skill = read(DCC_MCP_SKILL)
        self.assertIn("sidebar_browser_*` provider", top_skill)
        self.assertIn(
            "apply only to the DCC-CUA route, not to this sidebar route", top_skill
        )

    def test_ambient_sidebar_context_is_an_independent_trigger(self) -> None:
        top_skill = read(DCC_MCP_SKILL)
        section = top_skill.split("## DCC Buddy Desktop sidebar browser route", 1)[
            1
        ].split("## Live application workflow", 1)[0]
        self.assertIn("DCC_MCP_RUNTIME_SURFACE=desktop_sidebar", section)
        self.assertIn("DCC_MCP_SIDEBAR_BROWSER=1", section)
        self.assertIn("or when the ambient", section)
        self.assertIn('<sidebar-browser-context source="ambient-ui-state">', section)
        self.assertEqual(section.count("or when the ambient"), 1)

    def test_sidebar_preference_requires_an_already_open_target(self) -> None:
        top_skill = read(DCC_MCP_SKILL)
        section = top_skill.split("## DCC Buddy Desktop sidebar browser route", 1)[
            1
        ].split("## Live application workflow", 1)[0]

        condition = section.split("- Keep typed DCC-MCP tools", 1)[0]
        self.assertIn("`sidebar_browser_*` MCP tools", condition)
        self.assertIn("already open in that\nsidebar browser", condition)
        self.assertIn("without an explicit `dcc-cua` request", condition)

        reuse = section.split("For that already-open page or session", 1)[1].split(
            "Opening a new tab", 1
        )[0]
        self.assertIn("prefer the built-in `sidebar_browser_*` tools", reuse)
        self.assertIn("fail-closed `expected_url`", reuse)

        new_tab = section.split("Opening a new tab with `sidebar_browser_open`", 1)[1]
        self.assertIn("outside this reuse preference", new_tab)
        self.assertIn("not already open stays on `dcc-cua`", new_tab)

        ref = read(DCC_CUA_REF)
        self.assertIn("already open in the built-in sidebar browser", ref)

    def test_account_permission_boundary_requires_handoff_everywhere(self) -> None:
        top_skill = read(DCC_MCP_SKILL)
        skill = read(DCC_CUA_SKILL)
        ref = read(DCC_CUA_REF)

        mcp_handoff = re.search(
            r"Never automate ([^—]+) — call\s*`sidebar_browser_request_handoff`",
            top_skill,
        )
        self.assertIsNotNone(mcp_handoff)
        self.assertIn("account-permission", mcp_handoff.group(1))
        self.assertIn("payments", mcp_handoff.group(1))

        self.assertIn(
            "payment, or account-permission boundaries instead of automating them",
            skill,
        )
        self.assertIn("account-permission boundaries", ref)


if __name__ == "__main__":
    unittest.main()
