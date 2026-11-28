"""Verify the owner listing and default anonymous download for each released Skill."""

from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

from scripts.package_openclaw_skill import is_packable_path

API = "https://clawhub.ai/api/v1"
ROOT = Path(__file__).resolve().parents[1]


def fetch(url: str, limit: int) -> bytes:
    request = Request(url, headers={"User-Agent": "dcc-mcp-public-release-verifier"})
    with urlopen(request, timeout=30) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("public response exceeds the expected size")
    return data


def verify(entry: dict, files: dict[str, bytes]) -> None:
    owner, slug, version = entry["owner"], entry["slug"], entry["version"]
    query = urlencode({"ownerHandle": owner})
    listing = json.loads(fetch(f"{API}/skills/{quote(slug, safe='')}?{query}", 2 * 1024 * 1024))
    if listing["owner"]["handle"] != owner or listing["skill"]["slug"] != slug:
        raise ValueError("public listing belongs to a different owner or Skill")
    latest = listing["latestVersion"]["version"]
    tag = listing["skill"]["tags"].get("latest")
    if (latest, tag) != (version, version):
        raise ValueError(f"public listing shows {latest} (latest tag {tag}), expected {version}")

    # Allow archive headers and registry metadata in addition to the local payload.
    limit = sum(map(len, files.values())) + 2 * 1024 * 1024
    download = fetch(f"{API}/download?{urlencode({'slug': slug, 'ownerHandle': owner})}", limit)
    with ZipFile(BytesIO(download)) as archive:
        names = [i.filename for i in archive.infolist() if not i.is_dir()]
        if len(names) != len(set(names)):
            raise ValueError("default ZIP contains duplicate files")
        # ClawHub may generate a skill-card alongside the submitted source files.
        source_names = set(names) - {"_meta.json"}
        if "skill-card.md" not in files:
            source_names.discard("skill-card.md")
        if source_names != files.keys():
            raise ValueError("default ZIP file set differs from the release")
        if archive.getinfo("_meta.json").file_size > 65536:
            raise ValueError("default ZIP metadata is too large")
        metadata = json.loads(archive.read("_meta.json"))
        if (metadata.get("slug"), metadata.get("version")) != (slug, version):
            raise ValueError("default ZIP metadata differs from the release")
        for name, expected in files.items():
            if archive.getinfo(name).file_size != len(expected) or archive.read(name) != expected:
                raise ValueError(f"default ZIP differs from the release at {name}")


def release_files(snapshot: ZipFile, directory: str) -> dict[str, bytes]:
    files = {}
    prefix = directory + "/"
    for item in snapshot.infolist():
        if item.is_dir() or not item.filename.startswith(prefix):
            continue
        name = item.filename[len(prefix):]
        if stat.S_ISLNK(item.external_attr >> 16):
            raise ValueError(f"release contains a symbolic link: {name}")
        if is_packable_path(PurePosixPath(name)):
            files[name] = snapshot.read(item)
    if "SKILL.md" not in files:
        raise ValueError(f"missing released SKILL.md in {directory}")
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default="HEAD", help="Git release tag or commit to verify")
    revision = parser.parse_args().revision
    git = ["git", "-C", str(ROOT), "-c", "core.autocrlf=false"]
    commit = subprocess.check_output([*git, "rev-parse", "--verify", "--end-of-options",
                                      revision + "^{commit}"], text=True).strip()
    manifest = ".github/clawhub-skills.json"
    raw = subprocess.check_output([*git, "archive", "--format=zip", commit, manifest, "plugins/dcc-mcp/skills"])
    failed = False
    with ZipFile(BytesIO(raw)) as snapshot:
        entries = json.loads(snapshot.read(manifest))["skills"]
        if not entries:
            raise ValueError("empty release manifest")
        for entry in entries:
            identity = f"@{entry['owner']}/{entry['slug']}@{entry['version']}"
            try:
                verify(entry, release_files(snapshot, entry["path"]))
            except (OSError, ValueError, KeyError, TypeError, BadZipFile) as error:
                print(f"{identity}: public release unverified: {error}", file=sys.stderr)
                failed = True
            else:
                print(f"{identity}: public latest and default ZIP verified")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
