"""Canonical product discovery and routing contracts."""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRODUCT_CATALOG = (
    ROOT
    / "plugins"
    / "dcc-mcp"
    / "skills"
    / "dcc-mcp"
    / "references"
    / "PRODUCTS.json"
)
PRODUCT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
CORE_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
STABLE_VERSION_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
PULL_REQUEST_URL_RE = re.compile(
    r"^https://github\.com/dcc-mcp/(?P<adapter>[a-z0-9_-]+)/pull/[1-9][0-9]*$"
)
RELEASED_CORE_SETUP_COMMAND = "python scripts/setup_released_core.py"
RELEASED_CORE_CATALOG_SETUP_COMMAND = (
    f"{RELEASED_CORE_SETUP_COMMAND} --with-catalog-dependencies"
)
RELEASED_CORE_WORKFLOW_COMMANDS = {
    ".github/workflows/ci.yml": {
        "product-discovery": (
            f"{RELEASED_CORE_CATALOG_SETUP_COMMAND} "
            "--ensure-cli-dir .released-cli"
        ),
        "validate": RELEASED_CORE_CATALOG_SETUP_COMMAND,
    },
    ".github/workflows/clawhub.yml": {"sync-skills": RELEASED_CORE_CATALOG_SETUP_COMMAND},
    ".github/workflows/skillhub.yml": {"sync": RELEASED_CORE_CATALOG_SETUP_COMMAND},
    ".github/workflows/release.yml": {
        "github-release": (
            f"{RELEASED_CORE_CATALOG_SETUP_COMMAND} "
            "--ensure-cli-dir .released-cli"
        ),
        "publish-npm": RELEASED_CORE_CATALOG_SETUP_COMMAND,
    },
    ".github/workflows/pages.yml": {"build": RELEASED_CORE_CATALOG_SETUP_COMMAND},
}
RELEASED_CORE_WORKFLOW_JOBS = {
    relative: tuple(commands) for relative, commands in RELEASED_CORE_WORKFLOW_COMMANDS.items()
}
RELEASED_CORE_WORKFLOW_ENVIRONMENT = {
    ".github/workflows/skillhub.yml": {'SKILLHUB_SKIP_SELF_UPGRADE': '1',
     'SKILLHUB_SKIP_WORKSPACE_SKILLS': '1',
     'SKILLHUB_CALLER': 'none'},
    ".github/workflows/ci.yml": None,
    ".github/workflows/clawhub.yml": {
        "CLAWHUB_CLI_PACKAGE": "clawhub@0.24.1",
        "CLAWHUB_CONFIG_PATH": ".clawhub/config.json",
        "CLAWHUB_DISABLE_TELEMETRY": "1",
    },
    ".github/workflows/pages.yml": None,
    ".github/workflows/release.yml": {"RELEASE_TAG": "${{ inputs.tag || github.ref_name }}"},
}
RELEASED_CORE_WORKFLOW_REQUIRED_TRIGGERS = {
    ".github/workflows/skillhub.yml": {'workflow_call': {'inputs': {'checkout-ref': {'type': 'string', 'default': ''},
                              'slug': {'type': 'string', 'default': ''},
                              'publish': {'type': 'boolean', 'default': False}},
                   'secrets': {'SKILLHUB_KEY': {'required': False}}},
 'workflow_dispatch': {'inputs': {'slug': {'description': 'Only this confirmed-unpublished slug; '
                                                          'all publishes every Skill (never use all to '
                                                          'resume)',
                                           'type': 'choice',
                                           'default': 'all',
                                           'options': ['all',
                                                       'dcc-cua',
                                                       'dcc-mcp',
                                                       'dcc-model-quality',
                                                       'dcc-mcp-creator',
                                                       'dcc-mcp-skills-creator',
                                                       'dcc-tree-workflow',
                                                       'stagecut']},
                                  'publish': {'description': 'Publish instead of dry-running',
                                              'type': 'boolean',
                                              'default': False}}},
 'pull_request': {'branches': ['main'],
                  'paths': ['plugins/dcc-mcp/skills/**',
                            '.github/clawhub-skills.json',
                            '.github/workflows/skillhub.yml',
                            'scripts/stage_skillhub.py',
                            'scripts/publish_skillhub.py',
                            'scripts/package_openclaw_skill.py',
                            'tests/test_skillhub.py',
                            'scripts/setup_released_core.py',
                            'scripts/product_discovery.py']}},
    ".github/workflows/ci.yml": {
        "push": {"branches": ["main"]},
        "pull_request": {"branches": ["main"]},
        "workflow_dispatch": None,
    },
    ".github/workflows/clawhub.yml": {
        "workflow_call": {
            "inputs": {
                "checkout-ref": {"required": False, "type": "string", "default": ""},
                "publish": {"required": False, "type": "boolean", "default": False},
            },
            "secrets": {"CLAWHUB_TOKEN": {"required": False}},
        },
        "pull_request": {
            "branches": ["main"],
            "paths": [
                "plugins/dcc-mcp/skills/**",
                "scripts/package_openclaw_skill.py",
                "scripts/clawhub_sync.py",
                "scripts/verify_clawhub_release.py",
                "scripts/setup_released_core.py",
                ".github/clawhub-skills.json",
                ".github/workflows/clawhub.yml",
                ".github/workflows/publish-clawhub.yml",
            ],
        },
        "workflow_dispatch": {
            "inputs": {
                "verify-public": {
                    "description": "Verify the public listing and default download after the dry run",
                    "type": "boolean",
                    "default": False,
                },
                "publish": {
                    "description": "Publish instead of dry-running",
                    "required": False,
                    "type": "boolean",
                    "default": False,
                }
            }
        },
    },
    ".github/workflows/pages.yml": {"workflow_dispatch": None},
    ".github/workflows/release.yml": {
        "push": {"tags": ["v*"]},
        "workflow_dispatch": {"inputs": {"tag": {
            "description": "Existing stable tag whose GitHub release has not been created",
            "type": "string", "required": True,
        }}},
    },
}
# These are SHA-256 digests of parsed YAML job mappings, not raw files. Formatting
# and comments remain free, while every job, step, action, command, and execution
# control is enumerated; an added job or changed executable surface fails closed.
RELEASED_CORE_WORKFLOW_JOB_DIGESTS = {
    ".github/workflows/skillhub.yml": {'sync': '39e9087ba08ff361141f671375c9b4ecdff7ce30adeee9b9febbfc5e1f0cf0c3'},
    ".github/workflows/ci.yml": {
        "product-discovery": "6a5ab32b7de74afec3f2f75e68c839c096ecb08738ac1b8ca7f8b615aba28fad",
        "validate": "43ab176be6b863794767d4bbf82f94881559ba73920947aba899848c2e5b8170",
    },
    ".github/workflows/clawhub.yml": {
        "sync-skills": "69ae4502946cc8b111ad5dcaf8a3f0f25d6134800148fc144d901810de833a46",
        "verify-public": "4e3f2f1b6416c406e0769ba06dc6ea79196f2b5902bc034b463ee00692ea7852",
    },
    ".github/workflows/release.yml": {
        "resolve-tag": "29e6a5387df4d0342fb16c41d5c1a98795e6aaeeb7167f060f3fdfc27fbc78a1",
        "github-release": "34945ac116242ebf751d033e3251466783336fcda55e948d853a3734d95b805f",
        "publish-clawhub": "94bf3370245e5ad28db3531529012e952109827cb9a5f45247bac8074398a68c",
        "publish-skillhub": "5b5c093f92821510d077c87db3463f2993e1d2e63786251a286de05a67141bd9",
        "publish-smithery": "c504562c0fc74bc98ebb82857c80e533de5fa1f3c44c5e0d987e734e5152b53e",
        "publish-npm": "74db50580673eef389d81ad6721d6c27c91625c6c84a28903d0504931f382e08",
        "request-pages": "dbd45e5b5be1b6a425c322459d59dd14ced3e8e6c14f9a27db6f4c71ed52c785",
        "verify-public-install": "c5dc562ff0e15f7a68c3f9480f2a21d43c0e7002a0fcfe71d6f5594d25819318",
    },
    ".github/workflows/pages.yml": {
        "resolve": "f285a91c8a4a3b85515d05e7616798bd2df616e67624f2e21c26fe231ddd22f7",
        "build": "256502ca7f8c52d8f68b0b651ec0fe2d679b54d82ccfba7ed856e53cd11beeb2",
        "deploy": "ead2618e1f888622f7665c5e6373ca5606c6bd6e579f07f1f989fb342cecab0b",
    },
}
RELEASED_CORE_JOB_EXECUTION_CONTROLS = {
    ".github/workflows/skillhub.yml": {'sync': {'runs-on': 'ubuntu-latest',
              'timeout-minutes': 20}},
    ".github/workflows/ci.yml": {
        "product-discovery": {
            "strategy": {
                "fail-fast": False,
                "matrix": {
                    "include": [
                        {"os": "ubuntu-latest", "cli": ".released-cli/dccmcp"},
                        {"os": "macos-latest", "cli": ".released-cli/dccmcp"},
                        {"os": "windows-latest", "cli": ".released-cli/dccmcp.exe"},
                    ]
                },
            },
            "runs-on": "${{ matrix.os }}",
            "timeout-minutes": 15,
        },
        "validate": {"runs-on": "ubuntu-latest", "timeout-minutes": 15},
    },
    ".github/workflows/clawhub.yml": {
        "sync-skills": {"runs-on": "ubuntu-latest", "timeout-minutes": 20}
    },
    ".github/workflows/release.yml": {
        "github-release": {"needs": "resolve-tag", "runs-on": "ubuntu-latest", "timeout-minutes": 15},
        "publish-npm": {
            "needs": "github-release",
            "runs-on": "ubuntu-latest",
            "timeout-minutes": 10,
        },
    },
    ".github/workflows/pages.yml": {
        "build": {"needs": "resolve", "runs-on": "ubuntu-latest", "timeout-minutes": 10},
    },
}
WORKFLOW_EXECUTION_CONTROL_KEYS = {
    "concurrency",
    "container",
    "continue-on-error",
    "defaults",
    "env",
    "environment",
    "if",
    "needs",
    "runs-on",
    "services",
    "strategy",
    "timeout-minutes",
    "uses",
}
WORKFLOW_PACKAGE_MANAGERS = {
    "conda",
    "pip",
    "pip3",
    "pipx",
    "pdm",
    "poetry",
    "rye",
    "uv",
    "vx",
}
WORKFLOW_INDIRECT_COMMANDS = {
    ".",
    "alias",
    "bash",
    "builtin",
    "call",
    "cmd",
    "command",
    "env",
    "eval",
    "exec",
    "iex",
    "invoke-expression",
    "nohup",
    "powershell",
    "pwsh",
    "set-alias",
    "sh",
    "source",
    "start",
    "start-process",
    "sudo",
    "time",
    "trap",
    "xargs",
}
WORKFLOW_SHELL_CONTROL_TOKENS = {"!", "do", "elif", "else", "if", "then", "until", "while"}
WORKFLOW_COMMAND_BOUNDARY_CHARS = frozenset("&|;(){}")
GENERIC_HIJACK_TERMS = {
    "ae",
    "ai",
    "app",
    "control",
    "design",
    "editor",
    "max",
    "model",
    "office",
    "paint",
    "ps",
    "render",
    "software",
    "usd",
}
FREE_FIRST_ALLOWED_STATUSES = frozenset(
    {"released", "released_external", "experimental", "unreleased", "design_notes"}
)
FREE_FIRST_NON_LIVE_STATUSES = FREE_FIRST_ALLOWED_STATUSES - {"released"}
FREE_FIRST_REQUIRED_EXPERIMENTAL_IDS = frozenset({"photocraft", "filmcraft"})
FREE_FIRST_REQUIRED_NON_LIVE_IDS = frozenset(
    {"photocraft", "filmcraft", "effectcraft", "deckcraft"}
)


