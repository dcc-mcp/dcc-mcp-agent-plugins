# DCC-MCP Agent Plugins

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./plugins/dcc-mcp/assets/logo-dark.png">
  <img alt="DCC-MCP Agent Plugins" src="./plugins/dcc-mcp/assets/logo.png">
</picture>

The official distribution repository for DCC-MCP Agent Skills across Codex,
Claude Code, CodeBuddy, WorkBuddy, OpenClaw, ClawHub, Gemini CLI, GitHub
Copilot, Cursor, Windsurf, OpenCode, Cline, Roo Code, Kiro, Amp, and other
Agent Skills-compatible hosts.

One canonical Skill suite lives under `plugins/dcc-mcp/skills/`. Vendor
manifests are thin adapters; they do not fork instructions or runtime behavior.
Released-product discovery is generated from
[`plugins/dcc-mcp/skills/dcc-mcp/references/PRODUCTS.json`](plugins/dcc-mcp/skills/dcc-mcp/references/PRODUCTS.json),
a provenance-bearing snapshot of the official `dccmcp dcc-types` catalog
reconciled with the owning adapter repositories. It also carries a small
current-Core route set for adapters that have landed in Core before the next
CLI release. It carries one canonical identity and bounded aliases per route
instead of repeating hand-maintained product lists across manifests.

## Install

### Most agents (recommended)

Install the default `dcc-mcp` Skill with one command. The installer detects
supported agents in the current workspace and lets you choose the target:

The [DCC-MCP website](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/) also
provides a platform selector with copy-ready native and Agent Skills install
commands for Codex, Claude Code, Cursor, Gemini CLI, GitHub Copilot, Windsurf,
OpenCode, Cline, Roo Code, Kiro, Amp, OpenHands, Continue, Replit, OpenClaw,
CodeBuddy, and WorkBuddy.

```bash
npx --yes skills@1.5.22 add dcc-mcp/dcc-mcp-agent-plugins --skill dcc-mcp
```

