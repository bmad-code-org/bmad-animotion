/**
 * WebGL2 Multi-Plane 2.5D Stage Renderer (v2)
 * - C-infinity Diffeomorphic Mipmap-LOD Depth Warp (2-step fixed-point inverse warp)
 * - Fixed GLSL ES 3.00 depth-aware optical shallow depth-of-field (12-tap Vogel disk + dual FG guard)
 * - Optional Dynamic 2D Normal-Map Lighting (up to 4 colored animated lights wrapping 2D art per pixel)
 * - Optional 3D `.cube` LUT color grading (`setCubeLUT` via native WebGL2 TEXTURE_3D)
 * - Optional optical film halation, subtle stepped 35mm gate weave, vignette, and deterministic grain
 * - Optional `colorKey` texture cache to skip redundant 1080p uploads on static/12fps frames
 * - `preserveDrawingBuffer: true` for deterministic HyperFrames headless capture
 */

const VERT_SRC = `#version 300 es
precision highp float;
const vec2 POS[6] = vec2[6](
  vec2(-1.0, -1.0), vec2(1.0, -1.0), vec2(-1.0, 1.0),
  vec2(-1.0,  1.0), vec2(1.0, -1.0), vec2( 1.0, 1.0)
);
out vec2 vUv;
void main() {
  vec2 p = POS[gl_VertexID];
  vUv = vec2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5);
  gl_Position = vec4(p, 0.0, 1.0);
}
`;