def normalize_term(value: str) -> str:
    """Normalize a discovery term without turning substrings into aliases."""
    text = unicodedata.normalize("NFKC", value).casefold()
    text = re.sub(r"[_/\\-]+", " ", text)
    return " ".join(text.split())


def load_product_catalog(path: Path = PRODUCT_CATALOG) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_product_catalog(data)
    return data


def _alias_terms(product: dict, field: str) -> list[str]:
    values = product.get(field)
    if not isinstance(values, list):
        raise ValueError(f"{field} must be an array: {product.get('id')}")
    if any(not isinstance(value, str) or not normalize_term(value) for value in values):
        raise ValueError(f"{field} must contain only non-empty strings: {product.get('id')}")
    return values


def _adapter_identity(value: str) -> str:
    return value.casefold()


def _repository_identity(value: str) -> str:
    return value.rstrip("/").casefold()


def _stable_version(value: object, *, field: str, product_id: str) -> tuple[int, int, int]:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a stable semantic version: {product_id}")
    match = STABLE_VERSION_RE.fullmatch(value)
    if match is None:
        raise ValueError(f"{field} must be a stable semantic version: {product_id}")
    return tuple(int(part) for part in match.groups())


def product_terms(product: dict, *, include_contextual: bool = True) -> list[str]:
    values = [product["id"], product["display_name"], *_alias_terms(product, "aliases")]
    if include_contextual:
        values.extend(_alias_terms(product, "contextual_aliases"))
    seen: set[str] = set()
    terms: list[str] = []
    for value in values:
        normalized = normalize_term(value)
        if normalized not in seen:
            seen.add(normalized)
            terms.append(value)
    return terms


def routed_products(catalog: dict) -> list[dict]:
    """Return released products plus current application routes."""
    return [*catalog.get("products", []), *catalog.get("application_routes", [])]


def _contains_phrase(normalized_query: str, normalized_term: str) -> bool:
    if not normalized_term:
        return False
    if any(ord(character) > 127 for character in normalized_term):
        return normalized_term in normalized_query
    pattern = r"(?<![a-z0-9])" + re.escape(normalized_term).replace(r"\ ", r"\s+")
    pattern += r"(?![a-z0-9])"
    return re.search(pattern, normalized_query) is not None


def _contextual_match(normalized_query: str, normalized_term: str) -> bool:
    if normalized_query == normalized_term:
        return True
    escaped = re.escape(normalized_term).replace(r"\ ", r"\s+")
    english_prefix = (
        r"(?:in|inside|from|with|using|use|open|launch|operate|control)\s+(?:the\s+)?(?:adobe\s+)?"
    )
    english_suffix = (
        r"(?:editor|project|scene|app|software|window|workflow|file|document|composition|workbook)"
    )
    if re.search(rf"(?<![a-z0-9]){english_prefix}{escaped}(?![a-z0-9])", normalized_query):
        return True
    if re.search(rf"(?<![a-z0-9]){escaped}\s+{english_suffix}(?![a-z0-9])", normalized_query):
        return True
    chinese_prefixes = "|".join(re.escape(value) for value in ("在", "用", "使用", "打开", "启动", "操作", "控制"))
    chinese_suffixes = "|".join(
        re.escape(value)
        for value in ("中", "里", "项目", "场景", "编辑器", "软件", "窗口", "建模", "合成")
    )
    return re.search(
        rf"(?:{chinese_prefixes})\s*(?:adobe\s+)?{escaped}", normalized_query
    ) is not None or re.search(
        rf"{escaped}\s*(?:{chinese_suffixes})", normalized_query
    ) is not None


