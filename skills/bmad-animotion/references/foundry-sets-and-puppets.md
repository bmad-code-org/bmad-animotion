# Foundry: Sets, Detached-Head Rigs, Articulated Parts, and Calibration

Build and verify every recurring location, character, creature, or contraption in isolation before directing scenes so misaligned joints, double mouths, drifting overlays, and wrong facing are caught early. Anchor every `#dcdcdc` body, replacement-head, wardrobe, and set plate visually to the project's locked Visual Bible (`brief.md`) and approved master Character Reference Sheets (`<project>/raw/concepts/`) so identity and lighting never drift.

Conventions: `{skill-root}` is the `bmad-animotion` skill folder. Run scripts via `uv run "{skill-root}/scripts/<name>.py"` and check `--help` for full flags.

## 1. Multi-Plane Living Sets

Before generating `bg.png`, record in `<project>/assets/sets/sets.json` every exterior opening, animated environmental slot, and subject-environment interaction planned now or for a later polish pass so the base plate is generated completely empty of cast and temporary props.

### Set Asset Contract

- `bg.png`: empty `1920x1080` (or 16:9 high-res) set plate matching the project's lighting bible in `brief.md`.
- `bg_clean.png`: when animating any embedded set or prop element (flames, wheels, screens, swaying props) now or in a later polish pass, erase the static baked art with `uv run "{skill-root}/scripts/cleanplate.py"` (`LaMa` or OpenCV fallback) so moving layers never double-image over frozen pixels.
- `bg_depth.png`: grayscale depth map (`near=255`, `far=0`) via `uv run "{skill-root}/scripts/depth.py"` for `comp/shared/webgl-25d.js`.
- `bg_normal.png` (optional, for `cinematic` / `obsessive` dynamic lighting): tangent-space RGB normals via `uv run "{skill-root}/scripts/normals.py"`.
- `occluders/*.png`: foreground furniture, terrain, or foliage extracted via `uv run "{skill-root}/scripts/segment.py"` so subjects pass behind (`Z1`) or in front (`Z3`) of set pieces.
- `sets.json` geometry metadata:
  - `planes`: at least two calibrated depth planes (`y` floor baseline and perspective `scale`).
  - `floor_bounds`: valid floor margins so cast never stand on sloped borders or inside foreground props.
  - `no_cover_zones`: bounding boxes of signage or focal landmarks that UI overlays keep clear.
  - `anchors`, masks, and named rects: pixel coordinates measured on the raw `1920x1080` plate (never estimated by eye).

### Set Calibration Gate

Run `uv run "{skill-root}/scripts/calibrate_set.py"` (see `--help`) and inspect the `1920x1080` verification plate via `read_file`. Proceed to scenes only when every plane baseline, `floor_bounds` margin, `no_cover_zones` box, occluder placement, and anchor rect sits accurately on its painted landmark.

## 2. Detached Full Replacement Heads

Separate speaking characters cleanly at the neck socket rather than pasting small mouth-oval patches or vector eyelids over painted organic faces; smaller patches expose underlying painted lips and leave double mouths and cheek seams.

- Generate headless body poses (`body_<pose>.png`) terminating cleanly at the collar or neck on flat `#dcdcdc` neutral gray (avoid white, which blows out highlights), and slice with `uv run "{skill-root}/scripts/segment.py" --grid 2x2 --trim`.
- Record body metadata in `<project>/assets/puppets/detached_rigs.json`: `neck_socket: [x, y]`, `neck_scale`, `natural_facing` (`left`, `right`, `front`), and `framing` (`full_body`, `waist_up_bust`).
- Measure per-contact ground coordinates `feet: [cx, y_floor]` and `boots: [[cx, sole_y, rx], ...]` directly from each body sprite's alpha silhouette using `uv run "{skill-root}/scripts/measure_alpha.py" --input <body.png> --mode soles` so recessed 3/4 back contacts receive individual tucked shadows instead of floating over a generic midpoint oval.
- Record `unmirror_rect: [x, y, w, h]` covering 100% of any readable badge, emblem, or text decal's outer border so horizontal flips leave no mirrored border fringe behind.
- When removing a head from an existing pose to build a headless body, mask strictly around the head silhouette so nearby raised arms, hands, tools, or shoulders remain intact.
- Generate complete replacement head sheets (`heads/*.png`) on flat `#dcdcdc` gray sized to the chosen Craft Tier, and slice with `uv run "{skill-root}/scripts/segment.py" --grid 3x3 --align-heads` for sub-pixel ECC upper-head locking on a shared `neck_pivot: [x, y]`.
- When a headless body exposes a hollow forward-facing collar opening, trim the bottom of each head along the jawline and layer the head in front of the collar (`head_behind_collar: false`) so the jaw covers the opening seamlessly.
- For optional combinatorial upper/lower face splits (`cinematic` / `obsessive`), split strictly along a real physical boundary (eyewear rim, visor, facial hair, mask line) rather than across bare skin.
- For non-organic or mechanical subjects, animate native anatomy (articulated jaws, grilles, apertures, indicator lamps, recessed displays) instead of human lips, and keep radial glows circular and unclipped (tight `fillRect` clips create visible hard rectangular edges around soft glow falloff).

