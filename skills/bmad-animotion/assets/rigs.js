/**
 * Genre-Agnostic Starter Puppet & Contraption Rig Runtime for `bmad-animotion`
 *
 * Implements every core Foundry invariant cleanly out of the box:
 * - Story-driven facing (`resolveFacing`) from verified `natural_facing` metadata
 * - Floor-glued horizontal shear (`leanSkewX`) for stationary dialogue (0px hovering feet!)
 * - Individual per-contact shadows tucked under exact measured sole `[cx, sole_y, rx]` coords
 * - Detached Full Replacement Heads on Neck Sockets (zero floating mouth overlays)
 * - Universal 2-bone IK articulated rigs with true bone-axis angle subtraction & leveled ankles
 * - Full-coverage un-mirrored badge/text redraw when flipping horizontally
 */

import {
  DEG2RAD,
  clamp,
  step12,
  matMul,
  matTranslate,
  matRotateRad,
  matScale,
  matApplyPoint,
  solveTwoBoneIK,
} from "./utils.js";

export function resolveFacing(actorX, targetX, naturalFacing = "right") {
  if (naturalFacing === "front") return false;
  const wantRight = targetX >= actorX;
  return naturalFacing === "right" ? !wantRight : wantRight;
}

export function isBlinkingAt(t, phaseOffset = 0, period = 3.25) {
  const cyc = (((t + phaseOffset) % period) + period) % period;
  return cyc > period - 0.14;
}

export function getStepArcOffset(u, stepCount = 5) {
  if (u <= 0.001 || u >= 0.999) return { bobY: 0, rot: 0 };
  const phase = step12(u) * stepCount * Math.PI;
  return {
    bobY: -Math.abs(Math.sin(phase)) * 16,
    rot: Math.sin(phase) * 0.045,
  };
}

