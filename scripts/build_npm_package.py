"""Stage the canonical Skill suite as a publishable npm package.

The package vendors the same `skills/` directory as the other channels and a
small local installer that links agents to a single user-level copy.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

try:
    from distribution import ROOT, build_catalog, load_manifest
    from package_openclaw_skill import iter_skill_files
except ModuleNotFoundError:  # Imported as scripts.build_npm_package by unit tests.
    from .distribution import ROOT, build_catalog, load_manifest
    from .package_openclaw_skill import iter_skill_files


DEFAULT_OUTPUT = ROOT / "dist" / "npm"
SKILLS_DIR = ROOT / "plugins" / "dcc-mcp" / "skills"


def _package_json(catalog: dict, manifest: dict) -> dict:
    keywords = sorted({*catalog["keywords"], "agent-skills", "skills", "ai-agent", "dcc-mcp", "claude-code", "codex"})
    return {
        "name": manifest["npm"]["package"],
        "version": catalog["version"],
        "description": catalog["description"],
        "keywords": keywords,
        "license": catalog["license"],
        "author": f"{catalog['publisher']['name']} ({catalog['publisher']['url']})",
        "homepage": catalog["homepage"],
        "repository": {
            "type": "git",
            "url": f"git+{catalog['repository']}.git",
            "directory": "plugins/dcc-mcp",
        },
        "bugs": {"url": f"{catalog['repository']}/issues"},
        "publishConfig": {"access": manifest["npm"]["access"], "registry": manifest["npm"]["registry"]},
        "files": ["skills", "bin", "catalog.json", "agent-installers.json", "README.md", "LICENSE"],
        "bin": {"dcc-mcp-skills": "bin/dcc-mcp-skills.cjs"},
    }


def _readme(catalog: dict, manifest: dict) -> str:
    rows = "\n".join(
        f"| `{skill['slug']}` | {skill['description']} |" for skill in catalog["skills"]
    )
    agent_rows = "\n".join(
        f"| {agent['name']} | {agent['kind']} | {agent['target']} |"
        for agent in catalog["agent_installers"]
    )
    return f"""# {manifest["npm"]["package"]}

{catalog["description"]}

This package vendors the canonical DCC-MCP Agent Skills. It ships instructions
and a local shared-install helper. Skill files stay byte-identical to the
Skills published to every other channel; the package contains no DCC runtime.

## Install

```bash
{catalog["install"]["npm"]}
```

To install one canonical copy for your agents (requires Python 3.10+):

```bash
npx --yes --package {catalog["repository"]}/releases/download/v{catalog["version"]}/dcc-mcp-skills-{catalog["version"]}.tgz dcc-mcp-skills install --skill dcc-mcp --skill dcc-cua --agent codex --agent claude-code
```

The helper installs this package's exact version to `~/.agents/skills` and links
the selected agents. Existing private copies are preserved by default; the
command fails rather than replacing them. It works with one agent as well. Set
`DCC_SKILLS_PYTHON` if Python is not on PATH.

To replace existing private copies with links after authorizing migration, add
`--migrate`; each old copy is first backed up under `~/.agents/backups`:

```bash
npx --yes --package {catalog["repository"]}/releases/download/v{catalog["version"]}/dcc-mcp-skills-{catalog["version"]}.tgz dcc-mcp-skills install --skill dcc-mcp --skill dcc-cua --agent codex --agent claude-code --migrate
```

Skills land in `node_modules/{manifest["npm"]["package"]}/skills/<slug>/SKILL.md`.
Hosts that read Skills from `node_modules` can sync them with the Agent Skills
CLI:

```bash
npx --yes {manifest["skills_cli"]["package"]} experimental_sync
```

To install directly from the repository instead:

```bash
{catalog["install"]["skills_cli"]}
```

## Supported agent install paths

The same catalog also carries copy-ready install paths for the mainstream Agent
Skills hosts and native plugin marketplaces. The machine-readable list is
available in [`agent-installers.json`](./agent-installers.json).

| Platform | Path | Target |
| --- | --- | --- |
{agent_rows}

## Skills

| Skill | What it does |
| --- | --- |
{rows}

Machine-readable metadata: [`catalog.json`]({catalog["homepage"]}/catalog.json) ·
[`llms.txt`]({catalog["homepage"]}/llms.txt)

## License

{catalog["license"]}. Source: {catalog["repository"]}
"""


def copy_skill(source: Path, destination: Path) -> None:
    """Copy exactly the regular files accepted by the canonical Skill packager."""
    destination.mkdir(parents=True, exist_ok=True)
    for source_file in iter_skill_files(source):
        target = destination / source_file.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_file, target)


def build(output: Path, root: Path = ROOT) -> dict:
    catalog = build_catalog(root)
    manifest = load_manifest()

    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    for skill in catalog["skills"]:
        copy_skill(root / skill["source_path"], output / "skills" / skill["slug"])

    (output / "bin").mkdir()
    shutil.copyfile(root / "scripts/dcc-mcp-skills.cjs", output / "bin/dcc-mcp-skills.cjs")
    (output / "bin/dcc-mcp-skills.cjs").chmod(0o755)

    package = _package_json(catalog, manifest)
    (output / "package.json").write_text(json.dumps(package, indent=2) + "\n", encoding="utf-8")
    (output / "catalog.json").write_text(
        json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output / "agent-installers.json").write_text(
        json.dumps(catalog["agent_installers"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output / "README.md").write_text(_readme(catalog, manifest), encoding="utf-8")
    shutil.copyfile(root / "LICENSE", output / "LICENSE")
    return package


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage the npm package for the canonical Skill suite")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    try:
        package = build(args.output)
        print(f"Staged {package['name']}@{package['version']} at {args.output}")
        return 0
    except (KeyError, OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