const FRAG_SRC = `#version 300 es
precision highp float;
precision highp sampler3D;

uniform sampler2D uColor;
uniform sampler2D uDepth;
uniform sampler2D uNormal;
uniform sampler3D uLut;

uniform int   uHasNormal;
uniform int   uLightCount;
uniform vec4  uLightPos[4];    // xy = normalized 0..1 plate pos, z = light height, w = radius
uniform vec4  uLightColor[4];  // rgb = color, a = intensity
uniform vec3  uAmbientLight;   // base ambient multiplier when normal lighting active

uniform int   uHasLut;
uniform float uLutStrength;    // 0..1 blend with 3D .cube LUT
uniform float uLutSize;        // LUT grid dimension (e.g. 17, 33, 65) for half-texel alignment

uniform vec2  uCamCenter;      // normalized 0..1 focal center
uniform float uZoom;           // >= 1.0
uniform vec2  uParallax;       // calibrated 2.5D offset
uniform float uPivotDepth;     // neutral depth plane (0..1)
uniform float uFocusDepth;     // sharp focal plane depth (0..1)
uniform float uBokeh;          // 0..1 shallow DOF blur strength
uniform vec2  uDirBlur;        // directional velocity blur vector in UV
uniform float uExposure;       // 1.0 neutral
uniform float uWarmth;         // subtle color temperature shift (-1..1)
uniform float uVignette;       // corner darkening
uniform float uHalation;       // 0..1 warm optical highlight bleed
uniform float uGateWeave;      // 0..1 subtle stepped film-projector micro-weave
uniform float uGrain;          // deterministic film grain amplitude (default 0.014)
uniform float uTime;           // deterministic seed in seconds
uniform float uAlpha;          // overall opacity

in vec2 vUv;
out vec4 fragColor;

float hash12(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * 0.1031);
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.x + p3.y) * p3.z);
}

vec2 frameUv(vec2 uv) {
  float z = max(1.0, uZoom);
  vec2 span = vec2(1.0 / z);
  vec2 halfSpan = span * 0.5;
  vec2 c = clamp(uCamCenter, halfSpan, vec2(1.0) - halfSpan);
  return c + (uv - 0.5) * span;
}

float sampleSmoothDepth(vec2 uv) {
  vec2 c = clamp(uv, vec2(0.002), vec2(0.998));
  float d4 = textureLod(uDepth, c, 4.2).r;
  float d5 = textureLod(uDepth, c, 5.2).r;
  float d6 = textureLod(uDepth, c, 6.0).r;
  vec2 off = vec2(0.012, 0.021);
  float dL = textureLod(uDepth, clamp(c - vec2(off.x, 0.0), vec2(0.002), vec2(0.998)), 4.6).r;
  float dR = textureLod(uDepth, clamp(c + vec2(off.x, 0.0), vec2(0.002), vec2(0.998)), 4.6).r;
  float dU = textureLod(uDepth, clamp(c - vec2(0.0, off.y), vec2(0.002), vec2(0.998)), 4.6).r;
  float dD = textureLod(uDepth, clamp(c + vec2(0.0, off.y), vec2(0.002), vec2(0.998)), 4.6).r;
  return d4 * 0.20 + d5 * 0.30 + d6 * 0.18 + (dL + dR + dU + dD) * 0.08;
}

vec2 warpUv(vec2 baseUv, vec2 para) {
  vec2 safeUv = clamp(baseUv, vec2(0.002), vec2(0.998));
  if (length(para) < 0.00005) return safeUv;
  float d0 = sampleSmoothDepth(safeUv);
  vec2 uv1 = clamp(safeUv + para * (uPivotDepth - d0), vec2(0.002), vec2(0.998));
  float d1 = sampleSmoothDepth(uv1);
  return clamp(safeUv + para * (uPivotDepth - 0.5 * (d0 + d1)), vec2(0.002), vec2(0.998));
}

vec3 sampleFixedBokeh(vec2 hitUv, float sharpD, vec3 centerCol) {
  if (uBokeh <= 0.01) return centerCol;
  float coc = max(0.0, (uFocusDepth - sharpD) - 0.10) * uBokeh;
  if (coc <= 0.015) return centerCol;
  vec2 radius = vec2(coc * 0.0060, coc * 0.0060 * (1920.0 / 1080.0));
  vec3 acc = centerCol;
  float wSum = 1.0;
  const float GOLDEN = 2.39996323;
  for (int i = 1; i <= 12; i++) {
    float r = sqrt(float(i) / 12.0);
    float a = float(i) * GOLDEN;
    vec2 sUv = clamp(hitUv + vec2(cos(a), sin(a)) * radius * r, vec2(0.002), vec2(0.998));
    float sd = textureLod(uDepth, sUv, 0.0).r;
    float wBg  = 1.0 - smoothstep(uFocusDepth - 0.14, uFocusDepth - 0.04, sd);
    float wRel = 1.0 - smoothstep(sharpD + 0.04, sharpD + 0.10, sd);
    float w = wBg * wRel;
    acc += texture(uColor, sUv).rgb * w;
    wSum += w;
  }
  return acc / wSum;
}

vec3 applyNormalLighting(vec2 hitUv, vec3 col) {
  if (uHasNormal == 0 || uLightCount <= 0) return col;
  vec3 nSample = texture(uNormal, hitUv).rgb * 2.0 - 1.0;
  // Flip Y from image-down to light-space math cleanly
  vec3 N = normalize(vec3(nSample.x, -nSample.y, max(0.08, nSample.z)));
  vec3 totalLight = uAmbientLight;
  for (int i = 0; i < 4; i++) {
    if (i >= uLightCount) break;
    vec4 lp = uLightPos[i];
    vec4 lc = uLightColor[i];
    vec2 delta = (lp.xy - hitUv) * vec2(1.7778, 1.0);
    float dist = length(delta);
    float radius = max(0.05, lp.w);
    float atten = clamp(1.0 - dist / radius, 0.0, 1.0);
    atten = atten * atten;
    vec3 L = normalize(vec3(delta.x, -delta.y, max(0.05, lp.z)));
    // Soft wrap-Lambertian diffuse so painted art never crushes harsh black shadows
    float ndl = clamp((dot(N, L) + 0.25) / 1.25, 0.0, 1.0);
    totalLight += lc.rgb * lc.a * ndl * atten;
  }
  return col * totalLight;
}

vec3 applyHalation(vec2 hitUv, vec3 col) {
  if (uHalation <= 0.005) return col;
  vec3 glow = vec3(0.0);
  const float GOLDEN = 2.39996323;
  vec2 rad = vec2(0.0065, 0.0065 * 1.7778) * (0.6 + uHalation);
  for (int i = 1; i <= 8; i++) {
    float r = sqrt(float(i) / 8.0);
    float a = float(i) * GOLDEN;
    vec3 s = texture(uColor, clamp(hitUv + vec2(cos(a), sin(a)) * rad * r, vec2(0.002), vec2(0.998))).rgb;
    float lum = dot(s, vec3(0.299, 0.587, 0.114));
    float hi = smoothstep(0.72, 1.0, lum);
    glow += s * hi;
  }
  glow /= 8.0;
  // Classic photographic emulsion halation tint (warm red-amber bleed around bright practicals)
  return col + glow * vec3(1.0, 0.58, 0.28) * (uHalation * 0.55);
}

void main() {
  vec2 uv = vUv;
  // Optional subtle stepped 12fps film-projector gate weave
  if (uGateWeave > 0.001) {
    float stepIdx = floor(uTime * 12.0);
    float wx = (hash12(vec2(stepIdx, 13.7)) - 0.5) * 0.0016 * uGateWeave;
    float wy = (hash12(vec2(stepIdx, 41.3)) - 0.5) * 0.0022 * uGateWeave;
    uv = clamp(uv + vec2(wx, wy), vec2(0.001), vec2(0.999));
  }

  vec2 baseUv = frameUv(uv);
  vec2 hitUv = warpUv(baseUv, uParallax);
  vec3 col = texture(uColor, hitUv).rgb;
  float sharpD = textureLod(uDepth, hitUv, 0.0).r;

  float blurMag = length(uDirBlur);
  if (blurMag > 0.0005) {
    vec3 acc = col * 0.28;
    float wSum = 0.28;
    for (int i = 1; i <= 4; i++) {
      float f = float(i) / 4.0;
      float w = 0.18 * (1.0 - f * 0.45);
      acc += texture(uColor, warpUv(baseUv + uDirBlur * f, uParallax)).rgb * w;
      acc += texture(uColor, warpUv(baseUv - uDirBlur * f, uParallax)).rgb * w;
      wSum += 2.0 * w;
    }
    col = acc / wSum;
  } else {
    col = sampleFixedBokeh(hitUv, sharpD, col);
  }

  col = applyNormalLighting(hitUv, col);
  col = applyHalation(hitUv, col);

  // Exposure & color temperature
  col *= uExposure;
  col.r *= (1.0 + uWarmth * 0.035);
  col.b *= (1.0 - uWarmth * 0.030);

  // Optional 3D .cube LUT film grade (half-texel scale & bias avoids endpoint clamping error)
  if (uHasLut == 1 && uLutStrength > 0.001) {
    float sz = max(2.0, uLutSize);
    vec3 lutCoord = (clamp(col, 0.0, 1.0) * (sz - 1.0) + 0.5) / sz;
    vec3 lutCol = texture(uLut, lutCoord).rgb;
    col = mix(col, lutCol, clamp(uLutStrength, 0.0, 1.0));
  }

  // Subtle photographic vignette
  vec2 dc = uv - vec2(0.5, 0.47);
  float vig = 1.0 - dot(dc, dc) * uVignette;
  col *= clamp(vig, 0.62, 1.05);

  // Deterministic film grain
  if (uGrain > 0.0005) {
    float fIdx = floor(uTime * 24.0);
    float g = (hash12(floor(gl_FragCoord.xy) + vec2(fIdx * 17.3, fIdx * 9.7)) - 0.5) * uGrain;
    col = clamp(col + g, 0.0, 1.0);
  }

  fragColor = vec4(clamp(col, 0.0, 1.0), uAlpha);
}
`;