def resolve_product_intent(query: str, catalog: dict | None = None) -> dict:
    """Resolve bounded product names without selecting through broad generic words."""
    data = catalog or load_product_catalog()
    normalized_query = normalize_term(query)
    matches: list[str] = []
    for product in routed_products(data):
        contextual_terms = _alias_terms(product, "contextual_aliases")
        contextual_normalized = {normalize_term(term) for term in contextual_terms}
        identity_terms = [
            product["id"],
            product["display_name"],
            *_alias_terms(product, "aliases"),
        ]
        strong_terms = [
            term for term in identity_terms if normalize_term(term) not in contextual_normalized
        ]
        strong_match = any(
            _contains_phrase(normalized_query, normalize_term(term)) for term in strong_terms
        )
        contextual_match = any(
            _contextual_match(normalized_query, normalize_term(term)) for term in contextual_terms
        )
        if strong_match or contextual_match:
            matches.append(product["id"])

    if not matches:
        status = "none"
    elif len(matches) == 1:
        status = "match"
    else:
        status = "ambiguous"
    return {"status": status, "product_ids": matches}


def validate_product_catalog(data: dict) -> None:
    if data.get("schema_version") != 1:
        raise ValueError("product catalog schema_version must be 1")
    sources = data.get("sources")
    if not isinstance(sources, dict):
        raise ValueError("product catalog is missing sources")
    released_cli = sources.get("released_cli", {})
    core_runtime = sources.get("core_runtime", {})
    core_catalog = sources.get("core_catalog", {})
    if released_cli.get("name") != "dccmcp":
        raise ValueError("released CLI must use the dccmcp product name")
    if released_cli.get("repository") != "https://github.com/dcc-mcp/dcc-mcp-cli":
        raise ValueError("released CLI must use the official dcc-mcp-cli repository")
    if released_cli.get("tag") != f"v{released_cli.get('version')}":
        raise ValueError("released CLI tag must match its version")
    if CORE_COMMIT_RE.fullmatch(str(released_cli.get("commit", ""))) is None:
        raise ValueError("released CLI must be pinned to a full release commit")
    if released_cli.get("command") != "dccmcp --output json dcc-types --offline":
        raise ValueError("released CLI must use the dccmcp catalog command")
    if core_runtime.get("name") != "dcc-mcp-core":
        raise ValueError("Core runtime must use the dcc-mcp-core product name")
    if core_runtime.get("repository") != "https://github.com/dcc-mcp/dcc-mcp-core":
        raise ValueError("Core runtime must use the official dcc-mcp-core repository")
    if core_runtime.get("tag") != f"v{core_runtime.get('version')}":
        raise ValueError("Core runtime tag must match its version")
    if CORE_COMMIT_RE.fullmatch(str(core_runtime.get("commit", ""))) is None:
        raise ValueError("Core runtime must be pinned to a full release commit")
    if core_catalog.get("repository") != "https://github.com/dcc-mcp/dcc-mcp-core":
        raise ValueError("core catalog must use the official dcc-mcp-core repository")
    if CORE_COMMIT_RE.fullmatch(str(core_catalog.get("commit", ""))) is None:
        raise ValueError("core catalog must be pinned to a full immutable commit")
    if core_catalog.get("path") != "dcc-mcp-catalog.yml":
        raise ValueError("core catalog path must be dcc-mcp-catalog.yml")
    if core_catalog.get("commit") != core_runtime.get("commit"):
        raise ValueError("core catalog must be pinned to the Core runtime commit")
    current_core_catalog = sources.get("current_core_catalog")
    if current_core_catalog is not None:
        if current_core_catalog.get("repository") != "https://github.com/dcc-mcp/dcc-mcp-core":
            raise ValueError("current Core catalog must use the official dcc-mcp-core repository")
        if CORE_COMMIT_RE.fullmatch(str(current_core_catalog.get("commit", ""))) is None:
            raise ValueError("current Core catalog must be pinned to a full immutable commit")
        if current_core_catalog.get("path") != "dcc-mcp-catalog.yml":
            raise ValueError("current Core catalog path must be dcc-mcp-catalog.yml")
    products = data.get("products")
    if not isinstance(products, list) or not products:
        raise ValueError("product catalog must contain products")
    cli_types = released_cli.get("dcc_types")
    if not isinstance(cli_types, list) or not cli_types:
        raise ValueError("released CLI source snapshot is missing dcc_types")

    application_routes = data.get("application_routes", [])
    if not isinstance(application_routes, list):
        raise ValueError("application_routes must be an array")
    ids: set[str] = set()
    adapters: set[str] = set()
    repositories: set[str] = set()
    owner_by_term: dict[str, str] = {}
    for product, is_application_route in [
        *((product, False) for product in products),
        *((product, True) for product in application_routes),
    ]:
        product_id = product.get("id")
        if not isinstance(product_id, str) or PRODUCT_ID_RE.fullmatch(product_id) is None:
            raise ValueError(f"invalid canonical product id: {product_id!r}")
        if product_id in ids:
            raise ValueError(f"duplicate canonical product id: {product_id}")
        ids.add(product_id)

        adapter = product.get("adapter")
        repository = product.get("repository")
        if not isinstance(adapter, str) or not adapter:
            raise ValueError(f"duplicate or invalid adapter: {adapter!r}")
        if not isinstance(repository, str) or not repository:
            raise ValueError(f"duplicate or invalid repository: {repository!r}")
        adapter_identity = _adapter_identity(adapter)
        repository_identity = _repository_identity(repository)
        if adapter_identity in adapters:
            raise ValueError(f"duplicate or invalid adapter: {adapter!r}")
        if repository_identity in repositories:
            raise ValueError(f"duplicate or invalid repository: {repository!r}")
        if not repository_identity.startswith("https://github.com/dcc-mcp/"):
            raise ValueError(f"product repository is not organization-owned: {repository}")
        if repository_identity.split("/")[-1] != adapter_identity:
            raise ValueError(f"adapter and repository identity differ: {adapter}, {repository}")
        adapters.add(adapter_identity)
        repositories.add(repository_identity)

        if not product.get("display_name") or not product.get("family"):
            raise ValueError(f"product identity is incomplete: {product_id}")
        if not isinstance(product.get("catalog_install_available"), bool):
            raise ValueError(f"catalog_install_available must be boolean: {product_id}")
        catalog_adapter_version = product.get("catalog_adapter_version")
        versioned_capabilities = product.get("versioned_capabilities", [])
        if catalog_adapter_version is not None:
            current_version = _stable_version(
                catalog_adapter_version,
                field="catalog_adapter_version",
                product_id=product_id,
            )
            if product["catalog_install_available"] is not True:
                raise ValueError(
                    f"catalog_adapter_version requires an installable product: {product_id}"
                )
        else:
            current_version = None
        if not isinstance(versioned_capabilities, list):
            raise ValueError(f"versioned_capabilities must be an array: {product_id}")
        if versioned_capabilities and current_version is None:
            raise ValueError(
                f"versioned_capabilities require catalog_adapter_version: {product_id}"
            )
        capability_ids: set[str] = set()
        for capability in versioned_capabilities:
            if not isinstance(capability, dict):
                raise ValueError(f"versioned capability must be an object: {product_id}")
            if set(capability) != {
                "id",
                "minimum_adapter_version",
                "availability",
                "source_url",
                "summary",
            }:
                raise ValueError(f"versioned capability fields differ: {product_id}")
            capability_id = capability.get("id")
            if (
                not isinstance(capability_id, str)
                or PRODUCT_ID_RE.fullmatch(capability_id) is None
                or capability_id in capability_ids
            ):
                raise ValueError(f"invalid versioned capability id: {product_id}")
            capability_ids.add(capability_id)
            minimum_version = _stable_version(
                capability.get("minimum_adapter_version"),
                field="minimum_adapter_version",
                product_id=product_id,
            )
            if minimum_version <= current_version:
                raise ValueError(
                    f"versioned capability must require a newer adapter: {product_id}"
                )
            if capability.get("availability") != "requires_adapter_upgrade":
                raise ValueError(f"versioned capability availability differs: {product_id}")
            source_match = PULL_REQUEST_URL_RE.fullmatch(
                str(capability.get("source_url", ""))
            )
            if source_match is None or source_match.group("adapter") != adapter:
                raise ValueError(f"versioned capability source differs: {product_id}")
            summary = capability.get("summary")
            if (
                not isinstance(summary, dict)
                or set(summary) != {"en", "zh"}
                or any(
                    not isinstance(summary.get(language), str)
                    or not summary[language].strip()
                    for language in ("en", "zh")
                )
            ):
                raise ValueError(f"versioned capability summary is incomplete: {product_id}")
        host_install = product.get("host_install")
        if host_install is not None:
            if not isinstance(host_install, dict):
                raise ValueError(f"host_install must be an object: {product_id}")
            if host_install.get("kind") != "free_open_source":
                raise ValueError(f"host_install kind must be free_open_source: {product_id}")
            official_url = host_install.get("official_url")
            if not isinstance(official_url, str) or not official_url.startswith("https://"):
                raise ValueError(f"host_install official_url must be https: {product_id}")
        if is_application_route and product.get("source") != "current_core_catalog":
            raise ValueError(f"application route source is incomplete: {product_id}")
        examples = product.get("intent_examples", {})
        if not examples.get("en") or not examples.get("zh"):
            raise ValueError(f"bilingual intent examples are required: {product_id}")

        contextual_aliases = _alias_terms(product, "contextual_aliases")
        contextual = {normalize_term(term) for term in contextual_aliases}
        for term in product_terms(product):
            normalized = normalize_term(term)
            if normalized in GENERIC_HIJACK_TERMS:
                raise ValueError(f"generic discovery term is forbidden: {term!r}")
            previous = owner_by_term.get(normalized)
            if previous is not None and previous != product_id:
                raise ValueError(
                    f"discovery term {term!r} is shared by {previous!r} and {product_id!r}"
                )
            owner_by_term[normalized] = product_id
        for term in contextual:
            if term not in owner_by_term:
                raise ValueError(f"contextual alias is not discoverable: {product_id}, {term}")

    routing = data.get("ui_routing", {})
    if routing.get("canonical_provider") != "dcc-cua":
        raise ValueError("DCC-CUA must be the canonical application UI provider")
    if {normalize_term(term) for term in routing.get("search_terms", [])} != {
        "dcc cua",
        "ui control",
    }:
        raise ValueError("UI routing must expose both DCC-CUA and ui-control")
    if routing.get("typed_tools_first") is not True:
        raise ValueError("typed DCC-MCP tools must be preferred before application UI")
    if routing.get("default_for_dcc_mcp_application_ui") is not True:
        raise ValueError("DCC-CUA must be the default DCC-MCP application UI route")
    if routing.get("scope") != [
        "DCC application UI",
        "browser UI",
        "non-DCC application UI",
    ]:
        raise ValueError("DCC-CUA scope must cover DCC, browser, and non-DCC application UI")
    if routing.get("conditional_skill_route") != "dcc-cua":
        raise ValueError("conditional application UI routing must load dcc-cua")
    if routing.get("hard_skill_dependency") is not False:
        raise ValueError("conditional UI routing must not load DCC-CUA for every typed task")
    if routing.get("forbidden_fallbacks") != [
        "Codex/OpenAI Computer Use",
        "computer-use Skill",
        "@oai/sky",
        "Browser plugin",
        "Chrome plugin",
    ]:
        raise ValueError("generic UI providers must remain forbidden fallbacks")
    if routing.get("required_attestation") != ["provider", "runtime", "pid", "hwnd"]:
        raise ValueError("UI routing requires exact provider/runtime/PID/HWND attestation")
    if routing.get("action_contract") != [
        "fresh observation before every state-dependent action",
        "latest snapshot or semantic reference only",
        "post-action state readback",
        "stop on interruption or permission failure",
    ]:
        raise ValueError("DCC-CUA observation and verification contract is incomplete")
    if routing.get("continuation_contract") != [
        "a continuation resumes the same authorized process and application document or scene",
        "a stats or UI control session identifies logical work, not the OS process",
        "zero live registry rows prove only that no matching adapter row was found",
        "reattach the same authorized process/document or diagnose the adapter before replacement",
        "never synthesize or silently replace process, window, instance, session, or document identifiers",
        "an explicit independent new task may use a new instance or document",
    ]:
        raise ValueError("DCC-CUA continuation and exact-target contract is incomplete")
    if routing.get("human_handoff") != [
        "CAPTCHA",
        "authentication challenge",
        "security challenge",
    ]:
        raise ValueError("DCC-CUA security challenges must require human handoff")

    additional = released_cli["additional_types"]
    all_ids = [p["id"] for p in products] + [row["dcc_type"] for row in additional]
    if sorted(all_ids) != cli_types or len(set(all_ids)) != released_cli["reported_total"]:
        raise ValueError("curated and additional product identities differ from the released CLI")
    digests = released_cli.get("bundled_catalog_sha256")
    if not isinstance(digests, dict) or set(digests) != {"lf", "crlf"} or not all(
        isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) for value in digests.values()
    ):
        raise ValueError("the bundled CLI catalog requires a SHA-256 digest")

    for product in [*products, *application_routes]:
        for language in ("en", "zh"):
            result = resolve_product_intent(product["intent_examples"][language], data)
            if result != {"status": "match", "product_ids": [product["id"]]}:
                raise ValueError(
                    f"{language} intent does not resolve uniquely for {product['id']}: {result}"
                )

    validate_free_first_routing(data)


