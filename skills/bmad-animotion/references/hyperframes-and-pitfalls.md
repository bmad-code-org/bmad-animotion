# HyperFrames Production Laws, Choreography, and Two-Stage Visual QA

Use this reference once Foundry sets and rigs (`references/foundry-sets-and-puppets.md`) and pre-render Audio QA (`references/audio-and-foley.md`) are passing.

Conventions: `{skill-root}` is the `bmad-animotion` skill folder.

## Blocking Plan & Staging Laws

Before writing `comp/chapters/<ch>/index.html`, write `comp/chapters/<ch>/blocking.md` listing the chapter's camera plan (2–3 purposeful moves), depth planes (`Z0` backdrop -> `Z1` rear cast -> `Z2` foreground occluders -> `Z3` front cast -> `Z4` atmosphere/VFX -> `Z5` HUD), cast entry/exit beats, and speaking cues.

- **Grounded floor contacts:** Plant every standing subject on a calibrated `sets.json` plane (`y_floor` inside `floor_bounds`, never on sloped borders or inside foreground props). Draw per-contact tucked ground shadows from `boots` / `feet` measurements, and keep solid characters opaque over VFX so additive or translucent effects do not ghost through solid puppets.
- **Natural facing & orientation:** Flip poses horizontally (`scale(-1, 1)`) whenever `natural_facing` opposes the direction of travel or the listener, and restore readable decals with `unmirror_rect` so text and badges never render backwards.
- **Purposeful idle & acting:** Keep subtle alive micro-motion (breath, blinks, ambient background loops) active across dialogue holds so scenes never freeze.
- **Resting arm posture:** Keep resting arms down by default and trigger brief gestures only during natural emphasis beats so raised arms do not read as frozen statues across long dialogue lines.
- **Clear sightlines:** Offset secondary cast and props laterally or onto a separate depth plane from a foreground speaker's silhouette so sightlines stay unobstructed.
- **Uncluttered UI & focal landmarks:** Keep titles and callouts outside `sets.json` `no_cover_zones`, fade lower-third or caption overlays to zero opacity when the beat finishes, and keep safe margins from all four frame edges so pills and subtitles never clip.
- **Craft-tier staging & surprise-and-delight floor (`cinematic` / `obsessive`):** Never leave a hero frozen in one static front-facing pose and framing across the film — block distinct body poses (`body_<pose>.png`), purposeful camera/shot-scale shifts across beats, and real handcrafted physical props/layers rather than flat Canvas2D `roundRect` placeholder cards. For `obsessive` scenes, deliver the planned **5–10 surprise-and-delight handcrafted details per scene** (reactive critters, working mechanisms, physical follow-through, light/particle interplay) subordinate to the story beat.

## HyperFrames Determinism & Sync Laws

- **Chapter sync & local data manifests:** Run `uv run "{skill-root}/scripts/sync_chapters.py" --project . --scaffold` (and re-run without `--scaffold` after any audio or voice-stem rebuild) to keep `#root` / `<audio>` durations synchronized with `audio/timeline.json` and copy runtime JSON manifests into each chapter's local `data/` folder so `fetch("./data/...")` succeeds in HyperFrames.
- **Offline GSAP bundle:** Keep GSAP local in `comp/shared/gsap.min.js` (run `npm i gsap` and re-run `uv run "{skill-root}/scripts/sync_chapters.py" --project .` if `gsap_local` is false) so renders never depend on a live CDN.
- **Markup invariants:** Keep the `#root` and `#stage-webgl` markup scaffolded by `scripts/sync_chapters.py` intact — retain `data-layout-allow-overflow="true"` on `#stage-webgl` (required for full-bleed sizing in `hyperframes check`), keep an explicit `id` on every `<audio>` tag, and match `html, body, #root` background to the scene's dark ground tone so chapter cuts never flash white.
- **Single deterministic timeline:** Drive every visual update exclusively from HyperFrames' master GSAP timeline clock `t` (`window.__hf.registerTimeline(tl)` with `onUpdate` calling `renderFrame(tl.time())`) — never `requestAnimationFrame`, `Date.now()`, `performance.now()`, or `Math.random()`, because parallel headless workers seek frames out of order.
- **Async boot readiness:** Preload every image, JSON manifest, and WebGL texture inside `async function boot()`, render the timeline's current time `tl.time()` (not hardcoded `0`, so seeks at snapshot time never race or flash frame 0) before resolving, and await boot readiness before HyperFrames captures frames so parallel workers never capture blank or stale canvases.
- **Exact 2.5D overlay lock:** Project every 2D overlay coordinate (cast feet, shadow anchors, glowing windows, animated prop slots, light sources) through `projectPlatePoint(plateX, plateY, depthVal, camParams)` from `comp/shared/webgl-25d.js` so 2D layers lock pixel-for-pixel to the WebGL parallax camera across zoom and pan moves.
- **Pre-render structural check:** Run `hyperframes check comp/chapters/<ch>` on every chapter before Gate A; fix every error or layout warning before taking snapshots.

