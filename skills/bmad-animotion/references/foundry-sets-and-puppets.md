# Foundry: Sets, Subjects, Universal Slots, and Atmosphere Design

Build and verify every recurring location, character, creature, or contraption in isolation BEFORE directing scenes. Mixing rigging, coordinate discovery, and episode choreography guarantees misaligned joints, double mouths, drifting overlays, wrong facing, and coordinate hacks.

## 1. Unified 4-Tier Craft & Atmosphere Scale

Agree on a tier before generating assets (configurable globally, overridable per subject or per scene, and upgradeable in a modular polish pass after story lock):

- `minimal`: core body poses, essential speech/blink replacement heads, articulated kits only where locomotion is strictly required, and clean base lighting with minimal background motion. Built for rapid story/timing iteration or lean explainers.
- `living`: richer expression and reaction heads, subtle secondary follow-through on subjects, and multiple quiet background/midground environmental layers so every room feels inhabited rather than painted still.
- `cinematic`: deep expressive head/state libraries, articulated locomotion and mechanisms, modular wardrobe/accessory swaps, layered depth activity across foreground, midground, and distant openings/horizons, and physical interplay between subjects and their environment.
- `obsessive`: feature-artisan richness where micro-expressions, secondary attachments, multi-part mechanisms, ambient wildlife or background activity, weather/lighting interactions, and bespoke world details work together across multiple depth planes while remaining visually subordinate to the main story beat.

## 2. Multi-Plane Living Set Design & Scene Atmosphere Audit

Every location is a physical world, not a wallpaper backdrop. Before generating `bg.png`, run a fast Scene Atmosphere Audit for that location (even if you plan to draft at `minimal` first and layer polish later):

1. Depth beyond openings and horizons: what lives or moves outside windows, doorways, skylights, or distant skylines (weather, passing silhouettes, drifting clouds, distant traffic or wildlife)?
2. Embedded world mechanics and energy sources: which environmental elements inside the frame should shift, cycle, glow, sway, or rotate across multiple independent layers rather than sitting frozen?
3. Physical interplay with subjects: how does the environment visibly respond to or touch the cast (directional light bounce, temperature/weather reactions, dust or particles caught in light shafts, grounded surface interaction)?
4. Clean-plate discipline: generate every recurring set completely empty of cast and temporary props, and clean-plate behind ANY embedded element destined to animate now or in a later Atmosphere Polish Pass so moving layers never double-image over a frozen baked original.

### Set Asset Contract

- `bg.png`: empty architectural or landscape set plate (`1920x1080` or 16:9 high-res) obeying the project's shared material and lighting bible.
- `bg_clean.png` (when animating embedded set slots): clean-plated via `<SKILL_DIR>/scripts/cleanplate.py` (`LaMa` AI or OpenCV fallback) so moving layers never double-image over frozen baked art.
- `bg_depth.png`: generated via `<SKILL_DIR>/scripts/depth.py` (`near=255`, `far=0`) for `resources/webgl-25d.js`.
- `bg_normal.png` (optional, for dynamic 2D lighting at `cinematic` / `obsessive` tiers): generated via `<SKILL_DIR>/scripts/normals.py` (`Marigold-Normals` or zero-download depth-gradient mode).
- `occluders/*.png`: foreground furniture, terrain, architecture, or foliage extracted via `<SKILL_DIR>/scripts/segment.py` (MIT `BiRefNet` preferred or `RMBG-1.4`) so subjects pass behind (`Z1`) or in front (`Z3`) of set pieces.
- `sets.json` geometry metadata:
  - `planes`: at least two calibrated depth planes (`y` floor baseline and perspective `scale`).
  - `floor_bounds`: valid horizontal/vertical floor margins so subjects never stand on sloped borders, frames, or inside foreground props.
  - `no_cover_zones`: bounding boxes of set signage, landmarks, or focal areas that UI overlays must never cover.
  - `anchors`, masks, and named rects: exact pixel coordinates measured on the raw 1920x1080 plate for every screen, aperture, opening mask, or atmosphere slot (never guessed by eye).

