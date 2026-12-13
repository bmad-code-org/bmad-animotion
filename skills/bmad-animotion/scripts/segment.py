#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
# Uses the managed 2d-tools/.venv via ensure_venv_python(); install with doctor.py --install --pack core.
"""
Local background removal, 2x2 / 3x3 sprite / exploded-bone slicing, and replacement-head ECC locking.

Supports two local matting backends:
  - `birefnet` (MIT-licensed `ZhengPeng7/BiRefNet` — sharp hair, fur, felt, and translucent edges)
  - `rmbg` (`briaai/RMBG-1.4`, if cached locally — direct safetensors loader)
  - `auto` (selects cached BiRefNet first, else cached RMBG-1.4; fails non-zero if selected backend errors)

Examples:
  uv run "{skill-root}/scripts/segment.py" --input raw/prop.jpg --output assets/props/prop.png --trim
  uv run "{skill-root}/scripts/segment.py" \
    --input raw/hero_heads_3x3.jpg --grid 3x3 --align-heads --out-dir assets/puppets/hero/heads \
    --names closed,mid,wide,o,blink,brow_up,grin,skeptical,surprised --json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import sys
import types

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
            'Missing 2d-tools vision dependencies (cv2, numpy, pillow, torch). '
            f'Install core pack via `uv run "{SKILL_ROOT}/scripts/doctor.py" --install --pack core`.'
        )


def _find_snapshot(repo_id: str, required_files: tuple[str, ...] = ()) -> pathlib.Path | None:
    cache_roots = [resolve_hf_cache(), pathlib.Path.home() / ".cache" / "huggingface"]
    folder = "models--" + repo_id.replace("/", "--")
    for root in cache_roots:
        for base in (root / "hub" / folder, root / folder):
            snaps = base / "snapshots"
            if snaps.exists():
                for d in sorted(snaps.iterdir(), reverse=True):
                    if all((d / rf).exists() for rf in required_files):
                        return d
    return None


def select_matting_backend(requested: str) -> str:
    """Deterministically choose backend before inference without swallowing runtime failures."""
    if requested in ("birefnet", "rmbg"):
        return requested
    if _find_snapshot("ZhengPeng7/BiRefNet_HR") or _find_snapshot("ZhengPeng7/BiRefNet"):
        return "birefnet"
    if _find_snapshot("briaai/RMBG-1.4", ("model.safetensors", "briarmbg.py")):
        return "rmbg"
    raise FileNotFoundError(
        f"No cached matting model found. Run: uv run \"{SKILL_ROOT}/scripts/doctor.py\" --install --pack core"
    )


def load_rmbg_model(device: str):
    from safetensors.torch import load_file

    snap = _find_snapshot("briaai/RMBG-1.4", ("model.safetensors", "briarmbg.py"))
    if not snap:
        raise FileNotFoundError(
            "Cached briaai/RMBG-1.4 not found. Install MIT BiRefNet via "
            f'`uv run "{SKILL_ROOT}/scripts/doctor.py" --install --pack core` or cache briaai/RMBG-1.4.'
        )
    pkg_name = "bria_rmbg_pkg"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(snap)]
    sys.modules[pkg_name] = pkg

    def _load(mod_name: str, file_name: str):
        spec = importlib.util.spec_from_file_location(f"{pkg_name}.{mod_name}", str(snap / file_name))
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"{pkg_name}.{mod_name}"] = mod
        spec.loader.exec_module(mod)
        return mod

    _load("MyConfig", "MyConfig.py")
    bria_mod = _load("briarmbg", "briarmbg.py")
    model = bria_mod.BriaRMBG()
    state = load_file(str(snap / "model.safetensors"))
    model.load_state_dict(state, strict=True)
    model.to(device).eval()
    return ("rmbg", model)


def load_birefnet_model(device: str):
    from transformers import AutoModelForImageSegmentation

    snap = _find_snapshot("ZhengPeng7/BiRefNet_HR") or _find_snapshot("ZhengPeng7/BiRefNet")
    repo_or_path = str(snap) if snap else "ZhengPeng7/BiRefNet"
    model = AutoModelForImageSegmentation.from_pretrained(repo_or_path, trust_remote_code=True)
    model.to(device).eval()
    return ("birefnet", model)


def load_matting_backend(backend: str, device: str):
    chosen = select_matting_backend(backend)
    if chosen == "rmbg":
        return load_rmbg_model(device)
    return load_birefnet_model(device)


def matte_image(backend_tuple, img_rgb: Image.Image, device: str, alpha_floor: int = 8) -> Image.Image:
    import torch
    import torch.nn.functional as F

    kind, model = backend_tuple
    orig_w, orig_h = img_rgb.size

    with torch.no_grad():
        if kind == "birefnet":
            arr = np.asarray(img_rgb.resize((1024, 1024), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
            mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
            std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
            arr = (arr - mean) / std
            model_dtype = next(model.parameters()).dtype
            tensor = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device=device, dtype=model_dtype)
            preds = model(tensor)[-1].float().sigmoid()
            mask = F.interpolate(preds, size=(orig_h, orig_w), mode="bilinear", align_corners=False)
            alpha = (mask.squeeze().detach().cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)
        else:
            arr = np.asarray(img_rgb.resize((1024, 1024), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
            arr = arr - 0.5
            tensor = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device)
            preds = model(tensor)[0][0]
            mask = F.interpolate(preds, size=(orig_h, orig_w), mode="bilinear", align_corners=False)
            ma, mi = mask.max(), mask.min()
            mask = (mask - mi) / (ma - mi + 1e-8)
            alpha = (mask.squeeze().detach().cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)

    if alpha_floor > 0:
        alpha[alpha < alpha_floor] = 0

    rgba = img_rgb.convert("RGBA")
    rgba.putalpha(Image.fromarray(alpha, mode="L"))
    return rgba


def trim_rgba(img: Image.Image, pad: int = 4, alpha_thresh: int = 16) -> tuple[Image.Image, list[int]]:
    arr = np.asarray(img)
    ys, xs = np.where(arr[:, :, 3] >= alpha_thresh)
    if len(xs) == 0:
        return img, [0, 0, img.width, img.height]
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(img.width, int(xs.max()) + 1 + pad)
    y1 = min(img.height, int(ys.max()) + 1 + pad)
    return img.crop((x0, y0, x1, y1)), [x0, y0, x1, y1]


def align_replacement_heads(
    cells: dict[str, Image.Image],
    upper_frac: float = 0.60,
    pad: int = 6,
    max_shift_px: float = 20.0,
) -> tuple[dict[str, Image.Image], dict[str, dict], list[str]]:
    """Sub-pixel ECC lock all replacement heads onto the closed/first reference head on a shared canvas.

    Returns `(aligned_images, shifts_by_name, alignment_errors)`. Failed or rejected ECC transforms
    are recorded explicitly (`aligned: false`) rather than silently disguised as `dx=0, dy=0`.
    """
    names = list(cells.keys())
    ref_key = "closed" if "closed" in cells else names[0]
    max_w = max(im.width for im in cells.values()) + 8
    max_h = max(im.height for im in cells.values()) + 8

    padded: dict[str, np.ndarray] = {}
    errors: list[str] = []
    for k, im in cells.items():
        c = Image.new("RGBA", (max_w, max_h), (0, 0, 0, 0))
        c.paste(im, ((max_w - im.width) // 2, (max_h - im.height) // 2))
        arr = np.asarray(c)
        if not (arr[:, :, 3] >= 16).any():
            errors.append(f"{k}: empty alpha matte")
        padded[k] = arr

    ref = padded[ref_key]
    ref_gray = cv2.cvtColor(ref[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    mask = ((ref[:, :, 3] > 200).astype(np.uint8)) * 255
    mask[int(max_h * upper_frac) :, :] = 0
    if not mask.any():
        errors.append(f"{ref_key}: reference upper-head mask is empty")

    aligned: dict[str, np.ndarray] = {ref_key: ref}
    shifts: dict[str, dict] = {ref_key: {"aligned": True, "dx": 0.0, "dy": 0.0}}

    for k in names:
        if k == ref_key:
            continue
        cur = padded[k]
        cur_gray = cv2.cvtColor(cur[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
        warp = np.eye(2, 3, dtype=np.float32)
        try:
            _, warp = cv2.findTransformECC(
                ref_gray,
                cur_gray,
                warp,
                cv2.MOTION_TRANSLATION,
                (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 120, 1e-5),
                mask,
                5,
            )
            dx, dy = float(warp[0, 2]), float(warp[1, 2])
            if abs(dx) > max_shift_px or abs(dy) > max_shift_px:
                aligned[k] = cur
                shifts[k] = {
                    "aligned": False,
                    "dx": None,
                    "dy": None,
                    "rejected_shift": {"dx": round(dx, 2), "dy": round(dy, 2)},
                    "error": f"shift exceeds {max_shift_px}px bound",
                }
                errors.append(f"{k}: ECC shift ({dx:.2f}, {dy:.2f}) exceeds +/-{max_shift_px}px")
            else:
                aligned[k] = cv2.warpAffine(
                    cur,
                    warp,
                    (max_w, max_h),
                    flags=cv2.INTER_LINEAR + cv2.WARP_INVERSE_MAP,
                    borderMode=cv2.BORDER_CONSTANT,
                    borderValue=(0, 0, 0, 0),
                )
                shifts[k] = {"aligned": True, "dx": round(dx, 2), "dy": round(dy, 2)}
        except cv2.error as exc:
            aligned[k] = cur
            shifts[k] = {"aligned": False, "dx": None, "dy": None, "error": f"ECC failed: {exc}"}
            errors.append(f"{k}: ECC failed to converge")

    union = np.zeros((max_h, max_w), dtype=bool)
    for arr in aligned.values():
        union |= arr[:, :, 3] >= 16
    ys, xs = np.where(union)
    if len(xs) == 0:
        errors.append("all replacement head mattes are empty")
        return cells, shifts, errors
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(max_w, int(xs.max()) + 1 + pad)
    y1 = min(max_h, int(ys.max()) + 1 + pad)

    out_imgs = {k: Image.fromarray(arr[y0:y1, x0:x1], "RGBA") for k, arr in aligned.items()}
    return out_imgs, shifts, errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Remove backgrounds via local BiRefNet/RMBG and optionally slice grids.")
    ap.add_argument("--input", required=True, help="Input image path.")
    ap.add_argument("--output", help="Output PNG path (single-image mode).")
    ap.add_argument("--out-dir", help="Output directory (grid mode).")
    ap.add_argument("--grid", help="Grid dimensions RxC, e.g. 2x2 or 3x3.")
    ap.add_argument("--names", help="Comma-separated output names for grid cells (row-major).")
    ap.add_argument("--inset", type=float, default=0.015, help="Fractional cell inset before matting (default 0.015).")
    ap.add_argument("--trim", action="store_true", help="Tight-trim transparent borders around each output.")
    ap.add_argument("--pad", type=int, default=6, help="Transparent padding kept when --trim or --align-heads is set.")
    ap.add_argument(
        "--align-heads",
        action="store_true",
        help="Sub-pixel ECC lock all grid cells onto a shared canvas (ideal for 3x3 replacement head sheets).",
    )
    ap.add_argument(
        "--allow-unaligned",
        action="store_true",
        help="Do not fail non-zero if ECC head alignment fails or exceeds bounds (status is still recorded).",
    )
    ap.add_argument("--backend", default="auto", choices=["auto", "birefnet", "rmbg"])
    ap.add_argument("--device", default="auto", choices=["auto", "mps", "cuda", "cpu"])
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    ensure_venv_python()
    _require_deps()
    os.environ.setdefault("HF_HOME", str(resolve_hf_cache()))

    import torch

    device = args.device
    if device == "auto":
        if torch.backends.mps.is_available():
            device = "mps"
        elif torch.cuda.is_available():
            device = "cuda"
        else:
            device = "cpu"

    backend_tuple = load_matting_backend(args.backend, device)
    backend_name = backend_tuple[0]
    src = Image.open(args.input).convert("RGB")
    log_stream = sys.stderr if args.json else sys.stdout

    if not args.grid:
        if not args.output:
            raise SystemExit("Provide --output for single-image mode or --grid + --out-dir for grid mode.")
        out_path = pathlib.Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        rgba = matte_image(backend_tuple, src, device)
        arr = np.asarray(rgba)
        if not (arr[:, :, 3] >= 16).any():
            raise SystemExit(f"Matte output for {args.input} is completely transparent (empty alpha).")
        bbox = [0, 0, rgba.width, rgba.height]
        if args.trim:
            rgba, bbox = trim_rgba(rgba, pad=args.pad)
        rgba.save(out_path)
        if args.json:
            print(
                json.dumps(
                    {
                        "output": str(out_path),
                        "width": rgba.width,
                        "height": rgba.height,
                        "trim_bbox": bbox,
                        "backend": backend_name,
                        "device": device,
                    },
                    indent=2,
                )
            )
        else:
            print(f"Wrote {out_path} ({rgba.width}x{rgba.height}) via {backend_name} on {device}")
        return 0

    if not args.out_dir:
        raise SystemExit("--out-dir is required with --grid.")
    rows, cols = [int(v) for v in args.grid.lower().split("x")]
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    names = (
        [n.strip() for n in args.names.split(",")]
        if args.names
        else [f"cell_r{r}_c{c}" for r in range(rows) for c in range(cols)]
    )
    if len(names) != rows * cols:
        raise SystemExit(f"Expected {rows * cols} names for {args.grid}, got {len(names)}.")

    w, h = src.size
    cw, ch = w / cols, h / rows
    raw_cells: dict[str, Image.Image] = {}
    cell_sizes: dict[str, list[int]] = {}
    idx = 0
    for r in range(rows):
        for c in range(cols):
            name = names[idx]
            idx += 1
            x0 = int(round((c + args.inset) * cw))
            y0 = int(round((r + args.inset) * ch))
            x1 = int(round((c + 1 - args.inset) * cw))
            y1 = int(round((r + 1 - args.inset) * ch))
            cell = src.crop((x0, y0, x1, y1))
            raw_cells[name] = matte_image(backend_tuple, cell, device)
            cell_sizes[name] = [cell.width, cell.height]

    ecc_shifts: dict[str, dict] = {}
    align_errors: list[str] = []
    if args.align_heads:
        raw_cells, ecc_shifts, align_errors = align_replacement_heads(raw_cells, pad=args.pad)

    meta: dict[str, dict] = {}
    empty_cells: list[str] = []
    for i, name in enumerate(names, 1):
        rgba = raw_cells[name]
        if not (np.asarray(rgba)[:, :, 3] >= 16).any():
            empty_cells.append(name)
        bbox = [0, 0, rgba.width, rgba.height]
        if args.trim and not args.align_heads:
            rgba, bbox = trim_rgba(rgba, pad=args.pad)
        out_file = out_dir / f"{name}.png"
        rgba.save(out_file)
        entry: dict = {
            "file": out_file.name,
            "width": rgba.width,
            "height": rgba.height,
            "trim_bbox": bbox,
            "cell_size": cell_sizes[name],
            "backend": backend_name,
        }
        if name in ecc_shifts:
            entry["ecc_shift"] = ecc_shifts[name]
        meta[name] = entry
        print(f"  [{i}/{len(names)}] {out_file.name}: {rgba.width}x{rgba.height}", file=log_stream)

    meta_path = out_dir / "sprites_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    ok = (not empty_cells) and (not align_errors or args.allow_unaligned)
    payload = {
        "ok": ok,
        "meta_path": str(meta_path),
        "backend": backend_name,
        "device": device,
        "cells": meta,
        "empty_cells": empty_cells,
        "alignment_errors": align_errors,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Wrote {meta_path} via {backend_name} on {device}")
        for err in align_errors:
            print(f"error: {err}", file=sys.stderr)
        for ec in empty_cells:
            print(f"error: empty alpha matte for cell '{ec}'", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
