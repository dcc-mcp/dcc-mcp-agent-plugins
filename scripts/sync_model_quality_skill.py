"""Vendor the official DCC-CUA model-quality skill from an exact commit."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

try:
    import sync_backpack_bundle as snapshot_tools
except (
    ModuleNotFoundError
):  # Imported as scripts.sync_model_quality_skill by unit tests.
    from . import sync_backpack_bundle as snapshot_tools


ROOT = Path(__file__).resolve().parent.parent
DESTINATION = ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-model-quality"
PLUGIN_MANIFEST = ROOT / "plugins" / "dcc-mcp" / "plugin.json"
REPOSITORY = "https://github.com/dcc-mcp/dcc-cua.git"
SOURCE = "plugins/dcc-cua-computer-use/skills/dcc-model-quality"
MANIFEST = "source.json"
SOURCE_FILES = (
    "SKILL.md",
    "references/host-tools.md",
    "scripts/check_obj.py",
)
REQUIRED = {"LICENSE", *SOURCE_FILES}
INTERFACE = "agents/openai.yaml"
COMMIT = re.compile(r"[0-9a-f]{40}")
SEMVER = re.compile(r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$")
SUITE_LICENSE = "MIT-0"
MIT0_LICENSE = b"""MIT No Attribution

Copyright (c) 2024 Hal

Permission is hereby granted, free of charge, to any person obtaining a copy of this
software and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy, modify,
merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE
OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""
LICENSE_LINE = re.compile(
    r"^license:[ \t]*(?P<license>MIT(?:-0)?)(?P<tail>[ \t]*(?:#.*)?)$"
)
VERSION_LINE = re.compile(
    r'^(?P<indent> {4})version:\s*"(?P<version>[^"]+)"(?P<tail>[ \t]*(?:#.*)?)$'
)
OPENAI_INTERFACE = """interface:
  display_name: "DCC Model Quality"
  short_description: "Refine and audit editable cross-DCC models and UVs"
  default_prompt: "Use $dcc-model-quality to inspect editable shape, construction, shading, and UVs, apply native DCC refinements, and verify the portable UV audit plus the reopened deliverable."
"""


def plugin_version() -> str:
    version = json.loads(PLUGIN_MANIFEST.read_text(encoding="utf-8"))["version"]
    if not isinstance(version, str) or SEMVER.fullmatch(version) is None:
        raise ValueError("DCC-MCP plugin has an invalid semantic version")
    return version


def validate_source_contract(files: dict[str, bytes]) -> None:
    allowed = REQUIRED | {INTERFACE}
    unexpected = files.keys() - allowed
    if unexpected:
        raise ValueError(
            "upstream commit has unreviewed model-quality files: "
            + ", ".join(sorted(unexpected))
        )
    missing = REQUIRED - files.keys()
    if missing:
        raise ValueError(
            "upstream commit is missing required model-quality files: "
            + ", ".join(sorted(missing))
        )


def validate_interface(content: bytes) -> None:
    try:
        lines = content.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise ValueError("upstream agents/openai.yaml is not UTF-8") from error
    required = (
        "interface:",
        "  display_name:",
        "  short_description:",
        "  default_prompt:",
    )
    for prefix in required:
        if sum(line.startswith(prefix) for line in lines) != 1:
            raise ValueError(
                f"upstream agents/openai.yaml needs one {prefix.strip()} field"
            )


def source_files(commit: str, *, require_main: bool) -> dict[str, bytes]:
    if COMMIT.fullmatch(commit) is None or commit == "0" * 40:
        raise ValueError("expected a full DCC-CUA commit SHA")
    with TemporaryDirectory(prefix="dcc-model-quality-source-") as directory:
        checkout = Path(directory)
        snapshot_tools.git(checkout, "init", "--quiet")
        if require_main:
            snapshot_tools.git(
                checkout, "fetch", "--quiet", "--no-tags", REPOSITORY, "refs/heads/main"
            )
        else:
            snapshot_tools.git(
                checkout,
                "fetch",
                "--quiet",
                "--no-tags",
                "--depth=1",
                REPOSITORY,
                commit,
            )
            if (
                snapshot_tools.git(checkout, "rev-parse", "FETCH_HEAD^{commit}")
                .decode()
                .strip()
                != commit
            ):
                raise ValueError("fetched a different DCC-CUA commit")
        if (
            require_main
            and subprocess.run(
                [
                    "git",
                    "-C",
                    str(checkout),
                    "merge-base",
                    "--is-ancestor",
                    commit,
                    "FETCH_HEAD",
                ],
                capture_output=True,
                check=False,
            ).returncode
        ):
            raise ValueError("pinned commit is not on official DCC-CUA main")

        listing = snapshot_tools.git(
            checkout,
            "ls-tree",
            "-rz",
            commit,
            "--",
            "LICENSE",
            SOURCE,
        )
        files: dict[str, bytes] = {}
        for entry in listing.decode("ascii").split("\0"):
            if not entry:
                continue
            metadata, source_path = entry.split("\t", 1)
            mode, kind, oid = metadata.split()
            name = (
                "LICENSE"
                if source_path == "LICENSE"
                else source_path.removeprefix(SOURCE + "/")
            )
            if (
                kind != "blob"
                or mode not in {"100644", "100755"}
                or name in files
                or not all(
                    part not in {"", ".", ".."} for part in PurePosixPath(name).parts
                )
            ):
                raise ValueError(f"unsupported source entry: {source_path}")
            files[name] = snapshot_tools.git(checkout, "cat-file", "blob", oid)
        if INTERFACE in files:
            validate_interface(files[INTERFACE])
    validate_source_contract(files)
    return files


