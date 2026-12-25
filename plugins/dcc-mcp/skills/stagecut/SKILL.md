---
name: stagecut
description: >-
  Record desktop, browser, and DCC-MCP application walkthroughs and render declarative JSON
  screenplays into verified VP9 WebM demo videos, PR demos, and annotated PNG screenshots with
  StageCut. Use when creating a PR demo video, recording a DCC-MCP showcase (Maya, Blender,
  Houdini, 3ds Max, Unreal, Photoshop, Godot), capturing browser UI flows, or annotating
  before/after screenshots with highlights, redactions, and captions.
license: MIT-0
allowed-tools: Bash Read Write Edit
metadata:
  dcc-mcp:
    dcc: python
    layer: infrastructure
    compatibility: Cross-platform Windows/macOS/Linux. Uses the independently installed StageCut CLI (stagecut) with replaceable LGPL 2.1 FFmpeg 8.1 shared libraries.
    version: "0.19.153"
    search-hint: "stagecut demo video PR demo pull request video DCC showcase screen recording screenplay VP9 WebM screenshot annotate caption highlight redact before after 演示视频 PR视频 录屏 标注 截图"
    tags: "stagecut, demo-video, pr-demo, dcc-showcase, screen-recording, screenplay, screenshot-annotation, vp9, webm, dcc-mcp"
  openclaw:
    emoji: "🎬"
    homepage: https://github.com/dcc-mcp/dcc-mcp-agent-plugins/blob/main/plugins/dcc-mcp/skills/stagecut/SKILL.md
---

# StageCut — Demo Video, PR Walkthrough & Screenshot Toolkit

Use StageCut (`stagecut`) to turn live desktop, browser, or DCC-MCP workflows into
crisp, deterministic VP9 WebM demo videos and annotated PNG screenshots — ideal for
pull request reviews, feature walkthroughs, and DCC-MCP product showcases.

## Choose the right format first

| Situation | Format | Commands |
| --- | --- | --- |
| Static UI state, layout tweak, or Before / After comparison | Annotated PNG screenshot | `stagecut screenshot` → `stagecut annotate` |
| Interactive web/desktop feature or PR verification | VP9 WebM demo video (10–30 s) | `stagecut record` or offline `encode-capture` → `screenplay.json` → `frame` → `render` |
| DCC-MCP scene edit, viewport modeling, rigging, or shader showcase | DCC showcase video or side-by-side PNG | `dccmcp` + scoped dcc-cua + `stagecut record --window <HWND>` → `render` |

## 1. Preflight the StageCut CLI

Check whether `stagecut` is available on `PATH`, via `STAGECUT_BIN`, or through the
bundled resolver script (`scripts/stagecut.sh` on macOS/Linux, `scripts/stagecut.cmd` on Windows):

```bash
stagecut --version
stagecut doctor --json
```

- `stagecut doctor --json` verifies replaceable LGPL 2.1 FFmpeg 8.1 shared libraries
  (`libavutil 60`, `libavcodec 62`, `libavformat 62`, `libavfilter 11`, `libswscale 9`).
- `stagecut annotate` works standalone without FFmpeg.
- Use `stagecut --version` to identify the runtime. When `stagecut` surfaces a
  cached `stagecut_update` notice, follow `dcc-mcp-update-policy/v1`: report it
  once per task under the default `ask` policy, run `stagecut update check --json`
  for a fresh check, and ask user confirmation before `stagecut update apply` (or
  opting into same-major auto-updates via `stagecut update policy set auto --yes`).
  Advise a session reload when paired StageCut Skills refresh (`reload_required: true`).
  Disable automatic checks with `STAGECUT_NO_UPDATE_CHECK=1`,
  `DCC_MCP_DISABLE_UPDATE_CHECK=1`, or `stagecut update policy set off`.
- If `stagecut` is not installed yet, ask user consent before downloading a verified
  release archive from `https://github.com/dcc-mcp/stagecut/releases` (and verifying
  `SHA256SUMS.txt`), or build locally with `cargo build --release` and `scripts/build-ffmpeg.sh`.

## 2. Capture source footage or screenshots

For DCC-MCP projects, follow the [DCC showcase workflow](references/dcc-showcase-workflow.md) first. Use the scoped project dcc-cua provider through DCC-MCP `ui-control` for application UI. Never substitute generic browser capture or input. Show a DCC Buddy pet only during explicit, active MCP or CUA dispatch.

### Desktop, native app, or DCC window

