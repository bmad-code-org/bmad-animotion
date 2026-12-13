/**
 * Deterministic Three.js 3D Particle & True Multiplane Cutout Stage Adapter for HyperFrames
 *
 * 100% seek-safe (ZERO Math.random(), ZERO mutable frame accumulation):
 * Pass your pinned `THREE` namespace (from local node_modules or importmap) and call
 * `renderAt(timeSec)` inside your HyperFrames timeline update or `hf-seek` listener.
 */

import { hash1, step12 } from "./utils.js";

/** Create a soft circular radial bokeh sprite texture for GPU particles without external PNGs */
function makeSoftParticleTexture(THREE) {
  const c = document.createElement("canvas");
  c.width = 64;
  c.height = 64;
  const ctx = c.getContext("2d");
  const g = ctx.createRadialGradient(32, 32, 2, 32, 32, 30);
  g.addColorStop(0, "rgba(255, 255, 255, 1.0)");
  g.addColorStop(0.45, "rgba(255, 255, 255, 0.55)");
  g.addColorStop(1, "rgba(255, 255, 255, 0.0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
  const tex = new THREE.CanvasTexture(c);
  tex.needsUpdate = true;
  return tex;
}

/**
 * Deterministic 3D depth-sorted particle field (snow, embers, dust, petals, rain).
 * Supports thousands of GPU particles drifting cleanly across arbitrary Z planes!
 */
export class ThreeParticleLayer {
  constructor(THREE, opts = {}) {
    this.THREE = THREE;
    this.count = opts.count ?? 1200;
    this.bounds = opts.bounds || { x: 18, y: 11, zMin: -8, zMax: 4 };
    this.velocity = opts.velocity || { x: 0.45, y: -1.15, z: 0.0 };
    this.swirlAmp = opts.swirlAmp ?? 0.35;
    this.swirlFreq = opts.swirlFreq ?? 0.9;
    this.stepped12 = opts.stepped12 ?? true;
    this.seed = opts.seed ?? 101;

    const geom = new THREE.BufferGeometry();
    const positions = new Float32Array(this.count * 3);
    this._seeds = new Float32Array(this.count * 4);
    for (let i = 0; i < this.count; i++) {
      this._seeds[i * 4 + 0] = hash1(i * 19 + this.seed);
      this._seeds[i * 4 + 1] = hash1(i * 37 + this.seed + 7);
      this._seeds[i * 4 + 2] = hash1(i * 53 + this.seed + 13);
      this._seeds[i * 4 + 3] = 0.65 + hash1(i * 71 + this.seed + 29) * 0.85; // speed multiplier
    }
    geom.setAttribute("position", new THREE.BufferAttribute(positions, 3));

    const mat = new THREE.PointsMaterial({
      color: opts.color ?? 0xfff7e8,
      size: opts.size ?? 0.16,
      map: opts.texture || makeSoftParticleTexture(THREE),
      transparent: true,
      opacity: opts.opacity ?? 0.82,
      depthWrite: false,
      blending: opts.additive ? THREE.AdditiveBlending : THREE.NormalBlending,
      sizeAttenuation: true,
    });

    this.points = new THREE.Points(geom, mat);
    this.update(0);
  }

  /** Closed-form deterministic evaluation at any arbitrary timestamp `t` (100% seek-safe!). */
  update(t) {
    const qt = this.stepped12 ? step12(t) : t;
    const pos = this.points.geometry.attributes.position.array;
    const { x: bx, y: by, zMin, zMax } = this.bounds;
    const zSpan = Math.max(0.1, zMax - zMin);
    const vx = this.velocity.x;
    const vy = this.velocity.y;
    const vz = this.velocity.z;

    const wrap = (val, span) => ((((val % span) + span) % span) - span * 0.5);

    for (let i = 0; i < this.count; i++) {
      const s0 = this._seeds[i * 4 + 0];
      const s1 = this._seeds[i * 4 + 1];
      const s2 = this._seeds[i * 4 + 2];
      const sp = this._seeds[i * 4 + 3];

      const x0 = (s0 - 0.5) * bx;
      const y0 = (s1 - 0.5) * by;
      const z0 = zMin + s2 * zSpan;

      const x = wrap(x0 + qt * vx * sp + Math.sin(qt * this.swirlFreq + i) * this.swirlAmp, bx);
      const y = wrap(y0 + qt * vy * sp, by);
      const z = zMin + ((((z0 - zMin + qt * vz * sp) % zSpan) + zSpan) % zSpan);

      pos[i * 3 + 0] = x;
      pos[i * 3 + 1] = y;
      pos[i * 3 + 2] = z;
    }
    this.points.geometry.attributes.position.needsUpdate = true;
  }
}

/**
 * True 3D Multiplane Cutout Stage (`Three.js` + HyperFrames `hf-seek`).
 * Places 2D art cutouts at real 3D Z depths with perspective camera parallax, fog, and 3D particle layers.
 */
export class ThreeMultiplaneStage {
  constructor(THREE, canvas, opts = {}) {
    this.THREE = THREE;
    this.width = opts.width ?? 1920;
    this.height = opts.height ?? 1080;

    this.renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: opts.alpha ?? true,
      antialias: true,
      preserveDrawingBuffer: true,
    });
    this.renderer.setSize(this.width, this.height, false);
    this.renderer.setPixelRatio(1);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;

    this.scene = new THREE.Scene();
    if (opts.fogColor !== undefined) {
      this.scene.fog = new THREE.FogExp2(opts.fogColor, opts.fogDensity ?? 0.035);
    }

    this.camera = new THREE.PerspectiveCamera(opts.fov ?? 36, this.width / this.height, 0.1, 120);
    this.camera.position.set(0, 0, opts.cameraZ ?? 12);

    this.particleLayers = [];
    this.planes = new Map();
  }

  /** Place a 2D image or canvas as a transparent card plane at 3D depth `z`. */
  addPlane(id, imgOrCanvas, opts = {}) {
    const THREE = this.THREE;
    const tex = new THREE.Texture(imgOrCanvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.needsUpdate = true;
    const w = opts.width ?? 16;
    const h = opts.height ?? 9;
    const geom = new THREE.PlaneGeometry(w, h);
    const mat = new THREE.MeshBasicMaterial({
      map: tex,
      transparent: opts.transparent !== false,
      alphaTest: opts.alphaTest ?? 0.01,
      depthWrite: opts.depthWrite ?? false,
    });
    const mesh = new THREE.Mesh(geom, mat);
    mesh.position.set(opts.x ?? 0, opts.y ?? 0, opts.z ?? 0);
    mesh.renderOrder = opts.renderOrder ?? 0;
    this.scene.add(mesh);
    this.planes.set(id, { mesh, tex, mat });
    return mesh;
  }

  /** Add a deterministic 3D particle field layered cleanly between Z planes. */
  addParticleLayer(opts = {}) {
    const layer = new ThreeParticleLayer(this.THREE, opts);
    this.scene.add(layer.points);
    this.particleLayers.push(layer);
    return layer;
  }

  /** Render exact deterministic frame at `t` with optional camera rig state. */
  renderAt(t, cam = {}) {
    this.camera.position.set(cam.x ?? 0, cam.y ?? 0, cam.z ?? 12);
    this.camera.lookAt(cam.lookX ?? 0, cam.lookY ?? 0, cam.lookZ ?? 0);
    for (const p of this.particleLayers) {
      p.update(t);
    }
    this.renderer.render(this.scene, this.camera);
  }
}
