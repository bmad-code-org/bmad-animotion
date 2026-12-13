---
name: bmad-animotion
description: >-
  Direct and produce 2.5D animated cutout, miniature, stop-motion, or
  illustrated 2D films (characters, creatures, contraptions, and layered worlds
  in any artistic medium) in HyperFrames with zero generative AI video and zero
  3D rebuilds. Use when setting up the local 2D animation toolchain, building
  reusable multi-plane sets or calibrated modular rigs, animating scenes or
  episodes, layering dynamic lighting, 3D particles, mesh deformation, or
  atmospheric polish, swapping draft TTS for final voice stems, previewing rigs
  interactively, or running tight 1:1 visual QA on rendered animations.
---

# BMad Animotion

Pure 2D / 2.5D handcrafted animation pipeline in HyperFrames. Completely self-contained and portable across macOS (Apple Silicon), Linux, and Windows: includes hardware-aware setup, modular local model packs, pluggable creative providers, universal Chassis + Slots Foundry tooling, GPU lighting/particle/mesh runtime modules, an interactive rig inspector, and anti-blind-spot visual QA gates.

Throughout this skill, `<SKILL_DIR>` refers to the installed directory containing this `SKILL.md`.

## Preflight & First-Run Setup Gate (Always First)

Run the hardware-aware doctor before generating assets or rendering in a fresh session:

```bash
python3 <SKILL_DIR>/scripts/doctor.py --json
```

On first run, `doctor.py` probes CPU cores, RAM/VRAM, PyTorch accelerator (`mps` / `cuda` / `cpu`), FFmpeg hardware encoders (`videotoolbox` / `nvenc` / `vaapi`), and cached `hyperframes` binaries, then persists optimal local render settings (`parallel_chapters`, `workers_per_chapter`, `use_gpu_encode`, `kokoro_backend`) to `~/.local/share/bmad-animotion/config.json` (never committed to git).

1. If required core items are missing, install them with user approval: `python3 <SKILL_DIR>/scripts/doctor.py --install --pack core` (supports optional packs `--pack cleanplate`, `--pack lighting`, `--pack audio-fx`, or `--pack all`, matched to available RAM/GPU).
2. If `needs_first_run_onboarding` is true, ask the user one concise setup check covering only unconfigured creative providers, then save once with `doctor.py --configure`:
   - Still art / image source: built-in host agent image tool or connected image MCP (`host-agent`), local generator endpoint/CLI (`local-comfyui` / `local-cli`), or bring-your-own art / manual prompt-pack drop-in (`byo-manual`).
   - Optional local packs to install now (`cleanplate` ~220 MB LaMa inpainting, `lighting` ~3.5 GB diffusion normals, `audio-fx` ~2.8 GB local AI foley; every pack also has a zero-download fallback).
   - Music and SFX source: local packs (`local-acestep` / `local-ai`), host media tools (`host-media`), procedural fallback (`procedural`), or user-supplied audio (`byo-audio`).
3. Scaffold new projects cleanly into any folder with `python3 <SKILL_DIR>/scripts/init_project.py --dir ./my-film --title "..." --tier living --fps 24` (creates heavy-media `.gitignore`, folder layout, and copies starter GPU/rig runtime modules into `comp/shared/`).

## Step 0: Configure Craft & Atmosphere Tier Up Front

Agree on a target tier before entering Foundry (configurable globally, overridable per subject or per scene, and upgradeable in a modular polish pass after story lock):

- `minimal` (fast story-lock draft): essential acting poses, core speech/blink replacement heads, clean base lighting, and minimal background motion.
- `living` (warm, believable world): expanded expression and reaction heads, subtle secondary follow-through, and multiple quiet background/midground environmental layers.
- `cinematic` (rich multi-layered storytelling): deep expressive libraries, articulated locomotion or mechanisms, wardrobe reuse, layered depth activity across openings and horizons, dynamic normal-map lighting, and 3D depth-sorted particles or `.cube` LUT grading.
- `obsessive` (feature-artisan showcase): studio-miniature density where micro-expressions, secondary attachments, multi-part mechanisms, ambient background life, dynamic light/weather interplay, and bespoke world details work together while staying subordinate to the story beat.

