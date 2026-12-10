# DCC-MCP Agent Plugins

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./plugins/dcc-mcp/assets/logo-dark.png">
  <img alt="DCC-MCP Agent Plugins" src="./plugins/dcc-mcp/assets/logo.png">
</picture>

Official distribution repository for **DCC-MCP Agent Skills** across Codex, Claude Code,
CodeBuddy, WorkBuddy, OpenClaw, ClawHub, Gemini CLI, GitHub Copilot, Cursor, Windsurf,
OpenCode, Cline, Roo Code, Kiro, Amp, and other Agent Skills-compatible hosts.

Install the default `dcc-mcp` Skill to discover live DCC/creative/productivity applications,
run typed DCC-MCP tools, and route scoped application UI through project-owned `dcc-cua`.

## Skill suite

| Skill | Purpose | When to install |
|---|---|---|
| `dcc-mcp` | Discover supported apps, run typed DCC-MCP tools, and verify scene/document results | Default for all users |
| `dcc-cua` | Route bounded DCC, browser, and non-DCC UI actions through project-owned DCC-CUA | Bundled / explicit UI control |
| `dcc-model-quality` | Audit cross-DCC topology, normals, materials, lighting, and UVs against an editable deliverable | Bundled / model QA |
| `dcc-tree-workflow` | Coordinate reference-guided tree creation and verification across SpeedTree and Blender | Cross-host tree QA |
| `dcc-mcp-creator` | Create and modernize DCC-MCP adapters and standalone studio MCP services | Adapter developers |
| `dcc-mcp-skills-creator` | Author, scaffold, and validate DCC-MCP tool Skill packages | Skill authors |

## Install

### Most agents (recommended)

Install the default `dcc-mcp` Skill with one command. Name the target agents with
`--agent`; installs never auto-detect write targets. Prefer one user-level shared
installation in `~/.agents/skills`, with links for named agents instead of private copies. The
[DCC-MCP website](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/) also provides a
platform selector with copy-ready native and Agent Skills install commands for Codex,
Claude Code, Cursor, Gemini CLI, GitHub Copilot, Windsurf, OpenCode, Cline, Roo Code,
Kiro, Amp, OpenHands, Continue, Replit, OpenClaw, CodeBuddy, and WorkBuddy.

```bash
npx --yes --package https://github.com/dcc-mcp/dcc-mcp-agent-plugins/releases/latest/download/dcc-mcp-skills.tgz dcc-mcp-skills install --skill dcc-mcp --skill dcc-cua --agent codex
```

The default command reads the installer from the official GitHub release; it does not require npm publication credentials. Each release includes a versioned archive and `SHA256SUMS`.

The packaged installer requires Python 3.10+ and always populates the canonical
directory, even for a single agent. Use `--agent codex`, `--agent claude-code`,
or `--agent workbuddy` to name the targets; auto-detection is read-only and never
selects write targets. Existing private copies are preserved by default: the
command fails rather than replacing them. Only after authorizing replacement of
those copies, add `--migrate` to back each one up under `~/.agents/backups` and
link it to the shared installation:

```bash
npx --yes --package https://github.com/dcc-mcp/dcc-mcp-agent-plugins/releases/latest/download/dcc-mcp-skills.tgz dcc-mcp-skills install --skill dcc-mcp --skill dcc-cua --agent codex --migrate
```

Set `DCC_SKILLS_PYTHON` to a Python executable if it is not on PATH. Start a new
agent session if the host discovers Skills only at startup.

After installation, describe the task directly:

```text
Use the dcc-mcp Skill to <describe the DCC task>.
```

Example prompts:

- *"Use dcc-mcp to list running Blender/Maya instances, inspect the active camera, and export a preview."*
- *"Use dcc-mcp to check OBS Studio readiness and start recording."*
- *"Use dcc-cua to inspect this application window, click Export, and verify the output state."*

Install `dcc-mcp-creator` or `dcc-mcp-skills-creator` only when developing an adapter
or authoring a reusable DCC-MCP Skill.

### Verify your connection

Start the target DCC application and enable its DCC-MCP adapter, then run:

```powershell
dccmcp list
```

