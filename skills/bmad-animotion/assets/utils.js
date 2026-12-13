/**
 * Deterministic math, easing, 12fps/9fps quantization, 2D affine transforms, analytical 2-bone IK,
 * and asset preloading utilities for `bmad-animotion`. ZERO Math.random() anywhere — 100% seek-safe.
 */

export const DEG2RAD = Math.PI / 180;
export const RAD2DEG = 180 / Math.PI;

export function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

export function lerp(a, b, t) {
  return a + (b - a) * t;
}

export function invLerp(a, b, v) {
  if (Math.abs(b - a) < 1e-8) return 0;
  return clamp((v - a) / (b - a), 0, 1);
}

export function remap(inMin, inMax, outMin, outMax, v) {
  return lerp(outMin, outMax, invLerp(inMin, inMax, v));
}

export function smoothstep(edge0, edge1, x) {
  const t = invLerp(edge0, edge1, x);
  return t * t * (3 - 2 * t);
}

export function easeInOutCubic(t) {
  t = clamp(t, 0, 1);
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
}

export function easeOutCubic(t) {
  t = clamp(t, 0, 1);
  return 1 - Math.pow(1 - t, 3);
}

export function easeInCubic(t) {
  t = clamp(t, 0, 1);
  return t * t * t;
}

export function easeInPower4(t) {
  t = clamp(t, 0, 1);
  return t * t * t * t;
}

export function easeOutPower4(t) {
  t = clamp(t, 0, 1);
  return 1 - Math.pow(1 - t, 4);
}

export function easeOutBack(t, s = 1.55) {
  t = clamp(t, 0, 1);
  const c3 = s + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + s * Math.pow(t - 1, 2);
}

/** Quantize continuous time onto classic 12fps stop-motion twos */
export function step12(t) {
  return Math.floor(t * 12 + 1e-6) / 12;
}

/** Quantize speech head/viseme holds onto crisp 9fps cadence */
export function step9(t) {
  return Math.floor(t * 9 + 1e-6) / 9;
}

/** Deterministic integer hash -> [0, 1) */
export function hash1(n) {
  let x = Math.imul((n | 0) ^ 0x9e3779b9, 0x85ebca6b);
  x = Math.imul(x ^ (x >>> 13), 0xc2b2ae35);
  return ((x ^ (x >>> 16)) >>> 0) / 4294967296;
}

export function hash2(a, b) {
  return hash1(Math.imul(a | 0, 374761393) + Math.imul(b | 0, 668265263));
}

export function noise1D(x, seed = 0) {
  const i = Math.floor(x);
  const f = x - i;
  const u = f * f * (3 - 2 * f);
  return lerp(hash2(i, seed) * 2 - 1, hash2(i + 1, seed) * 2 - 1, u);
}

/** Deterministic damped impact camera shake returning `{ x, y }` in pixels */
export function impactShake(t, hitTime, duration, ampPx, freqHz = 24, seed = 11) {
  const dt = t - hitTime;
  if (dt < 0 || dt > duration) return { x: 0, y: 0 };
  const decay = Math.pow(1 - dt / duration, 2.2);
  const stepIdx = Math.floor(dt * freqHz);
  return {
    x: (hash2(stepIdx, seed) * 2 - 1) * ampPx * decay,
    y: (hash2(stepIdx, seed + 97) * 2 - 1) * ampPx * decay * 0.85,
  };
}

/** 2D Affine Matrix helpers `[a, b, c, d, e, f]` matching Canvas2D `transform()` */
export function matIdentity() {
  return [1, 0, 0, 1, 0, 0];
}

export function matMul(m1, m2) {
  return [
    m1[0] * m2[0] + m1[2] * m2[1],
    m1[1] * m2[0] + m1[3] * m2[1],
    m1[0] * m2[2] + m1[2] * m2[3],
    m1[1] * m2[2] + m1[3] * m2[3],
    m1[0] * m2[4] + m1[2] * m2[5] + m1[4],
    m1[1] * m2[4] + m1[3] * m2[5] + m1[5],
  ];
}