Modular Polish Option: draft fast at `minimal` (just like drafting on local scratch voices), lock story and timing, and then layer an Atmosphere, Lighting & FX Polish Pass (`living`, `cinematic`, or `obsessive`) onto clean-plated set sockets without redoing blocking or dialogue timing.

## Capability Routing (Read `active_backends` From `doctor.py --json`)

Every script defaults to `--backend auto` and automatically upgrades to the best installed pack on this machine. Use the reported `active_backends` and `packs` to choose the right tool for each job:

- Matting (`segment.py`): always run on `#dcdcdc` neutral-gray sheets (`--align-heads` on replacement head grids); uses MIT `BiRefNet` when cached (ideal for fur, hair, felt, fine edges), falling back cleanly to `RMBG-1.4`.
- Clean-plating (`cleanplate.py`): run on any set or prop chassis behind an animated slot (`living` and above); uses local TorchScript `LaMa` (`packs.cleanplate`) for realistic texture synthesis, falling back to OpenCV.
- Dynamic 2D lighting (`normals.py` + `webgl-25d.js` v2): enable at `cinematic` / `obsessive` whenever practical lights (fire, lamps, flashes, moving sources, time-of-day shifts) should wrap physically around flat 2D art; uses diffusion `Marigold-Normals` (`packs.lighting`) or instant depth-gradient normals.
- Dense 3D particles & big camera parallax (`three-stage.js`): use at `cinematic` / `obsessive` when snow, dust, embers, rain, or petals should pass in front of and behind Z planes or when staging true 3D cutout cards with fog.
- Smooth organic bending (`mesh-deform.js`): use on flexible parts (cloaks, scarves, tails, banners, foliage, breathing) instead of rigid cutout hinges.
- Color grading & finishing (`webgl-25d.js` v2): enable `.cube` 3D LUTs (`setCubeLUT`), `halation`, and `gateWeave` during look-dev or final polish; check `npx hyperframes catalog --query "<effect>"` before hand-coding standard overlays.
- Local foley & ambient beds (`sfx.py`): whenever `packs["audio-fx"]` is true, generate realistic ambient beds (hearth, wind, room tone) and bespoke foley hits via `--prompt "..."` (`AudioLDM2`); otherwise use built-in deterministic procedural presets or user WAVs.

## Workflow Gates (Do Not Skip)

1. Setup (`doctor` + `init_project`): verify core stack and hardware profile via [doctor.py](./scripts/doctor.py), confirm creative providers once, and scaffold with [init_project.py](./scripts/init_project.py).
2. Foundry Gate (`sets`, `rigs`, and `audio`): build and verify recurring sets, clean-plated slots, optional normal maps, detached-head subjects, mechanisms, and audio mixes in isolation BEFORE writing scenes. Read [foundry-sets-and-puppets.md](./references/foundry-sets-and-puppets.md) and [audio-and-foley.md](./references/audio-and-foley.md); pass [calibrate_set.py](./scripts/calibrate_set.py), [calibrate_rig.py](./scripts/calibrate_rig.py), optional live check in [preview_rig.py](./scripts/preview_rig.py), and [qa_audio.py](./scripts/qa_audio.py).
3. Production & Pre-Render Snapshot Gate (`scenes`): write a per-beat blocking plan, assemble modular HyperFrames chapters (keeping atmosphere and GPU FX modular), pass `hyperframes check`, and inspect standalone zoomed tight `hyperframes snapshot` crops of active speaking states, blinks, facing changes, joint extremes, and VFX anchors BEFORE full MP4 renders. Read [hyperframes-and-pitfalls.md](./references/hyperframes-and-pitfalls.md) and (for dynamic lighting, Three.js particles, mesh deformation, or LUTs) [lighting-shaders-and-fx.md](./references/lighting-shaders-and-fx.md).
4. Final Render & MP4 QA Gate (`render` + `inspect`): render chapters in parallel using hardware-tuned defaults via [render_chapters.py](./scripts/render_chapters.py), then run [qa_inspect.py](./scripts/qa_inspect.py) directly on the rendered MP4 with `--save-singles --upscale 2` and inspect standalone zoomed tight crops plus large wide plates using the adversarial defect-hunt checklist before delivery.

