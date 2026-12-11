"""Compose first-run evidence without launching a CLI, scanning, or installing.

The agent collects the existing Core reports after checking the selected CLI's
entry-point safety. This helper reads explicitly selected JSON, the existing
user-provided application-path cache, and (unless offline) performs one bounded,
read-only GET of the official public Skill catalog so first run can check
freshness without a separately supplied release file. It never installs,
launches, uploads, contacts a gateway, or executes report text.
"""

from __future__ import annotations

import argparse
import http.client
import json
import platform
import re
import shutil
import time
import urllib.request
from pathlib import Path
from typing import Any

import app_path_cache

PRODUCTS = Path(__file__).resolve().parent.parent / "references" / "PRODUCTS.json"
SKILL_MD = Path(__file__).resolve().parent.parent / "SKILL.md"
ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,99}\Z")
VERSION = re.compile(r"v?\d+(?:\.\d+){1,3}(?:[-+][A-Za-z0-9.-]+)?\Z")
MAX_BYTES = 1024 * 1024
RELEASE_API = "https://api.github.com/repos/dcc-mcp/dcc-mcp-cli/releases/latest"
SKILL_CATALOG_URL = "https://dcc-mcp.github.io/dcc-mcp-agent-plugins/catalog.json"
SKILL_RELEASE_API = (
    "https://api.github.com/repos/dcc-mcp/dcc-mcp-agent-plugins/releases/latest"
)


def read_object(path: Path) -> dict[str, Any]:
    """Bound input size and do not include local paths in errors."""
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("evidence exceeds the 1 MiB limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise TypeError("evidence must be a JSON object")
    return value


def fetch_skill_release(
    url: str = SKILL_CATALOG_URL, timeout: float = 10.0
) -> dict[str, Any] | None:
    """Read the official public Skill catalog once for first-run freshness.

    A network failure, oversized body or malformed JSON is reported as absence of
    evidence; it never becomes a claim that the installed Skill is current.
    """
    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "dcc-mcp-first-run",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES + 1)
    except (OSError, ValueError, http.client.HTTPException):
        return None
    if len(raw) > MAX_BYTES:
        return None
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


_COUNT_SLOTS = ("curated_count", "application_routes_count", "released_cli_types_count")


def _release_version(report: dict[str, Any]) -> str | None:
    """Identify a release by its version before using any of its counts."""
    raw_version = (
        report.get("version")
        or report.get("latest_version")
        or report.get("tag_name")
    )
    if raw_version is None and isinstance(report.get("skills"), list):
        for entry in report["skills"]:
            if isinstance(entry, dict) and entry.get("slug") == "dcc-mcp":
                raw_version = entry.get("version")
                break
    return _normalize_release_version(raw_version)


def _release_counts(report: dict[str, Any]) -> dict[str, int | None]:
    """Read each count by meaning, regardless of which supported shape carries it."""
    curated = _non_negative_int(report.get("curated_count"))
    if curated is None and isinstance(report.get("products"), list):
        curated = len(report["products"])
    routes = _non_negative_int(report.get("application_routes_count"))
    if routes is None and isinstance(report.get("application_routes"), list):
        routes = len(report["application_routes"])
    released = report.get("released_product_source")
    if not isinstance(released, dict) and isinstance(report.get("sources"), dict):
        released = report["sources"].get("released_cli")
    types_count = _non_negative_int(
        report.get("released_cli_types_count")
        if report.get("released_cli_types_count") is not None
        else report.get("product_count")
    )
    if isinstance(released, dict):
        if types_count is None:
            if isinstance(released.get("dcc_types"), list):
                types_count = len(released["dcc_types"])
            else:
                types_count = _non_negative_int(released.get("reported_total"))
    return {
        "curated_count": curated,
        "application_routes_count": routes,
        "released_cli_types_count": types_count,
    }


def _offline_release_evidence(report: dict[str, Any]) -> bool:
    """A supplement that is offline or errored cannot prove fresh counts."""
    source = report.get("source")
    return report.get("offline") is True or (
        isinstance(source, dict)
        and (
            source.get("offline") is True
            or source.get("refresh_error") is not None
            or source.get("reason") is not None
        )
    )


