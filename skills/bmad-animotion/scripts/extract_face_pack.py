#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26", "opencv-python-headless>=4.9"]
# ///
"""
Fixed-surface swap-region extractor with sub-pixel ECC registration.

Recommended use:
  - Fixed flat region swaps (`--mode region`) that cannot detach as independent silhouettes
    (cyclic fireplace flames, candle wicks, glowing gauges, or flat recessed robot LED panels).
  - For speaking characters on `#dcdcdc` gray, use Detached Full Replacement Heads (`segment.py --grid --align-heads`).

Example:
  uv run "{skill-root}/scripts/extract_face_pack.py" \
    --ref-plate raw/stage_plate.png \
    --grid-image raw/hearth_flames_2x2.jpg \
    --head-crop 420,180,260,260 \
    --patch-ellipse 132,188,36,24 \
    --out-dir assets/props/hearth_flames \
    --qa-sheet qa/hearth_flames_qa.jpg --json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.dont_write_bytecode = True

import cv2  # noqa: E402
import numpy as np  # noqa: E402


def align_excluding_target(
    ref_bgr: np.ndarray,
    cand_bgr: np.ndarray,
    exclude_rect: tuple[int, int, int, int],
    mode: str,
) -> tuple[np.ndarray, float, float, bool]:
    """Align `cand_bgr` onto `ref_bgr` using ECC outside `exclude_rect`.

    Returns `(aligned_bgr, correlation, abs_tx_px, converged)`.
    """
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
            return aligned, float(cc), tx, True
        except cv2.error:
            continue
    return cand_rs, 0.0, 0.0, False


def color_match_skin_ring(
    ref_bgr: np.ndarray,
    aligned_bgr: np.ndarray,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
) -> tuple[np.ndarray, bool]:
    h, w = ref_bgr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2)
    ring = (d >= 0.75) & (d <= 1.25)
    if ring.sum() < 30:
        return aligned_bgr, False

    ref_lab = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    cand_lab = cv2.cvtColor(aligned_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    out_lab = cand_lab.copy()
    for ch in range(3):
        rm, cm = ref_lab[:, :, ch][ring].mean(), cand_lab[:, :, ch][ring].mean()
        rs, cs = ref_lab[:, :, ch][ring].std() + 1e-4, cand_lab[:, :, ch][ring].std() + 1e-4
        gain = float(np.clip(rs / cs, 0.85, 1.18))
        out_lab[:, :, ch] = np.clip((cand_lab[:, :, ch] - cm) * gain + rm, 0.0, 255.0)
    return cv2.cvtColor(out_lab.astype(np.uint8), cv2.COLOR_LAB2BGR), True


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
    alpha = alpha * alpha * (3.0 - 2.0 * alpha)
    bgra = np.dstack([sub, (alpha * 255.0).round().astype(np.uint8)])
    return bgra, (x0, y0, x1, y1)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Extract sub-pixel aligned, LAB-matched fixed-surface swap patches.")
    ap.add_argument("--ref-plate", required=True, help="Original reference plate or crop image.")
    ap.add_argument("--grid-image", required=True, help="2x2 generated state sheet (or 1x1 single image with --grid 1x1).")
    ap.add_argument("--head-crop", required=True, help="Target region crop in ref-plate coords: x,y,w,h (use 0,0,W,H if already cropped).")
    ap.add_argument("--patch-ellipse", required=True, help="Target patch ellipse in crop-local coords: cx,cy,rx,ry.")
    ap.add_argument("--out-dir", required=True, help="Output directory for RGBA PNG patches + pack_meta.json.")
    ap.add_argument("--qa-sheet", required=True, help="Output path for 200%% zoom visual QA proof sheet.")
    ap.add_argument("--grid", default="2x2", help="Grid layout RxC (default 2x2).")
    ap.add_argument("--names", default="closed,mid,wide,o", help="Comma-separated cell names.")
    ap.add_argument("--mode", default="region", choices=["region", "mouth", "blink"])
    ap.add_argument("--feather", type=float, default=0.30, help="Elliptical edge feather fraction (default 0.30).")
    ap.add_argument("--allow-unaligned", action="store_true", help="Exit 0 even if ECC fails or blink shift > 2px.")
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    plate = cv2.imread(args.ref_plate, cv2.IMREAD_COLOR)
    grid_img = cv2.imread(args.grid_image, cv2.IMREAD_COLOR)
    if plate is None or grid_img is None:
        raise SystemExit("Failed to read --ref-plate or --grid-image.")

    hx, hy, hw, hh = [int(v) for v in args.head_crop.split(",")]
    cx, cy, rx, ry = [float(v) for v in args.patch_ellipse.split(",")]
    ref_head = plate[hy : hy + hh, hx : hx + hw]
    if ref_head.size == 0:
        raise SystemExit(f"Empty --head-crop {args.head_crop} on plate size {plate.shape[1]}x{plate.shape[0]}.")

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
        "qa_sheet": str(qa_path),
        "patches": {},
        "errors": [],
    }
    qa_tiles: list[np.ndarray] = []
    log_stream = sys.stderr if args.json else sys.stdout

    idx = 0
    for r in range(rows):
        for c in range(cols):
            name = names[idx]
            idx += 1
            x0, y0 = int(round((c + 0.01) * cw)), int(round((r + 0.01) * ch))
            x1, y1 = int(round((c + 0.99) * cw)), int(round((r + 0.99) * ch))
            cell = grid_img[y0:y1, x0:x1]

            aligned, cc, tx, converged = align_excluding_target(ref_head, cell, exclude, args.mode)
            matched, ring_ok = color_match_skin_ring(ref_head, aligned, cx, cy, rx, ry)
            patch_bgra, (px0, py0, px1, py1) = make_feathered_ellipse_patch(
                matched, cx, cy, rx, ry, feather=args.feather
            )

            out_png = out_dir / f"{name}.png"
            cv2.imwrite(str(out_png), patch_bgra)

            shift_warn = bool(args.mode == "blink" and tx > 2.0)
            if not converged:
                meta["errors"].append(f"{name}: ECC alignment failed to converge")
            if shift_warn:
                meta["errors"].append(f"{name}: blink horizontal shift {tx:.2f}px exceeds 2.0px")

            comp = ref_head.copy().astype(np.float32)
            a = patch_bgra[:, :, 3:4].astype(np.float32) / 255.0
            comp[py0:py1, px0:px1] = patch_bgra[:, :, :3] * a + comp[py0:py1, px0:px1] * (1.0 - a)
            tile = cv2.resize(comp.astype(np.uint8), (hw * 2, hh * 2), interpolation=cv2.INTER_CUBIC)
            warn_tag = " FAIL:ECC" if not converged else (" WARN:SHIFT" if shift_warn else "")
            cv2.putText(
                tile,
                f"{name} | cc={cc:.3f} tx={tx:.1f}px{warn_tag}",
                (10, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 180) if not warn_tag else (0, 80, 255),
                2,
                cv2.LINE_AA,
            )
            qa_tiles.append(tile)

            meta["patches"][name] = {
                "file": out_png.name,
                "plate_xy": [hx + px0, hy + py0],
                "size": [px1 - px0, py1 - py0],
                "aligned": converged,
                "ring_matched": ring_ok,
                "shift_warning": shift_warn,
                "ecc_cc": round(cc, 4),
                "ecc_tx_px": round(tx, 2),
            }
            print(f"  [{name}] aligned={converged} cc={cc:.3f} tx={tx:.2f}px -> {out_png}", file=log_stream)

    row_imgs = [np.hstack(qa_tiles[r * cols : (r + 1) * cols]) for r in range(rows)]
    cv2.imwrite(str(qa_path), np.vstack(row_imgs), [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    meta["ok"] = len(meta["errors"]) == 0 or args.allow_unaligned
    (out_dir / "pack_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(meta, indent=2))
    else:
        print(f"Wrote QA proof sheet -> {qa_path}")
        for err in meta["errors"]:
            print(f"error: {err}", file=sys.stderr)
    return 0 if meta["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
