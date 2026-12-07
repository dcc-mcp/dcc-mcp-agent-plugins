"""Inspect or link Agent Skills to one user-level installation; never download code."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

AGENTS = {
    "codex": ".codex",
    "claude-code": ".claude",
    "codebuddy": ".codebuddy",
    "workbuddy": ".workbuddy",
    "gemini-cli": ".gemini",
    "cursor": ".cursor",
}
SKILLS = {"dcc-cua", "dcc-mcp", "dcc-mcp-creator", "dcc-mcp-skills-creator", "dcc-model-quality", "dcc-tree-workflow"}


def exists(path: Path) -> bool:
    return os.path.lexists(path)


def identity(path: Path) -> dict:
    document = path / "SKILL.md"
    if not document.is_file():
        return {"path": str(path), "state": "missing"}
    digest = hashlib.sha256()
    for file in sorted(path.rglob("*")):
        if file.is_file() and "__pycache__" not in file.parts and file.suffix not in {".pyc", ".pyo"}:
            data = file.read_bytes()
            digest.update(file.relative_to(path).as_posix().encode() + b"\0")
            digest.update(str(len(data)).encode() + b"\0" + data)
    version = re.search(r'^\s+version:\s*["\']?([^"\'\s]+)', document.read_text(encoding="utf-8"), re.MULTILINE)
    return {"path": str(path), "resolved_path": str(path.resolve()), "state": "present",
            "version": version.group(1) if version else None, "sha256": digest.hexdigest()}


def inspect(home: Path, agents: list[str], skills: list[str]) -> dict:
    root = home / ".agents" / "skills"
    entries = []
    for skill in skills:
        canonical = root / skill
        source = identity(canonical)
        for agent in agents:
            alias = home / AGENTS[agent] / "skills" / skill
            current = identity(alias)
            linked = exists(alias) and alias.resolve() == canonical.resolve()
            entries.append({"agent": agent, "skill": skill, "canonical": source,
                            "installed": current, "shared": linked,
                            "drift": current.get("sha256") != source.get("sha256")})
    return {"canonical_root": str(root), "entries": entries}


def directory_link(destination: Path, source: Path) -> None:
    try:
        destination.symlink_to(source, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        environment = dict(os.environ, DCC_SKILL_LINK=str(destination), DCC_SKILL_SOURCE=str(source))
        # Constant PowerShell code; paths are data, never interpolated shell text.
        subprocess.run([
            "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
            "$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path $env:DCC_SKILL_LINK -Target $env:DCC_SKILL_SOURCE | Out-Null",
        ], env=environment, check=True, capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW)


def link_one(home: Path, agent: str, skill: str, *, migrate: bool = False) -> dict:
    if agent not in AGENTS or skill not in SKILLS:
        raise ValueError("unknown agent or Skill")
    canonical = home / ".agents" / "skills" / skill
    alias = home / AGENTS[agent] / "skills" / skill
    for parent in (canonical.parent, alias.parent, home / ".agents" / "backups"):
        if not parent.resolve().is_relative_to(home.resolve()):
            raise ValueError("managed Skill directory escapes the selected home")
    if not (canonical / "SKILL.md").is_file() or canonical.is_symlink() or getattr(canonical, "is_junction", lambda: False)():
        raise ValueError(f"install a regular canonical Skill first: {canonical}")
    if exists(alias) and alias.resolve() == canonical.resolve():
        return {"agent": agent, "skill": skill, "state": "already_shared"}
    if exists(alias) and not migrate:
        raise ValueError(f"existing private copy preserved: {alias}; inspect it, then use --migrate to retain a backup and link")
    alias.parent.mkdir(parents=True, exist_ok=True)
    nonce = uuid.uuid4().hex
    staged = alias.with_name(f".{skill}-{nonce}.link")
    backup = home / ".agents" / "backups" / "dcc-mcp" / agent / f"{skill}-{nonce}"
    if not backup.parent.resolve().is_relative_to(home.resolve()):
        raise ValueError("backup directory escapes the selected home")
    moved = False
    try:
        directory_link(staged, canonical)
        if staged.resolve() != canonical.resolve():
            raise ValueError("staged link does not resolve to the canonical Skill")
        if exists(alias):
            backup.parent.mkdir(parents=True, exist_ok=True)
            alias.rename(backup)
            moved = True
        staged.rename(alias)
    except BaseException:
        if moved and not exists(alias):
            backup.rename(alias)
        raise
    finally:
        if staged.is_symlink():
            staged.unlink()
        elif getattr(staged, "is_junction", lambda: False)():
            staged.rmdir()
    return {"agent": agent, "skill": skill, "state": "linked", "backup": str(backup) if moved else None}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["status", "link"], nargs="?", default="status")
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--agent", choices=sorted(AGENTS), action="append")
    parser.add_argument("--skill", choices=sorted(SKILLS), action="append")
    parser.add_argument("--migrate", action="store_true", help="Preserve private copies in .agents/backups before replacing them with links")
    args = parser.parse_args()
    home = args.home.expanduser().absolute()
    agents = sorted(set(args.agent or [name for name, directory in AGENTS.items() if (home / directory).is_dir()]))
    skills = sorted(set(args.skill or [name for name in SKILLS if (home / ".agents/skills" / name / "SKILL.md").is_file()]))
    if not skills:
        parser.error("no canonical Skills found; install to ~/.agents/skills first")
    if args.command == "status":
        print(json.dumps(inspect(home, agents, skills), ensure_ascii=False, indent=2))
        return 0
    changes = [link_one(home, agent, skill, migrate=args.migrate) for agent in agents for skill in skills]
    print(json.dumps({"changes": changes, "restart_agents": True, "inspection": inspect(home, agents, skills)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