/** Parse a standard Adobe/DaVinci `.cube` 3D LUT file into `{ size, data: Uint8Array }`. */
export function parseCubeLUT(cubeText) {
  let size = 0;
  const vals = [];
  for (const rawLine of cubeText.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    if (line.startsWith("LUT_3D_SIZE")) {
      size = parseInt(line.split(/\s+/)[1], 10);
      continue;
    }
    if (/^(TITLE|DOMAIN_MIN|DOMAIN_MAX|LUT_1D_SIZE)/.test(line)) continue;
    const parts = line.split(/\s+/);
    if (parts.length >= 3) {
      const r = parseFloat(parts[0]);
      const g = parseFloat(parts[1]);
      const b = parseFloat(parts[2]);
      if (!Number.isNaN(r) && !Number.isNaN(g) && !Number.isNaN(b)) {
        vals.push(
          Math.max(0, Math.min(255, Math.round(r * 255))),
          Math.max(0, Math.min(255, Math.round(g * 255))),
          Math.max(0, Math.min(255, Math.round(b * 255))),
          255
        );
      }
    }
  }
  if (!size || vals.length !== size * size * size * 4) {
    throw new Error(`Invalid .cube LUT: expected size^3 entries for size=${size}, got ${vals.length / 4}`);
  }
  return { size, data: new Uint8Array(vals) };
}

