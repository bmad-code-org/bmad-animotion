# HyperFrames Production, Modular Atmosphere, and Two-Stage Visual QA

Prerequisites before authoring scenes: recurring sets and rigs passed Foundry calibration (`foundry-sets-and-puppets.md`), and `audio/timeline.json` passed `qa_audio.py` (`audio-and-foley.md`).

Conventions: `{skill-root}` is the `bmad-animotion` skill folder. Run scripts via `uv run "{skill-root}/scripts/<name>.py"` and check `--help` for full flags.

## 1. Blocking, Direction, and Modular Atmosphere

Write a concise beat-blocking plan at `comp/chapters/<ch_id>/blocking.md` before authoring chapter code, specifying actor depth planes and positions, body poses, head/expression states, speaker/addressee, movement, and beat cadence.

### Blocking & Continuity Rules

- **Story-driven facing:** Derive horizontal flips using `resolveFacing(actorX, targetX, naturalFacing)` in `comp/shared/rigs.js` from each pose's verified `natural_facing` (`left`, `right`, `front`) rather than hardcoded `flipX` booleans so gaze, interaction, and travel direction match the story.
- **Continuous motion:** Traverse floors via articulated locomotion, stepped 12fps walk/hop arcs (`getStepArcOffset` in `comp/shared/rigs.js`), or clean cuts on action rather than sliding static cutouts sideways. Animate transitions across X and depth planes, keep solid characters opaque over VFX, and motivate exits with movement or a cut.
- **Grounded dialogue:** Anchor stationary full-body characters at `y_floor` with floor-glued horizontal shear (`leanSkewX` 0.008–0.014) and individual per-sole `boots` contact shadows via `drawDetachedPuppet` in `comp/shared/rigs.js` — rigid-body rotation or vertical bob lifts planted feet off the ground, and a single midpoint oval leaves recessed 3/4 back soles hovering.
- **Idle acting & cadence:** Lead dialogue with independent neck-pivoted head turns, nods, and facial states; keep resting arms down by default and trigger brief gestures only during natural pauses. Give non-speaking cast subtle blinks, glances, secondary overlap, or pose shifts every 2 to 4 seconds to avoid unmotivated static holds beyond ~8 to 10 seconds.
- **Set geometry & staging:** Keep UI cards and captions outside `no_cover_zones`, keep actor feet inside `floor_bounds`, leave walk-behind clearance and clear sightlines to background openings and focal gags, seat tabletop props dead-flat without shadow gaps or fixture intersections, and align interactive sub-props along the receiving device's physical axis.
- **Spoken-beat sync:** When narration enumerates distinct items, concepts, or steps sequentially, swap or reveal matching visuals on each item's spoken timestamp rather than holding one graphic across the list.
- **Platform end-screens (YouTube/series only):** Leave the final ~20 seconds cleanly framed with unobstructed room for clickable end-cards and zero placeholder text.

### Modular Atmosphere Layer (`atmosphere.js`)

Isolate exterior activity, weather/particles, animated set slots, light-shaft motes, and subject-environment reactions into a modular `atmosphere.js` layer keyed by the active tier (`minimal` | `living` | `cinematic` | `obsessive`) and anchored to `sets.json` sockets. Draft at `minimal` while locking script and blocking, then upgrade the tier in a polish pass without touching cue timing; keep atmospheric motion visually subordinate to the active speaker and focal action.

## 2. HyperFrames Chapter Contract & 2.5D Overlay Lock

Use `uv run "{skill-root}/scripts/sync_chapters.py" --project . --scaffold` to scaffold and keep chapter `index.html` files and local `data/` manifests synchronized with `audio/timeline.json`.

- **Composition markup:** Keep `<div id="root" data-composition-id="..." data-start="0" data-duration="..." data-width="1920" data-height="1080" data-fps="...">`, `<canvas id="stage-webgl" width="1920" height="1080" data-layout-allow-overflow="true"></canvas>` (`data-layout-allow-overflow="true"` allows full-bleed canvas sizing in `hyperframes check`), and an explicit `id="..."` on every `<audio>` tag (required by `hyperframes check`). Match `html, body, #root` background to the scene's dark ground tone so transitions never flash white.
- **Deterministic boot & clock:** In `chapter_boot.js` (`<script type="module">`), `await document.fonts.ready` and `await preloadAllAssets()` at top level before registering one paused GSAP timeline on `window.__timelines[compId]` (driving `state.t` linearly and calling `drawFrame(state.t)` in `onUpdate`), and call `drawFrame(0)` immediately on boot because paused timelines do not fire `onUpdate` at `t=0` (preventing black frame-0 captures). Derive all render-critical motion strictly from `t` (no `Math.random()`, `Date.now()`, `performance.now()`, or `requestAnimationFrame`) because HyperFrames renders frames out of order across parallel seek workers.
- **External assets & local data:** Pass `--include-outside-files` when symlinking media outside the chapter root, and keep runtime JSON manifests synced into each chapter's local `data/` directory via `sync_chapters.py` so browser `fetch()` resolves them inside bundled renders.
- **Handcrafted cadence:** Step puppet poses, replacement heads, secondary pivots, and IK updates on 12fps twos (`step12(t)`) and speech visemes on 8–10fps holds (`step9(t)`). Prefer `24 fps` for stop-motion/cutout films (exact 2:1 cadence and faster renders) and `30 fps` for smooth motion graphics.
- **2.5D overlay lock:** Raw-plate coordinates drift visibly under WebGL zoom and parallax; lock room-anchored inserts, apertures, beams, and animated set layers using one of three patterns:
  - *Pre-composite:* paint flat screens, masked exterior openings, depth wipes, and flat region swaps onto a `1920x1080` offscreen plate canvas before calling `stage3d.render()` for 0.0px lockstep under zoom, parallax, bokeh, lighting, and grain.
  - *Forward-projection:* project volumetric cones, flares, rising particles, or callouts using `projectPlatePoint` / `projectPlateRect` (`comp/shared/webgl-25d.js`) with identical `camParams` and sampled depth.
  - *Perspective surface warp:* measure a 4-corner `board_quad` on the raw plate, render flat UI offscreen, and blit onto the forward-projected trapezoid in perspective strips so diagrams sit physically glued to angled easels, boards, or screens.