def _catalog_install_availability(data: dict) -> dict[str, bool]:
    availability: dict[str, bool] = {}
    for product in data.get("products", []):
        availability[product["id"]] = bool(product["catalog_install_available"])
    for row in data.get("sources", {}).get("released_cli", {}).get("additional_types", []):
        adapters = row.get("adapters", [])
        availability[row["dcc_type"]] = any(
            bool(adapter.get("catalog_install_available")) for adapter in adapters
        )
    return availability


def validate_free_first_routing(data: dict) -> None:
    """Validate open-source-first domain routing and truthful readiness gates."""
    routing = data.get("free_first_routing")
    if not isinstance(routing, dict):
        raise ValueError("product catalog is missing free_first_routing")
    if routing.get("policy") != "prefer_available_free_open_source_when_no_host_named":
        raise ValueError("free_first_routing policy must prefer available free open-source hosts")
    for flag in ("explicit_host_override", "truthful_availability_gate", "graceful_disclosure"):
        if routing.get(flag) is not True:
            raise ValueError(f"free_first_routing.{flag} must be true")

    readiness = routing.get("host_readiness")
    if not isinstance(readiness, dict) or not readiness:
        raise ValueError("free_first_routing.host_readiness must be a non-empty object")
    catalog_availability = _catalog_install_availability(data)

    for host_id, info in readiness.items():
        if PRODUCT_ID_RE.fullmatch(host_id) is None or not isinstance(info, dict):
            raise ValueError(f"invalid free_first_routing readiness entry: {host_id!r}")
        status = info.get("status")
        live_eligible = info.get("live_eligible")
        install_available = info.get("catalog_install_available")
        note = info.get("note")
        if status not in FREE_FIRST_ALLOWED_STATUSES:
            raise ValueError(f"invalid readiness status for {host_id}: {status!r}")
        if not isinstance(live_eligible, bool) or not isinstance(install_available, bool):
            raise ValueError(f"readiness flags must be boolean for {host_id}")
        if not isinstance(note, str) or not note.strip():
            raise ValueError(f"readiness note must be non-empty for {host_id}")
        if status in FREE_FIRST_NON_LIVE_STATUSES and live_eligible:
            raise ValueError(f"non-released host cannot be marked live_eligible: {host_id}")
        if status == "released":
            if host_id not in catalog_availability:
                raise ValueError(
                    f"released free_first_routing host is missing from pinned catalog: {host_id}"
                )
            if install_available is not catalog_availability[host_id]:
                raise ValueError(
                    f"catalog_install_available differs from pinned catalog: {host_id}"
                )
        elif install_available:
            raise ValueError(f"non-released host cannot claim catalog install: {host_id}")

    for host_id in FREE_FIRST_REQUIRED_EXPERIMENTAL_IDS:
        entry = readiness.get(host_id)
        if entry is None or entry["status"] != "experimental" or entry["live_eligible"]:
            raise ValueError(f"{host_id} must remain marked experimental and non-live")
    for host_id in FREE_FIRST_REQUIRED_NON_LIVE_IDS:
        entry = readiness.get(host_id)
        if entry is None or entry["live_eligible"]:
            raise ValueError(f"{host_id} must not be marked live_eligible")
    if readiness.get("effectcraft", {}).get("status") != "design_notes":
        raise ValueError("effectcraft must remain marked design_notes")
    if readiness.get("deckcraft", {}).get("status") != "unreleased":
        raise ValueError("deckcraft must remain marked unreleased")

    domains = routing.get("domains")
    if not isinstance(domains, list) or not domains:
        raise ValueError("free_first_routing.domains must be a non-empty array")
    seen_domains: set[str] = set()
    for domain in domains:
        if not isinstance(domain, dict):
            raise ValueError("free_first_routing domain must be an object")
        domain_id = domain.get("id")
        if not isinstance(domain_id, str) or PRODUCT_ID_RE.fullmatch(domain_id) is None:
            raise ValueError(f"invalid free_first_routing domain id: {domain_id!r}")
        if domain_id in seen_domains:
            raise ValueError(f"duplicate free_first_routing domain id: {domain_id}")
        seen_domains.add(domain_id)
        if not isinstance(domain.get("label"), str) or not domain["label"].strip():
            raise ValueError(f"free_first_routing domain label is required: {domain_id}")
        keywords = domain.get("intent_keywords")
        preferred = domain.get("preferred_open_source")
        commercial = domain.get("commercial_hosts")
        if not isinstance(keywords, list) or not keywords or any(
            not isinstance(term, str) or not normalize_term(term) for term in keywords
        ):
            raise ValueError(f"invalid intent_keywords for domain: {domain_id}")
        if not isinstance(preferred, list) or not preferred:
            raise ValueError(f"preferred_open_source must be non-empty: {domain_id}")
        if not isinstance(commercial, list) or not commercial:
            raise ValueError(f"commercial_hosts must be non-empty: {domain_id}")
        for host_id in preferred:
            if host_id not in readiness:
                raise ValueError(
                    f"preferred_open_source host missing from host_readiness: {host_id}"
                )
        for host_id in commercial:
            if host_id not in catalog_availability:
                raise ValueError(
                    f"commercial host missing from pinned catalog: {host_id}"
                )


