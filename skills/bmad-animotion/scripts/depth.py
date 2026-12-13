#!/usr/bin/env python3
"""
Local Depth-Anything-V2 depth map generator for WebGL 2.5D stages.

Outputs 8-bit grayscale PNG depth maps normalized to [0..255] with near=white
(255) and far=black (0), matching `resources/webgl-25d.js`. Automatically
re-execs inside the 2d-tools Python 3.12 venv.

Examples:
  python3 <SKILL_DIR>/scripts/depth.py --input raw/stage_bg.jpg --output assets/sets/stage_bg_depth.png
  python3 <SKILL_DIR>/scripts/depth.py --input-dir raw/plates --out-dir assets/sets
"""
from __future__ import annotations

import argparse
import os
import pathlib

from _env import ensure_venv_python, resolve_hf_cache

ensure_venv_python()
os.environ.setdefault("HF_HOME", str(resolve_hf_cache()))

import numpy as np
import torch
from PIL import Image
from transformers import AutoImageProcessor, AutoModelForDepthEstimation

MODEL_ID = "depth-anything/Depth-Anything-V2-Base-hf"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


@torch.no_grad()
def predict_depth(processor, model, img: Image.Image, device: str) -> Image.Image:
    inputs = processor(images=img, return_tensors="pt").to(device)
    outputs = model(**inputs)
    pred = torch.nn.functional.interpolate(
        outputs.predicted_depth.unsqueeze(1),
        size=(img.height, img.width),
        mode="bicubic",
        align_corners=False,
    ).squeeze()
    arr = pred.detach().cpu().numpy().astype(np.float32)
    lo, hi = float(np.percentile(arr, 1.0)), float(np.percentile(arr, 99.5))
    norm = np.clip((arr - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    return Image.fromarray((norm * 255.0).round().astype(np.uint8), mode="L")


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate Depth-Anything-V2 maps for 2.5D parallax stages.")
    ap.add_argument("--input", help="Single input image path.")
    ap.add_argument("--output", help="Single output depth PNG path.")
    ap.add_argument("--input-dir", help="Batch input folder of set plates.")
    ap.add_argument("--out-dir", help="Batch output folder for `<stem>_depth.png`.")
    ap.add_argument("--device", default="auto", choices=["auto", "mps", "cuda", "cpu"])
    args = ap.parse_args()

    device = args.device
    if device == "auto":
        if torch.backends.mps.is_available():
            device = "mps"
        elif torch.cuda.is_available():
            device = "cuda"
        else:
            device = "cpu"

    processor = AutoImageProcessor.from_pretrained(MODEL_ID)
    model = AutoModelForDepthEstimation.from_pretrained(MODEL_ID).to(device).eval()

    pairs: list[tuple[pathlib.Path, pathlib.Path]] = []
    if args.input and args.output:
        pairs.append((pathlib.Path(args.input), pathlib.Path(args.output)))
    elif args.input_dir and args.out_dir:
        in_dir = pathlib.Path(args.input_dir)
        out_dir = pathlib.Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for p in sorted(in_dir.iterdir()):
            if p.suffix.lower() in IMAGE_EXTS:
                pairs.append((p, out_dir / f"{p.stem}_depth.png"))
    else:
        raise SystemExit("Provide either --input + --output OR --input-dir + --out-dir.")

    for idx, (src_p, dst_p) in enumerate(pairs, 1):
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        img = Image.open(src_p).convert("RGB")
        depth_img = predict_depth(processor, model, img, device)
        depth_img.save(dst_p)
        print(f"[{idx}/{len(pairs)}] {src_p.name} -> {dst_p} ({img.width}x{img.height}) on {device}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
