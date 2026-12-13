# HyperFrames Production, Modular Atmosphere, Audio, and Anti-Blind-Spot QA

## 1. Story-Driven Blocking, Direction, and Modular Atmosphere Layers

Before writing scene choreography, write a concise beat-blocking plan per chapter specifying actor planes and positions, body pose, head/expression state, speaker, addressee, movement, and visual beat cadence.

### Blocking and Continuity Laws

- Derive horizontal facing from story intent using each pose's verified `natural_facing` (`left`, `right`, or `front`) rather than hardcoded `flipX` booleans:

```js
export function resolveFacing(actorX, targetX, naturalFacing = "right") {
  if (naturalFacing === "front") return false;
  const wantRight = targetX >= actorX;
  return naturalFacing === "right" ? !wantRight : wantRight;
}
```

- Keep interaction, gaze, and travel direction consistent with the story: conversing subjects orient toward each other or their shared focal point; left-edge narrators orient inward rather than into the frame edge; moving subjects face their direction of travel.
- Never slide a static cutout sideways across a floor: use articulated locomotion, stepped 12fps stop-motion walk/hop arcs with foot lift and body tilt, or cut cleanly on action.
- Never teleport subjects across X or depth planes in a single frame, never turn solid characters into semi-transparent ghosts over VFX, and never drop cast members out of a room without a motivated exit.
- Keep standing bodies grounded and physically weighted during dialogue without hovering feet: NEVER apply rigid-body `ctx.rotate()` or vertical `bobY` lift to a stationary full-body subject, because rotating or bouncing around a floor midpoint visibly lifts one or both soles off the ground. Instead, apply subtle **floor-glued horizontal shear** (`ctx.transform(1, 0, leanSkewX, 1, 0, 0)` with `leanSkewX ~ 0.008 to 0.014` anchored at `y_floor`) so the torso breathes and leans naturally while EVERY pixel along `y_floor` moves `0.000px`, paired with individual contact shadows drawn directly beneath each foot/paw/base's measured sole `[cx, sole_y, rx]` (never a single offset oval that leaves a recessed 3/4 back foot hovering). Let independent neck-pivoted head turns, nods, and facial states lead the performance. Keep resting arms down by default and trigger signature idle gestures briefly during natural pauses or listening beats rather than freezing an arm held up indefinitely.
- Keep foreground props and story gags unobstructed: measure blocking horizontally so cast members never stand directly in front of a focal environmental gag, animated hearth/machine, or background opening, and check tabletop prop shadows and vertical floor offsets at 2x magnification so resting objects sit dead-flat on their supporting surface with zero shadow gap.
- Optional post-credits outtakes and platform end-screen composition: when targeting YouTube or multi-episode series, leave the final ~20 seconds framed cleanly (for example, a live outtake/blooper monitor or calm world vignette on one side paired with clean, recessed end-card frames on the opposite side with no placeholder text) so clickable platform cards drop straight in without covering active characters or titles.
- Keep scenes alive without distraction: give non-speaking cast subtle blinks, head nods/glances on their neck sockets, secondary attachment overlap, or pose shifts every 2 to 4 seconds; avoid unmotivated static visual holds beyond ~8 to 10 seconds.
- Respect set geometry and physical staging: never place UI cards, captions, or overlays over `no_cover_zones`, keep all actor feet within `floor_bounds`, orient foreground furniture naturally with realistic walk-behind clearance and unobstructed view of background openings, seat tabletop props flat without intersecting fixtures, and align interactive sub-props along the receiving device's real physical axis.
- Keep spoken beats visually synchronized: when narration enumerates distinct historical examples, concepts, or steps sequentially, swap or reveal a matching visual for each item on its exact spoken timestamp rather than holding one static graphic across the entire list.

### Modular Atmosphere Polish Pass (`atmosphere.js`)

Isolate all scene-atmosphere layers (distant exterior activity behind openings, environmental weather/particles, embedded animated set props, light-shaft motes, and physical subject-environment reactions) into a clean modular layer keyed by the active tier (`minimal` | `living` | `cinematic` | `obsessive`) and anchored to `sets.json` sockets:

- Draft workflow: run at `minimal` while iterating on script, pacing, blocking, and rough acting so renders stay fast and zero polish work is wasted on beats that get cut.
- Polish pass: once picture and timing lock (alongside or right before final master voice swap), switch scenes up to `living`, `cinematic`, or `obsessive` to layer multiple complementary environmental details across background, midground, and foreground without disturbing cue timing or character choreography.
- Hierarchy check: atmospheric motion must enrich mood and spatial depth without competing visually against the active speaker or main action.

## 2. Self-Contained HyperFrames Contract, Boot, and 2.5D Overlay Lock