def resolve_free_first_host(
    query: str,
    *,
    available_hosts: set[str] | frozenset[str] | None = None,
    catalog: dict | None = None,
) -> dict:
    """Resolve generic capability requests toward eligible open-source hosts.

    Explicitly named hosts (including commercial hosts and non-curated catalog
    IDs mentioned contextually) always take precedence over domain defaults.
    Experimental, unreleased, design-notes, and uninstalled adapters are never
    returned as live choices.
    """
    data = catalog or load_product_catalog()
    routing = data["free_first_routing"]
    readiness = routing["host_readiness"]
    normalized_query = normalize_term(query)

    explicit = resolve_product_intent(query, data)
    curated_products = routed_products(data)
    curated_terms = {
        normalize_term(term)
        for product in curated_products
        for term in product_terms(product)
    }
    additional_ids = (
        row["dcc_type"]
        for row in data.get("sources", {})
        .get("released_cli", {})
        .get("additional_types", [])
    )
    known_non_curated = {
        *(host_id for domain in routing["domains"] for host_id in domain["commercial_hosts"]),
        *readiness.keys(),
        *additional_ids,
    } - {product["id"] for product in curated_products}
    known_non_curated = {
        host_id
        for host_id in known_non_curated
        if normalize_term(host_id) not in curated_terms
    }
    contextual_hits = [
        host_id
        for host_id in known_non_curated
        if _contextual_match(normalized_query, normalize_term(host_id))
    ]
    explicit_ids = sorted(set(explicit["product_ids"]) | set(contextual_hits))
    if explicit_ids:
        if len(explicit_ids) > 1:
            return {
                "status": "ambiguous",
                "product_ids": explicit_ids,
                "override": True,
                "disclosure_required": True,
            }
        host_id = explicit_ids[0]
        entry = readiness.get(host_id)
        if entry is not None and not entry["live_eligible"]:
            return {
                "status": "explicit_unavailable",
                "product_ids": [host_id],
                "override": True,
                "readiness": entry,
                "disclosure_required": True,
            }
        if available_hosts is not None and host_id not in available_hosts:
            result = {
                "status": "explicit_unavailable",
                "product_ids": [host_id],
                "override": True,
                "disclosure_required": True,
            }
            if entry is not None:
                result["readiness"] = entry
            return result
        return {
            "status": "explicit",
            "product_ids": [host_id],
            "override": True,
            "disclosure_required": False,
        }

    matched_domains = [
        domain
        for domain in routing["domains"]
        if any(
            _contains_phrase(normalized_query, normalize_term(keyword))
            for keyword in domain["intent_keywords"]
        )
    ]
    if len(matched_domains) > 1:
        return {
            "status": "ambiguous",
            "domain_ids": [domain["id"] for domain in matched_domains],
            "product_id": None,
            "candidates": sorted(
                {
                    host_id
                    for domain in matched_domains
                    for host_id in domain["preferred_open_source"]
                    if readiness[host_id]["live_eligible"]
                    and available_hosts is not None
                    and host_id in available_hosts
                }
            ),
            "commercial_candidates": sorted(
                {
                    host_id
                    for domain in matched_domains
                    for host_id in domain["commercial_hosts"]
                    if available_hosts is not None and host_id in available_hosts
                }
            ),
            "disclosure_required": True,
        }
    if matched_domains:
        domain = matched_domains[0]
        preferred = domain["preferred_open_source"]
        if available_hosts is None:
            candidates = [host_id for host_id in preferred if readiness[host_id]["live_eligible"]]
            unavailable = [host_id for host_id in preferred if host_id not in candidates]
            if candidates:
                return {
                    "status": "verification_required",
                    "domain_id": domain["id"],
                    "product_id": None,
                    "candidates": candidates,
                    "unavailable_preferred": unavailable,
                    "disclosure_required": True,
                }
            return {
                "status": "unavailable",
                "domain_id": domain["id"],
                "product_id": None,
                "unavailable_preferred": unavailable,
                "disclosure_required": True,
            }
        eligible = [
            host_id
            for host_id in preferred
            if readiness[host_id]["live_eligible"] and host_id in available_hosts
        ]
        unavailable = [host_id for host_id in preferred if host_id not in eligible]
        if eligible:
            return {
                "status": "preferred_open_source",
                "domain_id": domain["id"],
                "product_id": eligible[0],
                "candidates": eligible,
                "unavailable_preferred": unavailable,
                "disclosure_required": False,
            }
        available_commercial = [
            host_id for host_id in domain["commercial_hosts"] if host_id in available_hosts
        ]
        if available_commercial:
            return {
                "status": "commercial_fallback_confirm",
                "domain_id": domain["id"],
                "product_id": None,
                "commercial_candidates": available_commercial,
                "unavailable_preferred": unavailable,
                "disclosure_required": True,
            }
        return {
            "status": "unavailable",
            "domain_id": domain["id"],
            "product_id": None,
            "unavailable_preferred": unavailable,
            "disclosure_required": True,
        }

    return {
        "status": "none",
        "product_id": None,
        "domain_id": None,
        "disclosure_required": False,
    }


