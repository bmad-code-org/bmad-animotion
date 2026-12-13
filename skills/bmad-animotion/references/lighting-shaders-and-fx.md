# Lighting, Shaders, 3D Particles, and 2D Mesh Deformation

Use these GPU/FX techniques when the film's Craft & Atmosphere Tier calls for dynamic lighting, color grading, 3D particle atmospheres, or organic mesh deformation (`cinematic` / `obsessive`, or selective `living` accents). Read `comp/shared/*.js` exports directly for exact method parameters and options.

Conventions: `{skill-root}` is the `bmad-animotion` skill folder.

## Dynamic 2D Normal-Map Lighting (`comp/shared/webgl-25d.js`)

Generate tangent-space RGB normal maps (`bg_normal.png`, optional `*_normal.png`) via `uv run "{skill-root}/scripts/normals.py"` (`marigold` when installed via `uv run "{skill-root}/scripts/doctor.py" --install --pack lighting`, else built-in `depth-grad`). Pass `params.normalSource` (with optional `params.normalKey` cache key) and up to 4 animated point `params.lights` into `WebGL25DStage.render()` for soft wrap-Lambertian diffuse relighting with quadratic distance attenuation.

- Keep `params.ambientLight` RGB triples around `[0.72, 0.72, 0.75]` to `[0.86, 0.86, 0.88]` when relighting painted art so dark regions do not crush to black, and animate flickering light positions and intensities directly from chapter clock `t`.
- Keep Canvas2D radial glows circular and unclipped across all scenes; tight `fillRect` clips create hard rectangular edges around soft glow falloff.

## 3D `.cube` LUTs, Halation, and Gate Weave (`comp/shared/webgl-25d.js`)

- Load any standard `.cube` 3D LUT string onto the GPU via `stage.setCubeLUT(cubeText)` (keeping `params.lutStrength` around `0.65`–`0.90` on painted art so colors retain natural craft warmth).
- Use subtle `params.halation` (`0.15`–`0.30`) for bright lanterns/windows and gentle `params.gateWeave` (`0.15`–`0.35`, stepped on film frames) for miniature stop-motion texture.

## 3D Depth-Sorted Particle Atmospheres (`comp/shared/three-stage.js`)

Use `ThreeMultiplaneStage` (with `addParticleLayer()` / `ThreeParticleLayer`) for camera-aware 3D cutout planes and particle volumes (falling snow, drifting dust motes, glowing embers, rain) sorted into near/mid/far parallax planes over the WebGL stage. Every particle position and opacity must be a pure closed-form function of `(seed, t)` using deterministic seeded PRNG (no per-frame incremental integration).

## Organic 2D Mesh Deformation (`comp/shared/mesh-deform.js`)

Use `drawDeformedSprite(ctx, img, opts)` (`mode`: `"wave"`, `"bend"`, `"breathe"`, or `"custom"`) for Canvas2D strip deformation on scarves, foliage, tails, or breathing torsos, and `solvePendulumChain(opts)` + `drawChainRibbon(ctx, pts, opts)` for hanging ropes, chains, and ribbons driven directly by `t`, keeping deformed pieces modular as separate overlays or attached socket children.
