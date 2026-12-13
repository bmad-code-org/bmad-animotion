#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
# Uses the managed 2d-tools/.venv via ensure_venv_python(); install with doctor.py --install --pack core.
"""
Local set & prop clean-plater (direct TorchScript LaMa AI inpainting with grain-matched OpenCV fallback).

Erases frozen baked elements (flames, reels, dials, doors, props, or unwanted background items)
behind animated set/prop slots so live moving layers never double-image over static originals.

Loads `big-lama.pt` (Apache 2.0) directly via `torch.jit.load` from `<hf_cache>/lama/big-lama.pt`
(installed by `doctor.py --install --pack cleanplate`), or uses deterministic OpenCV inpainting
when LaMa weights are not installed.

Examples:
  uv run "{skill-root}/scripts/cleanplate.py" \
    --input assets/sets/room_bg.png --output assets/sets/room_bg_clean.png \
    --boxes "248,636,122,146"
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _env import SKILL_ROOT, ensure_venv_python, resolve_hf_cache  # noqa: E402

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


def find_lama_weights() -> pathlib.Path | None:
    candidates = [
        resolve_hf_cache() / "lama" / "big-lama.pt",
        pathlib.Path.home() / ".cache" / "torch" / "hub" / "checkpoints" / "big-lama.pt",
    ]
    for p in candidates:
        if p.exists() and p.stat().st_size > 10_000_000:
            return p
    return None


def build_mask(
    h: int,
    w: int,
    mask_path: str | None,
    boxes: str,
    circles: str,
    dilate_px: int,
    max_y: int | None,
) -> np.ndarray:
    mask = np.zeros((h, w), dtype=np.uint8)
    if mask_path:
        mp = pathlib.Path(mask_path)
        if not mp.is_file():
            raise SystemExit(f"Mask image not found: {mp}")
        m = Image.open(mp).convert("L").resize((w, h), Image.Resampling.NEAREST)
        mask = np.maximum(mask, (np.asarray(m) > 127).astype(np.uint8) * 255)
    if boxes:
        for item in boxes.split(";"):
            item = item.strip()
            if not item:
                continue
            x, y, bw, bh = [int(round(float(v))) for v in item.split(",")]
            cv2.rectangle(mask, (x, y), (x + bw, y + bh), 255, -1)
    if circles:
        for item in circles.split(";"):
            item = item.strip()
            if not item:
                continue
            cx, cy, rad = [int(round(float(v))) for v in item.split(",")]
            cv2.circle(mask, (cx, cy), rad, 255, -1)
    if dilate_px > 0:
        k = dilate_px * 2 + 1
        mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    if max_y is not None:
        mask[max(0, max_y) :, :] = 0
    return mask


def _pad_mod8(arr: np.ndarray) -> tuple[np.ndarray, int, int]:
    h, w = arr.shape[:2]
    ph = (8 - h % 8) % 8
    pw = (8 - w % 8) % 8
    if ph == 0 and pw == 0:
        return arr, h, w
    if arr.ndim == 3:
        padded = np.pad(arr, ((0, ph), (0, pw), (0, 0)), mode="symmetric")
    else:
        padded = np.pad(arr, ((0, ph), (0, pw)), mode="symmetric")
    return padded, h, w


def inpaint_lama(img_rgb: Image.Image, mask_u8: np.ndarray, weights_path: pathlib.Path, device: str) -> Image.Image:
    import torch

    # LaMa TorchScript uses 2D FFT convolutions (unsupported on MPS -> fast on CUDA or CPU)
    run_dev = "cuda" if (device == "cuda" and torch.cuda.is_available()) else "cpu"
    with torch.no_grad():
        model = torch.jit.load(str(weights_path), map_location=run_dev)
        model.eval()

        img_arr = np.asarray(img_rgb, dtype=np.float32) / 255.0
        m_bin = (mask_u8 > 127).astype(np.float32)

        img_pad, orig_h, orig_w = _pad_mod8(img_arr)
        m_pad, _, _ = _pad_mod8(m_bin)

        img_t = torch.from_numpy(img_pad).permute(2, 0, 1).unsqueeze(0).to(run_dev)
        mask_t = torch.from_numpy(m_pad).unsqueeze(0).unsqueeze(0).to(run_dev)

        out = model(img_t, mask_t)[0].permute(1, 2, 0).detach().cpu().numpy()
    out = out[:orig_h, :orig_w]
    if out.max() <= 1.5:
        out = out * 255.0
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")


def inpaint_opencv(img_rgb: Image.Image, mask_u8: np.ndarray, radius: int = 9) -> Image.Image:
    bgr = cv2.cvtColor(np.asarray(img_rgb), cv2.COLOR_RGB2BGR)
    res = cv2.inpaint(bgr, mask_u8, radius, cv2.INPAINT_NS)
    soft = cv2.GaussianBlur(mask_u8.astype(np.float32) / 255.0, (9, 9), 2.0)[:, :, None]
    rng = np.random.default_rng(42)
    grain = rng.normal(0.0, 2.4, res.shape).astype(np.float32)
    blended = np.clip(bgr.astype(np.float32) * (1.0 - soft) + (res.astype(np.float32) + grain) * soft, 0, 255)
    return Image.fromarray(cv2.cvtColor(blended.astype(np.uint8), cv2.COLOR_BGR2RGB), mode="RGB")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Clean-plate static regions behind animated set or prop slots.")
    ap.add_argument("--input", required=True, help="Source image path.")
    ap.add_argument("--output", required=True, help="Clean-plated output PNG path.")
    ap.add_argument("--mask", help="Optional grayscale mask PNG (white pixels = erase).")
    ap.add_argument("--boxes", default="", help="Semicolon-separated `x,y,w,h` rectangles to erase.")
    ap.add_argument("--circles", default="", help="Semicolon-separated `cx,cy,r` circles to erase.")
    ap.add_argument("--dilate", type=int, default=4, help="Dilate mask by N pixels (default 4).")
    ap.add_argument("--max-y", type=int, default=None, help="Protect all pixels below this Y coordinate.")
    ap.add_argument("--feather", type=int, default=5, help="Edge feather blend radius in pixels (default 5).")
    ap.add_argument("--backend", default="auto", choices=["auto", "lama", "opencv"])
    ap.add_argument("--device", default="auto", choices=["auto", "mps", "cuda", "cpu"])
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    if not (args.mask or args.boxes or args.circles):
        raise SystemExit("Provide at least one of --mask, --boxes, or --circles.")

    ensure_venv_python()
    _require_deps()
    os.environ.setdefault("HF_HOME", str(resolve_hf_cache()))

    src = Image.open(args.input).convert("RGB")
    mask = build_mask(src.height, src.width, args.mask, args.boxes, args.circles, args.dilate, args.max_y)
    if not mask.any():
        raise SystemExit("Computed mask is empty; check --boxes / --circles / --mask coordinates.")

    lama_weights = find_lama_weights()
    if args.backend == "lama" or (args.backend == "auto" and lama_weights is not None):
        if lama_weights is None:
            raise SystemExit(
                f'LaMa weights (`big-lama.pt`) not found. Run `uv run "{SKILL_ROOT}/scripts/doctor.py" --install --pack cleanplate`.'
            )
        inpainted = inpaint_lama(src, mask, lama_weights, args.device)
        used_backend = "lama"
    else:
        inpainted = inpaint_opencv(src, mask)
        used_backend = "opencv"

    # Feather composite back onto exact original pixels so unmasked regions stay bit-identical.
    if args.feather > 0:
        k = args.feather * 2 + 1
        alpha = cv2.GaussianBlur(mask.astype(np.float32) / 255.0, (k, k), args.feather * 0.45)[:, :, None]
    else:
        alpha = (mask.astype(np.float32) / 255.0)[:, :, None]

    src_arr = np.asarray(src, dtype=np.float32)
    inp_arr = np.asarray(inpainted, dtype=np.float32)
    comp = np.clip(src_arr * (1.0 - alpha) + inp_arr * alpha, 0, 255).astype(np.uint8)

    out_path = pathlib.Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(comp, mode="RGB").save(out_path)

    if args.json:
        print(
            json.dumps(
                {
                    "output": str(out_path),
                    "width": src.width,
                    "height": src.height,
                    "backend": used_backend,
                    "masked_pixels": int((mask > 127).sum()),
                },
                indent=2,
            )
        )
    else:
        print(f"Wrote {out_path} ({src.width}x{src.height}) via {used_backend}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
