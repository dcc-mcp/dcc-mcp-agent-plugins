"""Validate an installable skill directory using dcc_mcp_core.validate_skill."""

from __future__ import annotations

from pathlib import Path
import re
import sys

_SHELL_FENCES = {"bash", "sh", "zsh", "shell", "powershell", "pwsh"}
_UNSAFE_PIPE_PATTERNS = (
    re.compile(r"(?i)\b(?:curl|wget)\b[^|\n]*\|\s*(?:env\s+)?(?:sh|bash|zsh)\b"),
    re.compile(
        r"(?i)\b(?:irm|iwr|invoke-webrequest|invoke-restmethod)\b[^|\n]*\|\s*(?:iex|invoke-expression)\b"
    ),
)
_UPDATE_GUIDANCE_MARKERS = (
    "dcc-mcp-update-policy",
    "update --check",
    "update check",
    "update --apply",
    "update apply",
    "update policy",
)


def _frontmatter_text(skill_md: Path) -> str:
    if not skill_md.is_file():
        return ""
    text = skill_md.read_text(encoding="utf-8")
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return "\n".join(lines[1:index])
    return ""


def _declares_required_bins(frontmatter: str) -> bool:
    lines = frontmatter.splitlines()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("bins:"):
            continue
        value = stripped.split(":", 1)[1].strip()
        if value and value != "[]":
            return True
        indent = len(line) - len(line.lstrip())
        for follow in lines[index + 1 :]:
            follow_stripped = follow.strip()
            if not follow_stripped or follow_stripped.startswith("#"):
                continue
            follow_indent = len(follow) - len(follow.lstrip())
            if follow_indent <= indent and not follow_stripped.startswith("-"):
                break
            if follow_stripped.startswith("-"):
                return True
    return False


def _iter_executable_shell_lines(skill_path: Path):
    md_files = [skill_path / "SKILL.md"]
    refs = skill_path / "references"
    if refs.is_dir():
        md_files.extend(sorted(refs.rglob("*.md")))
    for md in md_files:
        if not md.is_file():
            continue
        rel = md.relative_to(skill_path).as_posix()
        in_shell = False
        for line in md.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                lang = stripped[3:].strip().lower().split()[0] if stripped[3:].strip() else ""
                in_shell = (not in_shell) and (lang in _SHELL_FENCES)
                continue
            if in_shell and stripped and not stripped.startswith("#"):
                yield rel, line

    scripts = skill_path / "scripts"
    if scripts.is_dir():
        for script in sorted(scripts.rglob("*")):
            if script.is_file() and script.suffix.lower() in {".sh", ".bash", ".zsh", ".ps1", ".cmd", ".bat"}:
                rel = script.relative_to(skill_path).as_posix()
                for line in script.read_text(encoding="utf-8", errors="replace").splitlines():
                    stripped = line.strip()
                    if stripped and not stripped.startswith(("#", "::", "REM ")):
                        yield rel, line


def _update_policy_issues(skill_dir: str) -> list[dict]:
    """Check CLI-backed Skills for update-policy hygiene and unsafe installers."""
    skill_path = Path(skill_dir)
    issues: list[dict] = []

    for rel, line in _iter_executable_shell_lines(skill_path):
        if any(pattern.search(line) for pattern in _UNSAFE_PIPE_PATTERNS):
            issues.append(
                {
                    "severity": "error",
                    "category": "unsafe-update-shell",
                    "message": (
                        f"{rel} contains a piped remote download-and-execute command; "
                        "use the CLI's SHA-256 verified update command instead (dcc-mcp-update-policy/v1)."
                    ),
                }
            )
            break

    frontmatter = _frontmatter_text(skill_path / "SKILL.md")
    if _declares_required_bins(frontmatter):
        if not re.search(r"(?m)^\s*homepage:\s*https://", frontmatter):
            issues.append(
                {
                    "severity": "warning",
                    "category": "cli-update-policy",
                    "message": (
                        "CLI-backed Skill declares requires.bins without metadata.openclaw.homepage; "
                        "paired Skill refresh cannot verify ownership."
                    ),
                }
            )
        corpus_parts = [
            (skill_path / "SKILL.md").read_text(encoding="utf-8", errors="replace")
            if (skill_path / "SKILL.md").is_file()
            else ""
        ]
        refs = skill_path / "references"
        if refs.is_dir():
            for md in sorted(refs.rglob("*.md")):
                corpus_parts.append(md.read_text(encoding="utf-8", errors="replace"))
        corpus = "\n".join(corpus_parts).lower()
        if not any(marker in corpus for marker in _UPDATE_GUIDANCE_MARKERS):
            issues.append(
                {
                    "severity": "warning",
                    "category": "cli-update-policy",
                    "message": (
                        "CLI-backed Skill declares requires.bins without dcc-mcp-update-policy/v1 "
                        "update guidance (async update check, ask/auto/off policy, paired Skill refresh)."
                    ),
                }
            )

    return issues


def validate_skill_dir(skill_dir: str) -> dict:
    """Validate a skill directory and return a structured report.

    Args:
        skill_dir: Path to the installable skill directory containing SKILL.md.

    Returns:
        Dict with 'skill_dir', 'is_clean', 'has_errors', and 'issues' list.

    """
    from dcc_mcp_core import validate_skill

    report = validate_skill(skill_dir)
    issues = [{"severity": i.severity, "category": i.category, "message": i.message} for i in report.issues]
    issues.extend(_update_policy_issues(skill_dir))
    has_errors = any(issue["severity"] == "error" for issue in issues)
    has_warnings = any(issue["severity"] == "warning" for issue in issues)
    return {
        "skill_dir": report.skill_dir,
        "is_clean": not has_errors and not has_warnings,
        "has_errors": has_errors,
        "has_warnings": has_warnings,
        "issues": issues,
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python validate_skill_dir.py <skill_dir>")
        sys.exit(1)
    result = validate_skill_dir(sys.argv[1])
    print(f"Skill: {result['skill_dir']}")
    print(f"Clean: {result['is_clean']}")
    print(f"Errors: {result['has_errors']}")
    print(f"Warnings: {result['has_warnings']}")
    for issue in result["issues"]:
        print(f"  [{issue['severity']}] {issue['category']}: {issue['message']}")