export class WebGL25DStage {
  constructor(canvas, opts = {}) {
    this.canvas = canvas;
    this.clearRgb = opts.clearRgb || [0.078, 0.059, 0.043]; // Opaque dark ground (#140f0b default)
    const gl = canvas.getContext("webgl2", {
      alpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      premultipliedAlpha: false,
      preserveDrawingBuffer: true,
    });
    if (!gl) throw new Error("WebGL2 context unavailable");
    this.gl = gl;

    this.program = this._buildProgram(VERT_SRC, FRAG_SRC);
    gl.useProgram(this.program);
    this.vao = gl.createVertexArray();
    gl.bindVertexArray(this.vao);

    this.u = {};
    for (const name of [
      "uColor", "uDepth", "uNormal", "uLut",
      "uHasNormal", "uLightCount", "uLightPos", "uLightColor", "uAmbientLight",
      "uHasLut", "uLutStrength", "uLutSize",
      "uCamCenter", "uZoom", "uParallax",
      "uPivotDepth", "uFocusDepth", "uBokeh", "uDirBlur",
      "uExposure", "uWarmth", "uVignette", "uHalation", "uGateWeave", "uGrain",
      "uTime", "uAlpha",
    ]) {
      this.u[name] = gl.getUniformLocation(this.program, name);
    }

    this.colorTex = this._makeTexture(false);
    this.depthTex = this._makeTexture(true);
    this.normalTex = this._makeTexture(false);
    this.lutTex = this._makeDefaultLut3D();
    this._hasLut = false;
    this._lutSize = 2;
    this._lastColorKey = null;
    this._lastDepthKey = null;
    this._lastNormalKey = null;

    // Seed flat neutral normal texture (128, 128, 255) so sampler2D unit 2 is always valid
    gl.bindTexture(gl.TEXTURE_2D, this.normalTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([128, 128, 255, 255]));
  }

