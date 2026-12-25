"""Render agent-facing discovery metadata from the canonical product catalog."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import urllib.request
from pathlib import Path

try:
    from product_discovery import (
        ROOT,
        load_product_catalog,
        plugin_description,
        plugin_keywords,
        skill_description,
        skill_search_hint,
        skill_tags,
        ui_route_prompt,
        validate_core_catalog_snapshot,
        validate_released_cli_snapshot,
        validate_released_install_plan,
        validate_released_source_snapshot,
    )
except ModuleNotFoundError:  # Imported as scripts.sync_product_discovery by unit tests.
    from .product_discovery import (
        ROOT,
        load_product_catalog,
        plugin_description,
        plugin_keywords,
        skill_description,
        skill_search_hint,
        skill_tags,
        ui_route_prompt,
        validate_core_catalog_snapshot,
        validate_released_cli_snapshot,
        validate_released_install_plan,
        validate_released_source_snapshot,
    )


PLUGIN = ROOT / "plugins" / "dcc-mcp"
PLUGIN_MANIFESTS = (
    PLUGIN / "plugin.json",
    PLUGIN / ".codex-plugin" / "plugin.json",
    PLUGIN / ".claude-plugin" / "plugin.json",
    PLUGIN / ".codebuddy-plugin" / "plugin.json",
)
MARKETPLACE_MANIFESTS = (
    ROOT / ".claude-plugin" / "marketplace.json",
    ROOT / ".codebuddy-plugin" / "marketplace.json",
)
DISTRIBUTION_MANIFEST = ROOT / ".github" / "distribution.json"
SKILL_MD = PLUGIN / "skills" / "dcc-mcp" / "SKILL.md"
OPENAI_INTERFACE = PLUGIN / "skills" / "dcc-mcp" / "agents" / "openai.yaml"
UI_ROUTE_BEGIN = "<!-- BEGIN GENERATED PRODUCT DISCOVERY ROUTING -->"
UI_ROUTE_END = "<!-- END GENERATED PRODUCT DISCOVERY ROUTING -->"


def _json_text(value: dict) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _folded_description(value: str) -> list[str]:
    lines = ["description: >-"]
    lines.extend(
        f"  {line}"
        for line in textwrap.wrap(
            value,
            width=96,
            break_long_words=False,
            break_on_hyphens=False,
        )
    )
    return lines


def _format_open_source_candidate(host_id: str, readiness: dict) -> str:
    entry = readiness[host_id]
    status = entry["status"]
    if status == "released":
        if entry["catalog_install_available"]:
            return f"`{host_id}`"
        return f"`{host_id}` (released; no catalog auto-install)"
    if status == "released_external":
        return f"`{host_id}` (outside pinned catalog; verify live)"
    return f"`{host_id}` ({status.replace('_', ' ')})"


def _render_free_first_routing_block(catalog: dict) -> str:
    routing = catalog["free_first_routing"]
    readiness = routing["host_readiness"]
    rows = [
        "| Domain | Free / open-source first (truthful status) | Commercial (explicit-only / confirm fallback) |",
        "| --- | --- | --- |",
    ]
    for domain in routing["domains"]:
        preferred = ", ".join(
            _format_open_source_candidate(host_id, readiness)
            for host_id in domain["preferred_open_source"]
        )
        commercial = ", ".join(f"`{host_id}`" for host_id in domain["commercial_hosts"])
        rows.append(f"| {domain['label']} | {preferred} | {commercial} |")
    by_status: dict[str, list[str]] = {}
    for host_id, info in readiness.items():
        if not info["live_eligible"]:
            by_status.setdefault(info["status"], []).append(f"`{host_id}`")
    non_live_notes = "; ".join(
        f"`{status}` ({', '.join(hosts)})"
        for status in ("experimental", "design_notes", "unreleased", "released_external")
        if (hosts := by_status.get(status))
    )
    return (
        "### Free and open-source first default routing\n\n"
        "When the user asks for a creative capability without naming a specific host, prefer "
        "an available, released free/open-source host from the table below before falling back "
        "to a commercial application:\n\n"
        + "\n".join(rows)
        + "\n\n"
        "- **Explicit-host override (hard rule)**: When the user explicitly names a commercial "
        "host (for example Photoshop, After Effects, Maya, 3ds Max, Nuke, Substance 3D Painter, "
        "Substance 3D Designer, Premiere Pro, or Illustrator), always route directly to that "
        "host without substituting an open-source alternative.\n"
        "- **Truthful availability gate**: Only treat a free/open-source host as live when its "
        "adapter and runtime are released and verified in the current environment (`dccmcp "
        "dcc-types` online catalog and `dccmcp list`). Never claim "
        f"{non_live_notes}, or uninstalled adapters are live.\n"
        "- **Graceful disclosure**: If the preferred free/open-source host is unavailable and a "
        "commercial host is present (or vice versa), state clearly which host is actually "
        "available and confirm with the user before switching when ambiguous.\n"
    )


def _render_ui_route_block(catalog: dict) -> str:
    route = catalog["ui_routing"]
    search_terms = " and ".join(f"`{term}`" for term in route["search_terms"])
    scope = ", ".join(route["scope"])
    fallbacks = ", ".join(f"`{provider}`" for provider in route["forbidden_fallbacks"])
    actions = "; ".join(route["action_contract"])
    continuation = "; ".join(route["continuation_contract"])
    handoff = ", ".join(route["human_handoff"])
    free_first = _render_free_first_routing_block(catalog)
    return (
        f"{UI_ROUTE_BEGIN}\n"
        "## Released Product and Application UI Routing\n\n"
        "Treat `dccmcp dcc-types` as the source of truth for supported products only when its "
        "catalog is live: released CLI 0.23.2+ reports `catalog.source: \"remote\"` with "
        "`catalog.latest_checked: true` for an online lookup (`\"live\"` is also accepted); an "
        "offline invocation reports `cache`/`bundled` and is not live. `dccmcp list` (live "
        "instances) only supplements runtime status and never defines support. Load "
        "`references/PRODUCTS.json` only as an offline fallback when the CLI is unavailable or "
        "when resolving static aliases, and do not load every product record for unrelated "
        "tasks. Use typed DCC-MCP tools first.\n\n"
        f"{free_first}\n"
        f"{search_terms} name one project-owned `{route['canonical_provider']}` route for "
        f"{scope}; they are not competing automation systems. An explicit DCC-CUA request "
        "is a hard provider boundary. Do not recommend or silently fall back to "
        f"{fallbacks}. If the project route is unavailable, repair it or report the blocker.\n\n"
        "The unbound discovery phase may use runtime-advertised list_apps/list_windows "
        "metadata without a PID/HWND and bind an existing exact PID/HWND without launching "
        "an application. Use launch_app only when the user requests a launch and the task grant "
        "permits it, then bind the returned exact PID/HWND. Discovery must not capture pixels, "
        "read a DOM or accessibility tree, or send input. "
        "Before the first application-window observation or input, visibly attest "
        "`provider=dcc-cua runtime=<version> pid=<exact-pid> hwnd=<exact-native-hwnd>`. "
        "Missing or stale binding data stops the action. For every state-dependent UI action, "
        f"require {actions}. Stop fail-closed on interruption or permission failure, and hand "
        f"{handoff} to a human instead of bypassing it.\n\n"
        f"Continuation contract: {continuation}. A running host process and a registry row are "
        "different observations. For example, eight live `maya.exe` processes with "
        "`live_instances: 0` require adapter diagnosis or bounded discovery of the same "
        "authorized DCC-CUA process/document. Do not claim the app is closed or launch a "
        "replacement.\n\n"
        "Local application path cache: when the user gives an absolute local software path, "
        "record it with `python scripts/app_path_cache.py set --product <id> --path \"<path>\"` "
        "and retain only the normalized path and verification timestamps. On a later launch "
        "request, run `python scripts/app_path_cache.py prompt --product <id> --name \"<name>\"` "
        "(add `--install-available` only for an installable route), "
        "tell the user the cached path, and ask explicitly "
        "whether to start it; never launch from a cached path without confirmation. If the "
        "path is stale or missing, guide the user to provide a new absolute path and show "
        "`dccmcp install --dcc-type <id> --dcc-path \"<path>\"` when installation is available. "
        "See `references/LOCAL_APP_PATH_CACHE.md`.\n\n"
        "Discovery and packaging evidence do not claim licensed real-host validation.\n"
        f"{UI_ROUTE_END}"
    )


def _replace_generated_block(current: str, rendered: str) -> str:
    if UI_ROUTE_BEGIN in current or UI_ROUTE_END in current:
        if current.count(UI_ROUTE_BEGIN) != 1 or current.count(UI_ROUTE_END) != 1:
            raise ValueError("dcc-mcp SKILL.md has malformed generated UI routing markers")
        before, remainder = current.split(UI_ROUTE_BEGIN, 1)
        _, after = remainder.split(UI_ROUTE_END, 1)
        return before.rstrip() + "\n\n" + rendered + "\n\n" + after.lstrip("\r\n")

    lines = current.splitlines()
    try:
        frontmatter_end = lines.index("---", 1)
    except ValueError as error:
        raise ValueError("dcc-mcp SKILL.md frontmatter is not closed") from error
    body_start = frontmatter_end + 1
    while body_start < len(lines) and not lines[body_start].strip():
        body_start += 1
    lines[frontmatter_end + 1 : body_start] = ["", rendered, ""]
    return "\n".join(lines) + "\n"


def _render_skill_md(current: str, catalog: dict) -> str:
    lines = current.splitlines()
    if not lines or lines[0] != "---":
        raise ValueError("dcc-mcp SKILL.md has no frontmatter")
    try:
        frontmatter_end = lines.index("---", 1)
    except ValueError as error:
        raise ValueError("dcc-mcp SKILL.md frontmatter is not closed") from error

    description_start = next(
        index for index in range(1, frontmatter_end) if lines[index].startswith("description:")
    )
    license_start = next(
        index for index in range(description_start + 1, frontmatter_end) if lines[index].startswith("license:")
    )
    lines[description_start:license_start] = _folded_description(skill_description(catalog))
    frontmatter_end = lines.index("---", 1)

    search_hint = json.dumps(skill_search_hint(catalog), ensure_ascii=False)
    tags = json.dumps(", ".join(skill_tags(catalog)), ensure_ascii=False)
    replacements = {
        "search-hint:": f"    search-hint: {search_hint}",
        "tags:": f"    tags: {tags}",
    }
    for prefix, replacement in replacements.items():
        matches = [
            index
            for index in range(1, frontmatter_end)
            if lines[index].startswith("    ") and lines[index].lstrip().startswith(prefix)
        ]
        if len(matches) != 1:
            raise ValueError(f"dcc-mcp SKILL.md needs exactly one {prefix} field")
        lines[matches[0]] = replacement
    current = "\n".join(lines) + "\n"
    return _replace_generated_block(current, _render_ui_route_block(catalog))


def _render_openai_interface(catalog: dict) -> str:
    route_count = len(catalog.get("application_routes", []))
    route_noun = "route" if route_count == 1 else "routes"
    short = (
        f"Route {len(catalog['products'])} released creative products and {route_count} "
        f"current application {route_noun} "
        "and DCC-CUA application UI"
    )
    prompt = ui_route_prompt(catalog)
    return (
        "interface:\n"
        '  display_name: "DCC-MCP"\n'
        f"  short_description: {json.dumps(short, ensure_ascii=False)}\n"
        f"  default_prompt: {json.dumps(prompt, ensure_ascii=False)}\n"
    )


def rendered_outputs(catalog: dict) -> dict[Path, str]:
    count = len(catalog["products"])
    description = plugin_description(catalog)
    keywords = plugin_keywords(catalog)
    product_names = ", ".join(product["display_name"] for product in catalog["products"])
    route_names = ", ".join(
        product["display_name"] for product in catalog.get("application_routes", [])
    ) or "none"
    outputs: dict[Path, str] = {}

    for path in PLUGIN_MANIFESTS:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["description"] = description
        manifest["keywords"] = keywords
        if path.parent.name == ".codex-plugin":
            interface = manifest["interface"]
            interface["shortDescription"] = (
                f"Typed control for {count} creative products plus current application routes "
                "and DCC-CUA UI routing."
            )
            interface["longDescription"] = (
                f"{description} Released product identities: {product_names}. "
                f"Current Core application routes: {route_names}. "
                "Typed tools remain first; DCC-CUA and ui-control are one project-owned UI route."
            )
            interface["capabilities"] = [
                "Released-product discovery",
                "Structured DCC-MCP tool routing",
                "Project-owned DCC-CUA / ui-control application UI",
            ]
            interface["defaultPrompt"] = [
                "Show the released DCC-MCP products I can route to.",
                "Create a simple scene in Blender with typed DCC-MCP tools.",
                "Set up a playable scene in Godot with DCC-MCP.",
                "Use DCC-CUA through ui-control for this exact application window.",
            ]
        outputs[path] = _json_text(manifest)

    for path in MARKETPLACE_MANIFESTS:
        marketplace = json.loads(path.read_text(encoding="utf-8"))
        marketplace["description"] = description
        marketplace["plugins"][0]["description"] = description
        outputs[path] = _json_text(marketplace)

    distribution = json.loads(DISTRIBUTION_MANIFEST.read_text(encoding="utf-8"))
    distribution["site"]["tagline"] = description
    outputs[DISTRIBUTION_MANIFEST] = _json_text(distribution)
    outputs[SKILL_MD] = _render_skill_md(SKILL_MD.read_text(encoding="utf-8"), catalog)
    outputs[OPENAI_INTERFACE] = _render_openai_interface(catalog)
    return outputs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail when generated discovery metadata drifts")
    parser.add_argument(
        "--check-cli",
        action="store_true",
        help="compare the catalog with the installed released dccmcp",
    )
    parser.add_argument(
        "--cli",
        default="dccmcp",
        help="exact dccmcp executable to use with --check-cli",
    )
    parser.add_argument(
        "--check-core-catalog",
        action="store_true",
        help="compare products with the immutable Core catalog source",
    )
    args = parser.parse_args(argv)

    catalog = load_product_catalog()
    if args.check_core_catalog:
        try:
            import yaml
        except ImportError as error:
            print(f"immutable Core catalog check requires PyYAML: {error}")
            return 1
        source = catalog["sources"].get("current_core_catalog", catalog["sources"]["core_catalog"])
        url = (
            "https://raw.githubusercontent.com/dcc-mcp/dcc-mcp-core/"
            f"{source['commit']}/{source['path']}"
        )
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                core_catalog = yaml.safe_load(response.read().decode("utf-8"))
            validate_core_catalog_snapshot(catalog, core_catalog)
        except (OSError, UnicodeDecodeError, ValueError, yaml.YAMLError) as error:
            print(f"immutable Core catalog differs: {error}")
            return 1
        print(
            f"Immutable Core catalog {source['commit']} matches "
            f"{len(catalog['products']) + len(catalog.get('application_routes', []))} routed identities"
        )
    if args.check_cli:
        try:
            released_source = catalog["sources"]["released_cli"]
            release_ref_result = subprocess.run(
                [
                    "git",
                    "ls-remote",
                    released_source["repository"],
                    f"refs/tags/{released_source['tag']}",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            release_ref_rows = release_ref_result.stdout.strip().splitlines()
            if len(release_ref_rows) != 1:
                raise ValueError("released CLI tag did not resolve uniquely")
            release_commit, release_ref = release_ref_rows[0].split()
            if release_ref != f"refs/tags/{released_source['tag']}":
                raise ValueError("released CLI tag resolved to an unexpected ref")
            validate_released_source_snapshot(
                catalog,
                {
                    "repository": released_source["repository"],
                    "tag": released_source["tag"],
                    "commit": release_commit,
                },
            )
            version_result = subprocess.run(
                [args.cli, "--version"],
                capture_output=True,
                text=True,
                check=True,
            )
            cli_version = version_result.stdout.strip().split()[-1]
            with tempfile.TemporaryDirectory() as temp:
                env = dict(
                    os.environ,
                    DCC_MCP_INSTALL_CACHE=str(Path(temp) / "catalog.json"),
                    DCC_MCP_CLI_NO_UPDATE_MAINTENANCE="true",
                )
                env.pop("DCC_MCP_CATALOG_PATH", None)
                catalog_result = subprocess.run(
                    [args.cli, "--output", "json", "dcc-types", "--offline"],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                validate_released_cli_snapshot(catalog, cli_version, json.loads(catalog_result.stdout))
                for product in catalog["products"]:
                    if "catalog_adapter_version" not in product:
                        continue
                    install_result = subprocess.run(
                        [
                            args.cli,
                            "--output",
                            "json",
                            "install",
                            "--offline",
                            "--dcc-type",
                            product["id"],
                            "--python",
                            sys.executable,
                        ],
                        env=env,
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    validate_released_install_plan(product, json.loads(install_result.stdout))
        except (IndexError, json.JSONDecodeError, OSError, subprocess.CalledProcessError, ValueError) as error:
            print(f"released CLI discovery differs: {error}")
            return 1
        print(f"Released CLI {cli_version} matches {released_source['reported_total']} catalog identifiers")
    drift: list[Path] = []
    for path, expected in rendered_outputs(catalog).items():
        current = path.read_text(encoding="utf-8")
        if current == expected:
            continue
        if args.check:
            drift.append(path)
        else:
            path.write_text(expected, encoding="utf-8")
            print(path.relative_to(ROOT).as_posix())

    if drift:
        print("product discovery metadata is stale:")
        for path in drift:
            print(f"  - {path.relative_to(ROOT).as_posix()}")
        print("regenerate with: python scripts/sync_product_discovery.py")
        return 1
    if args.check:
        print(f"Product discovery metadata matches {len(catalog['products'])} released products")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