- **Pre-snapshot lint:** Pass `hyperframes check <chapter_dir>` with 0 errors and 0 warnings before snapshots or renders.

## 3. Two-Stage Visual QA (Standalone 2x Crops, No Packed Mosaics)

Re-verify every affected state after any coordinate, sprite, pivot, pose, overlay, or render change. Inspect standalone zoomed tight crops (`--save-singles --upscale 2`) rather than packed multi-row mosaics, which downsample seams out of view. Test every speaking pose across its full active speech state matrix (`closed`, `mid`, `wide`, `o`, `blink`, plus active expressions) sampled directly from speaking cues using `uv run "{skill-root}/scripts/sample_qa_timestamps.py" --timeline audio/timeline.json --out qa/qa_targets.json`. Inspect wide `960x540` (max 2-up) plates and standalone 2x crops adversarially (or hand the crop directory and checklist below to a fresh read-only review subagent).

### Gate A — Pre-Render Snapshots (Before Full MP4 Renders)

1. Capture active speaking cues, blinks, facing changes, joint extremes, atmosphere layers, and VFX anchors via `hyperframes snapshot` into `qa/snapshots/` (naming frames `t_<ts:.2f>.png` or listing explicit `frame` filenames in `qa/qa_targets.json`).
2. Extract standalone 2x tight crops and wide plates:
   ```bash
   uv run "{skill-root}/scripts/qa_inspect.py" \
     --frames-dir qa/snapshots --manifest qa/qa_targets.json \
     --out-dir qa/snap_audit --save-singles --upscale 2
   ```
3. Inspect every standalone crop and wide plate via `read_file`. Proceed to MP4 rendering only when all visual categories below pass with zero open defects.

### Gate B — Parallel Render & Direct-from-MP4 QA

1. Render chapters concurrently and stitch the mastered MP4:
   ```bash
   uv run "{skill-root}/scripts/render_chapters.py" --project . --json
   ```
2. Run technical and visual QA directly on the rendered MP4 (pass `--target-lufs` if targeting non-web loudness):
   ```bash
   uv run "{skill-root}/scripts/qa_inspect.py" \
     --mp4 renders/<project>_final.mp4 --manifest qa/qa_targets.json \
     --out-dir qa/mp4_audit --save-singles --upscale 2
   ```
3. Deliver only when `qa_inspect.py` and `qa_audio.py` report `all_ok: true` (A/V drift `<= 0.05s`, loudness within `target_lufs +/- 1.0 LUFS` and `<= -1.0 dBTP`, zero raw frozen segments, every flagged `dead_visual_holds` resolved or intentionally motivated) AND every standalone crop and wide plate passes all visual categories below (log pass/fail results in `qa/qa_report.md`):

- **Faces & heads (2x crops during active speech across every speech state + blink):** single cohesive mouth and eyes per viseme, clean neck-socket seating, and no unframed waist-up cutoffs in open space.
- **Articulated joints & pivots (1:1/2x crops across neutral, flipped, bent, and stride extremes):** concentric hinges without step-offs, double-joint bulges, or stray alpha slivers.
- **Grounding & resting props (1:1/2x crops):** leveled ground contacts, `0px` foot lift on stationary poses, and tight per-contact shadows tucked beneath every foot or prop base.
- **Text, badges & UI (1:1 crops):** un-mirrored badges at 100% outer border coverage; clean spelling, padding, no overflow, and clear separation from landmarks and subjects.
- **Blocking, 2.5D lock & staging (960x540 plates + 2x anchor crops):** story-consistent facing and continuous motion; beams meet exact apertures, clipped optical loupes stay inside inner bezels, tilted-surface overlays match perspective, animated prop parts show zero double-imaging, and layered atmosphere stays subordinate to the focal beat.
