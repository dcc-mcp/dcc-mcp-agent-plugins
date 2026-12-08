"""Shared distribution metadata for the release, catalog, and GEO pipelines."""

from __future__ import annotations

import json
from pathlib import Path

import dcc_mcp_core

try:
    from product_discovery import load_product_catalog
except ModuleNotFoundError:  # Imported as scripts.distribution by unit tests.
    from .product_discovery import load_product_catalog


ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "dcc-mcp"
DISTRIBUTION_MANIFEST = ROOT / ".github" / "distribution.json"
CLAWHUB_MANIFEST = ROOT / ".github" / "clawhub-skills.json"


def load_manifest(path: Path = DISTRIBUTION_MANIFEST) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("site", "npm", "skills_cli", "agent_installers", "channels"):
        if key not in data:
            raise ValueError(f"distribution manifest is missing {key!r}")
    base_url = data["site"]["base_url"]
    if not base_url.startswith("https://") or base_url.endswith("/"):
        raise ValueError("site.base_url must be an https URL without a trailing slash")
    installers = data["agent_installers"]
    if not isinstance(installers, list) or not installers:
        raise ValueError("agent_installers must be a non-empty list")
    required_agent_fields = {"id", "name", "kind", "target", "command", "description"}
    installer_ids = set()
    for installer in installers:
        if not isinstance(installer, dict) or not required_agent_fields.issubset(installer):
            raise ValueError("agent installer metadata is incomplete")
        if installer["id"] in installer_ids:
            raise ValueError(f"duplicate agent installer id: {installer['id']}")
        installer_ids.add(installer["id"])
    return data


def plugin_version(root: Path = ROOT) -> str:
    manifest = root / "plugins" / "dcc-mcp" / "plugin.json"
    return json.loads(manifest.read_text(encoding="utf-8"))["version"]


def _text(value) -> str:
    return " ".join(str(value or "").split())


def build_catalog(root: Path = ROOT, manifest_path: Path = DISTRIBUTION_MANIFEST) -> dict:
    """Return the machine-readable catalog every distribution target renders from."""
    manifest = load_manifest(manifest_path)
    site = manifest["site"]
    version = plugin_version(root)
    plugin = json.loads((root / "plugins" / "dcc-mcp" / "plugin.json").read_text(encoding="utf-8"))
    entries = json.loads((root / ".github" / "clawhub-skills.json").read_text(encoding="utf-8"))["skills"]
    repository = site["repository"]
    npm_package = manifest["npm"]["package"]
    install_archive = f"{repository}/releases/download/v{version}/dcc-mcp-skills-{version}.tgz"
    product_catalog = load_product_catalog(
        root
        / "plugins"
        / "dcc-mcp"
        / "skills"
        / "dcc-mcp"
        / "references"
        / "PRODUCTS.json"
    )

    skills = []
    for entry in entries:
        slug = entry["slug"]
        relative_path = entry["path"]
        metadata = dcc_mcp_core.parse_skill_md(str(root / relative_path))
        if metadata is None:
            raise ValueError(f"unreadable SKILL.md: {relative_path}")
        if metadata.name != slug or metadata.version != entry["version"]:
            raise ValueError(f"Skill metadata differs from the ClawHub manifest: {slug}")
        keywords = sorted({*(metadata.tags or []), *_text(metadata.search_hint).split()})
        skills.append(
            {
                "slug": slug,
                "version": metadata.version,
                "description": _text(metadata.description),
                "license": metadata.license or plugin["license"],
                "layer": metadata.layer,
                "dcc": metadata.dcc,
                "tags": list(metadata.tags or []),
                "keywords": keywords,
                "source_path": relative_path,
                "source_url": f"{repository}/tree/v{version}/{relative_path}",
                "skill_md_url": f"{repository}/blob/v{version}/{relative_path}/SKILL.md",
                "page_url": f"{site['base_url']}/skills/{slug}.html",
                "install": {
                    "skills_cli": f"npx --yes --package {install_archive} dcc-mcp-skills install --skill {slug} --agent codex --migrate",
                    "npm": f"npm install {npm_package}",
                    "clawhub": f"npx clawhub add {entry['owner']}/{slug}",
                },
            }
        )

    return {
        "name": site["title"],
        "description": _text(site["tagline"]),
        "version": version,
        "license": plugin["license"],
        "homepage": site["base_url"],
        "repository": repository,
        "publisher": {"name": site["publisher"], "url": site["publisher_url"]},
        "keywords": plugin["keywords"],
        "install": {
            "skills_cli": f"npx --yes --package {install_archive} dcc-mcp-skills install --skill dcc-mcp --skill dcc-cua --agent codex --migrate",
            "npm": f"npm install {npm_package}",
        },
        "agent_installers": [{**entry, "command": entry["command"].replace("{version}", version)}
                             for entry in manifest["agent_installers"]],
        "skills": skills,
        "products": product_catalog["products"],
        "application_routes": product_catalog.get("application_routes", []),
        "ui_routing": product_catalog["ui_routing"],
        "released_product_source": product_catalog["sources"]["released_cli"],
        "current_product_source": product_catalog["sources"].get(
            "current_core_catalog", product_catalog["sources"]["core_catalog"]
        ),
        "channels": manifest["channels"],
    }