### Set Calibration Gate

Run `scripts/calibrate_set.py` and inspect the full 1920x1080 plate via `read_file` before writing scenes:

```bash
python3 <SKILL_DIR>/scripts/calibrate_set.py \
  --sets-json assets/sets/sets.json \
  --set-key stage_main \
  --assets-root assets \
  --out qa/set_stage_main_verify.jpg
```

## 3. Detached Full Replacement Heads (Zero Mouth Overlays)

Never paste tiny elliptical mouth patches or procedural vector eyelids onto painted organic faces that already have painted mouths or eyes. Smaller speech shapes fail to cover an underlying painted smile and produce double mouths, ghost lines, and cheek seams.

Instead, separate speaking characters cleanly at the neck socket:

- Headless bodies (`body_<pose>.png` on flat `#dcdcdc` neutral gray, never white which blows out highlights; sliced via `segment.py --grid 2x2 --trim`): bodies terminate cleanly at the collar or neck joint and record `neck_socket: [x, y]`, `neck_scale`, `natural_facing` (`left`, `right`, `front`), `framing` (`full_body`, `waist_up_bust`), exact per-contact ground coordinates `boots: [[cx_left, sole_y_left, rx_left], [cx_right, sole_y_right, rx_right]]` measured directly from each foot/paw/base sole's alpha silhouette (so 3/4 recessed back contacts get individual shadows tucked right under their true soles instead of floating above a generic midpoint oval), and `unmirror_rect` (100% outer border coverage for any readable logo or badge). When removing a head from an existing pose to build a headless body, mask strictly around the head silhouette so raised arms, hands, tools, or shoulders near the head stay 100% intact.
- Complete replacement head libraries (`heads/*.png` on flat `#dcdcdc` gray, sliced cleanly via `<SKILL_DIR>/scripts/segment.py --grid 3x3 --align-heads` for automatic sub-pixel ECC upper-head lock): scale the library size to your chosen Craft Tier (essential speech shapes + blink for `minimal`; expanded reactions, gaze shifts, multi-angle head turns, and asymmetric facial expressions for `living` / `cinematic` / `obsessive`). Anchor every head on a shared `neck_pivot: [x, y]`.
- Collar Z-order rule: when a headless body exposes a hollow forward-facing collar opening, trim the bottom of each detached head along the natural chin/jawline and layer the head IN FRONT OF the collar rim so the jaw covers the empty opening seamlessly instead of clipping behind it.
- Outcome: cohesive jaw, cheek, brow, and eyelid motion inside every head; independent stepped head nods, tilts, and turns on the neck pivot; zero double mouths; and multiplicative reuse across every body pose and wardrobe outfit.
- Combinatorial face splits (optional at `cinematic` / `obsessive` tiers): if independent upper/lower face mixing is desired, split strictly along a real physical boundary (eyewear rim, visor, facial hair, mask line), never a soft oval across bare skin.
- Non-organic / mechanical subjects: animate each subject's authentic native anatomy (articulated jaws, grilles, apertures, indicator lamps, or recessed flat displays) rather than pasting human lips onto non-human surfaces; keep radial glows circular and unclipped (never tight rectangular `fillRect` clips).

## 4. Universal Chassis + Independent Slots (Joints, Secondary Motion, Mechanisms)

Every articulated creature, character, contraption, or animated set prop uses the same two slot types:

