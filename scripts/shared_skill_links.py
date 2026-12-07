"""Repository entry point for the shared-install helper shipped in the Skill."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
import sys

SOURCE = Path(__file__).resolve().parents[1] / "plugins/dcc-mcp/skills/dcc-cua/scripts/shared_skill_links.py"
SPEC = spec_from_file_location("dcc_shared_skill_links", SOURCE)
implementation = module_from_spec(SPEC)
sys.modules[SPEC.name] = implementation
SPEC.loader.exec_module(implementation)
identity = implementation.identity
inspect = implementation.inspect
link_one = implementation.link_one


if __name__ == "__main__":
    try:
        raise SystemExit(implementation.main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