This covers Gemini CLI, GitHub Copilot, Cursor, Windsurf, OpenCode, Cline, Roo
Code, Kiro CLI, Amp, OpenHands, Continue, Replit, and other Agent
Skills-compatible hosts. Start a new agent session if the host discovers Skills
only at startup. Use `--global` for a user-level installation or
`--agent <id> --yes` for a non-interactive explicit target; see the installer's
[supported-agent list](https://github.com/vercel-labs/skills#supported-agents).

After installation, prompts only need to describe the work:

```text
Use the dcc-mcp Skill to <describe the DCC task>.
```

The Skill handles DCC discovery, typed tool selection, and approval boundaries.
Install `dcc-mcp-creator` or `dcc-mcp-skills-creator` only when developing an
adapter or authoring a reusable DCC-MCP Skill.

### Portable Agent Plugin

GitHub Release archives include a root `plugin.json` conforming to the
[Agent Plugins 1.0.0 specification](https://agent-plugins.org/) and the same
canonical `skills/` directory. Compatible clients can load the archive as a
skills-only portable plugin; installation and distribution remain
client-defined by the standard.

### Native plugin marketplaces (optional)

Use a native marketplace when the host provides one. It installs the same
canonical Skills.

#### Codex

```powershell
codex plugin marketplace add dcc-mcp/dcc-mcp-agent-plugins
codex plugin add dcc-mcp@dcc-mcp
```

#### Claude Code

```text
/plugin marketplace add dcc-mcp/dcc-mcp-agent-plugins
/plugin install dcc-mcp@dcc-mcp
```

#### CodeBuddy

```powershell
codebuddy plugin marketplace add dcc-mcp/dcc-mcp-agent-plugins
codebuddy plugin install dcc-mcp@dcc-mcp
```

#### WorkBuddy

Add this repository URL from **Plugins > +**, or upload a standalone Skill ZIP
from the GitHub Release to **Skills > Add skill > Upload skill**.

#### OpenClaw and ClawHub

```bash
openclaw skills install @loonghao/dcc-mcp
openclaw skills install @loonghao/dcc-mcp-skills-creator
openclaw skills install @loonghao/dcc-mcp-creator
openclaw skills install @loonghao/dcc-cua
openclaw skills install @loonghao/dcc-model-quality
```

Direct ClawHub installs are also supported (ClawHub 0.24.1 requires Node.js
22.13+ on the 22.x line, or Node.js 24+; CI selects Node.js 24):

```bash
npx --yes clawhub@0.24.1 install @loonghao/dcc-mcp
npx --yes clawhub@0.24.1 install @loonghao/dcc-mcp-skills-creator
npx --yes clawhub@0.24.1 install @loonghao/dcc-mcp-creator
npx --yes clawhub@0.24.1 install @loonghao/dcc-cua
npx --yes clawhub@0.24.1 install @loonghao/dcc-model-quality
```

#### Keep installed Skills current

Use the updater that owns the installation. OpenClaw records ClawHub installs,
so workspace and shared Skills can be refreshed non-interactively:

```bash
openclaw skills update --all
openclaw skills update --all --global
```

A direct ClawHub install is tracked in the work directory where it was
installed. Run the update from that same directory:

```bash
npx --yes clawhub@0.23.3 update --all
```

Skills installed from GitHub with the universal Agent Skills CLI use its own
lock file and updater:

```bash
npx --yes skills@1.5.23 update -p -y
npx --yes skills@1.5.23 update -g -y
```

These non-interactive commands can run from Task Scheduler, cron, or the host's
automation service. Keep `--force` out of unattended ClawHub updates so pinned
or locally modified Skills stay protected. The universal Agent Skills updater
reinstalls changed managed copies from their recorded source, so custom changes
belong in the source repository. An untracked directory copied into an agent's
Skill folder must be reinstalled once through one of these managers before
automatic updates can discover it.

### First-run environment report

The default Skill starts with a non-executing CLI availability check and then
composes the existing host, adapter and update reports. Installed software,
registered instances, readiness and a successful tool call stay separate. See
[First run](plugins/dcc-mcp/skills/dcc-mcp/references/FIRST_RUN.md) for the report
helper and safe legacy-CLI boundary, and
[Software requests](plugins/dcc-mcp/skills/dcc-mcp/references/SOFTWARE_REQUEST.md)
for a reviewed, deduplicated issue draft. Neither flow installs software or
publishes an issue without the user's approval.

### Adapter connection troubleshooting

After installing the Skill, start the DCC application and enable its DCC-MCP
adapter. Then run:

```powershell
dccmcp list
```

The output must contain a running instance with the adapter's documented
`dcc_type`. If the command is missing, follow the adapter repository's setup
guide for the official CLI. If the command works but lists no matching
instance, keep the DCC application open and check that its extension, add-on,
or plugin is enabled. Restart the agent after installing a Skill or native
plugin when that agent discovers integrations only at startup.

Adapter repositories intentionally carry only a generated, short installation
entry. This repository owns the canonical commands and troubleshooting links;
see [Maintaining adapter README quickstarts](docs/adapter-readme-quickstarts.md)
for the rollout and drift-check contract.

### Smithery Skills

The five canonical Skills are mapped to Smithery's GitHub-backed Skills
Registry. Search and install them with the Smithery CLI:

```bash
npm install -g smithery@latest
smithery skill search "dcc-mcp"
smithery skill add loonghao/dcc-mcp --agent claude-code
```

Maintainers can validate the mapping locally, then publish only with an
explicit flag and `SMITHERY_API_KEY`:

```bash
python scripts/smithery_sync.py
SMITHERY_API_KEY=... python scripts/smithery_sync.py --publish
```

### npm

Teams that vendor Skills through `node_modules` can use the optional npm
package once it is published:

```bash
npm install @dcc-mcp/skills
npx --yes skills@1.5.22 experimental_sync
```

The release workflow publishes `@dcc-mcp/skills` to npm after the GitHub
Release is created when the publisher configures `NPM_TOKEN`. Public GitHub
installs are verified independently on Windows, Linux, and macOS. The package includes `catalog.json` and
`agent-installers.json` so other tools can discover the same platform install
paths without scraping the website.

### PulseMCP

PulseMCP is an MCP Server directory, not a raw Agent Skills registry. This
repository therefore does not publish Skill ZIPs there. Submit a hosted or
local DCC-MCP Server from the owning adapter/core release through
[`pulsemcp.com/submit`](https://www.pulsemcp.com/submit); keep Agent Skills on
Smithery, ClawHub, or an Agent Skills-compatible host.

## Catalog and discovery

Every release publishes a machine-readable catalog and GEO metadata to GitHub
Pages, generated from the same manifests CI validates:

| File | Purpose |
|---|---|
| [`catalog.json`](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/catalog.json) | Skill metadata, install commands, and distribution channels |
| [`llms.txt`](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/llms.txt) | Curated entry point for AI crawlers and answer engines |
| [`llms-full.txt`](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/llms-full.txt) | Every `SKILL.md` concatenated in full |
| [`sitemap.xml`](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/sitemap.xml) | Per-Skill pages carrying `schema.org/SoftwareApplication` JSON-LD |

`catalog.json` also projects the complete released-product matrix and the
application UI route. Typed DCC-MCP tools remain first. `DCC-CUA` and
`ui-control` are searchable names for the same project-owned application UI
provider across DCC, browser, and non-DCC apps; explicit DCC-CUA requests never
fall back to generic Computer Use, Browser, or Chrome providers.

`docs/DISTRIBUTION.md` is generated from the same source and lists every
channel plus ready-to-paste entries for the directories that need a human
submission. CI fails when it drifts:

```powershell
python scripts/build_geo_site.py          # regenerate site/ and docs/DISTRIBUTION.md
python scripts/build_geo_site.py --check  # fail when the committed doc is stale
```

## Skill suite

| Skill | Purpose |
|---|---|
| `dcc-mcp` | Operate live DCC applications through structured tools |
| `dcc-mcp-skills-creator` | Create and validate DCC-MCP Skills |
| `dcc-mcp-creator` | Create and modernize DCC-MCP adapters |
| `dcc-cua` | Route bounded DCC, browser, and non-DCC UI actions through project-owned DCC-CUA |
| `dcc-model-quality` | Audit cross-DCC topology, normals, materials, lighting, and UVs against an editable deliverable |

This repository is the source of truth for four authored public Skills. It owns
their instruction bodies, helpers, tests, versions, product discovery metadata,
vendor manifests, archives, GitHub Releases, ClawHub, and Smithery.
`dcc-model-quality` is published through the same channels from an exact,
hash-verified DCC-CUA `main` commit. Its `source.json` records upstream hashes
and the only downstream projections, which are the suite version, the `MIT` to
`MIT-0` publication license, and Codex interface metadata.
Core owns runtime code, schemas, the CLI, and Core-only/runtime Skills; public
Skill bodies are no longer copied from Core. See
[`docs/adr/0003-agent-plugins-source-of-truth.md`](docs/adr/0003-agent-plugins-source-of-truth.md).

Conditional DCC-CUA routing is deliberately not declared as a hard `depends`
edge, so typed-tool tasks keep progressive loading and do not load the UI
provider unless UI behavior is actually required.

The Skill suite version is this repository's own release line, deliberately
decoupled from `dcc-mcp-core` release numbers: Skill content can be re-published
without a Core release, and Core can release without changing Skill content.
`metadata.dcc-mcp.version` in each installed `SKILL.md` follows this
repository's suite version, including the deterministic projection applied to
the upstream-vendored model-quality Skill.

Core skill synchronization and product discovery are separate contracts. The
weekly `core-sync.yml` job compares the three canonical Skill bodies with the
pinned Core checkout. Product discovery is regenerated from `PRODUCTS.json` and
can add a route from the current Core catalog (for example OBS Studio, LiquiGen,
or the Office workflow) even while the released CLI snapshot remains at its
own version. Run `sync_product_discovery.py --check --check-core-catalog` to
verify both the generated surfaces and the pinned current catalog.

## CLI compatibility boundary

The `0.21.0` DCCMCP CLI release is a breaking change in the command and
distribution boundary. The primary executable is `dccmcp`, published from the
standalone [`dcc-mcp-cli`](https://github.com/dcc-mcp/dcc-mcp-cli) repository.
The `dcc-mcp-cli` executable remains a compatibility alias for existing
automation. This Skill suite requires `dccmcp >= 0.21.2`, records that contract
in [`agent-plugin.json`](plugins/dcc-mcp/agent-plugin.json), and does not treat
the Core repository as the CLI release source.

CLI updates use `dccmcp update` for the normal check, download, SHA-256
verification, and staged replacement flow. Windows release builds use the
MSVC target. WinGet keeps the `DccMcp.DccMcpCli` package identifier so existing
installations can upgrade, and macOS users can install the maintained formula
with `brew tap dcc-mcp/tap && brew install dccmcp`.

When a user gives an absolute local application path, the default Skill stores
it in the per-user cache used by
[`scripts/app_path_cache.py`](plugins/dcc-mcp/skills/dcc-mcp/scripts/app_path_cache.py).
Later requests reuse the path only after checking that it still exists and
asking the user to confirm startup. Missing paths produce a new-path prompt and
ask whether the host application needs installation. Free/open-source products
with `host_install` metadata show their official HTTPS source; downloading,
installing, and launching still require explicit user consent and remain
separate from the DCC-MCP adapter install hint. See
[`LOCAL_APP_PATH_CACHE.md`](plugins/dcc-mcp/skills/dcc-mcp/references/LOCAL_APP_PATH_CACHE.md).

```powershell
# After editing a public Skill, bump the suite and regenerate distribution data.
python scripts/bump_version.py --patch
$modelQualityCommit = (Get-Content plugins/dcc-mcp/skills/dcc-model-quality/source.json | ConvertFrom-Json).commit
python scripts/sync_model_quality_skill.py --update $modelQualityCommit --require-main --repair
python scripts/sync_product_discovery.py
python scripts/build_geo_site.py
python scripts/sync_product_discovery.py --check --check-core-catalog --check-cli
```

Merging any validated Skill version change publishes the five Skills to
ClawHub. Tagging `v<version>` creates the cross-channel GitHub Release,
Smithery, and Pages releases, with optional npm publication. A coordinated Core runtime change uses a
separate Core pull request; each repository reviews and validates its own
contract.

The backpack scripts and guides bundled with `dcc-mcp` are maintained upstream
in `dcc-mcp/dcc-cua`. To update the snapshot after an upstream change lands on
`main`, run `python scripts/sync_backpack_bundle.py --update <commit-sha> --require-main` and
commit the generated files and source manifest with the normal suite version
bump. `python scripts/sync_backpack_bundle.py --check` verifies the complete
snapshot against the pinned Git commit. Releases also require the pin on
DCC-CUA `main`.

`dcc-model-quality` follows the same main-only pinning rule:

```powershell
python scripts/sync_model_quality_skill.py --update <commit-sha> --require-main
python scripts/sync_model_quality_skill.py --check --require-main
```

The updater copies `SKILL.md`, `references/host-tools.md`, and
`scripts/check_obj.py`. It records upstream and installed hashes and projects the
supported `MIT` source and bundled license to the suite's `MIT-0` publication
license, the suite version, and Codex interface metadata.

The updater stages every upstream file and restores the previous bundle when
a handled update failure occurs. If restoration also fails, it retains the
previous bundle in the reported recovery directory. Restore that `previous`
directory to the bundle path before removing the recovery directory.
The replacement uses two directory renames,
so process termination can leave the checkout inconsistent. If files were
edited outside the updater or a checkout was left inconsistent, restore the
bundle with
`git restore plugins/dcc-mcp/skills/dcc-mcp/references/backpack-modeling` and
remove untracked files from that directory, then rerun the pinned `--update`
command. For a mixed snapshot whose manifest names the desired commit, use
`--update <commit-sha> --require-main --repair` to rewrite the exact snapshot
without relying on the mixed files.

[Publication gates](docs/publication-gates.md) check canonical manifest
coverage and version increases against a trusted Git baseline. Its first-time
activation and branch-protection requirements are documented separately from
upload acceptance and public registry visibility.

## Development

```powershell
python scripts/setup_released_core.py
python -m unittest discover -s tests -v
python scripts/sync_product_discovery.py --check
python scripts/validate_repository.py
npx --yes skills@1.5.22 add . --list
./scripts/build-packages.ps1

codex plugin marketplace add .
codex plugin add dcc-mcp@dcc-mcp

claude plugin validate . --strict
codebuddy plugin validate ./plugins/dcc-mcp
```

Tagging `v<version>` creates a GitHub Release with the plugin and standalone
Skill archives, then fans out to every automated channel: ClawHub, SkillHub, Smithery,
the GitHub Pages catalog, and npm when configured. Pages builds the latest
published tag from the protected main branch. A separate matrix job installs the released
Skills from the public repository on Linux, macOS, and Windows and asserts the
released version, so a broken public install fails the release.

| Secret | Channel |
|---|---|
| `CLAWHUB_TOKEN` | ClawHub |
| `SKILLHUB_KEY` | SkillHub (`skillhub.cn`) |
| `SMITHERY_API_KEY` | Smithery |
| `NPM_TOKEN` | npm (`@dcc-mcp/skills`, published with provenance) |

SkillHub uses the same five Skills and independent versions in
`.github/clawhub-skills.json`. The `Sync SkillHub Skills` workflow runs CLI
preflight on pull requests, supports manual dispatch (dry-run by default), and
publishes after the GitHub Release succeeds. Add `SKILLHUB_KEY` from
[SkillHub API keys](https://skillhub.cn/dashboard/keys) to repository secrets.
The CLI is pinned to 2026.8.5 with SHA-256 verification and self-upgrade disabled.
To upgrade it, update both the download URL and the verified archive digest.

`scripts/stage_skillhub.py` copies packable files into a fresh directory under
`dist/skillhub`, adding `slug`, `displayName`, `version`, and `summary` only to
the staged frontmatter. Canonical Skill content and its MIT-0 license are preserved.
The workflow retains staged files as an artifact; credentials are stored outside
that directory and removed after the run. See the
[official CLI publishing guide](https://skillhub.cn/tutorials#publish-via-cli).
A successful upload can return `pending_review`; public visibility requires
platform review. Existing-version or ownership errors fail the job; use a new
manifest version for changed content and verify the publishing account owns the slug.

GitHub Pages must be set to **Build and deployment > Source: GitHub Actions**.
skills.sh has no publish API — it indexes public repositories and ranks them
from anonymous `skills` CLI telemetry — so CI verifies public installability
and never generates install telemetry.

OpenAI and Claude public directories require human review; CI builds and
validates their submission artifacts but does not bypass those review portals.
See [`SUBMISSION.md`](SUBMISSION.md).

## Optional standalone Skills

[`polyfork-assets`](https://github.com/dcc-mcp/dcc-asset-polyfork) is maintained
in its independent source repository. It provides rights-aware public single-GLB
acquisition, private project caching/reuse and DCC readback guidance. Review its
Skill and current provider terms before use. No implementation, Polyfork asset,
module, hosted guide or persistent MCP configuration is bundled here.

For compatibility, request `$polyfork-assets` after separately selecting/installing
the Skill from that reviewed repository. This marketplace entry is a reference,
not an installer or a target in the canonical five-Skill release suite.

## Security boundary

The plugin ships no public MCP server. It connects to the user's local DCC-MCP
gateway through `dccmcp`; the `dcc-mcp-cli` binary remains a compatibility alias and a public multi-tenant MCP endpoint is a separate
security and deployment product.

Product catalog, package, and CI evidence proves discoverability and artifact
parity only. It does not claim licensed real-host validation for any listed
application.

## License

Repository code is MIT. Published Skill content is MIT-0 as declared by each
`SKILL.md` and required by ClawHub.