> **Note**: Standalone releases from [`dcc-mcp/dcc-mcp-cli`](https://github.com/dcc-mcp/dcc-mcp-cli)
> ship `dccmcp` as the primary executable and keep `dcc-mcp-cli` as a compatibility alias.

The output should contain a running instance with the adapter's documented `dcc_type`.
If `dccmcp` is missing, follow the official CLI installation guide. If it runs but lists
no matching instance, keep the DCC application open and verify that its extension,
add-on, or plugin is enabled. Restart your agent if it discovers Skills or plugins only
at startup.

On the first task in a new environment, `dcc-mcp` runs a non-executing CLI availability
check and composes host, adapter, and update reports while keeping installed software,
registered instances, readiness, and tool execution separate. See
[First run](plugins/dcc-mcp/skills/dcc-mcp/references/FIRST_RUN.md) and
[Software requests](plugins/dcc-mcp/skills/dcc-mcp/references/SOFTWARE_REQUEST.md);
neither flow installs software or files an issue without user approval.

### Other installation channels

#### Portable Agent Plugin

GitHub Release archives include a root `plugin.json` conforming to the
[Agent Plugins 1.0.0 specification](https://agent-plugins.org/) and the same canonical
`skills/` directory. Compatible clients can load the archive as a skills-only portable
plugin; installation and distribution remain client-defined by the standard.

#### Native plugin marketplaces

Native marketplaces remain available for host-managed plugin features. Prefer
the shared installation above when multiple agents should read one Skill copy;
avoid enabling a second copy from a native plugin at the same time:

- **Codex**:

  ```powershell
  codex plugin marketplace add dcc-mcp/dcc-mcp-agent-plugins
  codex plugin add dcc-mcp@dcc-mcp
  ```

- **Claude Code**:

  ```text
  /plugin marketplace add dcc-mcp/dcc-mcp-agent-plugins
  /plugin install dcc-mcp@dcc-mcp
  ```

- **CodeBuddy**:

  ```powershell
  codebuddy plugin marketplace add dcc-mcp/dcc-mcp-agent-plugins
  codebuddy plugin install dcc-mcp@dcc-mcp
  ```

- **WorkBuddy**: Add this repository URL from **Plugins > +**, or upload a standalone
  Skill ZIP from the GitHub Release to **Skills > Add skill > Upload skill**.

#### OpenClaw and ClawHub

```bash
openclaw skills install @loonghao/dcc-mcp
openclaw skills install @loonghao/dcc-mcp-skills-creator
openclaw skills install @loonghao/dcc-mcp-creator
openclaw skills install @loonghao/dcc-cua
openclaw skills install @loonghao/dcc-model-quality
openclaw skills install @loonghao/dcc-tree-workflow
```

Direct ClawHub installs are also supported (`clawhub@0.24.1` requires Node.js 22.13+ on
the 22.x line, or Node.js 24+; CI selects Node.js 24):

```bash
npx --yes clawhub@0.24.1 install @loonghao/dcc-mcp
npx --yes clawhub@0.24.1 install @loonghao/dcc-mcp-skills-creator
npx --yes clawhub@0.24.1 install @loonghao/dcc-mcp-creator
npx --yes clawhub@0.24.1 install @loonghao/dcc-cua
npx --yes clawhub@0.24.1 install @loonghao/dcc-model-quality
npx --yes clawhub@0.24.1 install @loonghao/dcc-tree-workflow
```

#### Smithery Skills

The six canonical Skills are mapped to Smithery's GitHub-backed Skills Registry:

```bash
npm install -g smithery@latest
smithery skill search "dcc-mcp"
smithery skill add loonghao/dcc-mcp --agent claude-code
```

#### npm

Teams that vendor Skills through `node_modules` can use the optional npm package once it
is published:

```bash
npm install @dcc-mcp/skills
npx --yes skills@1.5.23 experimental_sync
```

The release workflow publishes `@dcc-mcp/skills` to npm after the GitHub Release is
created when the publisher configures `NPM_TOKEN`. Public GitHub installs are verified
independently on Windows, Linux, and macOS. The package includes `catalog.json` and
`agent-installers.json` so other tools can discover the same platform install paths
without scraping the website.

#### Keep installed Skills current

Use one manager for the shared user installation and update it once. An explicit
project-local install is a separate pinned environment, not another copy to
silently prefer. Native plugin caches remain owned by their hosts; update or
disable duplicate plugin Skills through that host and start a new session.

For existing Codex, Claude Code, CodeBuddy, WorkBuddy, Gemini CLI or Cursor
directories, this repository supplies a read-only inventory and a link migration:

```bash
npx --yes --package https://github.com/dcc-mcp/dcc-mcp-agent-plugins/releases/latest/download/dcc-mcp-skills.tgz dcc-mcp-skills status
npx --yes --package https://github.com/dcc-mcp/dcc-mcp-agent-plugins/releases/latest/download/dcc-mcp-skills.tgz dcc-mcp-skills install --skill dcc-mcp --skill dcc-cua --agent workbuddy --agent codex --migrate
```

Run the migration only after authorizing replacement of the named private
copies. It keeps each old copy under `~/.agents/backups/dcc-mcp`, then links the
agent to the installed `~/.agents/skills/<skill>` directory. If two clients
share one install directory (for example Amp and Replit), name both with
`--agent`: a migration that would replace a copy still used by an unselected
client is refused before writing, and the error lists the clients to add. On Windows it uses
a directory junction when symlinks are unavailable. It never downloads a Skill
or rewrites plugin caches. The npm command uses only its versioned local package
as the installation source. Without npm, run the helper from an extracted
release at `skills/dcc-cua/scripts/shared_skill_links.py`; the repository wrapper
`python scripts/shared_skill_links.py` requires a checkout. A failed link preserves the old copy. The inventory
reports resolved paths, versions and content hashes, so equal version labels
cannot hide different content. Restart the agents after migration or update.
`CODEX_HOME`, `CLAUDE_CONFIG_DIR`, and `XDG_CONFIG_HOME` are honored. Status can
inspect external configured paths; changing one requires the explicit
`--allow-external-agent-root` flag. Private relative links are preserved and
reported rather than moved into a broken backup.

Native runtime versions are separate from Skill versions. Use the official
`dccmcp` component manager for `dcc-cua` and resolve the installed executable
before work: Windows defaults to `%LOCALAPPDATA%\\dcc-mcp\\bin`, Linux/macOS to
`~/.local/bin`. Keep development builds out of that release directory and report
a PATH or hash conflict instead of calling both builds the same release.

Use the updater that owns the installation:

```bash
# OpenClaw
openclaw skills update --all
openclaw skills update --all --global

# Direct ClawHub (run from the same work directory where installed; avoid --force for unattended runs)
npx --yes clawhub@0.24.1 update --all

# Universal Agent Skills CLI
npx --yes skills@1.5.23 update -p -y
npx --yes skills@1.5.23 update -g -y
```

These non-interactive commands can run from Task Scheduler, cron, or your host's
automation service. An untracked directory copied manually into an agent's Skill folder
must be reinstalled once through one of these managers before automatic updates can
discover it.

## Catalog and discovery

Every release publishes a machine-readable catalog and GEO metadata to GitHub Pages,
generated from the same manifests CI validates:

| File | Purpose |
|---|---|
| [`catalog.json`](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/catalog.json) | Skill metadata, install commands, and distribution channels |
| [`llms.txt`](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/llms.txt) | Curated entry point for AI crawlers and answer engines |
| [`llms-full.txt`](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/llms-full.txt) | Every `SKILL.md` concatenated in full |
| [`sitemap.xml`](https://dcc-mcp.github.io/dcc-mcp-agent-plugins/sitemap.xml) | Per-Skill pages carrying `schema.org/SoftwareApplication` JSON-LD |

`catalog.json` also projects the complete released-product matrix and the application UI
route. Typed DCC-MCP tools remain first. `DCC-CUA` and `ui-control` are searchable names
for the same project-owned application UI provider across DCC, browser, and non-DCC apps;
explicit DCC-CUA requests never fall back to generic Computer Use, Browser, or Chrome
providers.

## Architecture and CLI compatibility

One canonical Skill suite lives under `plugins/dcc-mcp/skills/`. This repository is the
source of truth for four authored public Skills, owning their instruction bodies, helpers,
tests, versions, product discovery metadata, vendor manifests, archives, GitHub Releases,
ClawHub, and Smithery. `dcc-model-quality` is published through the same channels from an
exact, hash-verified DCC-CUA `main` commit (`source.json` records upstream hashes and the
only downstream projections: suite version, `MIT` to `MIT-0` license, and Codex interface
metadata). Core owns runtime code, schemas, the CLI, and Core-only/runtime Skills; see
[`docs/adr/0003-agent-plugins-source-of-truth.md`](docs/adr/0003-agent-plugins-source-of-truth.md).

- **Decoupled versioning**: `metadata.dcc-mcp.version` in each installed `SKILL.md`
  follows this repository's own release line, independent of `dcc-mcp-core` release
  numbers.
- **CLI compatibility boundary (`dccmcp >= 0.23.2`)**: The `0.21.0` DCCMCP CLI release
  moved the CLI out of Core into [`dcc-mcp-cli`](https://github.com/dcc-mcp/dcc-mcp-cli).
  `dccmcp` is the primary executable and `dcc-mcp-cli` remains a compatibility alias. This
  suite requires `dccmcp >= 0.23.2` as recorded in
  [`agent-plugin.json`](plugins/dcc-mcp/agent-plugin.json). CLI updates use
  `dccmcp update` (WinGet `DccMcp.DccMcpCli`, macOS `brew tap dcc-mcp/tap && brew install dccmcp`).
- **Product discovery (`PRODUCTS.json`)**: Released-product discovery is generated from
  [`plugins/dcc-mcp/skills/dcc-mcp/references/PRODUCTS.json`](plugins/dcc-mcp/skills/dcc-mcp/references/PRODUCTS.json),
  a provenance-bearing snapshot of `dccmcp dcc-types` reconciled with the owning adapter
  repositories plus a current-Core route set. Verify against the pinned released Core
  catalog with `python scripts/sync_product_discovery.py --check --check-core-catalog`.
- **Conditional `dcc-cua` routing**: Deliberately not declared as a hard `depends` edge,
  so typed-tool tasks keep progressive loading and do not load the UI provider unless UI
  behavior is required.
- **Local application path cache**: Absolute local application paths provided by the user
  are cached per user via [`scripts/app_path_cache.py`](plugins/dcc-mcp/skills/dcc-mcp/scripts/app_path_cache.py)
  and reused only after verifying existence and asking for explicit launch confirmation.
  Free/open-source products with `host_install` metadata show their official HTTPS source
  and still require explicit user consent before downloading, installing, or launching.
  See [`LOCAL_APP_PATH_CACHE.md`](plugins/dcc-mcp/skills/dcc-mcp/references/LOCAL_APP_PATH_CACHE.md).
- **Adapter README quickstarts**: Adapter repositories carry only a short generated entry;
  this repository owns canonical install and troubleshooting docs. See
  [Maintaining adapter README quickstarts](docs/adapter-readme-quickstarts.md).

## Development and publishing

```powershell
# After editing a public Skill, bump the suite and regenerate distribution data.
python scripts/bump_version.py --patch
$modelQualityCommit = (Get-Content plugins/dcc-mcp/skills/dcc-model-quality/source.json | ConvertFrom-Json).commit
python scripts/sync_model_quality_skill.py --update $modelQualityCommit --require-main --repair
python scripts/sync_product_discovery.py
python scripts/build_geo_site.py
python scripts/sync_product_discovery.py --check --check-core-catalog --check-cli
```

Run full local validation and packaging checks:

```powershell
python scripts/setup_released_core.py
python -m unittest discover -s tests -v
python scripts/validate_repository.py
python scripts/build_geo_site.py --check
npx --yes skills@1.5.23 add . --list
./scripts/build-packages.ps1

codex plugin marketplace add .
codex plugin add dcc-mcp@dcc-mcp

claude plugin validate . --strict
codebuddy plugin validate ./plugins/dcc-mcp
```

### Upstream-pinned snapshots (`dcc-cua` `main`)

The bundled backpack modeling bundle (`sync_backpack_bundle.py`) and `dcc-model-quality`
(`sync_model_quality_skill.py`) are pinned to exact commits on `dcc-mcp/dcc-cua` `main`:

```powershell
python scripts/sync_backpack_bundle.py --update <commit-sha> --require-main
python scripts/sync_backpack_bundle.py --check
python scripts/sync_model_quality_skill.py --update <commit-sha> --require-main
python scripts/sync_model_quality_skill.py --check --require-main
```

If a backpack bundle checkout becomes mixed outside the updater, restore with
`git restore plugins/dcc-mcp/skills/dcc-mcp/references/backpack-modeling`, remove
untracked files, and rerun `--update <commit-sha> --require-main --repair`.

### Release channels

Merging a validated Skill version change updates the canonical source. Tagging
`v<version>` creates a GitHub Release with plugin and standalone Skill archives, then fans
out to ClawHub, SkillHub, Smithery, GitHub Pages, and npm (when `NPM_TOKEN` is configured).
Pages builds the latest published tag from the protected `main` branch, and a separate
matrix job verifies public installs on Linux, macOS, and Windows.

If GitHub leaves a tagged run stuck before creating its release, start a fresh
run from `main` with the existing immutable tag:

```bash
gh workflow run release.yml --ref main -f tag=v0.19.141
```

The recovery queue is independent of older runs. Packaging and every publisher
use the tag's exact commit, and the tag is checked again before publication.
Existing releases and assets are preserved; this entry point creates a missing
release rather than replacing one.

| Secret | Channel |
|---|---|
| `CLAWHUB_TOKEN` | ClawHub |
| `SKILLHUB_KEY` | SkillHub (`skillhub.cn`) |
| `SMITHERY_API_KEY` | Smithery |
| `NPM_TOKEN` | npm (`@dcc-mcp/skills`, published with provenance) |

- **SkillHub**: Uses the same six Skills and versions in `.github/clawhub-skills.json`.
  `scripts/stage_skillhub.py` stages packable files into `dist/skillhub` while preserving
  canonical content and the MIT-0 license. The SkillHub CLI is pinned to `2026.8.5` with
  SHA-256 verification and self-upgrade disabled. Add `SKILLHUB_KEY` from
  [SkillHub API keys](https://skillhub.cn/dashboard/keys). Note that a successful upload
  can return `pending_review` until platform review completes.
- **Smithery**: Validate locally with `python scripts/smithery_sync.py`, or publish
  explicitly with `SMITHERY_API_KEY=... python scripts/smithery_sync.py --publish`.
- **PulseMCP**: PulseMCP is an MCP Server directory, not an Agent Skills registry; submit
  hosted or local DCC-MCP Servers from the owning adapter/core release via
  [`pulsemcp.com/submit`](https://www.pulsemcp.com/submit).
- **GitHub Pages / skills.sh / Directories**: Set GitHub Pages to **Build and deployment >
  Source: GitHub Actions**. `skills.sh` indexes public repositories automatically from
  anonymous `skills` CLI telemetry. OpenAI and Claude public directories require human
  review; see [`SUBMISSION.md`](SUBMISSION.md).

[Publication gates](docs/publication-gates.md) check canonical manifest coverage and
version increases against a trusted Git baseline.

## Optional standalone Skills

[`polyfork-assets`](https://github.com/dcc-mcp/dcc-asset-polyfork) is maintained in its
independent source repository for rights-aware public single-GLB acquisition, private
project caching/reuse, and DCC readback guidance. Request `$polyfork-assets` only after
selecting and installing it from that repository; it is not bundled here.

## Security boundary

The plugin ships no public MCP server. It connects to the user's local DCC-MCP gateway
through `dccmcp`; the `dcc-mcp-cli` binary remains a compatibility alias, and a public
multi-tenant MCP endpoint is a separate security and deployment product.

Product catalog, package, and CI evidence proves discoverability and artifact parity
only. It does not claim licensed real-host validation for any listed application.

## License

Repository code is MIT. Published Skill content is MIT-0 as declared by each `SKILL.md`
and required by ClawHub.
