# Foundry: Preflight, Sets, Detached-Head Rigs, Articulated Parts, and Calibration

Build and verify every recurring location, character, creature, or contraption in isolation before directing scenes so misaligned joints, double mouths, drifting overlays, and wrong facing are caught early. Anchor every `#dcdcdc` body, replacement-head, wardrobe, and set plate visually to the project's locked Visual Bible (`brief.md`) and approved master Character Reference Sheets (`<project>/raw/concepts/`) so identity and lighting never drift.

Conventions: `{skill-root}` is the `bmad-animotion` skill folder.

## Production Preflight & Project Resume

Before building, updating, testing, or rendering assets in a fresh session, run `uv run "{skill-root}/scripts/doctor.py" --json --project <dir>` (pass `--probe-local-endpoints` when probing localhost ComfyUI/Forge during onboarding, or `--check-updates` when checking upstream releases online):

- If `project_state.exists` is true, read `project_state.brief_frontmatter` and `project_state.active_gate` to resume directly at the active gate instead of re-asking settled tier, FPS, or visual choices.
- If `ok` is false, install missing required local packs with user approval using the `fix` command reported by `scripts/doctor.py` (optional packs and sizes are listed in `checks`).
- If `needs_first_run_onboarding` is true, ask once for `missing_providers` (`image`, `voice`, `music`, `sfx`), optional local packs, and any `missing_preferences` (`default_resolution`, `default_tier`, `default_fps`), then save machine-local preferences and provider config via `uv run "{skill-root}/scripts/doctor.py" --configure`.
- If `image` is unconfigured and neither a built-in host image tool nor `detected_local_image_endpoints` (from `--probe-local-endpoints` / `--configure`) is present, explicitly offer an image MCP, a local generator (`local-comfyui` / `local-cli`), or `byo-manual` (below).
- If `updates_available` is non-empty, mention available upgrades in one line and ask before updating; after any upgrade or `version_changes`, inspect `--help` or release notes and update `~/.local/share/bmad-animotion/tool-notes.md`.

## Multi-Plane Living Sets

Before generating `bg.png`, record in `<project>/assets/sets/sets.json` every exterior opening, animated environmental slot, and subject-environment interaction planned now or for a later polish pass so the base plate is generated empty of cast and temporary props.

### Set Asset Contract

- `bg.png`: empty `1920x1080` (or 16:9 high-res) set plate matching the lighting bible in `brief.md`.
- `bg_clean.png`: when animating any embedded set or prop element (flames, wheels, screens, swaying props) now or later, erase static baked art with `uv run "{skill-root}/scripts/cleanplate.py"` (`LaMa` or OpenCV fallback) so moving layers never double-image over frozen pixels.
- `bg_depth.png`: grayscale depth map (`near=255`, `far=0`) via `uv run "{skill-root}/scripts/depth.py"` for `comp/shared/webgl-25d.js`.
- `bg_normal.png` (optional, for `cinematic` / `obsessive` dynamic lighting): tangent-space RGB normals via `uv run "{skill-root}/scripts/normals.py"`.
- `occluders/*.png`: foreground furniture, terrain, or foliage extracted via `uv run "{skill-root}/scripts/segment.py"` so subjects pass behind (`Z1`) or in front (`Z3`) of set pieces.
- `sets.json` geometry metadata: at least two calibrated depth `planes` (`y` floor baseline and perspective `scale`), valid `floor_bounds`, `no_cover_zones` kept clear by UI overlays, and pixel `anchors`/masks/rects measured directly on the raw `1920x1080` plate (never estimated by eye).

### Set Calibration Gate

Run `uv run "{skill-root}/scripts/calibrate_set.py"` (see `--help`) and inspect the `1920x1080` verification plate by opening the rendered image directly. Proceed to scenes only when every plane baseline, `floor_bounds` margin, `no_cover_zones` box, occluder placement, and anchor rect aligns with its painted landmark.

## Detached Full Replacement Heads

Separate speaking characters at the neck socket rather than pasting small mouth-oval patches or vector eyelids over painted organic faces; smaller patches expose underlying painted lips and leave double mouths and cheek seams.