  _compile(type, src) {
    const gl = this.gl;
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      throw new Error("GLSL error: " + gl.getShaderInfoLog(sh));
    }
    return sh;
  }

  _buildProgram(vs, fs) {
    const gl = this.gl;
    const p = gl.createProgram();
    gl.attachShader(p, this._compile(gl.VERTEX_SHADER, vs));
    gl.attachShader(p, this._compile(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      throw new Error("Link error: " + gl.getProgramInfoLog(p));
    }
    return p;
  }

  _makeTexture(useMipmap = false) {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, useMipmap ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    return tex;
  }

  _makeDefaultLut3D() {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_3D, tex);
    gl.texParameteri(gl.TEXTURE_3D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_3D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_3D, gl.TEXTURE_WRAP_R, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_3D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_3D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    const id = new Uint8Array([
      0, 0, 0, 255, 255, 0, 0, 255, 0, 255, 0, 255, 255, 255, 0, 255,
      0, 0, 255, 255, 255, 0, 255, 255, 0, 255, 255, 255, 255, 255, 255, 255,
    ]);
    gl.texImage3D(gl.TEXTURE_3D, 0, gl.RGBA, 2, 2, 2, 0, gl.RGBA, gl.UNSIGNED_BYTE, id);
    return tex;
  }

  /** Load a parsed `.cube` 3D LUT string onto the GPU for real-time film color grading. */
  setCubeLUT(cubeText) {
    if (!cubeText) {
      this._hasLut = false;
      this._lutSize = 2;
      return;
    }
    const { size, data } = parseCubeLUT(cubeText);
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_3D, this.lutTex);
    gl.texImage3D(gl.TEXTURE_3D, 0, gl.RGBA, size, size, size, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
    this._hasLut = true;
    this._lutSize = size;
  }

  render(colorSource, depthSource, depthKey, params = {}) {
    const gl = this.gl;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.clearColor(this.clearRgb[0], this.clearRgb[1], this.clearRgb[2], 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT);

    gl.useProgram(this.program);
    gl.bindVertexArray(this.vao);

    // 1. Color texture (optional `colorKey` lets static/stepped plates skip redundant GPU uploads)
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.colorTex);
    if (!params.colorKey || params.colorKey !== this._lastColorKey) {
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, colorSource);
      this._lastColorKey = params.colorKey || null;
    }
    gl.uniform1i(this.u.uColor, 0);

    // 2. Depth texture + mipmap pyramid (cached by depthKey)
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.depthTex);
    if (!depthKey || depthKey !== this._lastDepthKey) {
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, depthSource);
      gl.generateMipmap(gl.TEXTURE_2D);
      this._lastDepthKey = depthKey;
    }
    gl.uniform1i(this.u.uDepth, 1);

    // 3. Optional Normal map texture for dynamic 2D lighting
    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D, this.normalTex);
    const hasNormal = Boolean(params.normalSource && params.lights && params.lights.length > 0);
    if (params.normalSource) {
      const nKey = params.normalKey || null;
      if (!nKey || nKey !== this._lastNormalKey) {
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, params.normalSource);
        this._lastNormalKey = nKey;
      }
    }
    gl.uniform1i(this.u.uNormal, 2);
    gl.uniform1i(this.u.uHasNormal, hasNormal ? 1 : 0);

    if (hasNormal) {
      const lights = params.lights.slice(0, 4);
      const posArr = new Float32Array(16);
      const colArr = new Float32Array(16);
      for (let i = 0; i < lights.length; i++) {
        const L = lights[i];
        posArr[i * 4 + 0] = L.x ?? 0.5;
        posArr[i * 4 + 1] = L.y ?? 0.5;
        posArr[i * 4 + 2] = L.z ?? 0.28;
        posArr[i * 4 + 3] = L.radius ?? 0.75;
        const c = L.color || [1.0, 0.85, 0.65];
        colArr[i * 4 + 0] = c[0];
        colArr[i * 4 + 1] = c[1];
        colArr[i * 4 + 2] = c[2];
        colArr[i * 4 + 3] = L.intensity ?? 0.75;
      }
      gl.uniform1i(this.u.uLightCount, lights.length);
      gl.uniform4fv(this.u.uLightPos, posArr);
      gl.uniform4fv(this.u.uLightColor, colArr);
      const amb =
        typeof params.ambientLight === "number"
          ? [params.ambientLight, params.ambientLight, params.ambientLight]
          : params.ambientLight || [0.82, 0.82, 0.85];
      gl.uniform3f(this.u.uAmbientLight, amb[0], amb[1], amb[2]);
    } else {
      gl.uniform1i(this.u.uLightCount, 0);
      gl.uniform3f(this.u.uAmbientLight, 1.0, 1.0, 1.0);
    }

    // 4. Optional 3D .cube LUT
    gl.activeTexture(gl.TEXTURE3);
    gl.bindTexture(gl.TEXTURE_3D, this.lutTex);
    gl.uniform1i(this.u.uLut, 3);
    gl.uniform1i(this.u.uHasLut, this._hasLut ? 1 : 0);
    gl.uniform1f(this.u.uLutStrength, params.lutStrength ?? (this._hasLut ? 0.85 : 0.0));
    gl.uniform1f(this.u.uLutSize, this._lutSize);

    const cx = params.cx ?? 0.5;
    const cy = params.cy ?? 0.5;
    const zoom = Math.max(1.0, params.zoom ?? 1.02);
    const px = Math.max(-0.0095, Math.min(0.0095, (params.px ?? 0.0) * 0.72));
    const py = Math.max(-0.0065, Math.min(0.0065, (params.py ?? 0.0) * 0.72));

    gl.uniform2f(this.u.uCamCenter, cx, cy);
    gl.uniform1f(this.u.uZoom, zoom);
    gl.uniform2f(this.u.uParallax, px, py);
    gl.uniform1f(this.u.uPivotDepth, params.pivotDepth ?? 0.54);
    gl.uniform1f(this.u.uFocusDepth, params.focusDepth ?? 0.56);
    gl.uniform1f(this.u.uBokeh, params.bokeh ?? 0.0);
    gl.uniform2f(this.u.uDirBlur, params.dirBlurX ?? 0.0, params.dirBlurY ?? 0.0);
    gl.uniform1f(this.u.uExposure, params.exposure ?? 1.0);
    gl.uniform1f(this.u.uWarmth, params.warmth ?? 0.14);
    gl.uniform1f(this.u.uVignette, params.vignette ?? 0.24);
    gl.uniform1f(this.u.uHalation, params.halation ?? 0.0);
    gl.uniform1f(this.u.uGateWeave, params.gateWeave ?? 0.0);
    gl.uniform1f(this.u.uGrain, params.grain ?? 0.014);
    gl.uniform1f(this.u.uTime, params.t ?? 0.0);
    gl.uniform1f(this.u.uAlpha, params.alpha ?? 1.0);

    gl.drawArrays(gl.TRIANGLES, 0, 6);
  }
}