## Non-Obvious Invariants (Do Not Violate)

### 1. Detached Replacement Heads, Never Floating Mouth Overlays

- Never paste small mouth-oval patches or procedural vector eyelids onto painted organic faces that already contain painted mouths or eyes. Smaller speech shapes expose underlying painted lips, creating double mouths and ghost seams.
- Use Detached Full Replacement Heads on a Neck Socket: separate headless bodies (with measured `neck_socket`) from complete replacement head sheets sliced cleanly off flat `#dcdcdc` neutral gray via [segment.py](./scripts/segment.py) (`--align-heads` locks all 9 heads sub-pixel via ECC).
- Outcome: authentic jaw, cheek, brow, and eyelid physics inside each cohesive head, independent head nods and turns on the neck pivot, zero double mouths, and seamless wardrobe reuse across outfits.

### 2. Universal Chassis + Independent Slots (Subjects, Mechanisms, and Living Worlds)

- Treat every animated subject and every location as a stable base chassis with independent child layers:
  - Pivot Slots (detached moving parts): segment cleanly on `#dcdcdc` gray, anchor `pivot` to a parent `socket`, and drive with IK, smooth 2D mesh deformation ([mesh-deform.js](./resources/mesh-deform.js)), spring follow-through, or stepped 12fps cycles.
  - Swap Slots (fixed flat-surface state cycles): reserve [extract_face_pack.py](./scripts/extract_face_pack.py) (`--mode region`) ONLY for flat localized regions embedded in a static surface that cannot detach as a silhouette.
- Clean-plate rule for living sets: clean-plate behind ANY embedded element destined to animate now or in a later Atmosphere Polish Pass using [cleanplate.py](./scripts/cleanplate.py) (`LaMa` or OpenCV) so moving layers never double-image over frozen baked art.
- Universal joint hygiene: avoid double-stacking oversized joint caps on both mating pieces, subtract each limb's true natural bone axis `atan2(end - pivot)` instead of hardcoding `-Math.PI / 2`, keep ground-contacting feet/wheels/anchors leveled on `y_floor` with individual contact shadows, and verify concentric hinge alignment across bend extremes.
- Image-source agnostic Foundry: if the host agent has an image generation tool or MCP, generate `#dcdcdc` grids directly; if configured as `byo-manual`, write exact prompt sheets + target drop paths under `raw/` and pause cleanly for the user to supply art or photographed objects.

### 3. Anti-Blind-Spot Visual QA (Rule of Changed Pixels + Standalone Crops)

- Rule of Changed Pixels: if ANY coordinate, sprite, pivot, pose, overlay, or render parameter changes, EVERY affected state MUST be visually validated afterward via standalone tight zoomed crops before moving on or delivering.
- Never judge detail quality from tiny thumbnails or crowded multi-row mosaics; inspect standalone zoomed crops (`1:1` or `2x`) for detail checks, plus large 960x540 (max 2-up) wide frames for blocking and staging.
- Always verify the full active state matrix on every pose that speaks (every speech shape plus blink during real dialogue, never silent frames or a single expression).

### 4. Story-Driven Direction, Grounding, and 2.5D Lock

