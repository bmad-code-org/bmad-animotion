#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
# Uses the managed 2d-tools/.venv via ensure_venv_python(); install with doctor.py --install --pack core.
"""
Local Depth-Anything-V2 depth map generator for WebGL 2.5D stages.

Outputs 8-bit grayscale PNG depth maps normalized to [0..255] with near=white
(255) and far=black (0), matching `assets/webgl-25d.js`. Defaults to
`depth-anything/Depth-Anything-V2-Base-hf`; pass `--model depth-anything/Depth-Anything-V2-Small-hf`
if you prefer the Apache 2.0 Small checkpoint. Automatically re-execs inside the
2d-tools Python 3.12 venv when installed.

Examples:
  uv run "{skill-root}/scripts/depth.py" --input raw/stage_bg.jpg --output assets/sets/stage_bg_depth.png
  uv run "{skill-root}/scripts/depth.py" --input-dir raw/plates --out-dir assets/sets --json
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
    import numpy as np  # noqa: E402
    from PIL import Image  # noqa: E402
except ImportError:  # pragma: no cover - deferred until ensure_venv_python() re-execs inside 2d-tools/.venv
    np = None  # type: ignore[assignment]
    Image = None  # type: ignore[assignment]


def _require_deps() -> None:
    if np is None or Image is None:
        raise SystemExit(
            'Missing 2d-tools vision dependencies (numpy, pillow, torch, transformers). '
            f'Install core pack via `uv run "{SKILL_ROOT}/scripts/doctor.py" --install --pack core`.'
        )

DEFAULT_MODEL_ID = "depth-anything/Depth-Anything-V2-Base-hf"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def collect_pairs(
    input_path: str | None,
    output_path: str | None,
    input_dir: str | None,
    out_dir: str | None,
) -> list[tuple[pathlib.Path, pathlib.Path]]:
    pairs: list[tuple[pathlib.Path, pathlib.Path]] = []
    if input_path and output_path:
        src = pathlib.Path(input_path)
        if not src.is_file():
            raise SystemExit(f"Input image not found: {src}")
        pairs.append((src, pathlib.Path(output_path)))
    elif input_dir and out_dir:
        in_d = pathlib.Path(input_dir)
        if not in_d.is_dir():
            raise SystemExit(f"Input directory not found: {in_d}")
        out_d = pathlib.Path(out_dir)
        for p in sorted(in_d.iterdir()):
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
                pairs.append((p, out_d / f"{p.stem}_depth.png"))
        if not pairs:
            raise SystemExit(f"No supported images ({', '.join(sorted(IMAGE_EXTS))}) found in {in_d}")
    else:
        raise SystemExit("Provide either --input + --output OR --input-dir + --out-dir.")
    return pairs


def predict_depth(processor, model, img: Image.Image, device: str) -> Image.Image:
    import torch

    with torch.no_grad():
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate Depth-Anything-V2 maps for 2.5D parallax stages.")
    ap.add_argument("--input", help="Single input image path.")
    ap.add_argument("--output", help="Single output depth PNG path.")
    ap.add_argument("--input-dir", help="Batch input folder of set plates.")
    ap.add_argument("--out-dir", help="Batch output folder for `<stem>_depth.png`.")
    ap.add_argument(
        "--model",
        default=DEFAULT_MODEL_ID,
        help=f"Hugging Face depth checkpoint (default: {DEFAULT_MODEL_ID}; Apache-2.0 swap: depth-anything/Depth-Anything-V2-Small-hf).",
    )
    ap.add_argument("--device", default="auto", choices=["auto", "mps", "cuda", "cpu"])
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    # Validate inputs BEFORE re-execing or loading heavy ML weights.
    pairs = collect_pairs(args.input, args.output, args.input_dir, args.out_dir)

    ensure_venv_python()
    _require_deps()
    os.environ.setdefault("HF_HOME", str(resolve_hf_cache()))

    import torch
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation

    device = args.device
    if device == "auto":
        if torch.backends.mps.is_available():
            device = "mps"
        elif torch.cuda.is_available():
            device = "cuda"
        else:
            device = "cpu"

    processor = AutoImageProcessor.from_pretrained(args.model)
    model = AutoModelForDepthEstimation.from_pretrained(args.model).to(device).eval()

    written = []
    for idx, (src_p, dst_p) in enumerate(pairs, 1):
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        img = Image.open(src_p).convert("RGB")
        depth_img = predict_depth(processor, model, img, device)
        depth_img.save(dst_p)
        written.append({"input": str(src_p), "output": str(dst_p), "width": img.width, "height": img.height})
        print(f"[{idx}/{len(pairs)}] {src_p.name} -> {dst_p} ({img.width}x{img.height}) on {device}", file=sys.stderr if args.json else sys.stdout)

    if args.json:
        print(json.dumps({"model": args.model, "device": device, "outputs": written}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
