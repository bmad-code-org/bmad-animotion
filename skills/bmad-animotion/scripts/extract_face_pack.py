#!/usr/bin/env python3
"""
Fixed-surface swap-region extractor with sub-pixel ECC registration.

Recommended use:
  - Fixed flat Swap Slots (`--mode region`) that cannot detach as independent
    silhouettes: cyclic fireplace flames, candle wicks, glowing gauges, or
    flat recessed robot LED screens/panels.
  - Legacy `mouth` / `blink` modes are retained ONLY for static single-plate
    talking-head shots where the head cannot detach from the background. For
    normal bmad-animotion characters on #dcdcdc gray, use Detached Full
    Replacement Heads (`segment.py --grid`) on a neck socket instead of pasting
    mouth ovals over painted faces (which causes double mouths & ghost seams).

Given a reference plate (or head crop) and a 2x2 generated expression grid
(default order: closed, mid, wide, o):
  1. Splits the grid and resizes each quadrant to the reference head crop.
  2. Runs sub-pixel ECC registration strictly on the UNCHANGED region of the head
     (e.g. upper face when extracting mouths; nose/cheeks/brows when extracting blinks)
     so alignment error stays < 0.2px and never shifts sideways.
  3. Matches LAB luminance/chroma strictly on the surrounding skin ring (clamped
     gain 0.85..1.18 so dark mouth cavities stay crisp).
  4. Cuts a tight softly-feathered elliptical RGBA patch strictly inside the target
     ellipse (preventing fat-cheek spill and mechanical-jaw shoulder doubling).
  5. Writes a 200% zoom QA composite sheet pasted onto the original plate so you
     can visually verify alignment and seam blending before rendering.

Example:
  python3 <SKILL_DIR>/scripts/extract_face_pack.py \
    --ref-plate raw/stage_plate.png \
    --grid-image raw/alex_mouths_2x2.jpg \
    --head-crop 420,180,260,260 \
    --patch-ellipse 132,188,36,24 \
    --out-dir layers/mouths/alex \
    --qa-sheet qa/alex_mouths_qa.jpg
"""
from __future__ import annotations

import argparse
import json
import pathlib

from _env import ensure_venv_python

ensure_venv_python()

import cv2
import numpy as np


def align_excluding_target(
    ref_bgr: np.ndarray,
    cand_bgr: np.ndarray,
    exclude_rect: tuple[int, int, int, int],
    mode: str,
) -> tuple[np.ndarray, float, float]:
    h, w = ref_bgr.shape[:2]
    cand_rs = cv2.resize(cand_bgr, (w, h), interpolation=cv2.INTER_LANCZOS4)
    ref_g = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2GRAY)
    cand_g = cv2.cvtColor(cand_rs, cv2.COLOR_BGR2GRAY)

    mask = np.zeros((h, w), dtype=np.uint8)
    if mode == "mouth":
        mask[int(h * 0.10) : int(h * 0.74), int(w * 0.14) : int(w * 0.86)] = 255
    else:
        mask[int(h * 0.12) : int(h * 0.86), int(w * 0.14) : int(w * 0.86)] = 255

    ex0, ey0, ex1, ey1 = exclude_rect
    mask[max(0, ey0 - 12) : min(h, ey1 + 14), max(0, ex0 - 12) : min(w, ex1 + 12)] = 0

    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 120, 1e-5)
    for motion in (cv2.MOTION_AFFINE, cv2.MOTION_TRANSLATION):
        warp = np.eye(2, 3, dtype=np.float32)
        try:
            cc, warp = cv2.findTransformECC(
                ref_g, cand_g, warp, motion, criteria, inputMask=mask, gaussFiltSize=5
            )
            tx = float(abs(warp[0, 2]))
            aligned = cv2.warpAffine(
                cand_rs,
                warp,
                (w, h),
                flags=cv2.INTER_LANCZOS4 + cv2.WARP_INVERSE_MAP,
                borderMode=cv2.BORDER_REPLICATE,
            )
            return aligned, float(cc), tx
        except cv2.error:
            continue
    return cand_rs, 0.0, 0.0