def _merge_release_counts(
    explicit: dict[str, Any], fetched: dict[str, Any] | None
) -> dict[str, Any]:
    """Backfill only missing counts from fresh, same-version release evidence.

    Counts are compared by meaning, never by raw field name: an explicit value
    in any supported shape (e.g. `sources.released_cli.reported_total`) wins over
    a backfilled catalog field. A different-version or offline/errored catalog
    is never used to fill counts, and only a strictly newer, orderable official
    catalog supersedes a stale explicit release as a whole.
    """
    merged = dict(explicit)
    if not isinstance(fetched, dict) or not fetched:
        return merged
    explicit_version = _release_version(explicit)
    fetched_version = _release_version(fetched)
    if explicit_version is None or fetched_version is None:
        return merged
    if fetched_version != explicit_version:
        explicit_semver = stable_version(explicit_version)
        fetched_semver = stable_version(fetched_version)
        # Only a strictly newer, orderable official catalog supersedes a
        # stable explicit release. An unorderable fetched version is absent
        # evidence and must never masquerade as a newer release.
        if (
            fetched_semver is not None
            and (explicit_semver is None or fetched_semver > explicit_semver)
        ):
            return dict(fetched) if not _offline_release_evidence(fetched) else merged
        return merged
    if _offline_release_evidence(fetched):
        return merged
    explicit_counts = _release_counts(explicit)
    fetched_counts = _release_counts(fetched)
    # Write backfilled counts to a single well-known scalar field per slot so
    # _parse_skill_release reads them without a shape-dependent precedence race.
    for slot in _COUNT_SLOTS:
        if explicit_counts[slot] is None and fetched_counts[slot] is not None:
            merged[slot] = fetched_counts[slot]
    return merged


def identifier(value: Any) -> str:
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("evidence contains an invalid product identifier")
    return value


def version(value: Any) -> str | None:
    return value if isinstance(value, str) and VERSION.fullmatch(value) else None


def stable_version(value: Any) -> tuple[int, int, int] | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(
        r"v?(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})(?:\+[A-Za-z0-9.-]+)?",
        value,
    )
    return tuple(int(part) for part in match.groups()) if match else None


def enum(value: Any, choices: tuple[str, ...], default: str = "unknown") -> str:
    return value if isinstance(value, str) and value in choices else default


def indexed_rows(report: dict[str, Any] | None, field: str) -> dict[str, dict]:
    if report is None:
        return {}
    rows = report.get(field)
    if not isinstance(rows, list):
        raise TypeError("evidence is missing its expected row array")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise TypeError("evidence contains an invalid row")
        key = identifier(row.get("id"))
        if key in result:
            raise ValueError("evidence contains duplicate product identifiers")
        result[key] = row
    return result


def update_summary(report: dict[str, Any] | None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "installed_version": None,
        "runtime_version": None,
        "bundled_core_version": None,
        "latest_version": None,
        "version_status": "unknown",
        "reason": "safe_cli_inspection_not_supplied",
    }
    if report is None:
        return result
    if (
        report.get("schema_version") != "dcc-mcp.update-inspection.v1"
        or report.get("component") != "dcc-mcp-cli"
        or report.get("read_only") is not True
        or report.get("dry_run") is not True
    ):
        raise ValueError("unsupported update inspection schema")
    versions = report.get("versions")
    source = report.get("source")
    if not isinstance(versions, dict) or not isinstance(source, dict):
        raise TypeError("update inspection is missing version/source evidence")
    for field, output, expected_source in (
        ("installed", "installed_version", "package_manager_record"),
        ("runtime", "runtime_version", "executing_cli_build"),
        ("bundled_core", "bundled_core_version", "cli_workspace_build"),
    ):
        observation = versions.get(field)
        if (
            isinstance(observation, dict)
            and observation.get("source") == expected_source
            and observation.get("reason") is None
        ):
            result[output] = version(observation.get("version"))
    result["latest_version"] = version(report.get("latest_version"))
    result["reason"] = "explicit_update_inspection"
    # Retain the observation without converting offline/stale failure to current.
    age, ttl = source.get("cache_age_secs"), source.get("ttl_secs")
    checked = source.get("checked_at_unix_secs")
    elapsed = int(time.time()) - checked if type(checked) is int else None
    fresh = (
        source.get("offline") is False
        and type(age) is int
        and type(ttl) is int
        and 0 <= age < ttl
        and elapsed is not None
        and 0 <= elapsed < ttl
        and source.get("provider") == "official_github_release"
        and source.get("url") == RELEASE_API
        and report.get("channel") == "stable"
        and result["runtime_version"] is not None
        and result["latest_version"] is not None
        and source.get("reason") is None
        and source.get("refresh_error") is None
    )
    if fresh:
        current = stable_version(result["runtime_version"])
        latest = stable_version(result["latest_version"])
        expected = "unknown"
        if current is not None and latest is not None:
            expected = (
                "update_available"
                if latest > current
                else "ahead_of_channel"
                if latest < current
                else "up_to_date"
            )
        if report.get("version_status") == expected:
            result["version_status"] = expected
        else:
            result["reason"] = "inconsistent_update_evidence"
    else:
        result["reason"] = "offline_stale_or_unavailable_release_evidence"
    result["release_source"] = {
        "provider": enum(
            source.get("provider"),
            ("official_github_release", "gateway_update_cache", "unavailable"),
        ),
        "url": RELEASE_API if source.get("url") == RELEASE_API else None,
        "checked_at_unix_secs": checked
        if type(checked) is int and checked >= 0
        else None,
    }
    result["offline"] = source.get("offline") is True
    result["cache_age_secs"] = (
        max(age, elapsed)
        if type(age) is int and age >= 0 and elapsed is not None and elapsed >= 0
        else None
    )
    result["ttl_secs"] = ttl if type(ttl) is int and ttl > 0 else None
    return result


