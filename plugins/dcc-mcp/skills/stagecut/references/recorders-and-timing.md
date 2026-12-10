# Recorders, Coordinates & Event Timing

## Native host recording (`stagecut record`)

- **Windows**: DPI-aware Win32 enumeration (`EnumDisplayMonitors`, `EnumWindows`, `DWMWA_CLOAKED`) + GDI `BitBlt`/`GetDIBits` capture into VP9 WebM. Screen IDs are `"0"`, `"1"`, ...; window IDs are decimal `HWND` strings.
- **Linux**: X11 (`x11rb`) root/window enumeration (`_NET_WM_NAME` / `WM_NAME` + `translate_coordinates`) and frame capture. Under headless CI, run under `xvfb-run -a`.
- **macOS**: Screen Recording permission check (`stagecut record --list --request-permission`), CoreGraphics capture, and optional `--system-audio` Opus mixing.

## Browser CDP capture (`scripts/capture.mjs` + `stagecut encode-capture`)

1. Keep viewport width, height, and `deviceScaleFactor` constant throughout the capture.
2. `capture.mjs` refuses a non-empty output directory (it never overwrites an earlier `manifest.json` or `frame-*.png`): always pass a fresh capture directory. It installs its pointer binding once per Playwright Page and routes events to every active capture, so a second capture on the same page works and listeners survive navigation and already-open iframes (a nav-safe `addInitScript`, a listener install on the current document, and installs in existing child frames). Iframe pointer coordinates stay frame-local; add the frame offset before recording if you need clicks inside an iframe.
3. `capture.mjs` writes a StageCut v0.4.0 compatible manifest: absolute `epochSeconds` timestamps on `frames[]` and `events[]`, a `stopEpochSeconds` cutoff, `viewport: {width, height}`, and pointer `events[].type` (`move` / `click`) with a numeric `button` index (`0` left, `1` middle, `2` right, `3` back, `4` forward). Do not replace these with relative `timeMs` or string button names — `stagecut encode-capture` rejects the old shape at parse time. Viewport metrics are captured at setup, so `stop()` still writes a manifest if the page closes. Frames are capped at `maxFrames` (default 600); when the cap is hit, the `capture.truncated` field is set to `true` and `stop()` returns `truncated` — treat a truncated capture as incomplete and re-record with a larger cap instead of encoding it as a full walkthrough.
4. `stop()` disables frame acceptance, drains in-flight frame writes, and only then publishes `manifest.json`, so every listed PNG exists and no late frame is omitted.
5. `stagecut encode-capture manifest.json -o recording.webm --fps 24 --json` samples timestamped PNGs onto a fixed FPS cadence (holding the last observed frame) and emits normalized event coordinates in adjacent `recording.json`. StageCut derives relative `source_ms` from the first frame and rescales client coordinates into recording pixels:
   - `source_ms = round((event.epochSeconds - firstFrame.epochSeconds) * 1000)`
   - `pixel_x = client_x * (frameWidth / viewport.width)`
   - `pixel_y = client_y * (frameHeight / viewport.height)`
6. Reference `recording.webm` and normalized `events` directly inside `screenplay.json`.
