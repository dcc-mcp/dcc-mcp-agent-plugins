"""Vendor the official DCC-CUA backpack recipe from an exact Git commit."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from shutil import rmtree
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp


ROOT = Path(__file__).resolve().parent.parent
BUNDLE = ROOT / "plugins/dcc-mcp/skills/dcc-mcp/references/backpack-modeling"
REPOSITORY = "https://github.com/dcc-mcp/dcc-cua.git"
SOURCE = "plugins/dcc-cua-computer-use/skills/dcc-backpack-modeling"
MANIFEST = "source.json"
DOWNSTREAM_OVERRIDE = ROOT / "scripts" / "downstream_overrides" / "checkpoint_plan.py"
COMMIT = re.compile(r"[0-9a-f]{40}")
COMPONENT = re.compile(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*")
REQUIRED = {"LICENSE", "scripts/run.py", "references/rebuild.md"}
UPSTREAM_OVERRIDE_SHA256 = "f200870995bc93b1fdf42f5402a007763642039d4c7524a7580cda7c7e26d830"
UPSTREAM_FIXED_SHA256 = "790342f3ae830446a9bc200b8249409ca65e365fde1d4abefca39ddfeca6b645"


def git(repository: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(repository), *args])


def source_files(commit: str, *, require_main: bool) -> dict[str, bytes]:
    if not COMMIT.fullmatch(commit) or commit == "0" * 40:
        raise ValueError("expected a full DCC-CUA commit SHA")
    with TemporaryDirectory(prefix="dcc-backpack-source-") as directory:
        checkout = Path(directory)
        git(checkout, "init", "--quiet")
        if require_main:
            git(checkout, "fetch", "--quiet", "--no-tags", REPOSITORY, "refs/heads/main")
        else:
            git(checkout, "fetch", "--quiet", "--no-tags", "--depth=1", REPOSITORY, commit)
            if git(checkout, "rev-parse", "FETCH_HEAD^{commit}").decode().strip() != commit:
                raise ValueError("fetched a different DCC-CUA commit")
        if require_main and subprocess.run(
            ["git", "-C", str(checkout), "merge-base", "--is-ancestor", commit, "FETCH_HEAD"],
            capture_output=True,
        ).returncode:
            raise ValueError("pinned commit is not on official DCC-CUA main")
        listing = git(checkout, "ls-tree", "-rz", commit, "--", "LICENSE", f"{SOURCE}/scripts", f"{SOURCE}/references")
        files = {}
        for entry in listing.decode("ascii").split("\0"):
            if not entry:
                continue
            metadata, source_path = entry.split("\t", 1)
            mode, kind, oid = metadata.split()
            name = source_path if source_path == "LICENSE" else source_path.removeprefix(SOURCE + "/")
            if kind != "blob" or mode not in {"100644", "100755"} or not all(
                COMPONENT.fullmatch(part) for part in PurePosixPath(name).parts
            ):
                raise ValueError(f"unsupported source entry: {source_path}")
            files[name] = git(checkout, "cat-file", "blob", oid)
    if not REQUIRED <= files.keys():
        raise ValueError("upstream commit is missing the backpack runner, guide, or license")
    return files


def snapshot(commit: str, *, require_main: bool = False) -> dict[str, bytes]:
    files = source_files(commit, require_main=require_main)
    override_name = "scripts/checkpoint_plan.py"
    # Upstream blobs are LF; normalize a CRLF working-tree checkout on Windows.
    override = DOWNSTREAM_OVERRIDE.read_bytes().replace(b"\r\n", b"\n")
    manifest = {
        "repository": REPOSITORY,
        "commit": commit,
        "skill_path": SOURCE,
        "sha256": {name: hashlib.sha256(content).hexdigest() for name, content in sorted(files.items())},
    }
    # A pin before the checkpoint-plan feature has nothing to patch.
    if override_name not in files:
        return {**files, MANIFEST: (json.dumps(manifest, indent=2) + "\n").encode("utf-8")}
    upstream_override = files[override_name]
    upstream_override_sha256 = hashlib.sha256(upstream_override).hexdigest()
    if upstream_override == override:
        # Upstream has adopted the override; stop recording a downstream delta.
        return {**files, MANIFEST: (json.dumps(manifest, indent=2) + "\n").encode("utf-8")}
    if upstream_override_sha256 == UPSTREAM_FIXED_SHA256:
        # Upstream PR #457 fixed the same replay-safety and durability issues.
        # Keep its native checkpoint module and omit the downstream delta.
        return {**files, MANIFEST: (json.dumps(manifest, indent=2) + "\n").encode("utf-8")}
    if upstream_override_sha256 != UPSTREAM_OVERRIDE_SHA256:
        raise ValueError(
            "upstream checkpoint_plan.py changed outside the documented replay-safety fix; "
            "rebase the downstream override before updating the pin"
        )
    files[override_name] = override
    manifest["sha256"][override_name] = hashlib.sha256(override).hexdigest()
    manifest["downstream_override"] = {
        "path": override_name,
        "upstream_commit": commit,
        "upstream_sha256": upstream_override_sha256,
        "downstream_sha256": manifest["sha256"][override_name],
        "reason": (
            "Persist applied proofs as verified before dispatching pending actions, "
            "preventing replay if a resumed final readback fails."
        ),
        "source": DOWNSTREAM_OVERRIDE.relative_to(ROOT).as_posix(),
        "upstream_followup": "dcc-cua checkpoint_plan.py replay-safety change after PR #455",
    }
    return {**files, MANIFEST: (json.dumps(manifest, indent=2) + "\n").encode("utf-8")}


def local_files(bundle: Path | None = None) -> dict[str, bytes]:
    bundle = BUNDLE if bundle is None else bundle
    files = {}
    for path in bundle.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"unexpected symlink in snapshot: {path.relative_to(bundle)}")
        if path.is_file() and "__pycache__" not in path.relative_to(bundle).parts:
            files[path.relative_to(bundle).as_posix()] = path.read_bytes()
    return files


def verify(actual: dict[str, bytes], expected: dict[str, bytes]) -> None:
    changed = sorted(name for name in actual.keys() | expected.keys() if actual.get(name) != expected.get(name))
    if changed:
        raise ValueError("backpack snapshot differs from its pinned source: " + ", ".join(changed))


def replace_bundle(
    expected: dict[str, bytes],
    *,
    bundle: Path | None = None,
    prefix: str = "dcc-backpack-stage-",
) -> None:
    """Stage a complete snapshot and restore the previous bundle on handled failures."""
    bundle = BUNDLE if bundle is None else bundle
    directory = Path(mkdtemp(prefix=prefix, dir=bundle.parent))
    backup = directory / "previous"
    installed = False
    try:
        staged = directory / "snapshot"
        for name, content in expected.items():
            destination = staged / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
        had_bundle = bundle.exists()
        try:
            if had_bundle:
                bundle.replace(backup)
            staged.replace(bundle)
            if local_files(bundle) != expected:
                raise ValueError("new snapshot failed its post-write hash check")
            installed = True
        except BaseException:
            try:
                # A failed backup rename leaves the original bundle in place.
                if (backup.exists() or not had_bundle) and bundle.exists():
                    rmtree(bundle)
                if backup.exists():
                    backup.replace(bundle)
            except BaseException as recovery_error:
                raise OSError(
                    f"Snapshot rollback failed; recovery directory retained at {directory}"
                ) from recovery_error
            raise
    finally:
        # A failed restore must leave the last good copy available for recovery.
        if installed or not backup.exists():
            rmtree(directory)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--update", metavar="COMMIT", help="vendor the exact upstream commit")
    action.add_argument("--check", action="store_true", help="compare all files and hashes with the pinned commit")
    parser.add_argument("--require-main", action="store_true", help="require the upstream pin on DCC-CUA main")
    parser.add_argument("--repair", action="store_true", help="repair a partially written snapshot from its manifest")
    args = parser.parse_args()
    actual = local_files()
    if args.repair:
        if not args.update:
            raise ValueError("--repair requires --update; the manifest must declare the target commit")
    elif actual or args.check:
        current = json.loads(actual[MANIFEST])["commit"]
        verify(actual, snapshot(current, require_main=args.check and args.require_main))
    if args.update:
        expected = snapshot(args.update, require_main=args.require_main)
        replace_bundle(expected)
    print(f"Backpack snapshot matches DCC-CUA {args.update or current}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Backpack snapshot: {error}", file=sys.stderr)
        raise SystemExit(1) from error
