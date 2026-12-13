# HyperFrames Production Laws, Choreography, and Two-Stage Visual QA

Use this reference once Foundry sets and rigs (`references/foundry-sets-and-puppets.md`) and pre-render Audio QA (`references/audio-and-foley.md`) are passing.

Conventions: `{skill-root}` is the `bmad-animotion` skill folder. Run scripts via `uv run "{skill-root}/scripts/<name>.py"` and check `--help` for full flags.

## Blocking Plan & Staging Laws

Before writing `comp/chapters/<ch>/index.html`, write `comp/chapters/<ch>/blocking.md` listing the chapter's camera plan (2–3 purposeful moves), depth planes (`Z0` backdrop -> `Z1` rear cast -> `Z2` foreground occluders -> `Z3` front cast -> `Z4` atmosphere/VFX -> `Z5` HUD), cast entry/exit beats, and speaking cues.

- **Grounded floor contacts:** Plant every standing subject on a calibrated `sets.json` plane (`y_floor` inside `floor_bounds`, never on sloped borders or inside foreground props). Draw per-contact tucked ground shadows from `boots` / `feet` measurements, and keep solid characters opaque over VFX so additive or translucent effects do not ghost through solid puppets.
- **Natural facing & orientation:** Flip poses horizontally (`scale(-1, 1)`) whenever `natural_facing` opposes the direction of travel or the listener, and restore readable decals cleanly with `unmirror_rect` so text and badges never render backwards.
- **Purposeful idle & acting:** Keep subtle alive micro-motion (breath, blinks, ambient background loops) active across dialogue holds so scenes never freeze.
- **Resting arm posture:** Keep resting arms down by default and trigger brief gestures only during natural emphasis beats so raised arms do not read as frozen statues across long dialogue lines.
- **Clear sightlines:** Never park secondary cast or props directly behind a foreground speaker's silhouette; offset them laterally or step them onto a distinct depth plane.
- **Non-overlapping staging:** Maintain clean lateral margins between neighboring cast members unless physical contact is explicitly directed.
- **Dedicated cutaway framing:** Show close-up reactions or inserts cleanly in dedicated cutaway beats rather than cramming them over busy foreground staging.
- **Uncluttered UI & focal landmarks:** Keep titles and callouts outside `sets.json` `no_cover_zones`, and fade lower-third or caption overlays cleanly when the beat finishes.

## HyperFrames Determinism & Sync Laws

Run `uv run "{skill-root}/scripts/sync_chapters.py" --project . --scaffold` (and re-run without `--scaffold` after any audio or voice-stem rebuild) to keep `#root` / `<audio>` durations synchronized with `audio/timeline.json`, ensure local offline `comp/shared/gsap.min.js` (install via `npm i gsap` if missing so renders never depend on a live CDN), and copy runtime JSON manifests into each chapter's local `data/` folder so `fetch("./data/...")` succeeds in HyperFrames.

- **Markup invariants:** Keep the `#root` and `#stage-webgl` markup scaffolded by `scripts/sync_chapters.py` intact — retain `data-layout-allow-overflow="true"` on `#stage-webgl` (required for full-bleed sizing in `hyperframes check`), keep an explicit `id` on every `<audio>` tag, and match `html, body, #root` background to the scene's dark ground tone so chapter cuts never flash white.
- **Single deterministic timeline:** Drive every visual update exclusively from HyperFrames' master GSAP timeline clock `t` (`window.__hf.registerTimeline(tl)` with `onUpdate` calling `renderFrame(tl.time())`) — never `requestAnimationFrame`, `Date.now()`, `performance.now()`, or `Math.random()`, because parallel headless workers seek frames out of order.
- **Async boot readiness:** Preload every image, JSON manifest, and WebGL texture inside `async function boot()`, render the `t = 0` frame before resolving, and await boot readiness before HyperFrames captures frame 0 so parallel workers never capture blank canvases.
- **Exact 2.5D overlay lock:** Project every 2D overlay coordinate (cast feet, shadow anchors, glowing windows, animated prop slots, light sources) through `projectPlatePoint(plateX, plateY, depthVal, camParams)` from `comp/shared/webgl-25d.js` so 2D layers lock pixel-for-pixel to the WebGL parallax camera across zoom and pan moves.
- **Pre-render structural check:** Run `hyperframes check comp/chapters/<ch>` on every chapter before Gate A; fix every error or layout warning before taking snapshots.

## Two-Stage Visual QA (Gate A Snapshots -> Gate B MP4)

Never evaluate faces, lip-sync, neck seams, joints, or badges on downsampled 6-up or 8-up contact mosaics — downsampling hides double mouths, floating necks, and mirrored badges.

### Gate A: Pre-Render Snapshot Crop Audit (Before Rendering MP4s)

1. Generate compact active viseme, blink, and wide-plate timestamps without reading giant `audio/timeline.json` files raw:
   ```bash
   uv run "{skill-root}/scripts/sample_qa_timestamps.py" --timeline audio/timeline.json --out qa/qa_targets.json
   ```
   Populate `"crops"` in `qa/qa_targets.json` with tight crop boxes (`{chapter, group, label, local_ts, ts, box}`) for every speaking character's face/neck/badge and articulated joints across active viseme and blink timestamps.
2. Capture static pre-render chapter frames with `hyperframes snapshot` into `qa/snapshots/<chapter>/t_<local_ts:.2f>.png` using each entry's `local_ts` (chapters start at `data-start="0"`).
3. Crop standalone 2x zoomed singles directly from the snapshot directory:
   ```bash
   uv run "{skill-root}/scripts/qa_inspect.py" --frames-dir qa/snapshots --manifest qa/qa_targets.json --out-dir qa/snap_audit --save-singles --upscale 2
   ```
4. Inspect **every** standalone image in `qa/snap_audit/singles/*.jpg` plus wide plates by opening the rendered images directly (using a fresh review pass when available so author bias never excuses defects). Proceed to parallel MP4 rendering only when zero double mouths, floating necks, detached joints, mirrored decals, or bad floor contacts remain.

### Gate B: Parallel Render & Direct-from-MP4 QA

1. Render all chapters concurrently with hardware-tuned defaults and stitch the final MP4 with unified mastered audio:
   ```bash
   uv run "{skill-root}/scripts/render_chapters.py" --project . --json
   ```
2. Run direct-from-MP4 loudness, A/V sync (`<= 0.05s`), frozen-segment, and standalone 2x crop verification (uses global stitched `ts` from `qa/qa_targets.json`):
   ```bash
   uv run "{skill-root}/scripts/qa_inspect.py" --mp4 renders/final.mp4 --manifest qa/qa_targets.json --out-dir qa/mp4_audit --save-singles --upscale 2 --target-lufs <lufs>
   ```
3. Inspect every wide plate and standalone 2x crop in `qa/mp4_audit/singles/*.jpg` by opening the rendered images directly, verify `all_ok: true` in `scripts/qa_inspect.py` output, and log pass/fail evidence in `qa/qa_report.md` before final delivery.
