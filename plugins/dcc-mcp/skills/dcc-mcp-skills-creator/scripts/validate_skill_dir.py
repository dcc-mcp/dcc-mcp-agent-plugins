"""Validate an installable skill directory using dcc_mcp_core.validate_skill."""

from __future__ import annotations

from pathlib import Path
import re
import sys

_UNSAFE_PIPE_PATTERNS = (
    re.compile(r"(?is)\b(?:curl|wget)\b[^|\n]*\|\s*(?:env\s+)?(?:sh|bash|zsh)\b"),
    re.compile(
        r"(?is)\b(?:irm|iwr|invoke-webrequest|invoke-restmethod)\b[^|\n]*\|\s*(?:iex|invoke-expression)\b"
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
    text = skill_md.read_text(encoding="utf-8", errors="replace")
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return "\n".join(lines[1:index])
    return ""


def _parse_frontmatter(frontmatter: str) -> dict:
    if not frontmatter.strip():
        return {}
    try:
        from dcc_mcp_core.skills_helper import yaml_loads

        parsed = yaml_loads(frontmatter)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _openclaw_metadata(parsed_frontmatter: dict) -> dict:
    metadata = parsed_frontmatter.get("metadata")
    if not isinstance(metadata, dict):
        return {}
    openclaw = metadata.get("openclaw")
    return openclaw if isinstance(openclaw, dict) else {}


def _declares_required_bins(parsed_frontmatter: dict) -> bool:
    openclaw = _openclaw_metadata(parsed_frontmatter)
    requires = openclaw.get("requires") if isinstance(openclaw.get("requires"), dict) else parsed_frontmatter.get("requires")
    if not isinstance(requires, dict):
        return False
    bins = requires.get("bins")
    return isinstance(bins, list) and any(isinstance(item, str) and item.strip() for item in bins)


def _has_openclaw_homepage(parsed_frontmatter: dict) -> bool:
    homepage = _openclaw_metadata(parsed_frontmatter).get("homepage")
    return isinstance(homepage, str) and homepage.strip().startswith("https://")


def _logical_shell_lines(lines: list[str], comment_prefixes: tuple[str, ...]) -> list[str]:
    """Join lines continued via trailing `|` or `\\` into logical commands."""
    logical: list[str] = []
    buffer: list[str] = []
    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith(comment_prefixes):
            if buffer and not buffer[-1].endswith("|"):
                logical.append(" ".join(buffer))
                buffer = []
            continue
        if stripped.endswith("\\") and not stripped.endswith("\\\\"):
            buffer.append(stripped[:-1].rstrip())
            continue
        buffer.append(stripped)
        if stripped.endswith("|"):
            continue
        logical.append(" ".join(buffer))
        buffer = []
    if buffer:
        logical.append(" ".join(buffer))
    return logical


def _iter_executable_shell_lines(skill_path: Path):
    md_files = [skill_path / "SKILL.md"]
    refs = skill_path / "references"
    if refs.is_dir():
        md_files.extend(sorted(refs.rglob("*.md")))
    for md in md_files:
        if not md.is_file():
            continue
        rel = md.relative_to(skill_path).as_posix()
        in_fence = False
        fence_marker = ""
        fence_lines: list[str] = []
        for line in md.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not in_fence and (stripped.startswith("```") or stripped.startswith("~~~")):
                fence_marker = stripped[:3]
                in_fence = True
                fence_lines = []
                continue
            if in_fence and stripped.startswith(fence_marker) and stripped.strip(fence_marker[0]).strip() == "":
                in_fence = False
                for command in _logical_shell_lines(fence_lines, ("#",)):
                    yield rel, command
                fence_lines = []
                continue
            if in_fence:
                fence_lines.append(line)
        if in_fence and fence_lines:
            for command in _logical_shell_lines(fence_lines, ("#",)):
                yield rel, command

    scripts = skill_path / "scripts"
    if scripts.is_dir():
        for script in sorted(scripts.rglob("*")):
            if script.is_file() and script.suffix.lower() in {".sh", ".bash", ".zsh", ".ps1", ".cmd", ".bat"}:
                rel = script.relative_to(skill_path).as_posix()
                raw_lines = script.read_text(encoding="utf-8", errors="replace").splitlines()
                for command in _logical_shell_lines(raw_lines, ("#", "::", "REM ")):
                    yield rel, command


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

    parsed = _parse_frontmatter(_frontmatter_text(skill_path / "SKILL.md"))
    if _declares_required_bins(parsed):
        if not _has_openclaw_homepage(parsed):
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
