from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DesktopSidebarBrowserGuidanceTests(unittest.TestCase):
    def test_dcc_cua_skill_and_browser_reference_route_desktop_sidebar_tabs(self) -> None:
        skill = (ROOT / "plugins/dcc-mcp/skills/dcc-cua/SKILL.md").read_text(encoding="utf-8")
        ref = (
            ROOT / "plugins/dcc-mcp/skills/dcc-cua/references/BROWSER_AND_DESKTOP.md"
        ).read_text(encoding="utf-8")

        for doc in (skill, ref):
            self.assertIn("DCC_MCP_RUNTIME_SURFACE=desktop_sidebar", doc)
            self.assertIn("DCC_MCP_SIDEBAR_BROWSER=1", doc)
            self.assertIn("sidebar_browser_get_tab_context", doc)
            self.assertIn("sidebar_browser_snapshot", doc)
            self.assertIn("sidebar_browser_request_handoff", doc)
            self.assertIn("explicit `dcc-cua` request", doc)

        self.assertIn("Non-substitution contract", skill)
        self.assertIn("ambient-ui-state", ref)

    def test_dcc_mcp_top_level_router_documents_dcc_buddy_desktop_sidebar_route(self) -> None:
        top_skill = (ROOT / "plugins/dcc-mcp/skills/dcc-mcp/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("DCC Buddy", top_skill)
        self.assertIn("DCC_MCP_RUNTIME_SURFACE=desktop_sidebar", top_skill)
        self.assertIn("DCC_MCP_SIDEBAR_BROWSER=1", top_skill)
        self.assertIn("sidebar_browser_open", top_skill)
        self.assertIn("sidebar_browser_get_tab_context", top_skill)
        self.assertIn("sidebar_browser_request_handoff", top_skill)
        self.assertIn("explicit `dcc-cua` request", top_skill)


if __name__ == "__main__":
    unittest.main()