export function matTranslate(tx, ty) {
  return [1, 0, 0, 1, tx, ty];
}

export function matRotateRad(rad) {
  const c = Math.cos(rad);
  const s = Math.sin(rad);
  return [c, s, -s, c, 0, 0];
}

export function matScale(sx, sy) {
  return [sx, 0, 0, sy, 0, 0];
}

export function matApplyPoint(m, x, y) {
  return { x: m[0] * x + m[2] * y + m[4], y: m[1] * x + m[3] * y + m[5] };
}

/**
 * Analytical 2-bone IK solver in 2D (+x right, +y down).
 * `bendSign = +1` bends legs forward (+x); `bendSign = -1` bends arms back/down.
 */
export function solveTwoBoneIK(ax, ay, tx, ty, L1, L2, bendSign = 1) {
  const dx = tx - ax;
  const dy = ty - ay;
  const rawDist = Math.hypot(dx, dy);
  const minDist = Math.abs(L1 - L2) + 1.5;
  const maxDist = L1 + L2 - 1.0;
  const d = clamp(rawDist, minDist, maxDist);
  const baseAngle = Math.atan2(dy, dx);
  const cosA = clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1);
  const alpha = Math.acos(cosA);
  const theta1 = baseAngle - bendSign * alpha;
  const jx = ax + L1 * Math.cos(theta1);
  const jy = ay + L1 * Math.sin(theta1);
  const endX = ax + (rawDist > 1e-4 ? (dx / rawDist) * d : d);
  const endY = ay + (rawDist > 1e-4 ? (dy / rawDist) * d : 0);
  const theta2 = Math.atan2(endY - jy, endX - jx);
  return { jx, jy, ex: endX, ey: endY, theta1, theta2 };
}

/** Load an image and await full `decode()` for deterministic frame-0 capture */
export function loadImage(url) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.decoding = "async";
    img.onload = async () => {
      try {
        if (img.decode) await img.decode();
      } catch (_) {}
      resolve(img);
    };
    img.onerror = () => reject(new Error(`Failed to load image: ${url}`));
    img.src = url;
  });
}

export async function loadJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Failed to load JSON ${url}: ${res.status}`);
  return res.json();
}

export async function loadText(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Failed to load text ${url}: ${res.status}`);
  return res.text();
}

/** Pre-darken/tint an RGBA sprite once at boot for depth-separated far limbs (zero per-frame ctx.filter cost) */
export function createBrightnessVariant(img, brightness = 0.84, tintRgb = null, tintStrength = 0) {
  const w = img.naturalWidth || img.width;
  const h = img.naturalHeight || img.height;
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");
  ctx.drawImage(img, 0, 0);
  const imgData = ctx.getImageData(0, 0, w, h);
  const d = imgData.data;
  const tr = tintRgb ? tintRgb[0] : 0;
  const tg = tintRgb ? tintRgb[1] : 0;
  const tb = tintRgb ? tintRgb[2] : 0;
  for (let i = 0; i < d.length; i += 4) {
    if (d[i + 3] === 0) continue;
    let r = d[i] * brightness;
    let g = d[i + 1] * brightness;
    let b = d[i + 2] * brightness;
    if (tintStrength > 0) {
      r = r * (1 - tintStrength) + tr * tintStrength;
      g = g * (1 - tintStrength) + tg * tintStrength;
      b = b * (1 - tintStrength) + tb * tintStrength;
    }
    d[i] = r > 255 ? 255 : r < 0 ? 0 : r;
    d[i + 1] = g > 255 ? 255 : g < 0 ? 0 : g;
    d[i + 2] = b > 255 ? 255 : b < 0 ? 0 : b;
  }
  ctx.putImageData(imgData, 0, 0);
  return c;
}