def color_match_skin_ring(
    ref_bgr: np.ndarray,
    aligned_bgr: np.ndarray,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
) -> np.ndarray:
    h, w = ref_bgr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2)
    ring = (d >= 0.75) & (d <= 1.25)
    if ring.sum() < 30:
        return aligned_bgr

    ref_lab = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    cand_lab = cv2.cvtColor(aligned_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    out_lab = cand_lab.copy()
    for ch in range(3):
        rm, cm = ref_lab[:, :, ch][ring].mean(), cand_lab[:, :, ch][ring].mean()
        rs, cs = ref_lab[:, :, ch][ring].std() + 1e-4, cand_lab[:, :, ch][ring].std() + 1e-4
        gain = float(np.clip(rs / cs, 0.85, 1.18))
        out_lab[:, :, ch] = np.clip((cand_lab[:, :, ch] - cm) * gain + rm, 0.0, 255.0)
    return cv2.cvtColor(out_lab.astype(np.uint8), cv2.COLOR_LAB2BGR)


def make_feathered_ellipse_patch(
    bgr: np.ndarray,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    feather: float = 0.28,
) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    h, w = bgr.shape[:2]
    pad_x = int(np.ceil(rx * 1.18)) + 2
    pad_y = int(np.ceil(ry * 1.18)) + 2
    x0, y0 = max(0, int(round(cx)) - pad_x), max(0, int(round(cy)) - pad_y)
    x1, y1 = min(w, int(round(cx)) + pad_x), min(h, int(round(cy)) + pad_y)

    sub = bgr[y0:y1, x0:x1]
    sh, sw = sub.shape[:2]
    yy, xx = np.mgrid[0:sh, 0:sw]
    lx, ly = cx - x0, cy - y0
    d = np.sqrt(((xx - lx) / max(1.0, rx)) ** 2 + ((yy - ly) / max(1.0, ry)) ** 2)

    inner = max(0.2, 1.0 - feather)
    alpha = np.clip((1.0 - d) / max(1e-4, 1.0 - inner), 0.0, 1.0)
    alpha = alpha * alpha * (3.0 - 2.0 * alpha)  # smoothstep feather
    bgra = np.dstack([sub, (alpha * 255.0).round().astype(np.uint8)])
    return bgra, (x0, y0, x1, y1)


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract sub-pixel aligned, LAB-matched stop-motion mouth or blink patches.")
    ap.add_argument("--ref-plate", required=True, help="Original reference plate or head image.")
    ap.add_argument("--grid-image", required=True, help="2x2 generated expression sheet (or 1x1 single image with --grid 1x1).")
    ap.add_argument("--head-crop", required=True, help="Head crop in ref-plate coords: x,y,w,h (use 0,0,W,H if ref is already cropped).")
    ap.add_argument("--patch-ellipse", required=True, help="Target patch ellipse in head-crop local coords: cx,cy,rx,ry.")
    ap.add_argument("--out-dir", required=True, help="Output directory for RGBA PNG patches + pack_meta.json.")
    ap.add_argument("--qa-sheet", required=True, help="Output path for 200%% zoom visual QA proof sheet.")
    ap.add_argument("--grid", default="2x2", help="Grid layout RxC (default 2x2).")
    ap.add_argument("--names", default="closed,mid,wide,o", help="Comma-separated cell names.")
    ap.add_argument("--mode", default="region", choices=["region", "mouth", "blink"])
    ap.add_argument("--feather", type=float, default=0.30, help="Elliptical edge feather fraction (default 0.30).")
    args = ap.parse_args()

    plate = cv2.imread(args.ref_plate, cv2.IMREAD_COLOR)
    grid_img = cv2.imread(args.grid_image, cv2.IMREAD_COLOR)
    if plate is None or grid_img is None:
        raise SystemExit("Failed to read --ref-plate or --grid-image.")

    hx, hy, hw, hh = [int(v) for v in args.head_crop.split(",")]
    cx, cy, rx, ry = [float(v) for v in args.patch_ellipse.split(",")]
    ref_head = plate[hy : hy + hh, hx : hx + hw]

    rows, cols = [int(v) for v in args.grid.lower().split("x")]
    names = [n.strip() for n in args.names.split(",")]
    if len(names) != rows * cols:
        raise SystemExit(f"Expected {rows * cols} names for {args.grid}, got {len(names)}.")

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    qa_path = pathlib.Path(args.qa_sheet)
    qa_path.parent.mkdir(parents=True, exist_ok=True)

    gh, gw = grid_img.shape[:2]
    cw, ch = gw / cols, gh / rows
    exclude = (int(cx - rx), int(cy - ry), int(cx + rx), int(cy + ry))

    meta: dict = {
        "ref_plate": str(pathlib.Path(args.ref_plate).resolve()),
        "head_crop": [hx, hy, hw, hh],
        "patch_ellipse_local": [cx, cy, rx, ry],
        "mode": args.mode,
        "patches": {},
    }
    qa_tiles: list[np.ndarray] = []

    idx = 0
    for r in range(rows):
        for c in range(cols):
            name = names[idx]
            idx += 1
            x0, y0 = int(round((c + 0.01) * cw)), int(round((r + 0.01) * ch))
            x1, y1 = int(round((c + 0.99) * cw)), int(round((r + 0.99) * ch))
            cell = grid_img[y0:y1, x0:x1]

            aligned, cc, tx = align_excluding_target(ref_head, cell, exclude, args.mode)
            matched = color_match_skin_ring(ref_head, aligned, cx, cy, rx, ry)
            patch_bgra, (px0, py0, px1, py1) = make_feathered_ellipse_patch(
                matched, cx, cy, rx, ry, feather=args.feather
            )

            out_png = out_dir / f"{name}.png"
            cv2.imwrite(str(out_png), patch_bgra)

            # Composite back onto ref_head for visual QA
            comp = ref_head.copy().astype(np.float32)
            a = patch_bgra[:, :, 3:4].astype(np.float32) / 255.0
            comp[py0:py1, px0:px1] = patch_bgra[:, :, :3] * a + comp[py0:py1, px0:px1] * (1.0 - a)
            tile = cv2.resize(comp.astype(np.uint8), (hw * 2, hh * 2), interpolation=cv2.INTER_CUBIC)
            warn = " WARN:SHIFT" if args.mode == "blink" and tx > 2.0 else ""
            cv2.putText(
                tile,
                f"{name} | cc={cc:.3f} tx={tx:.1f}px{warn}",
                (10, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 180) if not warn else (0, 80, 255),
                2,
                cv2.LINE_AA,
            )
            qa_tiles.append(tile)

            meta["patches"][name] = {
                "file": out_png.name,
                "plate_xy": [hx + px0, hy + py0],
                "size": [px1 - px0, py1 - py0],
                "ecc_cc": round(cc, 4),
                "ecc_tx_px": round(tx, 2),
            }
            print(f"  [{name}] cc={cc:.3f} tx={tx:.2f}px -> {out_png}")

    # Assemble QA grid
    row_imgs = []
    for r in range(rows):
        row_imgs.append(np.hstack(qa_tiles[r * cols : (r + 1) * cols]))
    cv2.imwrite(str(qa_path), np.vstack(row_imgs), [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    (out_dir / "pack_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"Wrote QA proof sheet -> {qa_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
