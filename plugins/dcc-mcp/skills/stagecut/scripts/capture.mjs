#!/usr/bin/env node
// Timestamped CDP frame + pointer capture helper for StageCut (`stagecut encode-capture`).
// Requires Playwright in the calling project (`playwright` or `playwright-core`).
//
// The manifest written by stop() matches the StageCut v0.4.0 `capture.rs` contract:
//   { viewport: {width, height}, stopEpochSeconds, events: [{type, epochSeconds,
//     x, y, button}], frames: [{file, epochSeconds}] }
// Epoch seconds are absolute Unix timestamps; StageCut derives relative source_ms
// from the first frame and normalizes client-space coordinates to recording pixels.
import fs from "node:fs";
import path from "node:path";

// Playwright rejects registering the same exposed function twice on one Page, so the
// binding and navigation listeners are installed once per Page and every active
// capture subscribes to the shared stream.
const pageStates = new WeakMap();

function pageState(page) {
  let state = pageStates.get(page);
  if (!state) {
    state = { subscribers: new Set(), installed: false };
    pageStates.set(page, state);
  }
  return state;
}

// Serialized by Playwright into every document (the current one via evaluate,
// future ones via addInitScript). It never closes over module state.
function installPointerListeners() {
  if (window.__stagecutCaptureInstalled) return;
  window.__stagecutCaptureInstalled = true;
  const emit = (kind, event, button) => {
    if (typeof window.__stagecutPointer === "function") {
      window.__stagecutPointer({ kind, x: event.clientX, y: event.clientY, button });
    }
  };
  window.addEventListener("pointermove", (e) => emit("move", e, -1), {
    capture: true,
    passive: true,
  });
  window.addEventListener(
    "pointerdown",
    (e) => emit("click", e, e.button),
    { capture: true, passive: true },
  );
}

const BUTTON_INDEX = { left: 0, middle: 1, right: 2, back: 3, forward: 4 };

function assertFreshOutputDir(outputDir) {
  if (!fs.existsSync(outputDir)) return;
  const existing = fs.readdirSync(outputDir);
  const artifacts = existing.filter(
    (name) => name === "manifest.json" || /^frame-\d+\.png$/.test(name),
  );
  if (artifacts.length > 0) {
    throw new Error(
      `Capture output already exists in ${outputDir} (${artifacts.join(", ")}). ` +
        "Use a fresh directory; StageCut captures must never overwrite prior artifacts.",
    );
  }
}

/**
 * Attach CDP screencast and pointer tracking to a Playwright Page.
 * Writes PNG frames and a StageCut-compatible `manifest.json` into `outputDir`,
 * which must be fresh.
 */
export async function startCapture(page, outputDir, options = {}) {
  const { maxFrames = 600, everyNthFrame = 1 } = options;
  assertFreshOutputDir(outputDir);
  fs.mkdirSync(outputDir, { recursive: true });

  const state = pageState(page);
  if (!state.installed) {
    await page.exposeFunction("__stagecutPointer", (ev) => {
      for (const subscriber of state.subscribers) subscriber(ev);
    });
    await page.addInitScript(installPointerListeners);
    // addInitScript does not run in documents that are already loaded. Install
    // explicitly in the current frame and in every existing child frame; iframe
    // coordinates stay frame-local, so offsets must be normalized by the caller.
    await page.evaluate(installPointerListeners);
    for (const frame of page.frames()) {
      if (frame === page.mainFrame()) continue;
      try {
        await frame.evaluate(installPointerListeners);
      } catch {
        // A frame may detach between enumeration and evaluation.
      }
    }
    state.installed = true;
  }

  const cdp = await page.context().newCDPSession(page);
  const startHr = process.hrtime.bigint();
  const epochSeconds = () =>
    Number(startHr) / 1e9 + Number(process.hrtime.bigint() - startHr) / 1e9;

  // Retain viewport metrics at setup time; the page may close before stop().
  const viewport = await page.evaluate(() => ({
    width: window.innerWidth,
    height: window.innerHeight,
    deviceScaleFactor: window.devicePixelRatio || 1,
  }));

  const frames = [];
  const events = [];
  const onPointer = (ev) => {
    const button = Number(ev.button);
    const type = ev.kind === "click" ? "click" : "move";
    const entry = {
      type,
      epochSeconds: epochSeconds(),
      x: Number(ev.x) || 0,
      y: Number(ev.y) || 0,
    };
    if (type === "click") {
      entry.button = Number.isFinite(button) ? button : 0;
    }
    events.push(entry);
  };
  state.subscribers.add(onPointer);

  let frameIndex = 0;
  let truncated = false;
  // Once stop() starts, accepted frame handlers drain but no new frames are
  // written. A late already-encoding callback cannot add a frame to the manifest.
  let acceptingFrames = true;
  const pendingWrites = new Set();

  cdp.on("Page.screencastFrame", async (event) => {
    if (!acceptingFrames) return;
    const writing = (async () => {
      const frameEpoch = epochSeconds();
      try {
        await cdp.send("Page.screencastFrameAck", { sessionId: event.sessionId });
      } catch {
        // Ignore ack errors if the page is closing.
      }
      if (!acceptingFrames) return;
      if (frameIndex >= maxFrames) {
        truncated = true;
        return;
      }
      frameIndex += 1;
      const file = `frame-${String(frameIndex).padStart(5, "0")}.png`;
      fs.writeFileSync(path.join(outputDir, file), Buffer.from(event.data, "base64"));
      frames.push({ file, epochSeconds: frameEpoch });
    })();
    pendingWrites.add(writing);
    writing.finally(() => pendingWrites.delete(writing));
  });

  await cdp.send("Page.startScreencast", {
    format: "png",
    everyNthFrame,
  });

  return {
    recordMarker(kind, x, y, button = "left") {
      const entry = {
        type: kind === "click" ? "click" : "move",
        epochSeconds: epochSeconds(),
        x,
        y,
      };
      if (entry.type === "click") {
        entry.button = BUTTON_INDEX[button] ?? 0;
      }
      events.push(entry);
    },
    async stop() {
      state.subscribers.delete(onPointer);
      acceptingFrames = false;
      await Promise.allSettled([...pendingWrites]);
      try {
        await cdp.send("Page.stopScreencast");
      } catch {
        // Ignore stop errors if the page already closed.
      }
      events.sort((a, b) => a.epochSeconds - b.epochSeconds);
      const stopEpochSeconds = Math.max(
        epochSeconds(),
        frames.length ? frames[frames.length - 1].epochSeconds : Number.NEGATIVE_INFINITY,
      );
      const manifest = {
        viewport: { width: viewport.width, height: viewport.height },
        stopEpochSeconds,
        events,
        frames,
        capture: { version: 1, maxFrames, truncated, deviceScaleFactor: viewport.deviceScaleFactor },
      };
      const manifestPath = path.join(outputDir, "manifest.json");
      fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + "\n", "utf8");
      return {
        manifestPath,
        frameCount: frames.length,
        eventCount: events.length,
        truncated,
      };
    },
  };
}