- Pivot Slots (detached moving pieces):
  - Generate an exploded detached-part kit on flat `#dcdcdc` gray with every moving piece cleanly separated and consistent in scale.
  - Universal joint rule (any medium, creature, puppet, or machine): craft clean single-hinge rounded overlap caps so mating pieces rotate cleanly without pinching OR double-stacking bulky joint caps on both sides. Seat sockets inside the parent silhouette.
  - Separate ground-contacting feet, paws, treads, or wheels at their ankle/axle pivot so planted contacts remain level on `y_floor` during locomotion rather than tilting stiffly onto tips or edges.
  - Universal IK rotation rule: subtract each limb sprite's true natural bone axis `Math.atan2(end.y - pivot.y, end.x - pivot.x)` before applying the solved IK angle `theta`. Never hardcode `-Math.PI / 2`.
  - Secondary overlap attachments & animated prop sub-parts: detach flexible, dangling, springy, or rotating parts (headwear tips, antennae, tails, fabrics, appendages, gears, reels, needles, pendulums, levers, wings) onto named parent sockets and drive them with delayed phase follow-through, recoil, or stepped 12fps cycles. Always clean-plate any static baked moving part off the parent prop chassis BEFORE animating the detached piece so a frozen original never sits double-imaged beside the moving part.
  - Exact aperture calibration: whenever a framed or optical prop (lens, scope, visor, viewfinder, monitor) clips a magnified or live-sampled view inside itself, measure the exact transparent inner aperture center and radius directly from the prop's alpha channel so the clipped region stays strictly inside the inner bezel with zero overhang.
  - Darken far/rear limbs (~`brightness(0.84)`) behind the chassis so 3D depth reads immediately.
- Swap Slots (fixed flat-surface variants ONLY):
  - Reserve `scripts/extract_face_pack.py --mode region` ONLY for localized state cycles embedded inside a static flat surface that cannot detach as an independent silhouette (such as flickering energy/flames inside an enclosure, changing readouts, or surface indicator states). Verify the 200% proof sheet before wiring.

## 5. Wardrobe and Series Reuse

Keep subject identity decoupled from outfits so recurring characters can change clothes across scenes or episodes without redoing facial libraries or skeletons:

- Swappable Wardrobe Bodies: keep one locked Head Assembly (`heads/*.png` + head accessory sockets) and generate alternate headless body pose sheets (`wardrobe/<outfit>/`) or re-skinned clothed limb/torso parts matching the same `rig.json` proportions.
- Accessory Socket Layering: attach removable headwear, outerwear accents, eyewear, gear, and held props onto named sockets (`hat_socket`, `neck_socket`, `hand_socket`) so characters pick up props or change accessories dynamically mid-scene.

## 6. Image-Source Agnostic Foundry Workflow

Check `providers.image` from `doctor.py --json`:

- `host-agent`: invoke the host agent's built-in image generation tool or connected image MCP directly in parallel.
- `local-comfyui` / `local-cli`: submit the exact `#dcdcdc` grid/plate prompts to the user's configured local endpoint or CLI.
- `byo-manual` (photographed physical toys, hand-drawn art, or external web generators): emit a clean numbered prompt/photo checklist with exact target drop paths (`raw/sets/...`, `raw/puppets/...`), pause cleanly for the user to place the source files, and then resume automated segmentation, clean-plating, depth/normal mapping, and calibration.

## 7. Mandatory Isolated Foundry Review Gate (Before Any Scene)

Verify every set, body, replacement head state, and articulated kit in isolation before writing scene code:

```bash
# Tier A facing, framing, neck sockets, and flipped badge proof:
python3 <SKILL_DIR>/scripts/calibrate_rig.py \
  --mode tier-a \
  --poses-json assets/puppets/tier_a_faces.json \
  --char protagonist \
  --assets-root assets \
  --out qa/foundry_protagonist_tier_a.jpg

# Articulated 2x pivot crosshairs + bone-axis check + 1:1 6-pose stress sheet:
python3 <SKILL_DIR>/scripts/calibrate_rig.py \
  --mode bones \
  --rig-json assets/puppets/rig.json \
  --assets-root assets \
  --out-pivots qa/foundry_rig_pivots.jpg \
  --out-stress qa/foundry_rig_stress.jpg \
  --show-joints

# Optional interactive browser inspection (live zoom, flip, expressions, wardrobe swaps, walk/bend routines):
python3 <SKILL_DIR>/scripts/preview_rig.py \
  --rig assets/puppets/detached_rigs.json \
  --assets-root assets
```

Inspect EVERY replacement head state (`closed`, `mid`, `wide`, `o`, `blink`, and emotional states) mounted on its headless body via **standalone zoomed tight crops** (never packed into a crowded mosaic) before moving to scene choreography.