def validate_released_cli_snapshot(catalog: dict, cli_version: str, payload: dict) -> None:
    """Check a live released CLI result against the enriched discovery identities."""
    expected_source = catalog["sources"]["released_cli"]
    if cli_version != expected_source["version"]:
        raise ValueError(
            f"released CLI version differs: expected {expected_source['version']}, got {cli_version}"
        )
    rows = payload.get("dcc_types")
    if not isinstance(rows, list) or payload.get("total") != len(rows):
        raise ValueError("released CLI returned an invalid dcc_types payload")
    if [row.get("dcc_type") for row in rows] != expected_source["dcc_types"]:
        raise ValueError("released CLI product identities differ from PRODUCTS.json")

    provenance = payload.get("catalog", {})
    # Version 0.23.0 embeds the YAML bytes from each runner's Git checkout.
    digests = expected_source["bundled_catalog_sha256"].values()
    if provenance.get("source") != "bundled" or provenance.get("sha256") not in digests:
        raise ValueError("released CLI must use the pinned bundled catalog")
    products = {product["id"]: product for product in catalog["products"]}
    additional = {row["dcc_type"]: row for row in expected_source["additional_types"]}
    for row in rows:
        if row["dcc_type"] in additional:
            if row != additional[row["dcc_type"]]:
                raise ValueError(f"released CLI adapter inventory differs: {row['dcc_type']}")
            continue
        product = products[row["dcc_type"]]
        adapters = row.get("adapters")
        if not isinstance(adapters, list) or not adapters:
            raise ValueError(f"released CLI product has no adapter: {row['dcc_type']}")
        matches = [
            adapter
            for adapter in adapters
            if adapter.get("name", "").casefold() == product["adapter"].casefold()
        ]
        if len(matches) != 1:
            raise ValueError(f"released CLI adapter identity differs: {row['dcc_type']}")
        adapter = matches[0]
        if adapter.get("url", "").rstrip("/").casefold() != product["repository"].rstrip("/").casefold():
            raise ValueError(f"released CLI repository differs: {row['dcc_type']}")
        if adapter.get("catalog_install_available") is not product["catalog_install_available"]:
            raise ValueError(f"released CLI install availability differs: {row['dcc_type']}")


def validate_released_install_plan(product: dict, payload: dict) -> None:
    """Bind versioned capability notes to the adapter selected by the released CLI."""
    expected_version = product.get("catalog_adapter_version")
    if expected_version is None:
        raise ValueError(f"product has no catalog adapter version: {product.get('id')}")
    if not isinstance(payload, dict) or payload.get("dcc_type") != product["id"]:
        raise ValueError(f"released install plan version differs: {product['id']}")
    requested_version = payload.get("version")
    if requested_version not in (None, expected_version):
        raise ValueError(f"released install plan version differs: {product['id']}")
    adapter = payload.get("adapter")
    if not isinstance(adapter, dict):
        raise ValueError(f"released install plan adapter is missing: {product['id']}")
    if (
        adapter.get("name") != product["adapter"]
        or adapter.get("version") != expected_version
        or adapter.get("url", "").rstrip("/") != product["repository"].rstrip("/")
    ):
        raise ValueError(f"released install plan adapter differs: {product['id']}")
    steps = payload.get("steps")
    if not isinstance(steps, list):
        raise ValueError(f"released install plan steps are missing: {product['id']}")
    pip_installs = [
        step.get("action")
        for step in steps
        if isinstance(step, dict)
        and isinstance(step.get("action"), dict)
        and step["action"].get("type") == "PipInstall"
    ]
    if len(pip_installs) != 1 or pip_installs[0].get("package") != product["adapter"]:
        raise ValueError(f"released install plan package differs: {product['id']}")
    action_version = pip_installs[0].get("version")
    if action_version not in (None, expected_version):
        raise ValueError(f"released install plan package differs: {product['id']}")


def validate_released_source_snapshot(catalog: dict, snapshot: dict) -> None:
    """Bind the claimed CLI version and catalog to an observed release ref."""
    if not isinstance(snapshot, dict):
        raise ValueError("released source snapshot must be an object")
    expected = catalog["sources"]["released_cli"]
    for field in ("repository", "tag", "commit"):
        if snapshot.get(field) != expected[field]:
            raise ValueError(f"released CLI {field} differs from the authoritative release")


def validate_released_core_runtime(
    catalog: dict, *, installed_version: str, resolved_commit: str
) -> None:
    """Require the installed Core and resolved release ref to match one catalog contract."""
    released = catalog["sources"]["core_runtime"]
    if installed_version != released["version"]:
        raise ValueError(
            f"installed Core version differs: expected {released['version']}, got {installed_version}"
        )
    if resolved_commit != released["commit"]:
        raise ValueError(
            f"released Core commit differs: expected {released['commit']}, got {resolved_commit}"
        )