## 3. Articulated Parts, Secondary Attachments, and Region Swaps

Build every articulated creature, character, contraption, or animated prop from a stable base chassis with independent child parts:

- **Hinged moving parts:**
  - Generate an exploded part kit on flat `#dcdcdc` gray with every moving piece cleanly separated at consistent scale.
  - Shape single-hinge rounded overlap caps so mating pieces rotate smoothly without pinching or double-stacking bulky joint caps on both sides; seat sockets inside the parent silhouette.
  - Split ground-contacting feet, paws, treads, or wheels at the ankle or axle pivot so planted contacts stay level on `y_floor` during locomotion rather than tilting onto tips.
  - Subtract each limb sprite's rest bone axis `Math.atan2(end.y - pivot.y, end.x - pivot.x)` before applying solved IK `theta`, because painted limbs are rarely drawn straight vertical and hardcoding `-Math.PI / 2` rotates joints off-axis.
  - Detach flexible or rotating secondary attachments (tails, antennae, fabrics, gears, reels, pendulums, levers, wings) onto named parent sockets and drive them with delayed follow-through, `comp/shared/mesh-deform.js`, or stepped 12fps cycles.
  - For framed optical props (lenses, scopes, visors, viewfinders) that clip a live view inside a bezel, measure the exact inner transparent opening with `uv run "{skill-root}/scripts/measure_alpha.py" --input <prop.png> --mode aperture` so clipped content never overhangs the bezel.
  - Darken far/rear limbs (`brightness(0.84)`) behind the chassis so 3D depth reads immediately.
- **Fixed flat-surface region swaps:**
  - Use `uv run "{skill-root}/scripts/extract_face_pack.py" --mode region` only for localized state cycles embedded inside a static flat surface that cannot detach as a silhouette (enclosed flames, indicator gauges, recessed panels). Inspect its 200% proof sheet via `read_file` and wire the pack only when every state blends seamlessly with zero offset or color shift.

## 4. Wardrobe and Accessory Reuse

- Keep one locked Head Assembly (`heads/*.png`) and store alternate headless bodies under `assets/puppets/<char>/wardrobe/<outfit>/` matching the same `detached_rigs.json` proportions so outfits swap across scenes or episodes without redoing heads or skeletons.
- Attach removable headwear, eyewear, gear, and held props onto named sockets (`hat_socket`, `neck_socket`, `hand_socket`).

## 5. Image-Source Agnostic Foundry

Check `providers.image` and `detected_local_image_endpoints` from `doctor.py --json` (and `~/.local/share/bmad-animotion/tool-notes.md` for saved local endpoints or wrappers):

- `host-agent`: invoke the host agent's built-in image tool or connected image MCP directly in parallel. If the current host has no image tool, offer to switch to a local generator, an image MCP, or `byo-manual`.
- `local-comfyui`: submit `#dcdcdc` grid/plate prompts to the configured ComfyUI HTTP endpoint (e.g. `http://127.0.0.1:8188/prompt`) using a reusable project workflow wrapper under `<project>/tools/`, and record the working workflow path and checkpoint notes in `tool-notes.md`.
- `local-cli`: invoke the user's configured local generator CLI or local server wrapper (such as Automatic1111/Forge, Draw Things, Flux/SDXL CLI, or a custom script); if none is wired yet, offer to research and scaffold a small wrapper for the user's installed tool.
- `byo-manual`: write a numbered prompt or photo checklist with exact drop paths (`raw/sets/...`, `raw/puppets/...`), pause cleanly for the user to place illustrated, photographed, or externally generated files, and resume automated segmentation, clean-plating, depth/normal mapping, and calibration.

## 6. Isolated Foundry Rig Gate

Verify every detached-head character and articulated kit in isolation before writing scene code:

- **Detached-head rigs:** Run `uv run "{skill-root}/scripts/calibrate_rig.py" --mode detached --rig-json assets/puppets/detached_rigs.json --char <key> --assets-root assets --out-dir qa/foundry_<key> --save-singles --upscale 2 --show-joints`.
- **Articulated IK kits:** Run `uv run "{skill-root}/scripts/calibrate_rig.py" --mode bones --rig-json assets/puppets/rig.json --assets-root assets --out-pivots qa/foundry_rig_pivots.jpg --out-stress qa/foundry_rig_stress.jpg --show-joints`.
- **Optional live inspection:** Launch `uv run "{skill-root}/scripts/preview_rig.py" --project . --port 8765` to test zoom, horizontal flips, expressions, wardrobe swaps, and walk/bend routines interactively.

Inspect every standalone 2x head/collar crop (`closed`, `mid`, `wide`, `o`, `blink`, and emotional states) and full flipped/unflipped plate via `read_file`. Proceed to scene production only when every head seats cleanly at the neck with zero double mouths, every badge stays un-mirrored at full border coverage, and every joint rotates concentrically across extremes.