def read_skill_version(path: Path) -> str | None:
    """Read metadata.dcc-mcp.version from SKILL.md frontmatter without PyYAML."""
    if not path.is_file():
        return None
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("skill metadata exceeds the 1 MiB limit")
    lines = raw.decode("utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    closing = next(
        (index for index, line in enumerate(lines[1:], 1) if line.strip() == "---"),
        None,
    )
    if closing is None:
        return None
    metadata_indent: int | None = None
    dcc_mcp_indent: int | None = None
    for raw_line in lines[1:closing]:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if metadata_indent is not None and indent <= metadata_indent:
            metadata_indent = None
            dcc_mcp_indent = None
        if dcc_mcp_indent is not None and indent <= dcc_mcp_indent:
            dcc_mcp_indent = None
        if metadata_indent is None:
            if stripped == "metadata:":
                metadata_indent = indent
            continue
        if dcc_mcp_indent is None:
            if stripped == "dcc-mcp:":
                dcc_mcp_indent = indent
            continue
        match = re.fullmatch(
            r'version:\s*["\']?([^"\'#\s]+)["\']?\s*(?:#.*)?',
            stripped,
        )
        if match:
            return version(match.group(1))
    return None


def _non_negative_int(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _normalize_release_version(value: Any) -> str | None:
    parsed = version(value)
    if parsed is None:
        return None
    return parsed[1:] if parsed.startswith("v") else parsed


def _extract_bundled_product_counts(products: dict[str, Any]) -> dict[str, int | None]:
    raw_products = products.get("products", [])
    if not isinstance(raw_products, list):
        raise TypeError("products catalog must contain a products array")
    raw_routes = products.get("application_routes", [])
    if raw_routes is not None and not isinstance(raw_routes, list):
        raise TypeError("application_routes must be an array")
    sources = products.get("sources")
    released_cli = sources.get("released_cli") if isinstance(sources, dict) else None
    cli_types = released_cli.get("dcc_types") if isinstance(released_cli, dict) else None
    reported_total = (
        released_cli.get("reported_total") if isinstance(released_cli, dict) else None
    )
    cli_types_count = (
        len(cli_types)
        if isinstance(cli_types, list)
        else _non_negative_int(reported_total)
    )
    return {
        "curated_count": len(raw_products),
        "application_routes_count": len(raw_routes or []),
        "released_cli_types_count": cli_types_count,
    }


def _parse_dcc_types_report(
    report: dict[str, Any] | None,
) -> tuple[dict[str, dict[str, Any]], str | None, bool]:
    if report is None:
        return {}, None, False
    rows = report.get("dcc_types")
    if not isinstance(rows, list):
        raise TypeError("dcc-types report is missing its dcc_types array")
    total = report.get("total")
    if total is not None and (type(total) is not int or total != len(rows)):
        raise ValueError("dcc-types report total differs from dcc_types length")
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise TypeError("dcc-types report contains an invalid row")
        key = identifier(row.get("dcc_type"))
        if key in result:
            raise ValueError("dcc-types report contains duplicate product identifiers")
        result[key] = row
    catalog_meta = report.get("catalog")
    catalog_source = (
        enum(
            catalog_meta.get("source"),
            ("live", "cache", "bundled", "remote", "explicit"),
        )
        if isinstance(catalog_meta, dict)
        else "unknown"
    )
    # CLI contract: an online `dccmcp dcc-types` reports `catalog.source:
    # "remote"` with `catalog.latest_checked: true`; `--offline` reports a
    # `cache`/`bundled` source. A "remote" source without a successful live
    # check is not a source of truth, and an offline flag always downgrades it.
    catalog_is_live = (
        report.get("offline") is not True
        and catalog_source == "remote"
        and isinstance(catalog_meta, dict)
        and catalog_meta.get("latest_checked") is True
    ) or (report.get("offline") is not True and catalog_source == "live")
    if report.get("offline") is True:
        catalog_source = "cache"
    return result, catalog_source, catalog_is_live


def _parse_live_list_report(report: dict[str, Any] | None) -> set[str]:
    if report is None:
        return set()
    instances = report.get("instances")
    if not isinstance(instances, list):
        raise TypeError("live list report is missing its instances array")
    result: set[str] = set()
    for row in instances:
        if not isinstance(row, dict):
            raise TypeError("live list report contains an invalid row")
        if row.get("dcc_type") is not None:
            result.add(identifier(row.get("dcc_type")))
    return result


def _parse_skill_release(report: dict[str, Any]) -> dict[str, Any]:
    raw_version = (
        report.get("version")
        or report.get("latest_version")
        or report.get("tag_name")
    )
    if raw_version is None and isinstance(report.get("skills"), list):
        for entry in report["skills"]:
            if isinstance(entry, dict) and entry.get("slug") == "dcc-mcp":
                raw_version = entry.get("version")
                break
    latest_version = _normalize_release_version(raw_version)
    if latest_version is None:
        raise ValueError("unsupported skill release metadata")

    counts = _release_counts(report)
    offline_or_error = _offline_release_evidence(report)
    return {
        "latest_version": latest_version,
        "latest_products": {
            "curated_count": counts["curated_count"],
            "application_routes_count": counts["application_routes_count"],
            "released_cli_types_count": counts["released_cli_types_count"],
        },
        "evidence_fresh": not offline_or_error,
    }


def _skill_update_prompt(
    installed_version: str | None,
    latest_version: str | None,
    bundled_counts: dict[str, int | None],
    latest_counts: dict[str, int | None],
) -> str:
    bundled_types = bundled_counts.get("released_cli_types_count")
    latest_types = latest_counts.get("released_cli_types_count")
    if bundled_types is None:
        bundled_types = bundled_counts.get("curated_count")
    if latest_types is None:
        latest_types = latest_counts.get("curated_count")
    return (
        f"Installed dcc-mcp Skill ({installed_version or 'unknown'}, "
        f"curated={bundled_counts['curated_count']}, "
        f"released_types={bundled_types if bundled_types is not None else 'unknown'}) "
        f"does not match latest release ({latest_version or 'unknown'}, "
        f"curated={latest_counts['curated_count'] if latest_counts['curated_count'] is not None else 'unknown'}, "
        f"released_types={latest_types if latest_types is not None else 'unknown'}). "
        "Ask the user whether to update the dcc-mcp Skill using their installation method "
        "(a live `dccmcp dcc-types` catalog still provides current CLI-supported products; "
        "`dccmcp list` only inventories running instances)."
    )


def skill_summary(
    *,
    installed_version: str | None,
    products: dict[str, Any],
    skill_release: dict[str, Any] | None = None,
    live_dcc_types: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    bundled_counts = _extract_bundled_product_counts(products)
    live_diff: dict[str, Any] | None = None
    if live_dcc_types is not None:
        sources = products.get("sources")
        released_cli = sources.get("released_cli") if isinstance(sources, dict) else None
        cli_types = (
            released_cli.get("dcc_types") if isinstance(released_cli, dict) else None
        )
        if isinstance(cli_types, list):
            bundled_type_ids = {identifier(item) for item in cli_types}
        else:
            bundled_type_ids = {
                identifier(row.get("id")) for row in products.get("products", [])
            }
        live_type_ids = set(live_dcc_types.keys())
        live_diff = {
            "bundled_count": len(bundled_type_ids),
            "live_count": len(live_type_ids),
            "added_in_live": sorted(live_type_ids - bundled_type_ids),
            "removed_from_live": sorted(bundled_type_ids - live_type_ids),
            "matches": live_type_ids == bundled_type_ids,
        }

    base: dict[str, Any] = {
        "name": "dcc-mcp",
        "installed_version": installed_version,
        "latest_version": None,
        "version_status": "unknown",
        "bundled_products": bundled_counts,
        "latest_products": {
            "curated_count": None,
            "application_routes_count": None,
            "released_cli_types_count": None,
        },
        "product_count_status": "unknown",
        "live_cli_types_count": len(live_dcc_types)
        if live_dcc_types is not None
        else None,
        "live_catalog_diff": live_diff,
        "freshness": "unknown",
        "update_recommended": False,
        "update_prompt": None,
        "reason": "skill_release_not_supplied",
    }
    if skill_release is None:
        return base

    parsed = _parse_skill_release(skill_release)
    base["latest_version"] = parsed["latest_version"]
    base["latest_products"] = parsed["latest_products"]

    if not parsed["evidence_fresh"]:
        base["reason"] = "offline_stale_or_unavailable_skill_release_evidence"
        return base

    current_semver = stable_version(installed_version)
    latest_semver = stable_version(parsed["latest_version"])
    if current_semver is not None and latest_semver is not None:
        if latest_semver > current_semver:
            base["version_status"] = "update_available"
        elif latest_semver < current_semver:
            base["version_status"] = "ahead_of_channel"
        else:
            base["version_status"] = "up_to_date"

    comparable = [
        (bundled_counts[field], parsed["latest_products"][field])
        for field in (
            "curated_count",
            "application_routes_count",
            "released_cli_types_count",
        )
        if bundled_counts[field] is not None
        and parsed["latest_products"][field] is not None
    ]
    if comparable:
        base["product_count_status"] = (
            "matches"
            if all(local == remote for local, remote in comparable)
            else "mismatch"
        )

    if (
        base["version_status"] == "update_available"
        or base["product_count_status"] == "mismatch"
    ):
        base["freshness"] = "stale"
        base["update_recommended"] = True
        base["update_prompt"] = _skill_update_prompt(
            installed_version,
            parsed["latest_version"],
            bundled_counts,
            parsed["latest_products"],
        )
        base["reason"] = "installed_skill_differs_from_latest_release"
    elif base["version_status"] == "ahead_of_channel":
        base["freshness"] = "ahead_of_channel"
        base["reason"] = "installed_skill_ahead_of_release"
    elif base["version_status"] == "up_to_date":
        if base["product_count_status"] == "matches":
            base["freshness"] = "current"
            base["reason"] = "explicit_skill_release"
        else:
            base["reason"] = "latest_release_product_count_missing"
    else:
        base["reason"] = "installed_or_latest_skill_version_unverified"
    return base


def build_report(
    *,
    cli: str = "dccmcp",
    products: dict[str, Any] | None = None,
    host_report: dict[str, Any] | None = None,
    host_manifest: dict[str, Any] | None = None,
    decisions: list[dict[str, Any]] | None = None,
    update_report: dict[str, Any] | None = None,
    skill_md: Path | None = None,
    skill_version: str | None = None,
    skill_release: dict[str, Any] | None = None,
    dcc_types_report: dict[str, Any] | None = None,
    live_list_report: dict[str, Any] | None = None,
    runtime_scope: str = "local",
    fetch_release: bool = True,
    skill_catalog_url: str = SKILL_CATALOG_URL,
) -> dict[str, Any]:
    """Project independent observations; absence never proves missing software."""
    products = products if products is not None else read_object(PRODUCTS)
    if runtime_scope != "local":
        raise ValueError("this local first-run report cannot describe a remote runtime")
    if host_report is not None and host_report.get("read_only") is not True:
        raise ValueError("expected a host doctor report")
    if host_manifest is not None and host_manifest.get("version") != "1":
        raise ValueError("unsupported host manifest schema")
    hosts = indexed_rows(host_report, "hosts")
    manifest = indexed_rows(host_manifest, "hosts")
    live_types, cli_catalog_source, cli_types_are_live = _parse_dcc_types_report(
        dcc_types_report
    )
    live_list_types = _parse_live_list_report(live_list_report)
    live_known = set(live_types.keys()) | live_list_types
    # Only a live dcc-types response is a source of truth for supported products.
    # An offline/cache/bundled dcc-types catalog and the live instance inventory
    # are not: the latter only supplements runtime status.
    has_live_catalog = cli_types_are_live
    by_dcc = {}
    for decision in decisions or []:
        if (
            type(decision.get("schema_version")) is not int
            or decision.get("schema_version") != 1
        ):
            raise ValueError("unsupported local discovery decision schema")
        key = identifier(decision.get("dcc_type"))
        if key in by_dcc:
            raise ValueError("duplicate local discovery decisions")
        by_dcc[key] = decision
    entries = products.get("products", []) + products.get("application_routes", [])
    known = {identifier(row.get("id")): row for row in entries}
    os_name = {"Darwin": "macos", "Windows": "windows", "Linux": "linux"}.get(
        platform.system(), "unknown"
    )
    rows = []
    for key in sorted(
        known.keys() | live_known | hosts.keys() | manifest.keys() | by_dcc.keys()
    ):
        host, definition, decision = (
            hosts.get(key, {}),
            manifest.get(key, {}),
            by_dcc.get(key, {}),
        )
        try:
            cached = app_path_cache.get_path(key)
            path_state = (
                "not_observed"
                if cached is None
                else "stale"
                if cached.get("stale")
                else "present"
            )
        except (OSError, ValueError, TypeError):
            path_state = "unavailable"
        host_status = enum(
            host.get("status"),
            (
                "available",
                "missing",
                "version_mismatch",
                "version_unknown",
                "unsupported_platform",
                "unknown_host",
                "invalid_spec",
            ),
        )
        registration = enum(
            decision.get("registry_registration"),
            ("present", "absent", "unknown"),
        )
        readiness = enum(
            decision.get("direct_readiness"), ("ready", "not_ready", "unknown")
        )
        count = decision.get("live_instances")
        count = count if type(count) is int and count >= 0 else None
        if (registration == "present" and (count is None or count == 0)) or (
            registration == "absent" and count != 0
        ):
            registration = "unknown"
        if registration != "present":
            readiness = "unknown"
        license_class = enum(definition.get("license"), ("open_source", "commercial"))
        channels = definition.get("install_channels")
        installable = (
            license_class == "open_source"
            and definition.get("self_provision") is True
            and version(definition.get("pinned_version")) is not None
            and isinstance(channels, list)
            and os_name in channels
        )
        if registration == "present" and readiness == "ready":
            category = "available_for_discovery"
        elif (
            registration == "present"
            or host_status in ("available", "version_mismatch", "version_unknown")
            or path_state == "present"
        ):
            category = "configuration_needed"
        elif installable:
            category = "install_available"
        else:
            category = "unknown"
        if key in live_types and cli_types_are_live:
            catalog_origin = "live_cli_catalog"
        elif key in live_types:
            # Offline/cache/bundled dcc-types catalog: snapshot evidence, not a
            # live source of truth, so it cannot claim live_cli_catalog.
            catalog_origin = "offline_cli_catalog"
        elif key in live_list_types:
            catalog_origin = "live_instance_inventory"
        elif key in known:
            catalog_origin = (
                "bundled_skill_snapshot_only"
                if has_live_catalog
                else "bundled_skill_snapshot"
            )
        else:
            catalog_origin = "explicit_evidence"
        rows.append(
            {
                "product": key if (key in live_known or key in known) else None,
                "identity": {
                    "row_id": key,
                    "host_id": key if key in hosts or key in manifest else None,
                    "dcc_type": key
                    if (key in by_dcc or key in live_known or key in known)
                    else None,
                    "binding": "exact_identifier_only",
                },
                "category": category,
                "host_probe": host_status,
                "host_version": version(host.get("version")),
                "cached_path": path_state,
                # Current Core decisions do not inspect package installations.
                "adapter_installed": "unknown",
                "live_instances": count,
                "registered": registration,
                "healthy": readiness,
                "callable": "not_checked",
                "real_host_effect": "not_verified",
                "catalog": catalog_origin,
                "host_install": {
                    "status": "available" if installable else "not_established",
                    "version": version(definition.get("pinned_version"))
                    if installable
                    else None,
                    "requires_consent": True,
                },
            }
        )
    resolved = shutil.which(cli)
    versions = update_summary(update_report)
    installed_skill_version = (
        version(skill_version)
        if skill_version is not None
        else read_skill_version(skill_md if skill_md is not None else SKILL_MD)
    )
    # First run must check freshness on its own, without an explicitly supplied
    # release file. Fetch the official catalog once and backfill product counts
    # when the supplied release is version-only (e.g. a GitHub Release response).
    fetched_release = (
        fetch_skill_release(skill_catalog_url) if fetch_release else None
    )
    # A catalog response without a recognizable version carries no Skill
    # release identity; treat it as absent evidence and keep the full report.
    if not isinstance(fetched_release, dict) or not fetched_release:
        fetched_release = None
    elif _release_version(fetched_release) is None:
        fetched_release = None
    effective_release = (
        _merge_release_counts(skill_release, fetched_release)
        if skill_release is not None
        else fetched_release
    )
    skill = skill_summary(
        installed_version=installed_skill_version,
        products=products,
        skill_release=effective_release,
        live_dcc_types=live_types if cli_types_are_live else None,
    )
    if cli_types_are_live:
        source_of_truth = "live_cli_dcc_types"
    elif dcc_types_report is not None:
        # Offline/cache/bundled dcc-types output is not a live source of truth.
        source_of_truth = "offline_cli_catalog"
    else:
        # A live instance inventory only describes runtime status; it never
        # becomes the supported-product source of truth.
        source_of_truth = "bundled_skill_fallback"
    return {
        "schema_version": "dcc-mcp.first-run.v1",
        "read_only": True,
        "environment": {"os": os_name, "architecture": platform.machine()},
        "runtime_scope": runtime_scope,
        "cli": {
            "availability": "found" if resolved else "missing",
            "availability_scope": "selected_executable_lookup",
            **versions,
        },
        "skill": skill,
        "product_catalog": {
            "source_of_truth": source_of_truth,
            "cli_catalog_source": cli_catalog_source,
            "live_types_count": len(live_types) if cli_types_are_live else None,
            **skill["bundled_products"],
        },
        "applications": rows,
        "summary": {
            category: sum(row["category"] == category for row in rows)
            for category in (
                "available_for_discovery",
                "configuration_needed",
                "install_available",
                "unknown",
            )
        },
        "automatic_actions": [],
        "limits": [
            "no_complete_software_scan",
            "catalog_is_not_installation",
            "readiness_is_not_a_successful_call",
            "no_runtime_or_latest_claim_without_evidence",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", default="dccmcp")
    parser.add_argument("--host-report", type=Path)
    parser.add_argument("--host-manifest", type=Path)
    parser.add_argument("--decision", type=Path, action="append", default=[])
    parser.add_argument("--update-report", type=Path)
    parser.add_argument("--skill-md", type=Path)
    parser.add_argument("--skill-release", type=Path)
    parser.add_argument("--dcc-types", type=Path)
    parser.add_argument("--live-list", type=Path)
    parser.add_argument("--runtime-scope", choices=("local", "remote"), default="local")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="do not fetch the official Skill catalog; use only explicit release evidence",
    )
    parser.add_argument(
        "--skill-catalog-url",
        default=SKILL_CATALOG_URL,
        help="official catalog URL used for freshness (must be the official endpoint)",
    )
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()
    try:
        result = build_report(
            cli=args.cli,
            host_report=read_object(args.host_report) if args.host_report else None,
            host_manifest=read_object(args.host_manifest)
            if args.host_manifest
            else None,
            decisions=[read_object(path) for path in args.decision],
            update_report=read_object(args.update_report)
            if args.update_report
            else None,
            skill_md=args.skill_md,
            skill_release=read_object(args.skill_release)
            if args.skill_release
            else None,
            dcc_types_report=read_object(args.dcc_types)
            if args.dcc_types
            else None,
            live_list_report=read_object(args.live_list)
            if args.live_list
            else None,
            runtime_scope=args.runtime_scope,
            fetch_release=not args.offline,
            skill_catalog_url=args.skill_catalog_url,
        )
    except (OSError, ValueError, TypeError, KeyError):
        print(
            json.dumps(
                {
                    "schema_version": "dcc-mcp.first-run.v1",
                    "error": "invalid_or_unavailable_evidence",
                }
            )
        )
        return 2
    print(json.dumps(result, indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
