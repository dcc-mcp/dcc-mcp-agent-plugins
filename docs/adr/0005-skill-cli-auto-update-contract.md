# ADR 0005: Unified Skill & CLI Async Auto-Update Contract (`dcc-mcp-update-policy/v1`)

- Status: **Accepted**
- Date: 2026-12-13
- Builds on: [ADR 0001](0001-skill-ownership.md), [ADR 0002](0002-skill-sync-direction.md), [ADR 0003](0003-agent-plugins-source-of-truth.md)
- Contract ID: `dcc-mcp-update-policy/v1`

## Context

DCC-MCP Agent Skills (`dcc-mcp`, `dcc-cua`, `dcc-model-quality`, `dcc-mcp-skills-creator`, `dcc-mcp-creator`, `dcc-tree-workflow`, `agent-buddy`, `stagecut`) wrap standalone Rust/Python CLI tools (`dccmcp` / `dcc-mcp-cli`, `dcc-cua`, `agent-buddy` / `dcc-buddy-daemon`, `stagecut`). When a CLI ships bug fixes, new subcommands, or protocol changes, users frequently remain on stale CLI binaries or stale local `SKILL.md` copies across `~/.agents/skills`, `~/.codex/skills`, `~/.claude/skills`, and other agent directories.

At the same time, public Skill registries (ClawHub, SkillHub, Smithery, OpenAI Plugin Directory, Claude Marketplace) enforce strict automated and human security reviews:

1. **No raw download-and-execute shell snippets** (`curl | sh`, `wget | bash`, `irm | iex`) inside `SKILL.md`.
2. **No silent background mutations or unconsented upgrades** by default (`ask` must be the initial posture).
3. **No unverified binary downloads** (HTTPS official release origin + SHA-256 checksums + atomic replacement + rollback).
4. **No indirect prompt-injection persistence**: an attacker-controlled repository or tool output must never flip an agent's update policy to `auto` silently.
5. **No synchronous latency or telemetry leaks** on ordinary CLI invocations.

## Decision

Every CLI-backed Skill and its owning CLI binary in the DCC-MCP ecosystem must implement **`dcc-mcp-update-policy/v1`**:

### 1. Non-Blocking Async Update Check

- Ordinary CLI invocations read a local cache file (`24h` TTL on success, `1h` retry backoff on failure).
- When stale, the CLI spawns a single-flight detached background worker (`CREATE_NO_WINDOW` on Windows, file-locked, null stdio, `5–6s` timeout).
- Queries only official HTTPS GitHub Releases / signed release manifests; sends zero user, machine, or project identifiers.
- Strictly disabled when `CI=true|1`, `DCC_MCP_DISABLE_UPDATE_CHECK=1`, or tool-specific `<TOOL>_NO_UPDATE_CHECK=1`, or when persistent policy is `off`.
- Bypassed on hot paths and machine-protocol/read-only entry points (`--version`, `--help`, `update inspect`, `update discover`, `mcp-server`, `host-jsonl`, `task-jsonl`, daemon loops, and `agent-buddy emit`).

### 2. Three-State Persistent User Policy (`ask` | `auto` | `off`)

- Stored in a **user-owned local config file** (never inside a git workspace, `.env`, or tool result):
  ```json
  {
    "schema_version": 1,
    "policy": "ask",
    "updated_at": 1797120000
  }
  ```
- Canonical CLI subcommand surface (identical across `dccmcp`, `dcc-cua`, `agent-buddy`, and `stagecut`):
  - `<cli> update check` — fresh read-only version check (`--check` kept as backward-compatible alias).
  - `<cli> update apply` — explicit user-authorized verified update + paired Skill refresh (`--apply` kept as backward-compatible alias).
  - `<cli> update policy [show | set <ask|auto|off> [--yes]]` — inspect or change persistent policy; enabling `auto` requires `--yes` after explicit user consent.
  - Conflicting combinations (`--check` with `--apply`, or `--check`/`--apply` combined with an explicit subcommand) must fail closed.
- **`ask` (mandatory default)**:
  - CLI surfaces a cached update notice (`current_version`, `latest_version`, `update_available`, `policy`, `same_major`, `auto_eligible`, `update_command`, `policy_command`, `refreshes_skills`).
  - The agent deduplicates notices per component/version per task, informs the user once, and asks whether to:
    1. update now once (`<cli> update apply`),
    2. update now and opt in to automatic same-major updates (`<cli> update policy set auto --yes` + `<cli> update apply`), or
    3. skip.