def frontmatter_lines(content: bytes) -> tuple[list[str], int]:
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("upstream SKILL.md is not UTF-8") from error
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise ValueError("upstream SKILL.md has no frontmatter")
    try:
        closing = next(
            index for index in range(1, len(lines)) if lines[index].strip() == "---"
        )
    except StopIteration as error:
        raise ValueError("upstream SKILL.md frontmatter is not closed") from error
    return lines, closing


def skill_license(content: bytes) -> str:
    lines, closing = frontmatter_lines(content)
    matches = []
    for raw in lines[1:closing]:
        line = raw.rstrip("\r\n")
        match = LICENSE_LINE.fullmatch(line)
        if match is not None:
            matches.append(match)
    if len(matches) != 1:
        raise ValueError("upstream SKILL.md must declare one supported license")
    return matches[0].group("license")


def project_skill_md(content: bytes, version: str) -> bytes:
    lines, closing = frontmatter_lines(content)
    matches = []
    for index in range(1, closing):
        raw = lines[index]
        line = raw.rstrip("\r\n")
        match = VERSION_LINE.fullmatch(line)
        if match is not None:
            matches.append((index, match, raw[len(line) :]))
    if len(matches) != 1:
        raise ValueError("upstream SKILL.md must declare one metadata.dcc-mcp.version")
    index, match, ending = matches[0]
    lines[index] = (
        f'{match.group("indent")}version: "{version}"{match.group("tail")}{ending}'
    )
    licenses = []
    for index in range(1, closing):
        raw = lines[index]
        line = raw.rstrip("\r\n")
        match = LICENSE_LINE.fullmatch(line)
        if match is not None:
            licenses.append((index, match, raw[len(line) :]))
    if len(licenses) != 1:
        raise ValueError("upstream SKILL.md must declare one supported license")
    index, match, ending = licenses[0]
    lines[index] = f"license: {SUITE_LICENSE}{match.group('tail')}{ending}"
    return "".join(lines).encode("utf-8")


def snapshot(commit: str, *, require_main: bool = False) -> dict[str, bytes]:
    source = source_files(commit, require_main=require_main)
    upstream_sha256 = {
        name: hashlib.sha256(content).hexdigest()
        for name, content in sorted(source.items())
    }
    upstream_license = skill_license(source["SKILL.md"])
    version = plugin_version()
    files = dict(source)
    files["SKILL.md"] = project_skill_md(source["SKILL.md"], version)
    projection = {"SKILL.md": f'metadata.dcc-mcp.version -> "{version}"'}
    if files["LICENSE"] != MIT0_LICENSE:
        files["LICENSE"] = MIT0_LICENSE
        projection["LICENSE"] = "bundled upstream license -> MIT-0"
    if upstream_license != SUITE_LICENSE:
        projection["SKILL.md.license"] = f"{upstream_license} -> {SUITE_LICENSE}"
    if INTERFACE not in files:
        files[INTERFACE] = OPENAI_INTERFACE.encode("utf-8")
        projection[INTERFACE] = "Codex interface metadata for the DCC-MCP suite"
    manifest = {
        "repository": REPOSITORY,
        "commit": commit,
        "skill_path": SOURCE,
        "upstream_sha256": upstream_sha256,
        "projection": projection,
        "sha256": {
            name: hashlib.sha256(content).hexdigest()
            for name, content in sorted(files.items())
        },
    }
    files[MANIFEST] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    return files


def local_files(bundle: Path | None = None) -> dict[str, bytes]:
    return snapshot_tools.local_files(DESTINATION if bundle is None else bundle)


def verify(actual: dict[str, bytes], expected: dict[str, bytes]) -> None:
    changed = sorted(
        name
        for name in actual.keys() | expected.keys()
        if actual.get(name) != expected.get(name)
    )
    if changed:
        raise ValueError(
            "model-quality snapshot differs from its pinned source: "
            + ", ".join(changed)
        )


def replace_bundle(expected: dict[str, bytes], *, bundle: Path | None = None) -> None:
    snapshot_tools.replace_bundle(
        expected,
        bundle=DESTINATION if bundle is None else bundle,
        prefix="dcc-model-quality-stage-",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--update", metavar="COMMIT", help="vendor the exact upstream commit"
    )
    action.add_argument(
        "--check", action="store_true", help="compare files and hashes with the pin"
    )
    parser.add_argument(
        "--require-main", action="store_true", help="require the pin on DCC-CUA main"
    )
    parser.add_argument(
        "--repair",
        action="store_true",
        help="replace a snapshot after an intentional suite-version projection",
    )
    args = parser.parse_args()
    if args.repair and not args.update:
        raise ValueError("--repair requires --update")

    actual = local_files()
    current = None
    if not args.repair and (actual or args.check):
        if MANIFEST not in actual:
            raise ValueError(f"model-quality snapshot has no {MANIFEST}")
        current = json.loads(actual[MANIFEST])["commit"]
        verify(actual, snapshot(current, require_main=args.check and args.require_main))
    if args.update:
        expected = snapshot(args.update, require_main=args.require_main)
        replace_bundle(expected)
    print(f"Model-quality snapshot matches DCC-CUA {args.update or current}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Model-quality snapshot: {error}", file=sys.stderr)
        raise SystemExit(1) from error
