import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts.build_npm_package import build


class SharedInstallerPackageTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js required for the npm entry point")
    def test_packaged_single_agent_install_uses_shared_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "package"
            build(package)
            manifest = json.loads((package / "package.json").read_text())
            entry = package / manifest["bin"]["dcc-mcp-skills"]
            for agent, subdir in (("codex", ".codex"), ("claude-code", ".claude"), ("workbuddy", ".workbuddy")):
                home = root / agent
                environment = dict(os.environ, DCC_SKILLS_PYTHON=sys.executable)
                environment.pop("CODEX_HOME", None)
                environment.pop("CLAUDE_CONFIG_DIR", None)
                result = subprocess.run(["node", str(entry), "install", "--home", str(home),
                                         "--agent", agent, "--skill", "dcc-cua"],
                                        env=environment, text=True, capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(json.loads(result.stdout)["inspection"]["entries"][0]["shared"])
                canonical = home / ".agents/skills/dcc-cua"
                self.assertEqual((home / subdir / "skills/dcc-cua").resolve(), canonical.resolve())
                self.assertEqual((canonical / "SKILL.md").read_bytes(), (package / "skills/dcc-cua/SKILL.md").read_bytes())