- **`auto` (explicit user opt-in only)**:
  - **Same-major guard**: automatic updates apply **only** verified stable releases where `latest.major == current.major` and `latest > current`. Major-version upgrades (`v0 -> v1`, `v1 -> v2`), pre-releases, downgrades, or permission-scope expansions ALWAYS fall back to `ask`.
  - Never runs inside `CI=1`, read-only probes, or while interrupting active DCC renders/jobs, and never silently restarts a running gateway or DCC host process.
  - Always emits an explicit audit receipt (`auto_applied`, `previous_version`, `version`, `skills_refreshed`, `reload_required`).
- **`off`**:
  - Suppresses background checks and proactive notices; explicit `<cli> update --check` / `--apply` still works when requested by the user.

### 3. Cryptographic Verification & Atomic Swap

- Official hardcoded HTTPS origins (`https://github.com/dcc-mcp/<repo>/releases/...`) only.
- SHA-256 verification against `SHA256SUMS` or release manifest before unpacking or replacing binaries.
- Bounded download/extraction byte limits, path-traversal and symlink-escape rejection, smoke check (`--version`), atomic replacement, and transactional rollback on failure.

### 4. Co-Versioned Paired Skill Refresh (17 Unified Roots)

Whenever `<cli> update --apply` (or an eligible `auto` update) upgrades a CLI, it refreshes matching installed official Skills across all **17 canonical agent Skill roots** (plus `CODEX_HOME`, `CLAUDE_CONFIG_DIR`, `XDG_CONFIG_HOME` -> `opencode/skills`, `agents/skills`):

```text
.agents  .codex  .claude  .cursor  .codebuddy  .workbuddy  .gemini
.github  .copilot  .cline  .codeium/windsurf  .opencode  .roo
.kiro  .openhands  .continue  .openclaw
```

- Paths are canonicalized so symlinked shared installs (`~/.agents/skills`) are updated once.
- **Strict ownership gate**: a directory is refreshed **only** if its `SKILL.md` frontmatter declares BOTH the exact official `name` AND the exact official `metadata.openclaw.homepage` URL, AND its version is strictly lower than the newly installed release. Custom, forked, third-party, or git-managed directories are never overwritten.
  - Skills vendored verbatim from an external upstream source without `metadata.openclaw.homepage` (currently `dcc-model-quality`, synced from `dcc-mcp/dcc-cua` via `sync_model_quality_skill.py`) remain excluded from automatic paired refresh until upstream declares `metadata.openclaw.homepage` and must be updated via the plugin/marketplace installer.
- Reports `skills_refreshed` and `reload_required: true` so the agent informs the user to reload/restart the agent session to load updated Skill instructions.

## Ecosystem CLI Matrix

| CLI / Companion | Repository | Update Commands | Paired Skill Refresh |
|---|---|---|---|
| `dccmcp` / `dcc-mcp-cli` | `dcc-mcp/dcc-mcp-cli` | `dccmcp update check`, `dccmcp update apply`, `dccmcp update skills`, `dccmcp update policy` | Official `dcc-mcp` Skill suite from `dcc-mcp-agent-plugins` releases (`SHA256SUMS`-verified; `dcc-model-quality` excluded until upstream adds `homepage`) |
| `dcc-cua` | `dcc-mcp/dcc-cua` | `dcc-cua update check`, `dcc-cua update apply`, `dcc-cua update policy` | `dcc-cua` Skill (`name` + `homepage` gated) |
| `agent-buddy` / `dcc-buddy-daemon` | `dcc-mcp/agent-buddy` | `agent-buddy update check`, `agent-buddy update apply`, `agent-buddy update policy` | `agent-buddy-driver`, `voxy-asset-kit`, `voxy-behavior-port` (`name` + `homepage` gated) |
| `stagecut` | `dcc-mcp/stagecut` | `stagecut update check`, `stagecut update apply`, `stagecut update policy` | `stagecut`, `pr-demo-video`, `dcc-demo-video` (`name` + `homepage` gated) |

## Contributor Requirements for New CLI-Backed Skills

1. Implement `dcc-mcp-update-policy/v1` (async cached check, `ask|auto|off` policy defaulting to `ask`, same-major guard, SHA-256 verification, paired Skill refresh) inside the owning CLI binary—not as raw shell downloaders in `SKILL.md`.
2. Declare `metadata.openclaw.homepage` and `metadata.dcc-mcp.version` in `SKILL.md` frontmatter so the CLI's paired Skill refresh can verify ownership.
3. Validate with `validate_skill_dir.py`: it rejects piped shell downloaders (`curl | sh`, `wget | bash`, `irm | iex`) in fenced blocks or scripts across all Skills, and warns on missing `metadata.openclaw.homepage` or update guidance for Skills that declare `requires.bins` (Skills that omit `requires.bins` must be checked via `dcc-mcp-update-policy/v1` review).