- Record `natural_facing` (`left`, `right`, `front`), `framing` (`full_body`, `waist_up_bust`), measured per-foot `boots` soles, and `unmirror_rect` (100% outer border coverage for readable lettering/emblems). Derive flips from story intent (`resolveFacing`) so gaze, interaction, and travel always match the story.
- Keep stationary full-body characters floor-glued (`leanSkewX` horizontal shear anchored at `y_floor`, zero hovering rigid-body rotation/bob), never slide static cutouts sideways, never teleport across depth planes, and keep a dark opaque `#root` ground so seams never flash white.
- Lock room-anchored inserts, screens, beams, and effects to [webgl-25d.js](./resources/webgl-25d.js) via pre-compositing onto a plate canvas BEFORE `stage3d.render()` or forward-projecting anchors with `projectPlatePoint` / `projectPlateRect`.

### 5. Audio-First Modularity and Render Contracts

- Build timing and lip-sync envelopes from `$0` local Kokoro WAV stems + `faster-whisper` word timestamps via [build_audio.py](./scripts/build_audio.py), keeping dialogue, ducked music, and foley strictly separate so final studio voice stems drop in by filename and retime automatically without touching art.
- Pass [qa_audio.py](./scripts/qa_audio.py) BEFORE rendering video (`>= 12 dB` speech-over-music SNR, `<= 2.5 dB` cross-chapter spread) and master unified audio targeting `I=-14.0`, `TP=-1.6` before AAC muxing so the final MP4 lands at `-14.0 +/- 1.0 LUFS`, `<= -1.0 dBTP`, and `0.000s` A/V drift.

## Bundled Scripts & Runtime Modules

- [scripts/doctor.py](./scripts/doctor.py): hardware auto-optimizer, modular pack installer (`core`, `cleanplate`, `lighting`, `audio-fx`), and creative provider setup.
- [scripts/init_project.py](./scripts/init_project.py): standalone project scaffolder (works in any empty folder).
- [scripts/segment.py](./scripts/segment.py): local MIT `BiRefNet` / `RMBG-1.4` matting, 2x2 / 3x3 slicing, and `--align-heads` ECC head locking.
- [scripts/depth.py](./scripts/depth.py): `Depth-Anything-V2` 2.5D depth map generator.
- [scripts/cleanplate.py](./scripts/cleanplate.py): local `LaMa` AI (or OpenCV fallback) clean-plater for animated set/prop slots.
- [scripts/normals.py](./scripts/normals.py): tangent-space normal map generator (`Marigold-Normals` or zero-download depth-gradient mode) for dynamic 2D lighting.
- [scripts/extract_face_pack.py](./scripts/extract_face_pack.py): sub-pixel ECC + LAB ring match for fixed flat-surface Swap Slots (`--mode region`).
- [scripts/build_audio.py](./scripts/build_audio.py): cross-platform audio-first TTS (`mlx-audio` / `kokoro`), `faster-whisper` alignment, visemes, and unified broadcast mixing.
- [scripts/sfx.py](./scripts/sfx.py): local copyright-safe foley & ambient bed generator (`AudioLDM2` or deterministic procedural presets).
- [scripts/calibrate_set.py](./scripts/calibrate_set.py) and [scripts/calibrate_rig.py](./scripts/calibrate_rig.py): isolated Foundry calibration & 1:1 stress-sheet verifiers.
- [scripts/preview_rig.py](./scripts/preview_rig.py): local browser interactive Rig & Routine Inspector UI (live zoom, flip, expressions, wardrobe swaps, walk/bend tests).
- [scripts/render_chapters.py](./scripts/render_chapters.py): hardware-tuned parallel HyperFrames chapter renderer and zero-reencode MP4 stitcher.
- [scripts/qa_audio.py](./scripts/qa_audio.py) and [scripts/qa_inspect.py](./scripts/qa_inspect.py): pre-render audio QA and direct-from-MP4 standalone 2x visual QA.
- `resources/`: seek-safe drop-in modules [webgl-25d.js](./resources/webgl-25d.js) (2.5D parallax + dynamic normal lighting + `.cube` LUTs + halation/gate-weave), [three-stage.js](./resources/three-stage.js) (Three.js 3D particles & multiplane cards), [mesh-deform.js](./resources/mesh-deform.js) (2D strip deformation & spring chains), [utils.js](./resources/utils.js), and [rigs.js](./resources/rigs.js).