export function drawContactShadow(ctx, cx, cy, rx, ry, alpha = 0.54) {
  if (alpha <= 0.01 || rx <= 1 || ry <= 1) return;
  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(1, ry / rx);
  const grad = ctx.createRadialGradient(0, 0, rx * 0.08, 0, 0, rx);
  grad.addColorStop(0, `rgba(12, 10, 8, ${alpha.toFixed(3)})`);
  grad.addColorStop(0.55, `rgba(16, 13, 10, ${(alpha * 0.56).toFixed(3)})`);
  grad.addColorStop(1, "rgba(16, 13, 10, 0)");
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.arc(0, 0, rx, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

/** Redraw readable chest emblem/text un-mirrored at 100% outer border coverage inside a flipped sprite. */
export function drawUnmirroredBadgeInSpriteSpace(ctx, img, rect) {
  if (!rect || !img) return;
  const [bx, by, bw, bh] = rect;
  ctx.save();
  ctx.translate(bx + bw * 0.5, by + bh * 0.5);
  ctx.scale(-1, 1);
  ctx.beginPath();
  ctx.roundRect(-bw * 0.5, -bh * 0.5, bw, bh, Math.min(8, bh * 0.25));
  ctx.clip();
  ctx.drawImage(img, bx, by, bw, bh, -bw * 0.5, -bh * 0.5, bw, bh);
  ctx.restore();
}

/**
 * Render any Detached-Head subject (`detached_rigs.json` schema):
 *   rig = {
 *     head: { size: [w, h], neck_pivot: [x, y], sockets?: { ... } },
 *     head_behind_collar?: true | false,
 *     bodies: {
 *       <pose>: {
 *         size: [w, h], natural_facing: "left"|"right"|"front",
 *         neck_socket: [x, y], feet: [x, y], boots?: [[cx, sy, rx], ...],
 *         head_scale: 0.9, unmirror_rect?: [x, y, w, h]
 *       }
 *     }
 *   }
 */
export function drawDetachedPuppet(ctx, rig, bodyImgs, headImgs, opts = {}) {
  const {
    pose = Object.keys(rig.bodies)[0],
    x = 960,
    yFloor = 980,
    scale = 1.0,
    flipX: explicitFlipX,
    lookAtX,
    viseme = "closed",
    expression = null,
    rms = 0,
    isSpeaking = false,
    blink = false,
    t = 0,
    shadowAlpha = 0.54,
    alpha = 1.0,
    disableMotion = false,
    stepArc = null,
    headRotDeg = 0,
    headLiftY = 0,
    seed = 0.7,
    onDrawBehindBody = null,
    onDrawHeadAttachment = null,
    onDrawBodyAttachment = null,
  } = opts;

  if (alpha <= 0.01) return null;
  const bSpec = rig.bodies[pose] || Object.values(rig.bodies)[0];
  const bodyImg = bodyImgs[pose] || Object.values(bodyImgs)[0];
  if (!bSpec || !bodyImg) return null;

  let dirSign = 1;
  if (typeof explicitFlipX === "boolean") dirSign = explicitFlipX ? -1 : 1;
  else if (typeof lookAtX === "number") dirSign = lookAtX >= x ? 1 : -1;

  let headKey = "closed";
  if (isSpeaking) {
    const v = viseme || "closed";
    if (v === "closed" && expression && headImgs[expression]) headKey = expression;
    else if (headImgs[v]) headKey = v;
  } else if (blink && headImgs.blink) {
    headKey = "blink";
  } else if (expression && headImgs[expression]) {
    headKey = expression;
  }
  const headImg = headImgs[headKey] || headImgs.closed || Object.values(headImgs)[0];

  const bw = bodyImg.naturalWidth || bodyImg.width;
  const bodyNeedsFlip = bSpec.natural_facing === "left";
  const feetX = bodyNeedsFlip ? bw - bSpec.feet[0] : bSpec.feet[0];
  const feetY = bSpec.feet[1];
  const neckX = bodyNeedsFlip ? bw - bSpec.neck_socket[0] : bSpec.neck_socket[0];
  const neckY = bSpec.neck_socket[1];
  const qt = step12(t);

  // Floor-glued horizontal shear when stationary (0.000px foot lift!); stepArc only when walking!
  const leanSkewX = disableMotion || stepArc
    ? 0
    : isSpeaking
      ? Math.sin(qt * 5.2 + seed) * (0.007 + rms * 0.010)
      : Math.sin(qt * 1.4 + seed) * 0.006;
  const sBob = stepArc ? stepArc.bobY : 0;
  const sRot = stepArc ? stepArc.rot : 0;

  // Individual per-contact grounded shadows tucked directly under measured boots/feet!
  if (shadowAlpha > 0.01) {
    const liftFade = clamp(1 - Math.abs(sBob) / 48, 0.55, 1.0);
    if (Array.isArray(bSpec.boots) && bSpec.boots.length > 0) {
      for (const [bx0, sy0, rx0] of bSpec.boots) {
        const bxNorm = bodyNeedsFlip ? bw - bx0 : bx0;
        const wx = x + (bxNorm - feetX) * scale * dirSign;
        const wy = yFloor + (sy0 - feetY) * scale;
        const rx = (rx0 || 28) * scale * liftFade;
        drawContactShadow(ctx, wx, wy + 2, rx, rx * 0.30, shadowAlpha * alpha * liftFade);
      }
    } else {
      const spread = bw * 0.14 * scale;
      const rx = bw * 0.12 * scale * liftFade;
      drawContactShadow(ctx, x - spread, yFloor + 2, rx, rx * 0.28, shadowAlpha * alpha * liftFade);
      drawContactShadow(ctx, x + spread, yFloor + 2, rx, rx * 0.28, shadowAlpha * alpha * liftFade);
    }
  }

  const autoHeadDeg = disableMotion
    ? 0
    : isSpeaking
      ? Math.sin(qt * 6.4 + seed) * (1.8 + rms * 3.6)
      : Math.sin(qt * 1.35 + seed * 1.7) * 2.1;
  const headRad = (headRotDeg + autoHeadDeg) * DEG2RAD;
  const hs = bSpec.head_scale || 1.0;

  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.translate(x, yFloor + sBob * scale);
  if (sRot) ctx.rotate(sRot);
  // Anchor shear strictly at y=0 (yFloor) so planted soles stay locked to the floor!
  if (leanSkewX) ctx.transform(1, 0, leanSkewX, 1, 0, 0);
  ctx.scale(scale * dirSign, scale);
  ctx.translate(-feetX, -feetY);

  const drawHead = () => {
    const [px, py] = rig.head.neck_pivot;
    ctx.save();
    ctx.translate(neckX, neckY - headLiftY);
    ctx.rotate(headRad);
    ctx.scale(hs, hs);
    ctx.translate(-px, -py);
    ctx.drawImage(headImg, 0, 0);
    if (typeof onDrawHeadAttachment === "function") {
      onDrawHeadAttachment(ctx, { headRad, qt, isSpeaking, rms, rig });
    }
    ctx.restore();
  };

  const drawBody = () => {
    const attachCtx = { bw, feetX, feetY, neckX, neckY, qt, isSpeaking, rms, bodyNeedsFlip, dirSign };
    if (typeof onDrawBehindBody === "function") {
      ctx.save();
      onDrawBehindBody(ctx, attachCtx);
      ctx.restore();
    }
    ctx.save();
    if (bodyNeedsFlip) {
      ctx.translate(bw, 0);
      ctx.scale(-1, 1);
    }
    ctx.drawImage(bodyImg, 0, 0);
    const visuallyFlipped = (dirSign < 0) !== bodyNeedsFlip;
    if (visuallyFlipped && bSpec.unmirror_rect) {
      drawUnmirroredBadgeInSpriteSpace(ctx, bodyImg, bSpec.unmirror_rect);
    }
    ctx.restore();
    if (typeof onDrawBodyAttachment === "function") {
      ctx.save();
      onDrawBodyAttachment(ctx, attachCtx);
      ctx.restore();
    }
  };

  if (rig.head_behind_collar) {
    drawHead();
    drawBody();
  } else {
    drawBody();
    drawHead();
  }
  ctx.restore();

  return { x, yFloor, dirSign, headKey };
}

function drawPartMatrix(ctx, img, mat) {
  if (!img) return;
  ctx.save();
  ctx.transform(mat[0], mat[1], mat[2], mat[3], mat[4], mat[5]);
  ctx.drawImage(img, 0, 0);
  ctx.restore();
}

function getLimbNaturalAxisRad(partSpec) {
  const endPt = partSpec.end || partSpec.ankle;
  if (!endPt) return Math.PI * 0.5;
  return Math.atan2(endPt[1] - partSpec.pivot[1], endPt[0] - partSpec.pivot[0]);
}

/**
 * Universal 2-Bone IK Articulated Rig Renderer (subtracts true limb rest axis + levels split foot/boot!).
 */
export function drawArticulatedRig(ctx, rig, imgs, darkImgs, pose = {}) {
  const parts = rig.parts;
  const s = pose.scale ?? 1.0;
  const flip = pose.flipX ? -1 : 1;
  const x = pose.x ?? 960;
  const yFloor = pose.yFloor ?? 980;
  const alpha = pose.alpha ?? 1.0;
  const shadowAlpha = pose.shadowAlpha ?? 0.56;
  if (alpha <= 0.01) return;

  const pelvisRot = (pose.pelvisRotDeg ?? 0) * DEG2RAD;
  const torsoRot = (pose.torsoRotDeg ?? 0) * DEG2RAD;
  const headRot = (pose.headRotDeg ?? 0) * DEG2RAD;

  const rootX = pose.pelvisDx ?? 0;
  const rootY = -(rig.y_foot_offset ?? 240) + (pose.pelvisDy ?? 0);
  const stageMat = matMul(matTranslate(x, yFloor), matScale(s * flip, s));

  const pelvisSpec = parts.pelvis;
  const pelvisLocal = matMul(
    matMul(matTranslate(rootX, rootY), matRotateRad(pelvisRot)),
    matMul(matScale(pelvisSpec.scale, pelvisSpec.scale), matTranslate(-pelvisSpec.pivot[0], -pelvisSpec.pivot[1]))
  );
  const hipNear = matApplyPoint(pelvisLocal, pelvisSpec.sockets.hip_near[0], pelvisSpec.sockets.hip_near[1]);
  const hipFar = matApplyPoint(pelvisLocal, pelvisSpec.sockets.hip_far[0], pelvisSpec.sockets.hip_far[1]);
  const waist = matApplyPoint(pelvisLocal, pelvisSpec.sockets.waist_top[0], pelvisSpec.sockets.waist_top[1]);

  const torsoSpec = parts.torso;
  const torsoLocal = matMul(
    matMul(matTranslate(waist.x, waist.y), matRotateRad(pelvisRot + torsoRot)),
    matMul(matScale(torsoSpec.scale, torsoSpec.scale), matTranslate(-torsoSpec.pivot[0], -torsoSpec.pivot[1]))
  );
  const neck = matApplyPoint(torsoLocal, torsoSpec.sockets.neck_top[0], torsoSpec.sockets.neck_top[1]);
  const shNear = matApplyPoint(torsoLocal, torsoSpec.sockets.shoulder_near[0], torsoSpec.sockets.shoulder_near[1]);
  const shFar = matApplyPoint(torsoLocal, torsoSpec.sockets.shoulder_far[0], torsoSpec.sockets.shoulder_far[1]);

  const headKey = pose.headPart || (parts.head_3q ? "head_3q" : "head");
  const headSpec = parts[headKey];
  const headLocal = matMul(
    matMul(matTranslate(neck.x, neck.y), matRotateRad(pelvisRot + torsoRot + headRot)),
    matMul(matScale(headSpec.scale, headSpec.scale), matTranslate(-headSpec.pivot[0], -headSpec.pivot[1]))
  );

  const shinSpec = parts.shin || parts.shin_boot;
  const shinImg = imgs.shin || imgs.shin_boot;
  const shinDark = (darkImgs || imgs).shin || (darkImgs || imgs).shin_boot;
  const bootSpec = parts.boot;
  const forearmKey = pose.forearmPart || (parts.forearm_open ? "forearm_open" : "forearm");
  const faSpec = parts[forearmKey];

  const shinEnd = shinSpec.ankle || shinSpec.end;
  const L1_leg = Math.hypot(parts.thigh.end[0] - parts.thigh.pivot[0], parts.thigh.end[1] - parts.thigh.pivot[1]) * parts.thigh.scale;
  const L2_leg = Math.hypot(shinEnd[0] - shinSpec.pivot[0], shinEnd[1] - shinSpec.pivot[1]) * shinSpec.scale;
  const L1_arm = Math.hypot(parts.upper_arm.end[0] - parts.upper_arm.pivot[0], parts.upper_arm.end[1] - parts.upper_arm.pivot[1]) * parts.upper_arm.scale;
  const L2_arm = Math.hypot(faSpec.end[0] - faSpec.pivot[0], faSpec.end[1] - faSpec.pivot[1]) * faSpec.scale;

  const ankleH = rig.ankle_height ?? 32;
  const nf = pose.nearFoot || { dx: -18, liftY: 0, tiltDeg: 0 };
  const ff = pose.farFoot || { dx: 22, liftY: 0, tiltDeg: 0 };
  const na = pose.nearArm || { dx: -28, dy: 115 };
  const fa = pose.farArm || { dx: 56, dy: 108 };

  const fLegIK = solveTwoBoneIK(hipFar.x, hipFar.y, ff.dx, -ankleH - (ff.liftY || 0), L1_leg, L2_leg, 1);
  const nLegIK = solveTwoBoneIK(hipNear.x, hipNear.y, nf.dx, -ankleH - (nf.liftY || 0), L1_leg, L2_leg, 1);
  const fArmIK = solveTwoBoneIK(shFar.x, shFar.y, shFar.x + fa.dx, shFar.y + fa.dy, L1_arm, L2_arm, -1);
  const nArmIK = solveTwoBoneIK(shNear.x, shNear.y, shNear.x + na.dx, shNear.y + na.dy, L1_arm, L2_arm, -1);

  if (shadowAlpha > 0.01) {
    for (const ft of [ff, nf]) {
      const liftRatio = clamp((ft.liftY || 0) / 52, 0, 1);
      const wx = x + (ft.dx + 12) * s * flip;
      drawContactShadow(ctx, wx, yFloor + 2, (34 - liftRatio * 10) * s, (10 - liftRatio * 3) * s, shadowAlpha * (1 - liftRatio * 0.45) * alpha);
    }
  }

  const makeLimb = (ax, ay, rad, spec) =>
    matMul(
      matMul(matTranslate(ax, ay), matRotateRad(rad - getLimbNaturalAxisRad(spec))),
      matMul(matScale(spec.scale, spec.scale), matTranslate(-spec.pivot[0], -spec.pivot[1]))
    );
  const makeBoot = (ax, ay, tiltRad, spec) =>
    matMul(
      matMul(matTranslate(ax, ay), matRotateRad(tiltRad)),
      matMul(matScale(spec.scale, spec.scale), matTranslate(-spec.pivot[0], -spec.pivot[1]))
    );

  const dImgs = darkImgs || imgs;
  ctx.save();
  ctx.globalAlpha = alpha;

  // Far arm & far leg (darkened for 3D depth separation)
  drawPartMatrix(ctx, dImgs.upper_arm, matMul(stageMat, makeLimb(shFar.x, shFar.y, fArmIK.theta1, parts.upper_arm)));
  drawPartMatrix(ctx, dImgs[forearmKey], matMul(stageMat, makeLimb(fArmIK.jx, fArmIK.jy, fArmIK.theta2, faSpec)));
  drawPartMatrix(ctx, dImgs.thigh, matMul(stageMat, makeLimb(hipFar.x, hipFar.y, fLegIK.theta1, parts.thigh)));
  const fShinLocal = makeLimb(fLegIK.jx, fLegIK.jy, fLegIK.theta2, shinSpec);
  drawPartMatrix(ctx, shinDark, matMul(stageMat, fShinLocal));
  if (bootSpec && dImgs.boot) {
    const fAnk = matApplyPoint(fShinLocal, shinEnd[0], shinEnd[1]);
    drawPartMatrix(ctx, dImgs.boot, matMul(stageMat, makeBoot(fAnk.x, fAnk.y, (ff.tiltDeg || 0) * DEG2RAD, bootSpec)));
  }

  // Pelvis, Torso (+ un-mirrored badge), Head
  drawPartMatrix(ctx, imgs.pelvis, matMul(stageMat, pelvisLocal));
  const torsoWorld = matMul(stageMat, torsoLocal);
  drawPartMatrix(ctx, imgs.torso, torsoWorld);
  if (pose.flipX && torsoSpec.unmirror_rect) {
    const [bx, by, bw, bh] = torsoSpec.unmirror_rect;
    const cWorld = matApplyPoint(torsoWorld, bx + bw * 0.5, by + bh * 0.5);
    const dw = bw * torsoSpec.scale * s;
    const dh = bh * torsoSpec.scale * s;
    ctx.save();
    ctx.translate(cWorld.x, cWorld.y);
    ctx.rotate(-(pelvisRot + torsoRot));
    ctx.beginPath();
    ctx.roundRect(-dw * 0.5, -dh * 0.5, dw, dh, 7 * s);
    ctx.clip();
    ctx.drawImage(imgs.torso, bx, by, bw, bh, -dw * 0.5, -dh * 0.5, dw, dh);
    ctx.restore();
  }
  drawPartMatrix(ctx, imgs[headKey], matMul(stageMat, headLocal));

  // Near leg & near arm
  drawPartMatrix(ctx, imgs.thigh, matMul(stageMat, makeLimb(hipNear.x, hipNear.y, nLegIK.theta1, parts.thigh)));
  const nShinLocal = makeLimb(nLegIK.jx, nLegIK.jy, nLegIK.theta2, shinSpec);
  drawPartMatrix(ctx, shinImg, matMul(stageMat, nShinLocal));
  if (bootSpec && imgs.boot) {
    const nAnk = matApplyPoint(nShinLocal, shinEnd[0], shinEnd[1]);
    drawPartMatrix(ctx, imgs.boot, matMul(stageMat, makeBoot(nAnk.x, nAnk.y, (nf.tiltDeg || 0) * DEG2RAD, bootSpec)));
  }
  drawPartMatrix(ctx, imgs.upper_arm, matMul(stageMat, makeLimb(shNear.x, shNear.y, nArmIK.theta1, parts.upper_arm)));
  drawPartMatrix(ctx, imgs[forearmKey], matMul(stageMat, makeLimb(nArmIK.jx, nArmIK.jy, nArmIK.theta2, faSpec)));

  ctx.restore();
}