Even if a user has not installed separate HyperFrames skills, follow this minimal deterministic contract on every chapter `index.html`:

- Root composition element: `<div id="root" data-composition-id="ch01-opening" data-start="0" data-duration="42.5000" data-width="1920" data-height="1080" data-fps="24">` containing a full-frame `<canvas id="stage-webgl" width="1920" height="1080" data-layout-allow-overflow="true"></canvas>` and `<audio id="audio-ch01" class="clip" data-track-index="1" src="./audio/chapters/ch01_mix.wav" data-start="0" data-duration="42.5000" data-volume="1.0"></audio>`.
- Single paused timeline: register one paused GSAP timeline on `window.__timelines[compId]` (`gsap.timeline({ paused: true })`) that drives `state.t` from `0` to `DURATION` with `ease: "none"` and calls `drawFrame(state.t)` in `onUpdate` (AND calls `drawFrame(0)` immediately on boot!). Never use `Math.random()`, `Date.now()`, `performance.now()`, or `requestAnimationFrame` for render-critical animation.
- Top-level ESM await: in `chapter_boot.js` (`<script type="module">`), always `await document.fonts.ready` and `await preloadAllAssets()` at top level BEFORE registering `window.__timelines[compId]` so `hyperframes snapshot` never captures frame 0 black.
- Audio element ID: every `<audio>` tag MUST include an explicit `id="..."` attribute so `hyperframes check` passes cleanly.
- Opaque stage ground: match `html, body, #root` background to the scene's dark ground tone and keep `WebGL25DStage` opaque so transitions never flash white.
- External assets and JSON: pass `--include-outside-files` to `hyperframes render` when symlinking outside the chapter root, and copy runtime JSON manifests into each chapter's local `data/` folder before rendering.
- Hardware-tuned parallel chapter rendering: run `python3 <SKILL_DIR>/scripts/render_chapters.py --project .` to automatically apply the machine profile from `~/.local/share/bmad-animotion/config.json` (`parallel_chapters`, `workers_per_chapter`, `--gpu` hardware encode, and `--fps 24` for stop-motion twos).
- Locking 2D overlays and living set layers to a 2.5D WebGL background: NEVER draw room-anchored inserts, apertures, beams, animated room props, or depth wipes at static raw-plate pixel coordinates over a zoomed/parallax-warped stage. Use one of two exact patterns:
  - Pre-composite pattern (best for flat screens, masked exterior openings, depth wipes, and flat embedded Swap Slots): paint onto a `1920x1080` plate canvas BEFORE calling `stage3d.render(plateCanvas, depthImg, depthKey, camParams)` for guaranteed 0.0px lockstep under zoom, parallax, bokeh, dynamic normal lighting, and grain.
  - Forward-projection pattern (best for volumetric light cones, lens flares, rising particles, or callouts anchored to a foreground prop): import `projectPlatePoint` / `projectPlateRect` from `webgl-25d.js` using the exact same `camParams` and sampled depth.
  - Perspective surface warp pattern (best for diagrams, cards, or demos displayed on a tilted easel, board, monitor, or sign): measure the exact 4-corner surface quad on the raw plate (`board_quad`), render flat UI onto an offscreen canvas, and blit it onto the forward-projected trapezoid with perspective-foreshortened strips so overlays sit physically glued to the angled plane.
- Step puppet poses, replacement heads, secondary pivots, and IK updates on 12fps twos (`Math.floor(t * 12) / 12`) and speech head swaps on 8 to 10fps holds for tactile handcrafted cadence. Prefer `24 fps` for stop-motion/cutout films (exact 2:1 frame cadence + 20% faster renders) and `30 fps` for smooth motion graphics.
- Always run `hyperframes check <chapter_dir>` (0 errors, 0 warnings) before snapshots or renders.

## 3. Audio-First Modularity and Pre-Render Audio Gate

See [audio-and-foley.md](./audio-and-foley.md) for the complete cross-platform workflow (`scripts/build_audio.py`, `scripts/sfx.py`, and one-command final master voice swap).

- Pre-render audio gate: run `<SKILL_DIR>/scripts/qa_audio.py` BEFORE rendering a single chapter:

```bash
python3 <SKILL_DIR>/scripts/qa_audio.py \
  --timeline audio/timeline.json \
  --chapters-dir audio/chapters \
  --min-snr-db 12.0 \
  --max-spread-db 2.5
```

