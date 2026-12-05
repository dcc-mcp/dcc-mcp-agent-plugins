#!/usr/bin/env python3
"""One-step dependency check and setup for the DCC-MCP Skills.

Checks the three runtime pieces a new user needs and, only with ``--yes``,
installs or repairs the missing ones through their official channels:

* ``dccmcp``   - required. Official CLI (standalone installer / WinGet / Homebrew).
* ``dcc-cua``  - required for UI control. Installed via ``dccmcp components ensure``.
* ``dcc-buddy``- optional visual companion. Desktop sessions only; a missing or
  failed buddy never blocks the other two, and headless/CI/SSH sessions skip it.

Also reports whether this installed Skill is older than the latest published
release (issue #81), so stale product lists are noticed on first run.

Without ``--yes`` nothing is downloaded, installed or launched (plan only).
Standard library only; Python 3.8+.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
import tarfile
from pathlib import Path
from typing import Any, Dict, List, Optional

SKILL_DIR = Path(__file__).resolve().parent.parent
BUDDY_REPO = "dcc-mcp/dcc-buddy"
SKILLS_REPO = "dcc-mcp/dcc-mcp-agent-plugins"
CLI_INSTALL = {
    "Windows": ["winget", "install", "--id", "DccMcp.DccMcpCli", "--exact", "--accept-source-agreements", "--accept-package-agreements"],
    "Darwin": ["brew", "install", "dcc-mcp/tap/dccmcp"],
}
CLI_INSTALL_SH = "https://raw.githubusercontent.com/dcc-mcp/dcc-mcp-cli/main/install.sh"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
TIMEOUT = 20


def _run(cmd: List[str], timeout: int = TIMEOUT) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)


def _bin_dir() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "dcc-mcp" / "bin"
    return Path.home() / ".local" / "bin"


def _which(name: str) -> Optional[str]:
    found = shutil.which(name)
    if found:
        return found
    exe = name + (".exe" if os.name == "nt" else "")
    candidate = _bin_dir() / exe
    return str(candidate) if candidate.is_file() else None


def is_interactive_desktop() -> bool:
    """True only for a local user desktop where a companion overlay makes sense."""
    if os.environ.get("DCC_BUDDY_DISABLE") == "1":
        return False
    for var in ("CI", "GITHUB_ACTIONS", "SSH_CONNECTION", "SSH_TTY", "KUBERNETES_SERVICE_HOST"):
        if os.environ.get(var):
            return False
    if os.name == "nt":
        return os.environ.get("SESSIONNAME", "Console") != "Services"
    if sys.platform == "darwin":
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def check_cli() -> Dict[str, Any]:
    path = _which("dccmcp")
    return {"name": "dccmcp", "required": True, "present": bool(path), "path_known": bool(path)}


def check_cua(cli: Optional[str]) -> Dict[str, Any]:
    row: Dict[str, Any] = {"name": "dcc-cua", "required": True, "present": bool(_which("dcc-cua"))}
    if cli:
        try:
            out = _run([cli, "--no-update-maintenance", "--output", "json", "components", "status", "dcc-cua"])
            data = json.loads(out.stdout or "{}")
            row["status"] = data.get("status")
            row["version"] = data.get("version")
            row["present"] = data.get("status") == "ready"
        except (OSError, ValueError, subprocess.SubprocessError):
            row["status"] = "unknown"
    return row


def check_buddy() -> Dict[str, Any]:
    path = _which("dcc-buddy") or _which("dcc-buddy-daemon")
    row: Dict[str, Any] = {
        "name": "dcc-buddy",
        "required": False,
        "present": bool(path),
        "desktop": is_interactive_desktop(),
        "running": False,
    }
    try:
        with urllib.request.urlopen("http://127.0.0.1:9770/health", timeout=0.5) as resp:
            row["running"] = bool(json.loads(resp.read().decode("utf-8")).get("ok"))
    except Exception:
        pass
    return row


def _latest_release(repo: str) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "dcc-mcp-skill-setup"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def check_skill_freshness(offline: bool) -> Dict[str, Any]:
    installed = None
    manifest = SKILL_DIR.parent.parent / "plugin.json"
    for candidate in (manifest, SKILL_DIR / "plugin.json"):
        if candidate.is_file():
            try:
                installed = json.loads(candidate.read_text(encoding="utf-8")).get("version")
                break
            except ValueError:
                pass
    row: Dict[str, Any] = {"name": "skills", "installed": installed, "latest": None, "stale": None}
    if offline:
        return row
    rel = _latest_raw_version()
    if rel:
        row["latest"] = rel
        if installed:
            row["stale"] = _ver(installed) < _ver(rel)
    return row


def _latest_raw_version() -> Optional[str]:
    """Published Skill version on the default branch (releases can lag the plugin version)."""
    url = f"https://raw.githubusercontent.com/{SKILLS_REPO}/main/plugins/dcc-mcp/plugin.json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "dcc-mcp-skill-setup"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8")).get("version")
    except Exception:
        return None


def _ver(value: str) -> tuple:
    parts = []
    for p in value.split("-")[0].split("."):
        parts.append(int(p) if p.isdigit() else 0)
    return tuple(parts + [0] * (3 - len(parts)))


def _buddy_asset_name(version: str) -> Optional[str]:
    machine = platform.machine().lower()
    if os.name == "nt" and machine in ("amd64", "x86_64"):
        return f"dcc-buddy-{version}-x86_64-pc-windows-msvc.zip"
    if sys.platform == "darwin":
        arch = "aarch64" if machine in ("arm64", "aarch64") else "x86_64"
        return f"dcc-buddy-{version}-{arch}-apple-darwin.tar.gz"
    if sys.platform.startswith("linux") and machine in ("x86_64", "amd64"):
        return f"dcc-buddy-{version}-x86_64-unknown-linux-gnu.tar.gz"
    return None


def install_buddy() -> Dict[str, Any]:
    """Download the official release archive, verify SHA-256, extract binaries to the bin dir."""
    rel = _latest_release(BUDDY_REPO)
    if not rel:
        return {"ok": False, "reason": "release_unreachable"}
    version = str(rel.get("tag_name", "")).lstrip("v")
    name = _buddy_asset_name(version)
    assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}
    if not name or name not in assets or name + ".sha256" not in assets:
        return {"ok": False, "reason": "no_asset_for_platform"}
    with urllib.request.urlopen(assets[name], timeout=120) as resp:
        blob = resp.read()
    with urllib.request.urlopen(assets[name + ".sha256"], timeout=TIMEOUT) as resp:
        expected = resp.read().decode("utf-8").split()[0].lower()
    if hashlib.sha256(blob).hexdigest() != expected:
        return {"ok": False, "reason": "checksum_mismatch"}
    dest = _bin_dir()
    dest.mkdir(parents=True, exist_ok=True)
    wanted = {"dcc-buddy", "dcc-buddy.exe", "dcc-buddy-daemon", "dcc-buddy-daemon.exe"}
    written = []
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            for info in zf.infolist():
                base = Path(info.filename).name
                if base in wanted:
                    (dest / base).write_bytes(zf.read(info))
                    written.append(base)
    else:
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
            for member in tf.getmembers():
                base = Path(member.name).name
                if base in wanted and member.isfile():
                    data = tf.extractfile(member)
                    if data:
                        target = dest / base
                        target.write_bytes(data.read())
                        target.chmod(0o755)
                        written.append(base)
    return {"ok": bool(written), "version": version, "files": written}


def install_cli() -> Dict[str, Any]:
    system = platform.system()
    cmd = CLI_INSTALL.get(system)
    try:
        if cmd and shutil.which(cmd[0]):
            out = _run(cmd, timeout=600)
            return {"ok": out.returncode == 0, "via": cmd[0]}
        if system in ("Linux", "Darwin") and shutil.which("sh"):
            with tempfile.TemporaryDirectory() as tmp:
                script = Path(tmp) / "install.sh"
                with urllib.request.urlopen(CLI_INSTALL_SH, timeout=60) as resp:
                    script.write_bytes(resp.read())
                out = _run(["sh", str(script)], timeout=600)
                return {"ok": out.returncode == 0, "via": "install.sh"}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "reason": type(exc).__name__}
    return {"ok": False, "reason": "no_installer_for_platform"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="install/repair missing pieces (user consent)")
    ap.add_argument("--no-buddy", action="store_true", help="never install the optional visual companion")
    ap.add_argument("--start-buddy", action="store_true", help="start the companion daemon after setup (desktop only)")
    ap.add_argument("--offline", action="store_true", help="skip network freshness checks")
    ap.add_argument("--pretty", action="store_true")
    args = ap.parse_args()

    cli = check_cli()
    cli_path = _which("dccmcp")
    cua = check_cua(cli_path)
    buddy = check_buddy()
    skills = check_skill_freshness(args.offline)
    actions: List[Dict[str, Any]] = []

    if args.yes:
        if not cli["present"]:
            actions.append({"step": "install dccmcp", **install_cli()})
            cli_path = _which("dccmcp")
            cli = check_cli()
        if cli_path and not cua["present"]:
            out = _run([cli_path, "--no-update-maintenance", "components", "ensure", "dcc-cua", "--yes"], timeout=600)
            actions.append({"step": "dccmcp components ensure dcc-cua", "ok": out.returncode == 0})
            cua = check_cua(cli_path)
        if not args.no_buddy and buddy["desktop"] and not buddy["present"]:
            try:
                actions.append({"step": "install dcc-buddy (optional)", **install_buddy()})
            except Exception as exc:  # optional piece: never fail the whole setup
                actions.append({"step": "install dcc-buddy (optional)", "ok": False, "reason": type(exc).__name__})
            buddy = check_buddy()
        if args.start_buddy and buddy["present"] and buddy["desktop"] and not buddy["running"]:
            exe = _which("dcc-buddy")
            if exe:
                out = _run([exe, "ensure", "--json"], timeout=30)
                if out.returncode != 0:  # released v0.2.2 has no `ensure`; start the daemon directly
                    daemon = _which("dcc-buddy-daemon") or exe
                    subprocess.Popen(
                        [daemon, "daemon"] if daemon == exe else [daemon],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        creationflags=NO_WINDOW, close_fds=True,
                    )
                actions.append({"step": "start dcc-buddy", "ok": True})

    required_ok = cli["present"] and cua["present"]
    next_steps: List[str] = []
    if not cli["present"]:
        next_steps.append("Install the DCC-MCP CLI: rerun with --yes (needs user approval).")
    elif not cua["present"]:
        next_steps.append("Install UI control: dccmcp components ensure dcc-cua --yes")
    if not buddy["present"] and buddy["desktop"] and not args.no_buddy:
        next_steps.append("Optional: rerun with --yes to add the dcc-buddy visual companion.")
    if skills.get("stale"):
        next_steps.append(f"Skills {skills['installed']} is older than {skills['latest']}; update the installed Skill.")

    report = {
        "schema": "dcc-mcp.skill-setup.v1",
        "ready": required_ok,
        "components": [cli, cua, buddy],
        "skills": skills,
        "actions": actions,
        "next_steps": next_steps,
        "note": "dcc-buddy is optional; DCC-MCP and DCC-CUA work fully without it.",
    }
    print(json.dumps(report, indent=2 if args.pretty else None, ensure_ascii=False))
    return 0 if required_ok else 2


if __name__ == "__main__":
    sys.exit(main())