- Generate headless body poses (`body_<pose>.png`) terminating at the collar or neck on flat `#dcdcdc` neutral gray (avoid white, which blows out highlights), and slice with `uv run "{skill-root}/scripts/segment.py" --grid 2x2 --trim`.
- Record body metadata in `<project>/assets/puppets/detached_rigs.json` matching `drawDetachedPuppet` in `comp/shared/rigs.js` (`neck_socket: [x, y]`, `head_scale`, `natural_facing`, `framing`, `feet`, `boots`, and optional `unmirror_rect`).
- Measure per-contact ground coordinates `feet` and `boots` directly from each body sprite's alpha silhouette using `uv run "{skill-root}/scripts/measure_alpha.py" --input <body.png> --mode soles` so recessed 3/4 back contacts receive tucked shadows instead of floating over a midpoint oval.
- Set `unmirror_rect: [x, y, w, h]` covering 100% of any readable badge, emblem, or text decal's outer border so horizontal flips leave no mirrored border fringe behind.
- When removing a head from an existing pose to build a headless body, mask strictly around the head silhouette so nearby raised arms, hands, tools, or shoulders remain intact.
- Generate complete replacement head sheets (`heads/*.png`) on flat `#dcdcdc` gray sized to the chosen Craft Tier, and slice with `uv run "{skill-root}/scripts/segment.py" --grid 3x3 --align-heads` for sub-pixel ECC upper-head locking on a shared `neck_pivot: [x, y]`.
- When a headless body exposes a hollow forward-facing collar opening, trim the bottom of each head along the jawline and layer the head in front of the collar (`head_behind_collar: false`) so the jaw covers the opening with no visible gap. Conversely, when replacement heads already carry the collar or scarf, trim any redundant collar ring off the headless bodies so stacked collars never create a double-collar ledge; for props held up to the face (spyglasses, masks, phones), measure exact facial landmark anchors (e.g. open-eye pixel center) rather than estimating by eye.
- For optional combinatorial upper/lower face splits (`cinematic` / `obsessive`), split strictly along a real physical boundary (eyewear rim, visor, facial hair, mask line) rather than across bare skin.
- For non-organic or mechanical subjects, animate native anatomy (articulated jaws, grilles, apertures, indicator lamps, recessed displays) instead of human lips.

## Articulated Parts, Secondary Attachments, and Region Swaps

Use only for characters, creatures, or props whose Craft Tier calls for articulated motion or embedded surface cycles; build each from a stable base chassis with independent child parts:

- **Clean chassis & true Z-order (zero double appendages):** Never bolt moving arms, wings, tails, or attachments onto a character, creature, or prop chassis that still has static painted ones — generate the chassis without those moving limbs or erase them cleanly with `uv run "{skill-root}/scripts/cleanplate.py"` first so animated layers never double-image over frozen painted limbs (e.g., four-winged birds or arms over painted sleeves). In `drawDetachedPuppet` (`comp/shared/rigs.js`), draw trailing scarves, tails, wings, rear arms, and shoulder joints tucked behind coats or sleeves via `onDrawBehindBody`; reserve `onDrawBodyAttachment` strictly for front-of-torso overlays.
- **Hinged moving parts:**
  - Generate an exploded part kit on flat `#dcdcdc` gray with every moving piece separated at consistent scale.
  - Shape single-hinge rounded overlap caps so mating pieces rotate smoothly without pinching or double-stacking bulky joint caps on both sides; seat sockets inside the parent silhouette.
  - Split ground-contacting feet, paws, treads, or wheels at the ankle or axle pivot so planted contacts stay level on `y_floor` during locomotion rather than tilting onto tips.
  - Subtract each limb sprite's rest bone axis `Math.atan2(end.y - pivot.y, end.x - pivot.x)` before applying solved IK `theta`, because painted limbs are rarely drawn straight vertical and hardcoding `-Math.PI / 2` rotates joints off-axis.
  - Detach flexible or rotating secondary attachments (tails, antennae, fabrics, gears, reels, pendulums, levers, wings) onto named parent sockets and drive them with delayed follow-through, `comp/shared/mesh-deform.js`, or stepped 12fps cycles.
  - For framed optical props (lenses, scopes, visors, viewfinders) that clip a live view inside a bezel, measure the exact inner transparent opening with `uv run "{skill-root}/scripts/measure_alpha.py" --input <prop.png> --mode aperture` so clipped content never overhangs the bezel.
  - Pre-darken far/rear limbs at boot via `createBrightnessVariant(img, 0.84)` from `comp/shared/utils.js` so 3D depth reads immediately without per-frame `ctx.filter` cost.
