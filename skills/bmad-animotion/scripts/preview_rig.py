#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Interactive Local Foundry Rig & Animation Routine Inspector for `bmad-animotion`.

Zero extra dependencies (Python stdlib `http.server` + bundled `assets/rigs.js` & `utils.js`).
Loads either a Detached-Head rig JSON (`detached_rigs.json`) or an Articulated 2-Bone IK rig JSON
(`*_rig.json`) and serves a dark-studio inspection UI with live animation routines, 1x/2x/3x zoom,
flip toggle, socket crosshairs, and background alpha swatches.

Examples:
  # Auto-discover rig from a project directory:
  uv run "{skill-root}/scripts/preview_rig.py" --project ./my-film --port 8765

  # Inspect a specific detached-head or articulated rig JSON:
  uv run "{skill-root}/scripts/preview_rig.py" \
    --rig assets/puppets/detached_rigs.json --assets-root assets
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import pathlib
import socketserver
import sys
import webbrowser

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _env import SKILL_ROOT  # noqa: E402

HTML_APP = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>BMad Animotion · Foundry Rig Inspector</title>
<style>
  :root {
    --bg: #111318;
    --panel: #191d26;
    --border: #2c3342;
    --text: #eef2f7;
    --muted: #93a0b4;
    --accent: #f0b958;
    --green: #6be89b;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; height: 100%; background: var(--bg); color: var(--text); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
  .layout { display: grid; grid-template-columns: 320px 1fr; height: 100vh; }
  aside { background: var(--panel); border-right: 1px solid var(--border); padding: 16px; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; }
  h1 { font-size: 16px; margin: 0; color: var(--accent); letter-spacing: 0.02em; }
  .sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
  .sec { border-top: 1px solid var(--border); padding-top: 12px; display: flex; flex-direction: column; gap: 8px; }
  .sec label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); font-weight: 600; }
  select, input[type="range"] { width: 100%; background: #0f1218; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 7px 8px; font-size: 13px; }
  .btn-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  .btn-grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 6px; }
  button { background: #232937; color: var(--text); border: 1px solid var(--border); border-radius: 6px; padding: 7px 8px; font-size: 12px; cursor: pointer; transition: 0.12s; }
  button:hover { border-color: var(--accent); }
  button.active { background: rgba(240, 185, 88, 0.2); border-color: var(--accent); color: var(--accent); font-weight: 600; }
  .row { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; }
  main { position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center; overflow: hidden; }
  canvas { border: 1px solid var(--border); border-radius: 10px; box-shadow: 0 20px 50px rgba(0,0,0,0.45); max-width: calc(100vw - 360px); max-height: calc(100vh - 96px); }
  .hud { position: absolute; bottom: 16px; left: 20px; right: 20px; display: flex; align-items: center; justify-content: space-between; background: rgba(20, 24, 32, 0.9); border: 1px solid var(--border); border-radius: 8px; padding: 8px 14px; font-size: 12px; font-family: ui-monospace, SFMono-Regular, monospace; }
  .pill { color: var(--green); }
</style>
</head>
<body>
<div class="layout">
  <aside>
    <div>
      <h1>Foundry Rig Inspector</h1>
      <div class="sub" id="rig-meta">Loading rig...</div>
    </div>

    <div class="sec" id="char-sec" style="display:none">
      <label>Character</label>
      <select id="char-select"></select>
    </div>

    <div class="sec" id="body-sec" style="display:none">
      <label>Body Pose / Wardrobe</label>
      <div class="btn-grid" id="body-btns"></div>
    </div>

    <div class="sec" id="head-sec" style="display:none">
      <label>Replacement Head / Expression</label>
      <div class="btn-grid-3" id="head-btns"></div>
    </div>

    <div class="sec">
      <label>Animation Routines</label>
      <div class="btn-grid" id="routine-btns"></div>
    </div>

    <div class="sec">
      <label>Camera & Inspection</label>
      <div class="btn-grid-3" id="zoom-btns">
        <button data-zoom="1" class="active">1x Full</button>
        <button data-zoom="2">2x Tight</button>
        <button data-zoom="3">3x Macro</button>
      </div>
      <div class="btn-grid-3" id="focus-btns">
        <button data-focus="full" class="active">Center</button>
        <button data-focus="head">Head/Neck</button>
        <button data-focus="feet">Feet/Floor</button>
      </div>
      <div class="btn-grid">
        <button id="btn-flip">Flip L/R: Right</button>
        <button id="btn-step" class="active">Cadence: 12fps</button>
        <button id="btn-guides" class="active">Guides: ON</button>
        <button id="btn-play" class="active">Playing</button>
      </div>
    </div>

    <div class="sec">
      <label>Stage Background</label>
      <div class="btn-grid" id="bg-btns">
        <button data-bg="dark" class="active">Dark Studio</button>
        <button data-bg="gray">#DCDCDC Gray</button>
        <button data-bg="warm">Warm Stage</button>
        <button data-bg="checker">Alpha Check</button>
      </div>
    </div>

    <div class="sec">
      <div class="row"><label>Head Tilt / Scrubber</label><span id="t-readout">0.00s</span></div>
      <input type="range" id="time-scrub" min="0" max="6" step="0.041666" value="0" />
    </div>
  </aside>

  <main>
    <canvas id="stage" width="1080" height="900"></canvas>
    <div class="hud">
      <span id="hud-state">Initializing...</span>
      <span class="pill" id="hud-mode">READY</span>
    </div>
  </main>
</div>

<script type="module">
import { loadImage, loadJSON, step12, step9, createBrightnessVariant, clamp } from "/resources/utils.js";
import { drawDetachedPuppet, drawArticulatedRig, isBlinkingAt, getStepArcOffset } from "/resources/rigs.js";

const canvas = document.getElementById("stage");
const ctx = canvas.getContext("2d");

const state = {
  mode: "detached", // "detached" | "articulated"
  rigData: null,
  charKey: null,
  bodyPose: null,
  headKey: "closed",
  routine: "idle",
  zoom: 1,
  focus: "full",
  flipX: false,
  step12: true,
  guides: true,
  playing: true,
  bg: "dark",
  t: 0,
  assets: {},
};

function resolveAssetUrl(rawPath) {
  let p = String(rawPath || "").replace(/^\.\//, "");
  if (p.startsWith("foundry/")) p = p.slice("foundry/".length);
  if (p.startsWith("assets/")) p = p.slice("assets/".length);
  return "/assets/" + p;
}

async function init() {
  const cfg = await loadJSON("/api/rig-config");
  const rigData = cfg.data;
  state.rigData = rigData;

  if (rigData.parts && rigData.parts.torso && rigData.parts.pelvis) {
    state.mode = "articulated";
    document.getElementById("rig-meta").textContent = `Articulated 2-Bone IK · ${cfg.filename}`;
    const imgs = {};
    const darkImgs = {};
    for (const [k, spec] of Object.entries(rigData.parts)) {
      const url = resolveAssetUrl(spec.img || spec.file || `${rigData.parts_dir || "puppets"}/${k}.png`);
      try {
        imgs[k] = await loadImage(url);
        darkImgs[k] = createBrightnessVariant(imgs[k], 0.84, [18, 22, 34], 0.08);
      } catch (e) {
        console.warn("Skipped missing part:", k, url);
      }
    }
    state.assets = { imgs, darkImgs };
    setupRoutines([
      ["idle", "Neutral Stand"],
      ["walk", "Walk Cycle"],
      ["squat", "Knee Bend Extreme"],
      ["arm_reach", "Arm Reach & Wave"],
      ["flip_test", "Flip Badge Test"],
      ["cadence", "12fps vs Smooth"],
    ]);
  } else {
    state.mode = "detached";
    const chars = Object.keys(rigData);
    document.getElementById("rig-meta").textContent = `Detached-Head Cast (${chars.length}) · ${cfg.filename}`;
    document.getElementById("char-sec").style.display = "flex";
    const sel = document.getElementById("char-select");
    for (const ck of chars) {
      const opt = document.createElement("option");
      opt.value = ck;
      opt.textContent = ck;
      sel.appendChild(opt);
    }
    sel.addEventListener("change", () => selectDetachedChar(sel.value));

    for (const ck of chars) {
      const c = rigData[ck];
      const bodies = {};
      const heads = {};
      for (const [bn, bSpec] of Object.entries(c.bodies || {})) {
        bodies[bn] = await loadImage(resolveAssetUrl(bSpec.img));
      }
      const hDir = c.head_dir || "";
      for (const hn of c.head_names || ["closed"]) {
        heads[hn] = await loadImage(resolveAssetUrl(`${hDir}/${hn}.png`));
      }
      state.assets[ck] = { bodies, heads };
    }
    setupRoutines([
      ["idle", "Idle + Blink"],
      ["speak", "Speech Viseme Loop"],
      ["expressions", "All Heads Cycle"],
      ["wardrobe", "Wardrobe Swap"],
      ["head_nod", "Neck Pivot Stress"],
      ["walk_arc", "12fps Step Arc"],
    ]);
    selectDetachedChar(chars[0]);
  }
  wireControls();
  requestAnimationFrame(tick);
}

function selectDetachedChar(ck) {
  state.charKey = ck;
  const c = state.rigData[ck];
  const bodyKeys = Object.keys(c.bodies || {});
  const headKeys = c.head_names || ["closed"];
  state.bodyPose = bodyKeys[0];
  state.headKey = headKeys.includes("closed") ? "closed" : headKeys[0];

  document.getElementById("body-sec").style.display = "flex";
  const bWrap = document.getElementById("body-btns");
  bWrap.innerHTML = "";
  for (const bk of bodyKeys) {
    const b = document.createElement("button");
    b.textContent = bk;
    if (bk === state.bodyPose) b.classList.add("active");
    b.onclick = () => {
      state.bodyPose = bk;
      [...bWrap.children].forEach((el) => el.classList.toggle("active", el === b));
    };
    bWrap.appendChild(b);
  }

  document.getElementById("head-sec").style.display = "flex";
  const hWrap = document.getElementById("head-btns");
  hWrap.innerHTML = "";
  for (const hk of headKeys) {
    const b = document.createElement("button");
    b.textContent = hk;
    if (hk === state.headKey) b.classList.add("active");
    b.onclick = () => {
      state.headKey = hk;
      state.routine = "idle";
      updateRoutineButtons();
      [...hWrap.children].forEach((el) => el.classList.toggle("active", el === b));
    };
    hWrap.appendChild(b);
  }
}

function setupRoutines(list) {
  const wrap = document.getElementById("routine-btns");
  wrap.innerHTML = "";
  for (const [id, label] of list) {
    const b = document.createElement("button");
    b.dataset.routine = id;
    b.textContent = label;
    if (id === state.routine) b.classList.add("active");
    b.onclick = () => {
      state.routine = id;
      updateRoutineButtons();
    };
    wrap.appendChild(b);
  }
}

function updateRoutineButtons() {
  document.querySelectorAll("#routine-btns button").forEach((b) => {
    b.classList.toggle("active", b.dataset.routine === state.routine);
  });
}

function wireControls() {
  document.querySelectorAll("#zoom-btns button").forEach((b) => {
    b.onclick = () => {
      state.zoom = parseFloat(b.dataset.zoom);
      document.querySelectorAll("#zoom-btns button").forEach((x) => x.classList.toggle("active", x === b));
    };
  });
  document.querySelectorAll("#focus-btns button").forEach((b) => {
    b.onclick = () => {
      state.focus = b.dataset.focus;
      document.querySelectorAll("#focus-btns button").forEach((x) => x.classList.toggle("active", x === b));
    };
  });
  document.querySelectorAll("#bg-btns button").forEach((b) => {
    b.onclick = () => {
      state.bg = b.dataset.bg;
      document.querySelectorAll("#bg-btns button").forEach((x) => x.classList.toggle("active", x === b));
    };
  });
  const btnFlip = document.getElementById("btn-flip");
  btnFlip.onclick = () => {
    state.flipX = !state.flipX;
    btnFlip.textContent = `Flip L/R: ${state.flipX ? "Left" : "Right"}`;
    btnFlip.classList.toggle("active", state.flipX);
  };
  const btnStep = document.getElementById("btn-step");
  btnStep.onclick = () => {
    state.step12 = !state.step12;
    btnStep.textContent = `Cadence: ${state.step12 ? "12fps" : "Smooth"}`;
    btnStep.classList.toggle("active", state.step12);
  };
  const btnGuides = document.getElementById("btn-guides");
  btnGuides.onclick = () => {
    state.guides = !state.guides;
    btnGuides.textContent = `Guides: ${state.guides ? "ON" : "OFF"}`;
    btnGuides.classList.toggle("active", state.guides);
  };
  const btnPlay = document.getElementById("btn-play");
  btnPlay.onclick = () => {
    state.playing = !state.playing;
    btnPlay.textContent = state.playing ? "Playing" : "Paused";
    btnPlay.classList.toggle("active", state.playing);
  };
  const scrub = document.getElementById("time-scrub");
  scrub.oninput = () => {
    state.playing = false;
    btnPlay.textContent = "Paused";
    btnPlay.classList.remove("active");
    state.t = parseFloat(scrub.value);
  };
}

function drawBackground() {
  const w = canvas.width, h = canvas.height;
  if (state.bg === "gray") {
    ctx.fillStyle = "#dcdcdc";
    ctx.fillRect(0, 0, w, h);
  } else if (state.bg === "warm") {
    const g = ctx.createRadialGradient(w * 0.5, h * 0.45, 60, w * 0.5, h * 0.5, w * 0.7);
    g.addColorStop(0, "#463120");
    g.addColorStop(1, "#18100a");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  } else if (state.bg === "checker") {
    const sz = 24;
    for (let y = 0; y < h; y += sz) {
      for (let x = 0; x < w; x += sz) {
        ctx.fillStyle = ((x / sz + y / sz) % 2 === 0) ? "#2d323e" : "#222630";
        ctx.fillRect(x, y, sz, sz);
      }
    }
  } else {
    ctx.fillStyle = "#161a22";
    ctx.fillRect(0, 0, w, h);
  }
}

let lastNow = performance.now();
function tick(now) {
  const dt = Math.min(0.05, (now - lastNow) / 1000);
  lastNow = now;
  if (state.playing) {
    state.t = (state.t + dt) % 6.0;
    document.getElementById("time-scrub").value = state.t.toFixed(3);
  }
  document.getElementById("t-readout").textContent = `${state.t.toFixed(2)}s`;
  render();
  requestAnimationFrame(tick);
}

function render() {
  drawBackground();
  const w = canvas.width, h = canvas.height;
  const cx = w * 0.5;
  const floorY = 760;

  let focusY = 480;
  if (state.focus === "head") focusY = 300;
  else if (state.focus === "feet") focusY = 720;

  ctx.save();
  ctx.translate(cx, h * 0.5);
  ctx.scale(state.zoom, state.zoom);
  ctx.translate(-cx, -focusY);

  if (state.guides) {
    ctx.strokeStyle = "rgba(92, 232, 168, 0.45)";
    ctx.lineWidth = 1.5 / state.zoom;
    ctx.setLineDash([8, 6]);
    ctx.beginPath();
    ctx.moveTo(80, floorY);
    ctx.lineTo(w - 80, floorY);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  const t = state.t;
  const qt = state.step12 ? step12(t) : t;
  let hudInfo = "";

  if (state.mode === "detached" && state.charKey) {
    const rig = state.rigData[state.charKey];
    const { bodies, heads } = state.assets[state.charKey];
    const bodyKeys = Object.keys(rig.bodies);
    const headKeys = rig.head_names || ["closed"];

    let pose = state.bodyPose;
    let viseme = state.headKey;
    let expr = state.headKey;
    let isSpeaking = false;
    let rms = 0;
    let headRotDeg = 0;
    let headLiftY = 0;
    let stepArc = null;
    let blink = false;

    if (state.routine === "idle") {
      blink = isBlinkingAt(t, 0.5, 2.8);
    } else if (state.routine === "speak") {
      const seq = ["closed", "mid", "wide", "o", "mid", "wide"];
      viseme = seq[Math.floor(step9(t) * 9) % seq.length];
      isSpeaking = true;
      rms = viseme === "closed" ? 0.05 : (viseme === "wide" ? 0.85 : 0.55);
    } else if (state.routine === "expressions") {
      expr = headKeys[Math.floor(t / 0.65) % headKeys.length];
      viseme = expr;
    } else if (state.routine === "wardrobe") {
      const idx = Math.floor(t / 1.5) % bodyKeys.length;
      pose = bodyKeys[idx];
      const frac = (t % 1.5) / 1.5;
      headLiftY = frac < 0.2 ? Math.sin((frac / 0.2) * Math.PI) * 52 : 0;
    } else if (state.routine === "head_nod") {
      headRotDeg = Math.sin(qt * 4.5) * 12.0;
    } else if (state.routine === "walk_arc") {
      stepArc = getStepArcOffset((t % 2.0) / 2.0, 4);
    }

    const res = drawDetachedPuppet(ctx, rig, bodies, heads, {
      pose,
      x: cx,
      yFloor: floorY,
      scale: 0.92,
      flipX: state.flipX,
      viseme,
      expression: expr,
      rms,
      isSpeaking,
      blink,
      t,
      headRotDeg,
      headLiftY,
      stepArc,
    });
    hudInfo = `char=${state.charKey} | body=${pose} | head=${res?.headKey || expr} | routine=${state.routine} | zoom=${state.zoom}x`;
  } else if (state.mode === "articulated") {
    const rig = state.rigData;
    const { imgs, darkImgs } = state.assets;
    let flipX = state.flipX;
    let pose = { x: cx, yFloor: floorY, scale: 1.0, flipX, nearFoot: { dx: -18, liftY: 0, tiltDeg: 0 }, farFoot: { dx: 22, liftY: 0, tiltDeg: 0 }, nearArm: { dx: -28, dy: 115 }, farArm: { dx: 56, dy: 108 } };

    if (state.routine === "walk" || state.routine === "cadence") {
      const qPhase = (state.routine === "cadence" ? (t > 3.0 ? step12(t) : t) : qt) * 1.45;
      const cyc = qPhase * Math.PI * 2;
      const nfLift = Math.max(0, Math.cos(cyc)) * 24;
      const ffLift = Math.max(0, Math.cos(cyc + Math.PI)) * 24;
      pose = {
        ...pose,
        pelvisDy: -Math.abs(Math.cos(cyc)) * 7,
        pelvisRotDeg: Math.sin(cyc) * 3.0,
        torsoRotDeg: Math.sin(cyc + 0.5) * 2.2,
        headRotDeg: Math.sin(cyc) * -1.8,
        nearFoot: { dx: Math.sin(cyc) * 48, liftY: nfLift, tiltDeg: nfLift > 2 ? clamp(-Math.sin(cyc) * 8, -8, 8) : 0 },
        farFoot: { dx: Math.sin(cyc + Math.PI) * 48, liftY: ffLift, tiltDeg: ffLift > 2 ? clamp(-Math.sin(cyc + Math.PI) * 8, -8, 8) : 0 },
        nearArm: { dx: -22 - Math.sin(cyc) * 42, dy: 112 - Math.max(0, -Math.sin(cyc)) * 20 },
        farArm: { dx: 52 + Math.sin(cyc) * 42, dy: 108 - Math.max(0, Math.sin(cyc)) * 20 },
      };
    } else if (state.routine === "squat") {
      const sq = (0.5 - 0.5 * Math.cos(qt * 3.2)) * 42;
      pose = { ...pose, pelvisDy: sq, torsoRotDeg: sq * 0.25, nearArm: { dx: 18, dy: 100 - sq * 0.6 }, farArm: { dx: 64, dy: 96 - sq * 0.6 } };
    } else if (state.routine === "arm_reach") {
      const wv = Math.sin(qt * 6.5) * 34;
      pose = { ...pose, nearArm: { dx: 76, dy: 15 + wv }, farArm: { dx: 82, dy: 30 - wv * 0.6 }, headRotDeg: Math.sin(qt * 3.2) * 8 };
    } else if (state.routine === "flip_test") {
      flipX = Math.floor(t / 1.2) % 2 === 1;
      pose.flipX = flipX;
    }

    drawArticulatedRig(ctx, rig, imgs, darkImgs, pose);
    hudInfo = `articulated | routine=${state.routine} | flipX=${pose.flipX} | zoom=${state.zoom}x`;
  }

  ctx.restore();
  document.getElementById("hud-state").textContent = hudInfo;
  document.getElementById("hud-mode").textContent = state.step12 ? "12FPS TWOS" : "SMOOTH";
}

init().catch((err) => {
  document.getElementById("hud-state").textContent = "Error: " + err.message;
  console.error(err);
});
</script>
</body>
</html>
"""


class RigInspectorHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, rig_path: pathlib.Path, assets_root: pathlib.Path, **kwargs):
        self.rig_path = rig_path
        self.assets_root = assets_root
        super().__init__(*args, **kwargs)

    def log_message(self, format: str, *args) -> None:
        return  # Keep terminal output quiet and clean

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_file(self, root: pathlib.Path, rel_path: str) -> None:
        resolved_root = root.resolve()
        safe = (resolved_root / rel_path.lstrip("/")).resolve()
        if not safe.is_relative_to(resolved_root) or not safe.is_file():
            self._send_bytes(b"Not found", "text/plain", 404)
            return
        ext = safe.suffix.lower()
        ctype = {
            ".js": "application/javascript; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
        }.get(ext, "application/octet-stream")
        self._send_bytes(safe.read_bytes(), ctype)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._send_bytes(HTML_APP.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/api/rig-config":
            payload = {
                "filename": self.rig_path.name,
                "data": json.loads(self.rig_path.read_text(encoding="utf-8")),
            }
            self._send_bytes(json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")
        elif path.startswith("/resources/"):
            self._serve_file(SKILL_ROOT / "assets", path[len("/resources/") :])
        elif path.startswith("/assets/"):
            self._serve_file(self.assets_root, path[len("/assets/") :])
        else:
            self._send_bytes(b"Not found", "text/plain", 404)


def resolve_rig_and_assets(
    project: str, rig: str, assets_root: str
) -> tuple[pathlib.Path, pathlib.Path]:
    """Resolve rig JSON and assets root from `--rig` or auto-discovered `--project`."""
    if rig:
        rig_path = pathlib.Path(rig).expanduser().resolve()
        if project and assets_root == "assets":
            a_root = (pathlib.Path(project).expanduser().resolve() / "assets").resolve()
        else:
            a_root = pathlib.Path(assets_root).expanduser().resolve()
        return rig_path, a_root
    if project:
        proj = pathlib.Path(project).expanduser().resolve()
        a_root = (proj / "assets").resolve()
        puppets_dir = a_root / "puppets"
        candidates = [
            puppets_dir / "detached_rigs.json",
            puppets_dir / "rig.json",
            *(sorted(puppets_dir.glob("*_rig*.json")) if puppets_dir.is_dir() else []),
            *(sorted(puppets_dir.glob("*.json")) if puppets_dir.is_dir() else []),
        ]
        for cand in candidates:
            if cand.is_file():
                return cand.resolve(), a_root
        raise SystemExit(
            f"No rig JSON found under {puppets_dir}. Pass --rig <path> explicitly or create assets/puppets/detached_rigs.json."
        )
    raise SystemExit("Provide either --rig <path-to-rig.json> or --project <project-dir>.")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Launch the local Foundry Rig & Routine Inspector UI.")
    ap.add_argument("--project", default="", help="Project root directory (auto-discovers assets/puppets/*.json).")
    ap.add_argument("--rig", default="", help="Path to detached_rigs.json or articulated *_rig.json.")
    ap.add_argument("--assets-root", default="assets", help="Assets root directory referenced by the rig JSON.")
    ap.add_argument("--port", type=int, default=8765, help="Local HTTP port (default 8765; 0 picks random free port).")
    ap.add_argument("--no-open", action="store_true", help="Do not auto-open the system web browser.")
    args = ap.parse_args(argv)

    rig_path, assets_root = resolve_rig_and_assets(args.project, args.rig, args.assets_root)
    if not rig_path.exists():
        raise SystemExit(f"Rig file not found: {rig_path}")

    handler = functools.partial(RigInspectorHandler, rig_path=rig_path, assets_root=assets_root)
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", args.port), handler) as httpd:
        actual_port = httpd.server_address[1]
        url = f"http://127.0.0.1:{actual_port}/"
        print(f"Foundry Rig Inspector running at {url} (rig={rig_path.name}, Ctrl-C to stop)", flush=True)
        if not args.no_open:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped Rig Inspector.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