export function projectPlatePoint(plateX, plateY, depthVal = 0.54, params = {}, width = 1920, height = 1080) {
  const z = Math.max(1.0, params.zoom ?? 1.02);
  const halfSpan = 0.5 / z;
  const cx = Math.max(halfSpan, Math.min(1.0 - halfSpan, params.cx ?? 0.5));
  const cy = Math.max(halfSpan, Math.min(1.0 - halfSpan, params.cy ?? 0.5));
  const px = Math.max(-0.0095, Math.min(0.0095, (params.px ?? 0.0) * 0.72));
  const py = Math.max(-0.0065, Math.min(0.0065, (params.py ?? 0.0) * 0.72));
  const pivotDepth = params.pivotDepth ?? 0.54;

  const hitU = plateX / width;
  const hitV = plateY / height;
  const baseU = hitU - px * (pivotDepth - depthVal);
  const baseV = hitV - py * (pivotDepth - depthVal);
  const screenU = (baseU - cx) * z + 0.5;
  const screenV = (baseV - cy) * z + 0.5;
  return { x: screenU * width, y: screenV * height };
}

export function projectPlateRect(rect, depthVal = 0.54, params = {}, width = 1920, height = 1080) {
  const tl = projectPlatePoint(rect.x, rect.y, depthVal, params, width, height);
  const br = projectPlatePoint(rect.x + rect.w, rect.y + rect.h, depthVal, params, width, height);
  return { x: tl.x, y: tl.y, w: br.x - tl.x, h: br.y - tl.y };
}