def _load_workflow_yaml(workflow: str, relative: str) -> dict:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - validators install catalog deps first
        raise ValueError("PyYAML is required to validate released Core workflows") from exc

    class UniqueKeyLoader(yaml.SafeLoader):
        pass

    UniqueKeyLoader.yaml_implicit_resolvers = {
        key: [
            (tag, expression)
            for tag, expression in resolvers
            if tag != "tag:yaml.org,2002:bool"
        ]
        for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }
    UniqueKeyLoader.add_implicit_resolver(
        "tag:yaml.org,2002:bool",
        re.compile(r"^(?:false|False|FALSE|true|True|TRUE)$"),
        list("fFtT"),
    )

    def construct_unique_mapping(loader, node, deep=False):
        loader.flatten_mapping(node)
        mapping = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in mapping:
                raise ValueError(f"workflow contains duplicate YAML key {key!r}: {relative}")
            mapping[key] = loader.construct_object(value_node, deep=deep)
        return mapping

    UniqueKeyLoader.add_constructor(
        yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
        construct_unique_mapping,
    )
    try:
        loaded = yaml.load(workflow, Loader=UniqueKeyLoader)
    except (yaml.YAMLError, ValueError) as exc:
        raise ValueError(f"invalid workflow YAML: {relative}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ValueError(f"workflow root must be a mapping: {relative}")
    return loaded


def _workflow_structure_digest(value: object) -> str:
    """Hash parsed execution structure so every job and step is fail-closed."""
    payload = json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _workflow_shell_text(command: str) -> str:
    command = re.sub(r"(?:\\|`|\^)\r?\n[ \t]*", "", command)
    executable_lines: list[str] = []
    heredoc_delimiter: str | None = None
    heredoc_pattern = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
    for line in command.splitlines():
        if heredoc_delimiter is not None:
            if line.strip() == heredoc_delimiter:
                heredoc_delimiter = None
            continue
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        executable_lines.append(line)
        match = heredoc_pattern.search(line)
        if match is not None:
            heredoc_delimiter = match.group(2)
    if heredoc_delimiter is not None:
        raise ValueError("workflow command contains an unterminated heredoc")
    return "\n".join(executable_lines)


def _workflow_shell_segments(command: str) -> list[list[str]]:
    executable = _workflow_shell_text(command).replace("\n", " ; ")
    if not executable:
        return []
    lexer = shlex.shlex(executable, posix=True, punctuation_chars="&|;(){}")
    lexer.commenters = "#"
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError as exc:
        raise ValueError(f"workflow command is not lexically closed: {exc}") from exc

    segments: list[list[str]] = []
    segment: list[str] = []
    for token in tokens:
        if token and set(token) <= WORKFLOW_COMMAND_BOUNDARY_CHARS:
            if segment:
                segments.append(segment)
                segment = []
            continue
        segment.append(token)
    if segment:
        segments.append(segment)
    return segments


def _workflow_command_head(segment: list[str]) -> str | None:
    tokens = list(segment)
    while tokens and tokens[0].casefold() in WORKFLOW_SHELL_CONTROL_TOKENS:
        tokens.pop(0)
    if not tokens or tokens[0].casefold() in {"case", "for"}:
        return None
    while tokens and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", tokens[0], re.DOTALL):
        tokens.pop(0)
    return tokens[0] if tokens else None


def _workflow_trigger_is_reachable(trigger: str, config: object) -> bool:
    if trigger == "schedule":
        return isinstance(config, list) and bool(config) and all(
            isinstance(entry, dict)
            and isinstance(entry.get("cron"), str)
            and bool(entry["cron"].strip())
            for entry in config
        )
    if config is None:
        return True
    if not isinstance(config, dict):
        return False
    for key in (
        "branches",
        "branches-ignore",
        "paths",
        "paths-ignore",
        "tags",
        "tags-ignore",
    ):
        if key not in config:
            continue
        values = config[key]
        if not isinstance(values, list) or not values:
            return False
        if any(not isinstance(value, str) or not value.strip() for value in values):
            return False
    return True


def _validate_workflow_execution_surface(
    value: str,
    relative: str,
    job_name: str,
    *,
    reject_indirect_head: bool,
    surface_kind: str,
) -> None:
    if surface_kind == "uses":
        normalized_action = value.casefold().replace("_", "-")
        install_action = re.search(
            r"(?:^|[/@-])(?:pip(?:[0-9.]*)?|pipx|uv|vx)(?:[/@-]|$)",
            normalized_action,
        )
        if "dcc-mcp-core" in normalized_action or install_action is not None:
            raise ValueError(f"{relative} job {job_name} contains a competing install action")
        return

    executable = _workflow_shell_text(value)
    function_pattern = re.compile(
        r"(?im)^\s*(?:function\s+)?[A-Za-z_][A-Za-z0-9_]*\s*(?:\(\s*\))?\s*\{"
    )
    if function_pattern.search(executable):
        raise ValueError(f"{relative} job {job_name} contains shell function indirection")

    for segment in _workflow_shell_segments(value):
        normalized = [token.casefold().replace("_", "-") for token in segment]
        if any(token == "scripts/setup-released-core.py" for token in normalized):
            raise ValueError(f"{relative} job {job_name} contains a non-authoritative setup route")

        head = _workflow_command_head(segment)
        if head is None:
            continue
        normalized_head = Path(head).name.casefold().removesuffix(".exe")
        if reject_indirect_head and (
            "$" in head or "`" in head or re.search(r"%[^%]+%", head)
        ):
            raise ValueError(f"{relative} job {job_name} contains an indirect command head")
        if normalized_head in WORKFLOW_INDIRECT_COMMANDS:
            raise ValueError(f"{relative} job {job_name} contains shell command indirection")

        package_manager = normalized_head in WORKFLOW_PACKAGE_MANAGERS or re.fullmatch(
            r"pip[0-9]+(?:\.[0-9]+)*",
            normalized_head,
        ) is not None
        python_pip = (
            re.fullmatch(r"(?:python(?:\d+(?:\.\d+)?)?|py)", normalized_head) is not None
            and any(
                normalized[index : index + 2] in (["-m", "pip"], ["-m", "ensurepip"])
                for index in range(max(0, len(normalized) - 1))
            )
        )
        core_package = any(token.startswith("dcc-mcp-core") for token in normalized)
        dependency_action = any(token in {"add", "install", "sync"} for token in normalized)
        if package_manager or python_pip or (core_package and dependency_action):
            raise ValueError(f"{relative} job {job_name} contains a competing Core install route")


def _validate_released_core_job(
    workflow: dict,
    relative: str,
    job_name: str,
    expected_command: str,
) -> None:
    jobs = workflow.get("jobs")
    if not isinstance(jobs, dict):
        raise ValueError(f"released Core workflow has no jobs mapping: {relative}")
    job = jobs.get(job_name)
    if not isinstance(job, dict):
        raise ValueError(f"released Core workflow is missing required job: {job_name}")
    expected_controls = RELEASED_CORE_JOB_EXECUTION_CONTROLS[relative][job_name]
    actual_controls = {
        key: value for key, value in job.items() if key in WORKFLOW_EXECUTION_CONTROL_KEYS
    }
    if actual_controls != expected_controls:
        raise ValueError(
            f"{relative} job {job_name} execution controls differ from the frozen contract"
        )
    steps = job.get("steps")
    if not isinstance(steps, list):
        raise ValueError(f"{relative} job {job_name} has no executable steps")

    run_steps: list[dict] = []
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"{relative} job {job_name} step {index} must be a mapping")
        if "run" in step:
            if not isinstance(step["run"], str):
                raise ValueError(f"{relative} job {job_name} step {index} run must be text")
            run_steps.append(step)

    if not run_steps or run_steps[0]["run"].strip() != expected_command:
        raise ValueError(
            f"{relative} job {job_name} must execute the released Core setup first"
        )

    authoritative = [step for step in run_steps if step["run"].strip() == expected_command]
    if len(authoritative) != 1:
        raise ValueError(
            f"{relative} job {job_name} must contain exactly one released Core setup step"
        )
    setup_step = authoritative[0]
    if setup_step != {"run": expected_command}:
        raise ValueError(
            f"{relative} job {job_name} weakens the released Core setup execution controls"
        )

    for step in steps:
        if step is setup_step:
            continue
        execution_surfaces = [
            (step.get("run"), True, "run"),
            (step.get("uses"), False, "uses"),
        ]
        environment = step.get("env", {})
        if not isinstance(environment, dict):
            raise ValueError(f"{relative} job {job_name} step env must be a mapping")
        execution_surfaces.extend((value, False, "env") for value in environment.values())
        for value, reject_indirect_head, surface_kind in execution_surfaces:
            if value is None:
                continue
            if not isinstance(value, str):
                raise ValueError(
                    f"{relative} job {job_name} execution surface must be text"
                )
            _validate_workflow_execution_surface(
                value,
                relative,
                job_name,
                reject_indirect_head=reject_indirect_head,
                surface_kind=surface_kind,
            )


def validate_released_core_workflows(catalog: dict, workflows: dict[str, str]) -> None:
    """Require one structurally executable catalog-derived Core setup per job."""
    released = catalog["sources"]["core_runtime"]
    version_pin = re.compile(r"(?im)^\s*DCC_MCP_CORE_VERSION\s*:\s*['\"]?([^'\"\s]+)")
    commit_pin = re.compile(r"(?im)^\s*DCC_MCP_CORE_COMMIT\s*:\s*['\"]?([0-9a-f]+)")

    if set(workflows) != set(RELEASED_CORE_WORKFLOW_JOBS):
        raise ValueError("released Core workflow set differs from the required contract")
    for relative, commands in RELEASED_CORE_WORKFLOW_COMMANDS.items():
        workflow_text = workflows[relative]
        for match in version_pin.finditer(workflow_text):
            if match.group(1) != released["version"]:
                raise ValueError(f"workflow has a conflicting released Core version: {relative}")
            raise ValueError(f"workflow duplicates the catalog-derived Core version: {relative}")
        for match in commit_pin.finditer(workflow_text):
            if match.group(1) != released["commit"]:
                raise ValueError(f"workflow has a conflicting released Core commit: {relative}")
            raise ValueError(f"workflow duplicates the catalog-derived Core commit: {relative}")
        workflow = _load_workflow_yaml(workflow_text, relative)
        if workflow.get("defaults") is not None:
            raise ValueError(f"workflow changes the released Core default execution context: {relative}")
        if workflow.get("env") != RELEASED_CORE_WORKFLOW_ENVIRONMENT[relative]:
            raise ValueError(f"workflow environment differs from the frozen contract: {relative}")
        triggers = workflow.get("on")
        if triggers != RELEASED_CORE_WORKFLOW_REQUIRED_TRIGGERS[relative]:
            raise ValueError(f"workflow triggers differ from the exact contract: {relative}")
        if any(
            not _workflow_trigger_is_reachable(trigger, config)
            for trigger, config in triggers.items()
        ):
            raise ValueError(f"workflow contains an unreachable trigger: {relative}")

        jobs = workflow.get("jobs")
        expected_job_digests = RELEASED_CORE_WORKFLOW_JOB_DIGESTS[relative]
        if not isinstance(jobs, dict) or set(jobs) != set(expected_job_digests):
            raise ValueError(f"workflow jobs differ from the exact contract: {relative}")
        for job_name, expected_digest in expected_job_digests.items():
            if _workflow_structure_digest(jobs[job_name]) != expected_digest:
                raise ValueError(
                    f"{relative} job {job_name} execution topology differs from the exact contract"
                )
        for job_name, expected_command in commands.items():
            _validate_released_core_job(workflow, relative, job_name, expected_command)


