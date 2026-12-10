#!/usr/bin/env node
// Timestamped CDP frame + pointer capture helper for StageCut (`stagecut encode-capture`).
// Requires Playwright in the calling project (`playwright` or `playwright-core`).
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

// Serialized by Playwright into every document (current page via evaluate, future
// documents via addInitScript). It never closes over module state.
function installPointerListeners() {
  if (window.__stagecutCaptureInstalled) return;
  window.__stagecutCaptureInstalled = true;
  const emit = (kind, event, button) => {
    if (typeof window.__stagecutPointer === "function") {
      window.__stagecutPointer({
        kind,
        x: event.clientX,
        y: event.clientY,
        button,
      });
    }
  };
  window.addEventListener("pointermove", (e) => emit("move", e, "left"), {
    capture: true,
    passive: true,
  });
  window.addEventListener(
    "pointerdown",
    (e) => emit("click", e, e.button === 2 ? "right" : e.button === 1 ? "middle" : "left"),
    { capture: true, passive: true },
  );
}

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
 * Writes PNG frames and `manifest.json` into `outputDir`, which must be fresh.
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
    await page.evaluate(installPointerListeners);
    state.installed = true;
  }

  const cdp = await page.context().newCDPSession(page);
  const startHr = process.hrtime.bigint();
  const elapsedMs = () => Number((process.hrtime.bigint() - startHr) / 1_000_000n);

  // Retain viewport metrics at setup time; the page may close before stop().
  const viewport = await page.evaluate(() => ({
    width: window.innerWidth,
    height: window.innerHeight,
    deviceScaleFactor: window.devicePixelRatio || 1,
  }));

  const frames = [];
  const pointer = [];
  const onPointer = (ev) => {
    pointer.push({
      timeMs: elapsedMs(),
      x: Number(ev.x) || 0,
      y: Number(ev.y) || 0,
      kind: ev.kind === "click" ? "click" : "move",
      ...(ev.kind === "click" ? { button: ev.button || "left" } : {}),
    });
  };
  state.subscribers.add(onPointer);

  let frameIndex = 0;
  let truncated = false;

  cdp.on("Page.screencastFrame", async (event) => {
    const timeMs = elapsedMs();
    try {
      await cdp.send("Page.screencastFrameAck", { sessionId: event.sessionId });
    } catch {
      // Ignore ack errors if the page is closing.
    }
    if (frameIndex >= maxFrames) {
      truncated = true;
      return;
    }
    frameIndex += 1;
    const file = `frame-${String(frameIndex).padStart(5, "0")}.png`;
    fs.writeFileSync(path.join(outputDir, file), Buffer.from(event.data, "base64"));
    frames.push({ timeMs, file });
  });

  await cdp.send("Page.startScreencast", {
    format: "png",
    everyNthFrame,
  });

  return {
    recordMarker(kind, x, y, button = "left") {
      pointer.push({ timeMs: elapsedMs(), x, y, kind, ...(kind === "click" ? { button } : {}) });
    },
    async stop() {
      state.subscribers.delete(onPointer);
      try {
        await cdp.send("Page.stopScreencast");
      } catch {
        // Ignore stop errors if the page already closed.
      }
      const manifest = {
        version: 1,
        viewport,
        maxFrames,
        truncated,
        frames,
        pointer,
      };
      const manifestPath = path.join(outputDir, "manifest.json");
      fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + "\n", "utf8");
      return {
        manifestPath,
        frameCount: frames.length,
        pointerCount: pointer.length,
        truncated,
      };
    },
  };
}
