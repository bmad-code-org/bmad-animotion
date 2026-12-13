# Dynamic Lighting, GPU Shaders, 3D Particles, Mesh Deformation, and Color Grading

Load this reference when elevating a film beyond 2D Canvas compositing and base `webgl-25d.js` depth parallax (`cinematic` and `obsessive` tiers, or any scene calling for dynamic relighting, dense depth-sorted particles, smooth organic bending, or film-stock color grading). Every module in `comp/shared/` (copied from `{skill-root}/assets/`) is 100% seek-safe and deterministic for HyperFrames headless capture.

Conventions: `{skill-root}` is the `bmad-animotion` skill folder. Run scripts via `uv run "{skill-root}/scripts/<name>.py"` and read `comp/shared/*.js` for exact constructor and method signatures.

## Tool Selection & Non-Obvious Tuning Rules

- **Base 2.5D stage (`minimal` / `living`):** 2D Canvas compositing + `WebGL25DStage` (`comp/shared/webgl-25d.js`) for depth warp, shallow bokeh, subtle vignette, and deterministic grain.
- **Dynamic 2D normal-map lighting:** Generate tangent-space normal maps with `uv run "{skill-root}/scripts/normals.py"` (uses `Marigold-Normals` when `--pack lighting` is installed, or instant depth-gradient + micro-relief normals with zero extra downloads — see `--help`) and pass `normalSource`, `normalKey`, `ambientLight`, and up to 4 `lights` into `WebGL25DStage.render()`.
  - Keep `ambientLight` around `0.72` to `0.86` when relighting already-painted art so dark areas do not crush to muddy black; treat point lights as expressive accents unifying practical sources (firelight, lanterns, flashes, time-of-day shifts).
- **`.cube` 3D LUTs, halation, gate weave & texture caching:** Load Adobe/DaVinci `.cube` files (`17^3`, `33^3`, or `65^3`) with `setCubeLUT()` and pass `lutStrength`, `halation`, and `gateWeave` into `WebGL25DStage.render()`.
  - Pass a stepped `colorKey` (for example `plate_${Math.floor(t * 12)}`) whenever a pre-composited plate only updates on 12fps ticks so `webgl-25d.js` skips redundant 1080p GPU texture uploads on duplicate sub-frames.
- **Dense 3D depth-sorted particles & multiplane cards:** Use `ThreeMultiplaneStage` and `ThreeParticleLayer` (`comp/shared/three-stage.js`) whenever snow, dust, embers, rain, or petals must weave cleanly in front of and behind Z planes or when staging true 3D cutout cards with fog.
  - Pass a pinned local `THREE` module (`node_modules/three`) rather than an unpinned CDN import for offline render reliability, and call `stage.renderAt(t, cam)` strictly from the deterministic HyperFrames timeline clock.
- **Smooth organic bending & secondary chains:** Use `drawDeformedSprite` (`wave`, `bend`, `breathe`, or custom offset) and closed-form `solvePendulumChain` / `drawChainRibbon` (`comp/shared/mesh-deform.js`) on flexible parts (cloaks, scarves, tails, banners, foliage, hanging cords) instead of rigid cutout hinges or mutable frame-to-frame physics that break parallel worker renders.
- **Standard post-FX registry check:** Before hand-coding standard overlays (CRT scanlines, glitch, chromatic aberration, overlays), search HyperFrames' built-in catalog via `npx hyperframes catalog --query "<effect>"`, keeping every time-driven parameter derived strictly from HyperFrames' deterministic `t` clock (no `Math.random()`, wall-clock time, or `requestAnimationFrame`).
