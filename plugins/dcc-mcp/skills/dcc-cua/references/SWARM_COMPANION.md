# Visual Companion & Presence (`dcc-buddy`)

Single-responsibility reference for visual companion presence across native desktop
windows and paired Chrome/Edge browser tabs via the standalone **`dcc-buddy-daemon`**
(also hosted or adopted by the **DCC Buddy** desktop app, `dcc-mcp-desktop`).

## Studio presentation

Before designing or changing a DCC-MCP interface or visual, read `README.md`,
`studio/system.json`, `studio/ui/README.md`, `studio/ui/tokens.css` and
`studio/brand/README.md` in **dcc-mcp/artwork**. Reuse shared components and
semantic tokens across desktop, mobile, web and embedded DCC panels. Adapt the
layout to actual space, DPI and input method. Pin the source version and file
SHA-256 values downstream.

For an embedded panel, use the native controls and live theme first.
Resolve `studio/ui/hosts/profiles.json` by `hosts[].id`, `aliasIds` or a
verified `aliases` match. Use that host's `defaultTheme` and explicit
light or dark defaults only for missing values. Match native color, hover,
focus, selection, density and DPI. Respect `reserve` and `submitMode` in
their keyboard scope. Restore `focus` on exit. Require a documented profile
and native comparison before claiming support for another host.

Use **DCC Buddy** for product names in UI, docs, service labels and package
captions. Use `dcc-buddy`, `DCC_BUDDY` or `DccBuddy` for new product identifiers.
Preserve existing CLI, IPC, package, repository, schema and environment names.
Keep DCC-MCP for the protocol and organization. Pair the Studio companion mark
with original workflow art and a plain host name. Omit vendor marks by default.
Use Buddy Ink Display for covered short titles, system fonts for controls and
body text, and semantic theme colors with visible labels.

Keep conversation portraits human. Select `classic` (小L), `fold` (小X) or
`chick` (小C) with `neutral` (base or `idle`), `thinking`, `searching`, `executing`,
`waiting`, `success`, `failed`, `speaking` and `blink`. Restore the underlying
state after a blink. Fall back to the same person and a label.

Display pets only for a real, explicitly dispatched, active MCP or CUA task.
A daemon, tool mention, ordinary chat or busy flag alone never qualifies.
Keep `lead` and seven actual specialists, `model`, `rig`, `skin`, `anim`, `param`,
`lookdev` and `code`. Never send a profile key as a role. Use the Studio skin
and `statusArt` mapping, preserve handedness and show a static label under
reduced motion. Suppress overlays for clean capture and human takeover.
Require matched readback for success. Clear the pet on completion, cancellation
or loss of the task binding.

For specialist design review, check `studio/specialists/review.json` for each role's parent, candidate, five poses, sample sizes and approval state. Keep active skin selection on `studio/system.json` → `profiles[key].skin` until a reviewed change is adopted. Preserve the existing `agent-buddy.skin.v1` contract and IDs. Verify receiver support separately.

## Architecture and compatibility

- **Out-of-process companion daemon (`dcc-buddy-daemon`)**:
  - Only when separately authorized, install or repair with `dccmcp components ensure dcc-buddy` (or run
    **DCC Buddy** desktop, which hosts/adopts the same daemon endpoint).
  - For an explicit dispatch with companion feedback, use `dcc-buddy daemon [--skin voxy]` (or
    `dcc-buddy-daemon [--skin voxy]`), and inspect state with `dcc-buddy status --json`
    (`BuddyClient` never blocks DCC UI threads). In `dcc-buddy v0.2.2` the client does
    **not** self-recover: if the daemon is absent at connect time the client stays a
    permanent no-op, and after a write failure its worker exits. Start the daemon
    **before** initializing the client, and restart the client process after a disconnect.
    Released `dcc-buddy v0.2.2` defines `daemon`, `status`, `emit`, and `manifest`
    with `--endpoint`, `--http-addr`, `--stdio`, `--headless`, and `--skin`; only use
    `dcc-buddy ensure`, `--capture-visible`, or `--guardian` on newer builds where
    `dcc-buddy --help` / `dcc-buddy daemon --help` explicitly advertises them.
  - Windows IPC endpoint: `\\.\pipe\dcc-buddy-v1`; macOS/Linux: `~/.dcc-mcp/buddy.sock`
    (overridable via `DCC_BUDDY_ENDPOINT`).
  - Read-only HTTP/WS/SSE stream on `127.0.0.1:9770` (or `--http-addr`):
    `GET /health`, `GET /v1/snapshot`, `GET /v1/events` (SSE), `GET /v1/ws` (WebSocket).
