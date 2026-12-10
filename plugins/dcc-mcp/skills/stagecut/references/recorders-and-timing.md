# Recorders, Coordinates & Event Timing

## Native host recording (`stagecut record`)

- **Windows**: DPI-aware Win32 enumeration (`EnumDisplayMonitors`, `EnumWindows`, `DWMWA_CLOAKED`) + GDI `BitBlt`/`GetDIBits` capture into VP9 WebM. Screen IDs are `"0"`, `"1"`, ...; window IDs are decimal `HWND` strings.
- **Linux**: X11 (`x11rb`) root/window enumeration (`_NET_WM_NAME` / `WM_NAME` + `translate_coordinates`) and frame capture. Under headless CI, run under `xvfb-run -a`.
- **macOS**: Screen Recording permission check (`stagecut record --list --request-permission`), CoreGraphics capture, and optional `--system-audio` Opus mixing.

## Browser CDP capture (`scripts/capture.mjs` + `stagecut encode-capture`)

1. Keep viewport width, height, and `deviceScaleFactor` constant throughout the capture.
2. `capture.mjs` refuses a non-empty output directory (it never overwrites an earlier `manifest.json` or `frame-*.png`): always pass a fresh capture directory. It installs its pointer binding once per Playwright Page and routes events to every active capture, so a second capture on the same page works and listeners survive navigation (a nav-safe `addInitScript` plus a listener install on the current document).
3. `capture.mjs` records monotonic `timeMs` relative to capture start and client-space pointer `(x, y)` coordinates. It captures viewport metrics at setup, so `stop()` still writes a manifest if the page closes. Frames are capped at `maxFrames` (default 600); when that cap is hit, the manifest records `truncated: true` and `stop()` returns `truncated` — treat a truncated capture as incomplete and re-record with a larger cap instead of encoding it as a full walkthrough.
4. `stagecut encode-capture manifest.json -o recording.webm --fps 24 --json` samples timestamped PNGs onto a fixed FPS cadence (holding the last observed frame) and emits normalized event coordinates in adjacent `recording.json`:
   - `pixel_x = client_x * deviceScaleFactor`
   - `pixel_y = client_y * deviceScaleFactor`
5. Reference `recording.webm` and normalized `events` directly inside `screenplay.json`.
