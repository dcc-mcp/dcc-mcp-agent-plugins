# StageCut Screenplay JSON Contract

Run `stagecut schema --json` for the authoritative draft 2020-12 JSON Schema, including
a schema-valid `example` object. StageCut v0.4.0 rejects unknown fields, so copy the
shape below (or the schema example) rather than inventing keys.

## Top-level structure

The four required top-level keys are `version`, `recording`, `edit`, and `render`.
Clips, cover, camera, captions, highlights, and redactions all live **inside `edit`**;
do not put them at the top level.

```json
{
  "version": 1,
  "recording": {
    "path": "/abs/path/raw.webm",
    "platform": "windows",
    "dimensions": { "width": 1280, "height": 720 },
    "events": [
      { "type": "move", "source_ms": 0, "position": { "x": 100, "y": 180 } },
      { "type": "shortcut", "source_ms": 1300, "key": "K", "modifiers": ["CMD"] },
      { "type": "click", "source_ms": 1500, "position": { "x": 650, "y": 200 } }
    ]
  },
  "edit": {
    "clips": [
      { "start_ms": 500, "end_ms": 4500, "speed": 1.0 },
      { "start_ms": 4500, "end_ms": 10500, "speed": 2.5 },
      { "start_ms": 10500, "end_ms": 15000, "speed": 1.0 }
    ],
    "cover": { "at_ms": 10000 },
    "camera": [
      { "at_ms": 0, "center": { "x": 640, "y": 360 }, "zoom": 1.0 },
      { "at_ms": 1200, "center": { "x": 640, "y": 360 }, "zoom": 1.5 }
    ],
    "captions": [
      { "start_ms": 200, "end_ms": 3800, "text": "Open the settings panel" }
    ],
    "highlights": [
      { "start_ms": 1400, "end_ms": 3400, "rect": { "x": 420, "y": 240, "width": 260, "height": 90 } }
    ],
    "redactions": [
      { "start_ms": 0, "end_ms": 4000, "rect": { "x": 10, "y": 10, "width": 220, "height": 32 } }
    ]
  },
  "render": { "width": 1280, "height": 720, "fps": 30 }
}
```

## Key rules

- `render.width` and `render.height` must be even integers (VP9 `yuv420p` requirement).
- `recording.events` are tagged objects ordered by `source_ms`, measured from frame 0
  in full decoded recording pixels. Use `recording.events` for pointer moves, clicks,
  and shortcut badges (`type: "shortcut"`, `key`, `modifiers`), not top-level arrays.
- The story duration here is `4000 + 6000 / 2.5 + 4500 = 10900` ms. `cover.at_ms`
  selects the story frame encoded as frame 0 without shifting story timestamps, so it
  must stay within that duration; use a value such as `10000`, never `12000` here.
- A speed-1 clip does **not** enable audio by itself. When the demonstration needs the
  recorded audio, set `"audio": { "source_track": 0 }` inside `edit`. The chosen audio
  track requires contiguous speed-1 clips; omit `edit.audio` for silent output.
- Use timed `edit.redactions` (each with `start_ms`, `end_ms`, and `rect`) for privacy
  masks; there is no top-level `privacy` array. Camera keyframes use `center` + `zoom`
  with no `duration_ms` field, and the first keyframe must be at `at_ms: 0` — StageCut
  rejects a camera timeline that does not start at zero.
- Always preview 2–4 timestamps via `stagecut frame screenplay.json --at-ms <ms> -o review.png` before running `stagecut render`.