- **Z-Order Window Tracking & Maximized-Window Ergonomics**:
  - Overlays track their target `HWND`'s exact Win32 Z-band (`sync_overlay_z_order`) so covering foreground apps naturally occlude background DCC overlays.
  - Multiple active DCC windows (e.g. Blender + Maya in parallel) each host their own concurrent `Lead` companion (`voxy-primary-<hwnd>`) while coalescing duplicate producers on the same window; once tasks return to `idle`, sub-agents merge, status pills and 4-edge frames turn off, inactive windows clear, and some older builds retain a resting companion. Clear it when dispatch ends.
  - On maximized/fullscreen windows (`DWMWA_EXTENDED_FRAME_BOUNDS` clamped to `MONITORINFO::rcWork`), companions dock at DPI-safe top header pixel offsets clearing `— □ ×` caption buttons, slim the 4-edge glow to `9 DIP`, and ghost-fade (`18%` alpha) + dodge aside whenever the human mouse cursor approaches within `108 DIP`.
- **Zero-cost headless no-op (`< 2 ns`)**:
  - When `dcc-buddy-daemon` is absent or `DCC_BUDDY_DISABLE=1` is set, all
    `dcc-buddy-client` calls inside `dcc-cua-host`, `dcc-mcp-gateway`, and `dccmcp`
    short-circuit in `< 2 ns` without blocking or spawning legacy in-process cursors
    or banners.
  - Quick read-only probes (`list`, `ping`, `doctor`) emit nothing.
- **Headless / Docker / CI / SSH / Cloud VM safety**:
  - When running inside a headless container, CI runner, SSH session, or cloud Personal
    Agent VM without a local desktop display, **do NOT run `dccmcp components ensure dcc-buddy`,
    `dcc-buddy ensure`, or start `dcc-buddy-daemon`** (unless the user explicitly asks for
    `dcc-buddy-daemon --headless` HTTP/SSE state aggregation).
  - All `dcc-mcp-gateway`, `dccmcp`, `dcc-cua-host`, and Python `dcc_mcp_core` hooks
    carry zero GUI library dependencies and automatically degrade to a `< 2 ns`
    zero-cost in-memory no-op (or set `DCC_BUDDY_DISABLE=1` to skip even the initial
    socket probe).
- **Automatic `dcc-cua-host` Protocol v2 telemetry**:
  - `OpenSession` / `OpenDesktopSession` emits `SessionStart`; `StopSession` /
    `StopDesktopSession` emits `SessionEnd` (daemon staggers spawns `>= 220 ms`).
  - `Snapshot` / `DesktopSnapshot` / `CapturePreparationSnapshot` emits
    `Status(capture)` + `Orav(observe)`.
  - Input actions (`ExecuteAction`, `ExecuteDesktopAction`, `ExecuteActionSequence`,
    `BrowserClick`, `BrowserType`, `BrowserPointer`) emit `Interaction`
    (`type | click | long_press | drag | scrub`, phases `begin | update | end | cancel`)
    with `session` attribution so the overlay draws the acting agent's paw and role hue
    (`BuddyRole`: `lead | model | rig | skin | anim | param | lookdev | code`).
- **7 Core Statuses & Reducer Priority**:
  - `failed > connecting > capture > busy > search > done > idle`.
  - `done` auto-decays to `idle` after `2.4 s`; `failed` auto-decays after `6.0 s`.