## Two-Stage Visual QA (Gate A Snapshots -> Gate B MP4)

**Mandatory cold-context QA:** Every Gate A, Gate B, and post-edit re-check MUST execute in a **fresh, zero-context QA subagent** (or fresh session when subagents are unavailable) instructed to read `{skill-root}/references/visual-qa.md` in full and execute the fail-closed audit independently. Self-grading by the authoring agent is **forbidden**, and any visual/rig/scene change automatically triggers a brand-new fresh QA run.

### Gate A: Pre-Render Snapshot Audit — Full-Frame Wide Plates + 2x Crops (Before Rendering MP4s)

1. Generate compact active viseme, blink, and wide-plate timestamps without reading giant `audio/timeline.json` files raw:
   ```bash
   uv run "{skill-root}/scripts/sample_qa_timestamps.py" --timeline audio/timeline.json --out qa/qa_targets.json
   ```
   Populate `"crops"` in `qa/qa_targets.json` with tight crop boxes (`{chapter, group, label, local_ts, ts, box}`) for every speaking character's face/neck/badge, articulated joints, and attached limbs/props across active viseme and blink timestamps, and verify `"wide_samples"` covers every chapter's key beats.
2. Capture deduplicated per-chapter pre-render snapshots deterministically via `scripts/capture_snapshots.py`:
   ```bash
   uv run "{skill-root}/scripts/capture_snapshots.py" --project . --manifest qa/qa_targets.json --out-dir qa/snapshots --json
   ```
3. Extract standalone headerless full-frame wide plates (`wide/*.jpg`) and standalone 2x zoomed detail crops (`singles/*.jpg`) directly from the snapshot directory:
   ```bash
   uv run "{skill-root}/scripts/qa_inspect.py" --frames-dir qa/snapshots --manifest qa/qa_targets.json --out-dir qa/snap_audit --save-singles --upscale 2
   ```
4. Launch a **fresh QA subagent** (passing ONLY `{skill-root}/references/visual-qa.md`, `<project>/brief.md`, `qa/qa_targets.json`, `qa/snap_audit/wide/*.jpg`, and `qa/snap_audit/singles/*.jpg` — zero author commentary). Proceed to parallel MP4 rendering **only** after an unconditional `PASS`. On `FAIL`, batch **every** flagged defect (including missing poses or physical props) in one thorough pass before re-capturing and launching a brand-new fresh QA subagent so QA converges in 1–2 passes.

### Gate B: Parallel Render & Direct-from-MP4 QA

1. Render all chapters concurrently with hardware-tuned defaults and stitch the final MP4 with unified mastered audio:
   ```bash
   uv run "{skill-root}/scripts/render_chapters.py" --project . --out renders/final.mp4 --json
   ```
2. Run direct-from-MP4 loudness, A/V sync (`<= 0.05s`), frozen-segment, standalone full-frame wide plate (`wide/*.jpg`), and standalone 2x crop (`singles/*.jpg`) verification (uses global stitched `ts` from `qa/qa_targets.json` and the stitched MP4 from step 1):
   ```bash
   uv run "{skill-root}/scripts/qa_inspect.py" --mp4 renders/final.mp4 --manifest qa/qa_targets.json --out-dir qa/mp4_audit --save-singles --upscale 2 --target-lufs <target_lufs>
   ```
3. Verify `all_ok: true` in `scripts/qa_inspect.py` output, then launch a **fresh QA subagent** reading `{skill-root}/references/visual-qa.md` in full to inspect every `qa/mp4_audit/wide/*.jpg` and `qa/mp4_audit/singles/*.jpg` independently. Log the reviewer's verdict and inspected files in `qa/qa_report.md`; deliver **only** on an unconditional `PASS` after the final edit.