- **Fixed flat-surface region swaps:**
  - Use `uv run "{skill-root}/scripts/extract_face_pack.py" --mode region` only for localized state cycles embedded inside a static flat surface that cannot detach as a silhouette (enclosed flames, indicator gauges, recessed panels). Inspect its 200% proof sheet by opening the rendered image directly and wire the pack only when every state blends with zero offset or color shift.

## Wardrobe and Accessory Reuse

- Keep one locked Head Assembly (`heads/*.png`) and store alternate headless bodies under `assets/puppets/<char>/wardrobe/<outfit>/` matching the same `detached_rigs.json` proportions so outfits swap across scenes or episodes without redoing heads or skeletons.
- Attach removable headwear, eyewear, gear, and held props onto named sockets (`hat_socket`, `neck_socket`, `hand_socket`).

## Image-Source Agnostic Foundry

Check `providers.image` and `detected_local_image_endpoints` from `uv run "{skill-root}/scripts/doctor.py" --json --probe-local-endpoints` (and `~/.local/share/bmad-animotion/tool-notes.md` for saved local endpoints or wrappers):

- `host-agent`: invoke the host agent's built-in image tool or connected image MCP directly in parallel. If the current host has no image tool, offer to switch to a local generator, an image MCP, or `byo-manual`.
- `local-comfyui`: submit `#dcdcdc` grid/plate prompts to the configured ComfyUI HTTP endpoint (e.g. `http://127.0.0.1:8188/prompt`) using a reusable project workflow wrapper under `<project>/tools/`, and record the working workflow path and checkpoint notes in `~/.local/share/bmad-animotion/tool-notes.md`.
- `local-cli`: invoke the user's configured local generator CLI or local server wrapper (such as Automatic1111/Forge, Draw Things, Flux/SDXL CLI, or a custom script); if none is wired yet, offer to research and scaffold a small wrapper for the user's installed tool.
- `byo-manual`: write a numbered prompt or photo checklist with exact drop paths (`raw/sets/...`, `raw/puppets/...`), pause for the user to place illustrated, photographed, or externally generated files, and resume automated segmentation, clean-plating, depth/normal mapping, and calibration.

## Isolated Foundry Rig Gate

Verify **every** animated subject — detached-head heroes, articulated kits, sidekick creatures, and every attached limb, wing, scarf, or held prop — in isolation before writing scene code (never wire uncalibrated attachments ad-hoc in scene scripts):

- Run `uv run "{skill-root}/scripts/calibrate_rig.py"` (`--mode detached --save-singles --upscale 2 --show-joints` for replacement heads, or `--mode bones --out-pivots ... --out-stress ...` for articulated IK kits; see `--help` for full flags), and render an isolated full-body + attachment proof plate for every hero attachment and sidekick creature showing both resting and extreme poses.
- Optionally launch `uv run "{skill-root}/scripts/preview_rig.py" --project . --port 8765` to test zoom, horizontal flips, expressions, wardrobe swaps, and walk/bend routines interactively in a browser.

**Mandatory cold-context QA:** Hand all Foundry calibration plates and 2× crops to a **fresh, zero-context QA subagent** (or fresh session) instructed to read `{skill-root}/references/visual-qa.md` in full and return an unconditional `PASS`/`FAIL`. Proceed to scene production only on a fresh-reviewer `PASS`, and automatically re-run a fresh QA reviewer after any rig or sprite fix.