```bash
stagecut record --list --json
# Record a specific window (e.g., Maya, Blender, Unreal, Electron, browser)
stagecut record --window WINDOW_ID --duration-ms 12000 -o /abs/path/raw.webm --json
# Or capture a single clean PNG
stagecut screenshot --window WINDOW_ID -o /abs/path/raw.png --json
```

- Record silently unless audio is part of the demonstrated behavior (`--system-audio` on macOS).
- On Windows/macOS/Linux, prefer `--window` over full `--screen` to avoid leaking unrelated desktop content.

### Browser recordings and existing capture manifests

Use project dcc-cua through DCC-MCP `ui-control` for native windows, external
browsers, AuroraView and DCC-MCP application demos. Bind and report the exact
provider, runtime, PID and HWND before observing or interacting. Keep that route
for every explicit dcc-cua request or project requirement. If it cannot bind
the target, stop and report the missing prerequisite.

For a page already open in the DCC Buddy sidebar, check the
sidebar policy in the suite’s `dcc-cua` skill under “Browser and non-DCC route”.
Only when it applies and no user or project rule requires dcc-cua, use
`sidebar_browser_get_tab_context` and bind subsequent `sidebar_browser_*`
operations to that exact tab and `expected_url`. A tab binding grants no
native window capture. Never switch routes after a failed binding.

Outside those projects and any explicit dcc-cua request, `scripts/capture.mjs`
is available when a CDP recording is specifically requested. For an existing
capture manifest, encode the recorded frames and timestamps offline.

```bash
stagecut encode-capture /abs/path/capture-dir/manifest.json -o /abs/path/raw.webm --json
```

See [Recorders & event timing](references/recorders-and-timing.md) for coordinate normalization and FPS rules.

## 3. Compose and visually verify

### Annotated screenshot

Write `annotations.json` with `highlights`, `redactions` (for tokens/emails/paths), and an optional bottom `caption`:

```bash
stagecut annotate /abs/path/raw.png /abs/path/annotations.json -o /abs/path/annotated.png --json
```

### Declarative screenplay demo video

1. Query the live schema and inspect the recorded clip:

   ```bash
   stagecut schema --json
   stagecut inspect /abs/path/raw.webm --json
   ```

2. Author `screenplay.json` (see [Screenplay contract](references/screenplay-contract.md)):
   - Trim dead setup/wait time with `clips`; speed up repetitive waits (`speed: 2`–`4`) rather than hiding state transitions.
   - Use `camera` zoom (`1.2`–`2.0`) only on dense panels, small buttons, or viewport details.
   - Record pointer and shortcut beats in `recording.events`; use timed `edit.highlights`, `edit.captions`, and `edit.redactions` for callouts and for masking secrets or local paths.
   - Choose `cover.at_ms` at the clearest moment so PR thumbnails open on the strongest frame.
3. Render and visually inspect 2–4 review PNG frames BEFORE full encoding:

   ```bash
   stagecut frame /abs/path/screenplay.json --at-ms 1500 -o /abs/path/review-1.png
   ```

   Inspect every review PNG (`read_file`) to confirm zero cropped controls, legible captions, accurate redactions, and crisp cursor placement.
4. Render the final verified VP9 WebM:

   ```bash
   stagecut render /abs/path/screenplay.json -o /abs/path/demo.webm --json
   ```

## 4. Specialized workflows

Read only the reference matching your task:

- **PR submission demo videos** (GitHub PR / GitLab MR preview comment, media branch, reusable CI workflow): [PR demo workflow](references/pr-demo-workflow.md)
- **DCC-MCP & DCC Buddy showcases** (Maya, Blender, Houdini, 3ds Max, Unreal, Photoshop viewport capture, multi-agent overlay sync, before/after validation): [DCC showcase workflow](references/dcc-showcase-workflow.md)
- **Screenplay JSON reference** (clips, timeline, camera, cursor, overlays, audio, privacy): [Screenplay contract](references/screenplay-contract.md)
- **Capture & timing details** (`record`, `encode-capture`, `capture.mjs` pointer events): [Recorders and timing](references/recorders-and-timing.md)

## Rules & boundaries

- Never overwrite an existing artifact silently — StageCut refuses to overwrite output paths; pick a fresh output filename when iterating.
- Never publish secrets, API tokens, personal bookmarks, or internal filesystem paths in demo frames — crop cleanly or apply timed `edit.redactions` for videos and `redactions` in annotation JSON for screenshots.
- Never fabricate visual verification: always inspect rendered review PNGs before claiming a video or screenshot is ready for a PR.
