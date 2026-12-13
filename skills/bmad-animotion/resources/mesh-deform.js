/**
 * Deterministic 2D Mesh Strip Deformation & Analytical Secondary Physics (Pure JS, Seek-Safe)
 *
 * Gives flat 2D sprites smooth organic bending (waving scarves, cloaks, tails, swaying foliage,
 * breathing torsos, liquid squash-and-stretch) without rigid hinge seams, plus closed-form
 * pendulum/spring chains for hanging ropes, chains, ribbons, and ornaments.
 */

import { clamp, lerp, step12 } from "./utils.js";

/**
 * Draw a 2D sprite deformed smoothly along horizontal or vertical strips.
 *
 * Modes (`opts.mode`):
 *   - "wave": traveling sine wave pinned at `anchor` ("top" | "bottom" | "left" | "right")
 *   - "bend": quadratic arc bend (great for swaying trees, tails, feathers, capes)
 *   - "breathe": gentle organic chest/belly expansion anchored at bottom edge
 *   - "custom": pass `opts.offsetFn(u)` returning `{ dx, dy, scale }` for normalized `u in [0..1]`
 */
export function drawDeformedSprite(ctx, img, opts = {}) {
  if (!img) return;
  const {
    x = 0,
    y = 0,
    width = img.naturalWidth || img.width,
    height = img.naturalHeight || img.height,
    axis = "vertical", // "vertical" slices horizontal bands top->bottom; "horizontal" slices vertical strips left->right
    slices = 20,
    mode = "wave",
    anchor = "top", // "top" | "bottom" | "left" | "right"
    amp = 10,
    freq = 3.2,
    wavelength = 1.6,
    t = 0,
    stepped12 = true,
    bendAmount = 0,
    offsetFn = null,
  } = opts;

  const qt = stepped12 ? step12(t) : t;
  const sw = img.naturalWidth || img.width;
  const sh = img.naturalHeight || img.height;
  const n = Math.max(4, Math.floor(slices));

  ctx.save();
  ctx.translate(x, y);

  for (let i = 0; i < n; i++) {
    const u0 = i / n;
    const u1 = (i + 1) / n;
    const uMid = (u0 + u1) * 0.5;
    // Pin factor `pin` = 0 at anchored edge, 1 at free tip
    let pin = uMid;
    if (anchor === "bottom" || anchor === "right") pin = 1.0 - uMid;
    const weight = pin * pin; // Smooth quadratic ease out from anchor (zero kink at attachment!)

    let dx = 0;
    let dy = 0;
    let sc = 1.0;

    if (typeof offsetFn === "function") {
      const res = offsetFn(uMid, pin, qt) || {};
      dx = res.dx || 0;
      dy = res.dy || 0;
      sc = res.scale ?? 1.0;
    } else if (mode === "wave") {
      const wv = Math.sin(qt * freq - pin * Math.PI * wavelength) * amp * weight;
      if (axis === "vertical") dx = wv;
      else dy = wv;
    } else if (mode === "bend") {
      const b = (bendAmount || amp) * weight;
      if (axis === "vertical") dx = b;
      else dy = b;
    } else if (mode === "breathe") {
      const bell = Math.sin(uMid * Math.PI);
      const pulse = Math.sin(qt * freq) * amp;
      sc = 1.0 + (pulse * 0.008) * bell;
      dy = -pulse * 0.15 * (1.0 - uMid);
    }

    if (axis === "vertical") {
      const sy = u0 * sh;
      const sBand = (u1 - u0) * sh;
      const dyPos = u0 * height;
      const dBand = (u1 - u0) * height + 0.8; // +0.8px overlap prevents sub-pixel hairlines
      const dw = width * sc;
      const ox = (width - dw) * 0.5 + dx;
      ctx.drawImage(img, 0, sy, sw, sBand, ox, dyPos + dy, dw, dBand);
    } else {
      const sx = u0 * sw;
      const sBand = (u1 - u0) * sw;
      const dxPos = u0 * width;
      const dBand = (u1 - u0) * width + 0.8;
      const dh = height * sc;
      const oy = (height - dh) * 0.5 + dy;
      ctx.drawImage(img, sx, 0, sBand, sh, dxPos + dx, oy, dBand, dh);
    }
  }
  ctx.restore();
}

/**
 * Deterministic closed-form multi-link hanging pendulum/spring chain (100% seek-safe!).
 * Returns an array of `{ x, y, angleRad }` joint points starting at `(anchorX, anchorY)`.
 */
export function solvePendulumChain(opts = {}) {
  const {
    anchorX = 0,
    anchorY = 0,
    links = 6,
    linkLen = 18,
    t = 0,
    stepped12 = true,
    windAngle = 0.0, // Mean tilt in radians (e.g. from character velocity or breeze)
    swayAmp = 0.18, // Base angular oscillation amplitude in radians
    swayFreq = 3.2, // Oscillation speed
    phaseLag = 0.45, // Traveling wave lag per segment down the chain
    seed = 0,
  } = opts;

  const qt = stepped12 ? step12(t) : t;
  const pts = [{ x: anchorX, y: anchorY, angleRad: 0 }];
  let cx = anchorX;
  let cy = anchorY;

  for (let i = 1; i <= links; i++) {
    const frac = i / links;
    // Lower segments swing slightly wider and lag in phase like real physical whip/cloth inertia
    const ang =
      windAngle * (0.45 + 0.75 * frac) +
      Math.sin(qt * swayFreq - i * phaseLag + seed) * swayAmp * (0.5 + 0.8 * frac);
    cx += Math.sin(ang) * linkLen;
    cy += Math.cos(ang) * linkLen;
    pts.push({ x: cx, y: cy, angleRad: ang });
  }
  return pts;
}

/** Draw a curved smooth stroke through solved chain joints (tassel cord, lantern chain, ribbon, rope). */
export function drawChainRibbon(ctx, pts, opts = {}) {
  if (!pts || pts.length < 2) return;
  const {
    color = "#d4a24a",
    widthStart = 6,
    widthEnd = 3,
    outlineColor = null,
  } = opts;

  ctx.save();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i];
    const p1 = pts[i + 1];
    const w = lerp(widthStart, widthEnd, clamp(i / (pts.length - 1), 0, 1));
    if (outlineColor) {
      ctx.strokeStyle = outlineColor;
      ctx.lineWidth = w + 2.4;
      ctx.beginPath();
      ctx.moveTo(p0.x, p0.y);
      ctx.lineTo(p1.x, p1.y);
      ctx.stroke();
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = w;
    ctx.beginPath();
    ctx.moveTo(p0.x, p0.y);
    ctx.lineTo(p1.x, p1.y);
    ctx.stroke();
  }
  ctx.restore();
}