- **Atomic `YieldOverlay` 15 ms Handoff (for `pixels_only` captures)**:
  - Before any `pixels_only` capture, `dcc-cua-host` sends synchronous
    `YieldOverlay { hwnd, token, ttl_ms: 500 }` within a **15 ms timeout budget**
    and calls `RestoreOverlay { token }` immediately after capture (alongside
    `WDA_EXCLUDEFROMCAPTURE`), ensuring zero overlay pixels contaminate zero-trust
    screenshots.
- **Skins & Customization**:
  - `dcc-buddy-daemon --skin <voxy|mint|ember|violet|orb|prism|codex:id|path.skin.json>`
    (supports both `dcc-cua.skin.v1` and `dcc-buddy.skin.v1` packs, plus
    `DCC_CUA_SKIN` / `.dcc-mcp/cua-skin.json`).

## Available effects during active dispatch

- **Safe-Zone Autonomous States**: window-edge latching + non-obstructing top safe-zone
  breathing, gentle patrol walking (`patrol`), waiting 3-dot orbit (`wait`), and long-task
  deep sleep (`sleep` + floating `zZz`) on maximized/fullscreen/topmost windows.
- **Action Telemetry**: gaze lock (`look_at`), projected dotted route preview, click laser
  beam + shockwave (`click_ray_target`), elastic drag tether + tension beads (`drag`),
  press-and-hold `0→100%` radial charge ring (`hold`), text-box latch + blinking neon caret +
  keystroke sparks (`type`, never leaking typed text/passwords), external web radar waves
  (`web`), automatic cross-window directional portal warp-in (`switch_window` + `portal_from`),
  cartoon sweat droplet (`warn`), and natural rotating micro-thought bubbles (`thought`).
- **DCC Ecosystem VFX**: articulated FK/IK bone chain & weight halo (`rig`), animated `[  ]` render buckets (`render`), swirling fluid/particle vortex (`sim`), UV checkerboard (`uv`), glossy Lookdev sphere (`shader`), and timeline keyframes (`keyframe`).
- **Exaggerated Creative & Safety VFX**: viscous melt puddle + gravity drips (`liquify`), comic blast star + ballistic shards + smoke (`explode`), red-amber hexagonal laser shield + padlock + bump shake (`permission`), and RGB chromatic glitch + electric arcs (`glitch`).
- **Soft-Body Dynamics & 5-Phase Lifecycle**: 2nd-order squash-and-stretch springs (ballistic landing squash + braking wobble + anticipation-crouch supernova star-pop exit).

## Multi-Agent Hives & Showcase Recordings

For an explicitly dispatched task, reuse the authorized worker, inspect
live state with `dcc-buddy status --json`, and stream custom multi-agent telemetry
(`parent` splits, `Status`, `Interaction`, `Orav`, `Focus`, `Spotlight`) via
`dcc-buddy emit` or the zero-dependency Python `dcc_buddy` SDK.

For application UI use scoped project dcc-cua through the DCC-MCP
`ui-control` route. Report `provider=dcc-cua runtime=<version> pid=<PID> hwnd=<HWND>`
for the authorized target before the first observation or input. If the route
or any binding is missing, stop UI work and report the gap. Never switch to a
generic browser or desktop controller. Record real demonstrations with
StageCut on the same target. Keep raw footage, timestamps and matching
readback separate from illustrative overlays or replay.

For every 3D model, accessory and assembled scene, follow the pinned
`studio/production/ORBIT.md` from `dcc-mcp/artwork`. Reopen the actual
deliverable and render a full 360° baseline movie before fixing anything.
Rotate a single asset at fixed orthographic scale or orbit the camera around
the intact, frozen scene. Keep occluders and add separate passes for hidden
parts. Check the encoded movie with FFprobe, then decode at least 12 views
with FFmpeg at 30° intervals from 0° to 330° without a duplicate end frame.
Inspect 90° and 270° at full resolution. Compare each view with its reference
and previous version for silhouette, assembly, contact, intersections,
occlusion and lighting. Mark inferred views. Fix the editable source,
re-export, reopen, re-render and repeat the decoded review at matching angles.
Keep both movies, settings, per-angle notes, source and export hashes and
unverified receivers. Geometry changes invalidate prior evidence. A hero
frame or process recording cannot establish this review.
