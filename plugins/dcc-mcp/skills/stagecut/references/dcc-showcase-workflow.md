# DCC-MCP & DCC Buddy Showcase Workflow

Combine typed `dccmcp` tools, optional `dcc-buddy` companion overlays, and `stagecut`
window capture + declarative screenplay rendering to produce high-clarity DCC demos
(Maya, Blender, Houdini, 3ds Max, Unreal Engine, Photoshop, Godot, Nuke).

## 1. Prepare a clean DCC stage

For application UI use scoped project dcc-cua through the DCC-MCP
`ui-control` route. Report `provider=dcc-cua runtime=<version> pid=<PID> hwnd=<HWND>`
for the authorized target before the first observation or input. If the route
or any binding is missing, stop UI work and report the gap. Never switch to a
generic browser or desktop controller. Record real demonstrations with
StageCut on the same target. Keep raw footage, timestamps and matching
readback separate from illustrative overlays or replay.

For DCC Buddy, keep the human portrait in conversation. Display a pet
only while an explicit MCP or CUA dispatch is active. A running daemon,
status update or ordinary chat does not qualify. Keep overlays off clean
captures, respect reduced motion and clear them when dispatch ends. Require
matching readback before showing success.

- Keep shelves, viewport HUD, and scene outliner free of internal paths, personal plugins, or sensitive assets.
- Discover live DCC instances with `dccmcp list` first. Never launch a replacement host if an authorized instance is already running.
- For authorized companion feedback during dispatch only, start the companion with `dcc-buddy daemon --skin voxy` and check it with `dcc-buddy status --json` (omit in headless CI). Released `dcc-buddy v0.2.2` exposes `daemon`, `status`, `emit`, and `manifest`; use `dcc-buddy ensure --capture-visible` only when `dcc-buddy --help` / `dcc-buddy daemon --help` explicitly advertises those newer flags. See the dcc-cua `SWARM_COMPANION.md` reference for the capability boundary.

## 2. Bind the exact DCC window for StageCut

```bash
stagecut record --list --json
```

Locate the target DCC window's exact decimal `HWND` (Windows), window ID (Linux X11),
or window ID (macOS) matching the active DCC instance.

## 3. Record live DCC-MCP execution

Start a bounded StageCut window capture, execute the consolidated `dccmcp call` batch, and save raw footage:

```bash
stagecut record --window <WINDOW_ID> --duration-ms 20000 -o /abs/path/dcc-raw.webm --json
```

Tip: Record timestamps (`source_ms`) of each major `dccmcp call` milestone (e.g. geometry creation, shader assignment, render preview) so your screenplay captions and camera zooms align with exact viewport changes.

## 4. Polish into a crisp VP9 showcase or before/after comparison

- **Trim slow cooks/renders**: split idle waits into separate `clips` with `speed: 3.0`–`4.0` while keeping hero camera orbits and final viewport reveals at `speed: 1.0`.
- **Zoom on parameters & node graphs**: add `camera` zooms (`1.3`–`1.8`) when modifying shader graphs, Attribute Editor values, or modifiers, then smoothly zoom back to `1.0` for the full viewport reveal.
- **Label tools clearly**: place concise `captions` (e.g. `"Create beveled proxy mesh via dccmcp"`, `"Assign PBR metallic shader"`) and `highlights` around updated viewport regions.
- **Verify keyframes**: render 3–4 PNGs with `stagecut frame ... --at-ms <ms>` and inspect every frame with `read_file` before running `stagecut render`.
- **Static before/after**: capture two matched viewport PNGs with `stagecut screenshot --window <WINDOW_ID>` and annotate both with `stagecut annotate`.

## Studio visuals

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

## Model and scene review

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
