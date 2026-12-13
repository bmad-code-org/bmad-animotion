#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26", "pillow>=10.0"]
# ///
"""
Deterministic alpha-channel geometry measurer for `bmad-animotion` Foundry sprites.

Modes:
  - `--mode soles`: measures ground-contact sole coordinates from the bottom of an RGBA character
    sprite's alpha silhouette, returning `feet: [cx, y_floor]` and `boots: [[cx, sole_y, rx], ...]`.
  - `--mode aperture`: finds the largest enclosed transparent interior opening inside an opaque
    frame/bezel (optical lens, scope, visor, window), returning `center`, `radius`, and `bbox`.

Examples:
  uv run "{skill-root}/scripts/measure_alpha.py" --input assets/puppets/hero/body_stand.png --mode soles
  uv run "{skill-root}/scripts/measure_alpha.py" --input assets/props/loupe.png --mode aperture
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import pathlib
import sys

sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402


def measure_soles(alpha: np.ndarray, *, alpha_thresh: int = 16, band_frac: float = 0.08) -> dict:
    h, w = alpha.shape
    opaque = alpha >= alpha_thresh
    ys, xs = np.where(opaque)
    if len(xs) == 0:
        raise ValueError("Sprite alpha channel is completely empty.")

    y_min = int(ys.min())
    y_max = int(ys.max())
    sprite_h = max(1, y_max - y_min + 1)
    band_h = max(4, int(round(sprite_h * band_frac)))
    y_band_top = max(y_min, y_max - band_h + 1)

    band = opaque[y_band_top : y_max + 1, :]
    col_has = band.any(axis=0)

    # Extract horizontal contact runs in the bottom sole band.
    runs: list[tuple[int, int]] = []
    in_run = False
    start = 0
    for x in range(w):
        if col_has[x] and not in_run:
            start = x
            in_run = True
        elif not col_has[x] and in_run:
            runs.append((start, x - 1))
            in_run = False
    if in_run:
        runs.append((start, w - 1))

    # Merge tiny 1-2px anti-aliasing gaps, drop 1px noise speckles.
    merged: list[tuple[int, int]] = []
    for x0, x1 in runs:
        if merged and x0 - merged[-1][1] <= 3:
            merged[-1] = (merged[-1][0], x1)
        else:
            merged.append((x0, x1))
    merged = [(x0, x1) for x0, x1 in merged if (x1 - x0 + 1) >= 3]
    if not merged:
        merged = [(int(xs.min()), int(xs.max()))]

    boots: list[list[float]] = []
    for x0, x1 in merged:
        sub_ys, _ = np.where(opaque[:, x0 : x1 + 1])
        sole_y = int(sub_ys.max())
        cx = round((x0 + x1) * 0.5, 1)
        rx = round(max(6.0, (x1 - x0 + 1) * 0.5), 1)
        boots.append([cx, float(sole_y), rx])

    feet_cx = round(sum(b[0] for b in boots) / len(boots), 1)
    feet_y = max(b[1] for b in boots)
    return {
        "mode": "soles",
        "size": [w, h],
        "feet": [feet_cx, feet_y],
        "boots": boots,
    }


def measure_aperture(alpha: np.ndarray, *, alpha_thresh: int = 16) -> dict:
    h, w = alpha.shape
    transparent = alpha < alpha_thresh
    if not (~transparent).any():
        raise ValueError("Sprite alpha channel is completely empty.")

    # BFS flood-fill exterior transparency from all 4 image edges.
    exterior = np.zeros((h, w), dtype=bool)
    q: collections.deque[tuple[int, int]] = collections.deque()

    for x in range(w):
        if transparent[0, x] and not exterior[0, x]:
            exterior[0, x] = True
            q.append((0, x))
        if transparent[h - 1, x] and not exterior[h - 1, x]:
            exterior[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if transparent[y, 0] and not exterior[y, 0]:
            exterior[y, 0] = True
            q.append((y, 0))
        if transparent[y, w - 1] and not exterior[y, w - 1]:
            exterior[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and transparent[ny, nx] and not exterior[ny, nx]:
                exterior[ny, nx] = True
                q.append((ny, nx))

    interior = transparent & (~exterior)
    if not interior.any():
        raise ValueError("No enclosed transparent interior aperture found in sprite alpha channel.")

    # Find largest 4-connected interior transparent hole.
    visited = np.zeros((h, w), dtype=bool)
    best_pixels: list[tuple[int, int]] = []
    ys, xs = np.where(interior)
    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if visited[sy, sx]:
            continue
        comp: list[tuple[int, int]] = []
        cq: collections.deque[tuple[int, int]] = collections.deque([(sy, sx)])
        visited[sy, sx] = True
        while cq:
            cy, cx = cq.popleft()
            comp.append((cy, cx))
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < h and 0 <= nx < w and interior[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    cq.append((ny, nx))
        if len(comp) > len(best_pixels):
            best_pixels = comp

    arr = np.asarray(best_pixels, dtype=np.int32)
    y0, y1 = int(arr[:, 0].min()), int(arr[:, 0].max())
    x0, x1 = int(arr[:, 1].min()), int(arr[:, 1].max())
    bw = x1 - x0 + 1
    bh = y1 - y0 + 1
    cx = round((x0 + x1) * 0.5, 2)
    cy = round((y0 + y1) * 0.5, 2)
    area = len(best_pixels)
    eq_radius = round(math.sqrt(area / math.pi), 2)
    inscribed_radius = round(min(bw, bh) * 0.5, 2)
    return {
        "mode": "aperture",
        "size": [w, h],
        "center": [cx, cy],
        "radius": inscribed_radius,
        "equivalent_radius": eq_radius,
        "bbox": [x0, y0, bw, bh],
        "area_px": area,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Measure ground-contact soles or enclosed transparent apertures from RGBA sprite alpha.")
    ap.add_argument("--input", required=True, help="Input RGBA PNG path.")
    ap.add_argument("--mode", required=True, choices=["soles", "aperture"])
    ap.add_argument("--alpha-thresh", type=int, default=16, help="Minimum alpha value treated as opaque (default 16).")
    ap.add_argument("--band-frac", type=float, default=0.08, help="Bottom sprite height fraction scanned for soles (default 0.08).")
    args = ap.parse_args(argv)

    src = pathlib.Path(args.input)
    if not src.is_file():
        raise SystemExit(f"Input image not found: {src}")
    rgba = Image.open(src).convert("RGBA")
    alpha = np.asarray(rgba)[:, :, 3]

    try:
        result = (
            measure_soles(alpha, alpha_thresh=args.alpha_thresh, band_frac=args.band_frac)
            if args.mode == "soles"
            else measure_aperture(alpha, alpha_thresh=args.alpha_thresh)
        )
    except ValueError as exc:
        raise SystemExit(f"error: {exc}") from exc

    result["input"] = str(src)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