- Master ONCE on the unified concatenated track targeting the project's broadcast loudness default (`loudnorm=I=-14.0:TP=-1.6:LRA=11` for YouTube/web; configurable for broadcast TV `-24 LKFS` or podcast targets) before slicing per-chapter WAVs and AAC muxing so chapter seams have 0.0 dB jump and the final MP4 lands cleanly within target tolerance (`<= -1.0 dBTP`). Remember `>= 12 dB` speech-over-music SNR is a minimum clarity floor; actual measured per-chapter values will naturally vary above that threshold.

## 4. Anti-Blind-Spot Two-Stage Visual QA (No Packed Mosaics!)

### Why QA Misses Obvious Bugs (And How We Prevent It)

1. Unverified edits (Rule of Changed Pixels): changing a coordinate, scale, socket, sprite, or overlay and skipping direct visual proof on every affected state lets broken edits ship straight into the final render. Every edit MUST be visually validated afterward via standalone tight zoomed crops across all its states before moving on.
2. Vision resolution dilution: packing 6 to 18 faces or joints into one composite JPG downsamples fine seams out of view. ALWAYS inspect standalone zoomed tight crops (`--save-singles --upscale 2`) for faces, joints, badges, and VFX anchors.
3. Testing silent frames or only one state: inspecting a subject only while silent, blinking, or on one expression misses failures that appear on other active speech shapes. ALWAYS inspect the full active state matrix (`closed`, `mid`, `wide`, `o`, `blink`, plus expression states) on EVERY pose that speaks, sampled directly from active cues in `timeline.json`.
4. Confirmation bias: checking only the timestamps of things you just edited leaves untouched failure modes invisible. Inspect wide sequence plates AND standalone tight crops adversarially (or pass the generated crop directory + checklist to a fresh read-only review subagent).

### Gate A: Fast Pre-Render Snapshot Audit (Before Full 1080p MP4 Renders)

Capture key frames across every chapter via `hyperframes snapshot` (active mid-word speaking cues for EVERY subject and pose, blinks, facing changes, articulated bend/stride extremes, living atmosphere layers, VFX anchors, and titles). Inspect large 960x540 wide plates AND standalone 2x tight crops via `read_file`, fixing defects in seconds before rendering.

### Gate B: Direct-from-MP4 Multi-Target QA

After rendering and muxing the final MP4, run `scripts/qa_inspect.py` with `--manifest`, `--save-singles`, and `--upscale 2`:

```bash
python3 <SKILL_DIR>/scripts/qa_inspect.py \
  --mp4 renders/final.mp4 \
  --manifest qa/qa_targets.json \
  --out-dir qa/mp4_audit \
  --save-singles \
  --upscale 2
```

### Mandatory 7-Point Adversarial Defect-Hunt Checklist

Inspect every standalone tight crop and large wide plate via `read_file` and log pass/fail for all 7 before delivery:

1. Faces, heads, and expressions (standalone 2x tight crops during ACTIVE speech across every speech state + blink): zero double mouths, zero ghost seams, zero vector eyelids, clean neck-socket seating, zero floating waist-up cutoffs in open space.
2. Articulated joints, secondary attachments, and locomotion (standalone 1:1/2x crops): every hinge, neck, and secondary pivot seats concentrically across neutral, flipped, bent, and mid-stride extremes with zero step-offs, zero double-joint bulges, zero stray alpha slivers from crop/erase boundaries, leveled ground contacts, floor-glued standing poses (`0px` foot lift when stationary), and tight per-contact shadows tucked directly beneath every foot or resting prop base.
3. Text, badges, and UI (standalone 1:1 crops): every emblem or text decal stays un-mirrored at 100% border coverage; every title, pill, and overlay has clean spelling, padding, no overflow, and zero overlap with set landmarks or subjects.
4. Blocking, gaze, and continuity (large 960x540 max 2-up sequence): facing, interaction, and travel direction match the story; zero cardboard floor slides, teleports, plane snaps, ghost fades, or unexplained disappearances.
5. 2.5D lock, perspective surfaces, living sets, and VFX anchors (standalone 1:1/2x crops): beams meet exact apertures, clipped optical loupes stay strictly inside inner bezels with zero overhang, overlays on tilted boards match surface perspective, animated prop sub-parts never double-image over frozen originals, depth wipes align seamlessly, and tabletop props sit solidly grounded along realistic axes.
6. Pacing and layered atmosphere: zero raw frozen segments and zero unmotivated stale visual holds (`dead_visual_holds` reviewed and resolved); multiple complementary ambient layers enrich mood without distracting from the focal story beat.
7. Audio integrity: `av_drift_sec <= 0.05`, `-15.0 <= LUFS <= -13.0`, `true_peak_dbtp <= -1.0`, `qa_audio.py` clean on transcript accuracy, >= 12 dB speech-over-music headroom, and <= 2.5 dB cross-chapter speech spread.