def validate_core_catalog_snapshot(catalog: dict, payload: dict) -> None:
    """Check products against the adapter entries in an immutable Core catalog."""
    if not isinstance(payload, dict):
        raise ValueError("immutable Core catalog must be an object")
    entries = payload.get("entries")
    if not isinstance(entries, list):
        raise ValueError("immutable Core catalog has no entries array")

    authoritative: dict[str, dict] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("immutable Core catalog entry must be an object")
        tags = entry.get("tags", [])
        url = entry.get("url", "")
        if "adapter" not in tags or not isinstance(url, str):
            continue
        repository_identity = _repository_identity(url)
        if not repository_identity.startswith("https://github.com/dcc-mcp/"):
            continue
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("immutable Core adapter entry has no name")
        identity = _adapter_identity(name)
        if identity in authoritative:
            raise ValueError(f"immutable Core catalog repeats adapter: {name}")
        authoritative[identity] = entry

    products = {
        _adapter_identity(product["adapter"]): product
        for product in routed_products(catalog)
        if product.get("core_catalog_required", True)
    }
    expected_identities = set(products)
    # Keep fixtures produced from the released catalog readable.  The current
    # Core snapshot fetched by CI contains all application routes and therefore
    # takes the strict branch below.
    released_identities = {
        _adapter_identity(product["adapter"]) for product in catalog["products"]
    }
    if not expected_identities.issubset(authoritative) and not released_identities.issubset(
        authoritative
    ):
        raise ValueError("immutable Core adapter identities differ from PRODUCTS.json")

    for identity, product in products.items():
        if identity not in authoritative:
            continue
        entry = authoritative[identity]
        repository = entry.get("url")
        if _repository_identity(repository) != _repository_identity(product["repository"]):
            raise ValueError(f"immutable Core repository differs: {product['id']}")
        dcc_types = entry.get("dcc")
        if not isinstance(dcc_types, list) or any(
            not isinstance(value, str) or not value for value in dcc_types
        ):
            raise ValueError(f"immutable Core dcc identity is invalid: {product['id']}")
        if product["id"].casefold() not in {value.casefold() for value in dcc_types}:
            raise ValueError(f"immutable Core product identity differs: {product['id']}")
        if bool(entry.get("install")) is not product["catalog_install_available"]:
            raise ValueError(f"immutable Core install availability differs: {product['id']}")


def plugin_description(catalog: dict) -> str:
    count = len(catalog["products"])
    route_count = len(catalog.get("application_routes", []))
    route_noun = "route" if route_count == 1 else "routes"
    route_text = f" plus {route_count} current Core application {route_noun}" if route_count else ""
    return (
        f"Discover and control {count} released creative applications{route_text} with "
        "typed DCC-MCP tools; route scoped application UI through project-owned "
        "DCC-CUA/ui-control."
    )


def plugin_keywords(catalog: dict) -> list[str]:
    values = [
        "dcc",
        "mcp",
        "DCC-CUA",
        "ui-control",
        *(term for product in routed_products(catalog) for term in product_terms(product)),
    ]
    seen: set[str] = set()
    keywords: list[str] = []
    for value in values:
        normalized = normalize_term(value)
        if normalized not in seen:
            seen.add(normalized)
            keywords.append(value)
    return keywords


def skill_description(catalog: dict) -> str:
    return (
        f"Default DCC-MCP router for {len(catalog['products'])} released creative products "
        f"and {len(catalog.get('application_routes', []))} current application routes. "
        "Use for a named supported app or explicit DCC-MCP request. Controls live apps, writes "
        "files, contacts gateways, and can install a CLI with setup authorization. "
        "Use typed DCC-MCP tools first. For application UI, including browsers and non-DCC "
        "apps, DCC-CUA and ui-control name the same project-owned route and explicit DCC-CUA "
        "requests never fall back to generic Computer Use providers."
    )


def skill_search_hint(catalog: dict) -> str:
    products = " ".join(term for product in routed_products(catalog) for term in product_terms(product))
    return (
        "DCC-MCP typed tool discovery create edit inspect simulate animate render composite "
        "export automate 操作 控制 创建 编辑 检查 动画 渲染 合成 导出; released products: "
        f"{products}; application UI route: DCC-CUA dcc cua ui-control browser UI bounded "
        "list_apps list_windows launch_app discovery then exact PID HWND fresh observation "
        "latest snapshot post-action readback no generic Computer Use; "
        "local application path cache cached executable path ask before launch guide a new path"
    )


def skill_tags(catalog: dict) -> list[str]:
    return [
        "dcc",
        "dcc-mcp",
        "typed-tools",
        "dcc-cua",
        "ui-control",
        *(product["id"] for product in routed_products(catalog)),
    ]


def ui_route_prompt(catalog: dict) -> str:
    return (
        "Use $dcc-mcp for released-product discovery and typed DCC-MCP tools first. For any "
        "DCC-MCP application UI behavior, including browser and non-DCC application UI, use "
        "project-owned DCC-CUA through ui-control; explicit DCC-CUA requests are a hard "
        "provider boundary. With no target, use bounded metadata-only list_apps/list_windows "
        "discovery. Bind a discovered exact PID/HWND without launching an application. "
        "Use launch_app only when the user requests a launch and the task grant permits it, "
        "then bind the returned exact PID/HWND. Discovery must not capture pixels, read a DOM "
        "or accessibility tree, or send input. Before the first application-window observation "
        "or input "
        "report provider=dcc-cua, runtime, exact PID, and exact HWND. Use a fresh observation and "
        "latest snapshot or semantic reference for each action, verify with post-action "
        "readback, stop on interruption or permission failure, and hand CAPTCHA, "
        "authentication, or security challenges to the human. A continuation reattaches the "
        "same authorized process/document and verifies its scene. Stats and UI session IDs are "
        "not OS process identities, and zero registry rows do not prove the app is closed. "
        "Never synthesize identifiers. An explicit independent new task may use a new instance "
        "or document. Never substitute generic "
        "Codex/OpenAI Computer Use, computer-use, @oai/sky, Browser, or Chrome plugins. "
        "When a user provides an absolute local application path, save it in the local "
        "application path cache. On a later request, run the cache prompt and verify the "
        "cached path still exists, "
        "tell the user which path was found, and ask for explicit confirmation before starting "
        "the software. If it is missing, ask whether the user wants the host application "
        "installed. For a product record with `host_install`, show its official HTTPS source "
        "and wait for explicit consent before downloading or installing; keep host software "
        "installation separate from the DCC-MCP adapter command. Guide the user to provide a "
        "new absolute path or use the catalog install command; never launch automatically."
    )

