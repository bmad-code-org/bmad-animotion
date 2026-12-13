# Dynamic Lighting, GPU Shaders, 3D Particles, Mesh Deformation, and Color Grading

Load this reference when elevating a film beyond basic 2D Canvas compositing (`cinematic` and `obsessive` tiers, or any scene calling for dynamic lighting, dense depth-sorted particles, smooth cloth/tail bending, or film-stock color grading). Every technique below is 100% seek-safe and deterministic for HyperFrames headless capture.

## 1. Decision Guide: Pick the Lightest Tool That Delivers the Look

- `minimal` / `living`: 2D Canvas compositing + `resources/webgl-25d.js` base 2.5D warp, shallow bokeh, subtle vignette, and deterministic grain.
- Dynamic light reacting across flat 2D art (firelight flicker, moving lanterns, flashlights, lightning, time-of-day shifts): generate normal maps with `scripts/normals.py` and enable dynamic lights in `resources/webgl-25d.js`.
- Dense depth-sorted particles (hundreds to thousands of flakes, embers, dust, petals, or rain weaving in front of and behind Z planes) or big perspective camera moves across separate cutout cards: layer `resources/three-stage.js` via HyperFrames' native `three` (`hf-seek`) adapter.
- Organic flexible bending on flat 2D sprites (waving scarves, capes, tails, foliage, soft breathing, liquid squash): use `resources/mesh-deform.js` (`drawDeformedSprite` + `solvePendulumChain`).
- Film-stock color looks, halation, gate weave, or named post-FX (CRT scanlines, glitch, chromatic aberration, overlays): use `.cube` LUTs + `halation` / `gateWeave` in `webgl-25d.js`, or search HyperFrames' built-in registry first (`npx hyperframes catalog --query "<effect>"`) before hand-coding standard effects.

## 2. Dynamic 2D Normal-Map Lighting (`normals.py` + `webgl-25d.js` v2)

Standard depth maps only describe distance from the lens. A tangent-space RGB normal map (`R=Nx, G=Ny, B=Nz`, neutral flat `(128, 128, 255)`) describes surface orientation so colored light wraps physically around curved cheeks, folds, masonry, and mechanical bevels.

### Step A: Generate Normal Maps in the Foundry

```bash
# Works immediately with zero extra downloads (uses Depth-Anything-V2 + micro-relief):
python3 <SKILL_DIR>/scripts/normals.py \
  --input assets/sets/stage_bg.png \
  --depth assets/sets/stage_bg_depth.png \
  --output assets/sets/stage_bg_normal.png

# For highest-fidelity diffusion surface normals (requires `--pack lighting`):
python3 <SKILL_DIR>/scripts/normals.py \
  --input assets/sets/stage_bg.png \
  --output assets/sets/stage_bg_normal.png \
  --backend marigold
```

### Step B: Pass Dynamic Colored Lights Into `WebGL25DStage.render()`

Up to 4 animated lights can shade any plate per pixel (coordinates in normalized `0..1` plate UV space):

```js
bgStage3d.render(plateCanvas, depthImg, "stage_main", {
  normalSource: normalImg,
  normalKey: "stage_main_normal",
  ambientLight: [0.74, 0.78, 0.88], // Cool ambient fill
  lights: [
    {
      x: 0.16,
      y: 0.65,
      z: 0.24,
      radius: 0.68,
      color: [1.0, 0.62, 0.24], // Warm flickering practical source
      intensity: 0.72 + 0.16 * Math.sin(step12(t) * 7.8),
    },
  ],
  halation: 0.22,    // Warm emulsion glow around bright practicals
  gateWeave: 0.18,   // Subtle stepped 12fps film-projector micro-weave
  t,
});
```

Tip: keep `ambientLight` high enough (`~0.72 to 0.86`) when relighting already-painted art so dark areas never crush to muddy black; use directional lights as expressive accents that unify set and practical sources.

## 3. 3D `.cube` LUT Color Grading Right in WebGL2

`WebGL25DStage` natively parses standard Adobe / DaVinci `.cube` 3D LUT files (`17^3`, `33^3`, or `65^3`) onto a WebGL2 `TEXTURE_3D`:

```js
import { loadText } from "./utils.js";

const lutText = await loadText("./assets/luts/vintage_film.cube");
finalStage3d.setCubeLUT(lutText);

// Inside drawFrame(t):
finalStage3d.render(comp2dCanvas, flatDepthCanvas, "flat_master", {
  lutStrength: 0.75,
  halation: 0.15,
  grain: 0.014,
  t,
});
```

Performance tip: pass a `colorKey` string (e.g. `colorKey: \`plate_${Math.floor(t * 12)}\``) on `bgStage3d.render()` whenever your pre-composited plate only updates on 12fps ticks to skip redundant 1080p GPU texture uploads on duplicate sub-frames.

## 4. Three.js 3D Depth-Sorted Particles & Multiplane Cards (`three-stage.js`)

HyperFrames natively drives Three.js through deterministic `hf-seek` events or inside your main GSAP `onUpdate` draw loop. Always pass a pinned Three.js module (local `node_modules/three` preferred for offline reliability) into `resources/three-stage.js`:

```js
import * as THREE from "three";
import { ThreeMultiplaneStage } from "./three-stage.js";

const stage = new ThreeMultiplaneStage(THREE, threeCanvas, {
  width: 1920,
  height: 1080,
  fogColor: 0x101828,
  fogDensity: 0.028,
});

// Place real 2D cutout planes across Z depth:
stage.addPlane("far_hills", farImg, { z: -6, width: 22, height: 12.4 });
stage.addPlane("mid_stage", midImg, { z: -2, width: 16, height: 9 });
stage.addPlane("fg_frame", fgImg, { z: 2.5, width: 14, height: 8 });

// Deterministic 3D particles weaving cleanly between far, mid, and foreground planes:
stage.addParticleLayer({
  count: 1400,
  bounds: { x: 18, y: 11, zMin: -7, zMax: 4 },
  velocity: { x: 0.4, y: -1.1, z: 0 },
  size: 0.14,
  stepped12: true,
});

// Render frame deterministically at any timestamp `t`:
stage.renderAt(t, { x: Math.sin(t * 0.25) * 0.8, y: 0, z: 12 });
```

## 5. Smooth 2D Mesh Deformation & Analytical Chains (`mesh-deform.js`)

Use `resources/mesh-deform.js` whenever rigid hinge rotation looks too papery or mechanical:

- `drawDeformedSprite(ctx, img, { mode: "wave", anchor: "top", amp: 12, freq: 3.2, t })`: waves scarves, banners, flames, capes, tails, and hanging foliage with zero hinge seams.
- `drawDeformedSprite(ctx, img, { mode: "breathe", anchor: "bottom", amp: 6, freq: 2.1, t })`: gives soft organic breathing to rounded bodies without moving planted feet.
- `solvePendulumChain({ anchorX, anchorY, links: 6, linkLen: 16, windAngle, t })` + `drawChainRibbon(...)`: drives dangling cords, ropes, ribbons, and hanging fixtures with closed-form seek-safe phase lag (never frame-to-frame mutable state that breaks parallel worker renders!).

## 6. Checking HyperFrames Registry Before Hand-Coding Common VFX

Before authoring standard post-FX overlays or UI flourishes from scratch, check the local HyperFrames catalog:

```bash
npx hyperframes catalog --query "film grain halation scanlines"
```

When reusing a registry component or WebGPU/Three.js block, keep every time-driven value strictly derived from HyperFrames' deterministic clock (never `Math.random()`, `Date.now()`, or `requestAnimationFrame`).
