#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
# Uses the managed 2d-tools/.venv via ensure_venv_python(); install with doctor.py --install --pack core.
"""
Local tangent-space RGB normal map generator for dynamic 2D lighting in `assets/webgl-25d.js`.

Outputs 8-bit tangent-space RGB normal PNGs (`R=Nx, G=Ny, B=Nz`, flat neutral = `(128, 128, 255)`):
  - `marigold`: diffusion surface normal estimation (`prs-eth/marigold-normals-lcm-v0-1`, Apache 2.0 via `--pack lighting`)
  - `depth-grad`: instant zero-extra-download normal derivation combining depth gradients + micro-relief
  - `auto`: deterministically selects `marigold` when `--pack lighting` (diffusers + snapshot) is installed, else `depth-grad`.

Examples:
  uv run "{skill-root}/scripts/normals.py" --input assets/sets/room_bg.png --depth assets/sets/room_bg_depth.png --output assets/sets/room_bg_normal.png
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import sys

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _env import SKILL_ROOT, ensure_venv_python, place_diffusers_pipeline, resolve_hf_cache  # noqa: E402

try:
    import cv2  # noqa: E402
    import numpy as np  # noqa: E402
    from PIL import Image  # noqa: E402
except ImportError:  # pragma: no cover - deferred until ensure_venv_python() re-execs inside 2d-tools/.venv
    cv2 = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]


def _require_deps() -> None:
    if cv2 is None or np is None or Image is None:
        raise SystemExit(
            'Missing 2d-tools vision dependencies (cv2, numpy, pillow). '
            f'Install core pack via `uv run "{SKILL_ROOT}/scripts/doctor.py" --install --pack core`.'
        )


def _find_marigold_snapshot() -> pathlib.Path | None:
    cache_roots = [resolve_hf_cache(), pathlib.Path.home() / ".cache" / "huggingface"]
    for repo in ("prs-eth/marigold-normals-lcm-v0-1", "prs-eth/marigold-normals-v1-1"):
        folder = "models--" + repo.replace("/", "--")
        for root in cache_roots:
            for base in (root / "hub" / folder, root / folder):
                snaps = base / "snapshots"
                if snaps.exists():
                    dirs = sorted([p for p in snaps.iterdir() if p.is_dir()])
                    if dirs:
                        return dirs[-1]
    return None


def select_normals_backend(requested: str) -> str:
    """Deterministically choose backend before inference; never swallow runtime/OOM failures."""
    if requested in ("marigold", "depth-grad"):
        return requested
    has_diffusers = importlib.util.find_spec("diffusers") is not None
    if has_diffusers and _find_marigold_snapshot() is not None:
        return "marigold"
    return "depth-grad"


def predict_marigold_normals(img_rgb: Image.Image, device: str, steps: int = 4) -> np.ndarray:
    import torch
    from diffusers import MarigoldNormalsPipeline

    snap = _find_marigold_snapshot()
    repo_or_path = str(snap) if snap else "prs-eth/marigold-normals-lcm-v0-1"
    dtype = torch.float16 if device in ("mps", "cuda") else torch.float32
    with torch.no_grad():
        pipe = MarigoldNormalsPipeline.from_pretrained(repo_or_path, torch_dtype=dtype)
        pipe = place_diffusers_pipeline(pipe, device, torch)
        out = pipe(img_rgb, num_inference_steps=steps)
        pred = np.asarray(out.prediction[0], dtype=np.float32)
    if pred.shape[0] == 3 and pred.ndim == 3 and pred.shape[2] != 3:
        pred = np.transpose(pred, (1, 2, 0))
    if pred.shape[:2] != (img_rgb.height, img_rgb.width):
        pred = cv2.resize(pred, (img_rgb.width, img_rgb.height), interpolation=cv2.INTER_CUBIC)
    norm_len = np.linalg.norm(pred, axis=2, keepdims=True) + 1e-6
    pred = pred / norm_len
    return np.clip((pred * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)


def derive_depth_grad_normals(
    img_rgb: Image.Image,
    depth_img: Image.Image | None,
    alpha_mask: np.ndarray | None,
    strength: float = 2.4,
    micro_relief: float = 0.45,
) -> np.ndarray:
    rgb = np.asarray(img_rgb, dtype=np.float32) / 255.0
    h, w = rgb.shape[:2]
    lum = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]).astype(np.float32)

    if depth_img is not None:
        d = np.asarray(depth_img.convert("L").resize((w, h), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        d_coarse = cv2.GaussianBlur(d, (0, 0), sigmaX=max(2.0, min(w, h) * 0.012))
        d_mid = cv2.GaussianBlur(d, (0, 0), sigmaX=max(1.2, min(w, h) * 0.004))
        height_field = d_coarse * 0.65 + d_mid * 0.35
    elif alpha_mask is not None and (alpha_mask < 240).any():
        bin_m = (alpha_mask > 20).astype(np.uint8)
        dist = cv2.distanceTransform(bin_m, cv2.DIST_L2, 5)
        max_d = max(float(dist.max()), 1.0)
        t = np.clip(dist / max_d, 0.0, 1.0)
        dome = np.sqrt(np.clip(2.0 * t - t * t, 0.0, 1.0))
        height_field = cv2.GaussianBlur(dome, (0, 0), sigmaX=max(2.0, min(w, h) * 0.015))
    else:
        height_field = cv2.GaussianBlur(lum, (0, 0), sigmaX=max(2.0, min(w, h) * 0.01))

    gx_macro = cv2.Scharr(height_field, cv2.CV_32F, 1, 0) / 16.0
    gy_macro = cv2.Scharr(height_field, cv2.CV_32F, 0, 1) / 16.0

    lum_soft = cv2.GaussianBlur(lum, (5, 5), 1.0)
    gx_micro = cv2.Scharr(lum_soft, cv2.CV_32F, 1, 0) / 16.0
    gy_micro = cv2.Scharr(lum_soft, cv2.CV_32F, 0, 1) / 16.0

    nx = -(gx_macro * strength * 4.0 + gx_micro * micro_relief)
    ny = -(gy_macro * strength * 4.0 + gy_micro * micro_relief)
    nz = np.ones_like(nx, dtype=np.float32)

    if alpha_mask is not None:
        m = (alpha_mask > 16).astype(np.float32)
        nx *= m
        ny *= m

    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len

    out = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=2)
    return np.clip(out * 255.0, 0, 255).astype(np.uint8)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate tangent-space RGB normal maps for 2D dynamic lighting.")
    ap.add_argument("--input", required=True, help="Input RGB/RGBA image path.")
    ap.add_argument("--output", required=True, help="Output normal map PNG path.")
    ap.add_argument("--depth", default="", help="Optional companion grayscale depth PNG (accelerates depth-grad mode).")
    ap.add_argument("--backend", default="auto", choices=["auto", "marigold", "depth-grad"])
    ap.add_argument("--strength", type=float, default=2.4, help="Macro normal relief strength for depth-grad (default 2.4).")
    ap.add_argument("--micro-relief", type=float, default=0.45, help="Fine surface texture relief (default 0.45).")
    ap.add_argument("--steps", type=int, default=4, help="Marigold LCM inference steps (default 4).")
    ap.add_argument("--device", default="auto", choices=["auto", "mps", "cuda", "cpu"])
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    ensure_venv_python()
    _require_deps()
    os.environ.setdefault("HF_HOME", str(resolve_hf_cache()))

    src_path = pathlib.Path(args.input)
    if not src_path.is_file():
        raise SystemExit(f"Input image not found: {src_path}")
    raw = Image.open(src_path)
    alpha_mask = np.asarray(raw.convert("RGBA"))[:, :, 3] if raw.mode in ("RGBA", "LA") else None
    rgb = raw.convert("RGB")

    depth_img = None
    if args.depth:
        dp = pathlib.Path(args.depth)
        if not dp.is_file():
            raise SystemExit(f"Depth image not found: {dp}")
        depth_img = Image.open(dp)
    else:
        auto_depth = src_path.with_name(f"{src_path.stem}_depth.png")
        if auto_depth.exists():
            depth_img = Image.open(auto_depth)

    used = select_normals_backend(args.backend)
    device = args.device
    if used == "marigold":
        import torch

        if device == "auto":
            if torch.backends.mps.is_available():
                device = "mps"
            elif torch.cuda.is_available():
                device = "cuda"
            else:
                device = "cpu"
        norm_rgb = predict_marigold_normals(rgb, device, steps=args.steps)
    else:
        device = "cpu"
        norm_rgb = derive_depth_grad_normals(rgb, depth_img, alpha_mask, args.strength, args.micro_relief)

    out_path = pathlib.Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if alpha_mask is not None:
        rgba_out = np.dstack([norm_rgb, alpha_mask])
        Image.fromarray(rgba_out, mode="RGBA").save(out_path)
    else:
        Image.fromarray(norm_rgb, mode="RGB").save(out_path)

    if args.json:
        print(
            json.dumps(
                {
                    "output": str(out_path),
                    "width": rgb.width,
                    "height": rgb.height,
                    "backend": used,
                    "device": device,
                    "has_alpha": alpha_mask is not None,
                },
                indent=2,
            )
        )
    else:
        print(f"Wrote {out_path} ({rgb.width}x{rgb.height}) via {used} on {device}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
