#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26", "pillow>=10.0"]
# ///
"""
Foundry set calibration & verification plate generator for bmad-animotion.

Renders a full-resolution (1920x1080) verification plate for any set in sets.json
so you can read exact pixel coordinates and inspect floor planes, occluders,
no-cover zones, and 2.5D-projected anchor regions at 1:1 before writing scenes.

Example:
  uv run "{skill-root}/scripts/calibrate_set.py" \
    --sets-json assets/sets/sets.json \
    --set-key stage_main \
    --assets-root assets \
    --out qa/set_stage_main_verify.jpg --json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


def resolve_asset_path(raw: str, assets_root: pathlib.Path, sets_json_dir: pathlib.Path) -> pathlib.Path | None:
    p = pathlib.Path(raw)
    if p.is_absolute() and p.exists():
        return p
    for base in (assets_root, sets_json_dir, sets_json_dir.parent):
        cand = base / raw
        if cand.exists():
            return cand
        if raw.startswith("foundry/"):
            cand2 = base / raw[len("foundry/") :]
            if cand2.exists():
                return cand2
        if raw.startswith("assets/"):
            cand3 = base / raw[len("assets/") :]
            if cand3.exists():
                return cand3
    return None


def project_plate_point(
    plate_x: float,
    plate_y: float,
    depth_val: float,
    zoom: float,
    px: float,
    py: float = 0.0,
    cx: float = 0.5,
    cy: float = 0.5,
    pivot_depth: float = 0.54,
    width: int = 1920,
    height: int = 1080,
) -> tuple[float, float]:
    z = max(1.0, zoom)
    half_span = 0.5 / z
    cx = max(half_span, min(1.0 - half_span, cx))
    cy = max(half_span, min(1.0 - half_span, cy))
    cpx = max(-0.0095, min(0.0095, px * 0.72))
    cpy = max(-0.0065, min(0.0065, py * 0.72))
    base_u = (plate_x / width) - cpx * (pivot_depth - depth_val)
    base_v = (plate_y / height) - cpy * (pivot_depth - depth_val)
    su = (base_u - cx) * z + 0.5
    sv = (base_v - cy) * z + 0.5
    return su * width, sv * height


def sample_depth(depth_arr: np.ndarray | None, x: float, y: float) -> float:
    if depth_arr is None:
        return 0.54
    h, w = depth_arr.shape[:2]
    ix = max(0, min(w - 1, int(round(x))))
    iy = max(0, min(h - 1, int(round(y))))
    return float(depth_arr[iy, ix]) / 255.0


def normalize_floor_bounds(raw: object, planes: dict) -> tuple[int, int, int, int] | None:
    """Parse `floor_bounds` as `{x_min, x_max, y_min?, y_max?}`, `{x, y, w, h}`, `[x_min, x_max]`, or `[x0, y0, x1, y1]`."""
    if not raw:
        return None
    plane_ys = [int(round(float(ps["y"]))) for ps in planes.values() if isinstance(ps, dict) and "y" in ps]
    default_y0 = min(plane_ys) if plane_ys else 600
    default_y1 = max(plane_ys) if plane_ys else 1040
    if isinstance(raw, dict):
        if all(k in raw for k in ("x", "y", "w", "h")):
            x0, y0 = int(round(float(raw["x"]))), int(round(float(raw["y"])))
            x1, y1 = x0 + int(round(float(raw["w"]))), y0 + int(round(float(raw["h"])))
            return (x0, y0, x1, y1)
        if "x_min" in raw and "x_max" in raw:
            x0, x1 = int(round(float(raw["x_min"]))), int(round(float(raw["x_max"])))
            y0 = int(round(float(raw.get("y_min", default_y0))))
            y1 = int(round(float(raw.get("y_max", default_y1))))
            return (x0, y0, x1, y1)
    elif isinstance(raw, (list, tuple)):
        if len(raw) == 2:
            return (int(round(float(raw[0]))), default_y0, int(round(float(raw[1]))), default_y1)
        if len(raw) == 4:
            return (
                int(round(float(raw[0]))),
                int(round(float(raw[1]))),
                int(round(float(raw[2]))),
                int(round(float(raw[3]))),
            )
    raise SystemExit(
        "Invalid 'floor_bounds' format in sets.json; expected {x_min,x_max[,y_min,y_max]}, {x,y,w,h}, or [x_min,x_max]."
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render full-res set calibration & anchor verification plate.")
    ap.add_argument("--sets-json", required=True, help="Path to sets.json.")
    ap.add_argument("--set-key", required=True, help="Key inside sets.json to inspect.")
    ap.add_argument("--assets-root", default="assets", help="Base directory for resolving asset paths.")
    ap.add_argument("--out", required=True, help="Output 1920x1080 JPG path.")
    ap.add_argument("--grid-step", type=int, default=100, help="Coordinate grid spacing in pixels (default 100).")
    ap.add_argument("--check-zoom", type=float, default=1.04, help="Test zoom for 2.5D parallax anchor envelope.")
    ap.add_argument("--check-px", type=float, default=0.012, help="Test +/- px amplitude for parallax envelope.")
    ap.add_argument("--allow-single-plane", action="store_true", help="Permit fewer than 2 calibrated depth planes.")
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    sets_path = pathlib.Path(args.sets_json).resolve()
    assets_root = pathlib.Path(args.assets_root).resolve()
    sets_cfg = json.loads(sets_path.read_text(encoding="utf-8"))
    if args.set_key not in sets_cfg:
        raise SystemExit(f"Set key '{args.set_key}' not in {sets_path}. Available: {list(sets_cfg.keys())}")
    spec = sets_cfg[args.set_key]
    planes = spec.get("planes", {})
    if len(planes) < 2 and not args.allow_single_plane:
        raise SystemExit(
            f"Set '{args.set_key}' declares {len(planes)} depth plane(s); declare at least 2 calibrated planes in sets.json "
            "(or pass --allow-single-plane)."
        )
    floor_bounds = normalize_floor_bounds(spec.get("floor_bounds"), planes)

    bg_path = resolve_asset_path(spec["bg"], assets_root, sets_path.parent)
    if not bg_path:
        raise SystemExit(f"Could not locate bg '{spec['bg']}' under {assets_root}")
    canvas = Image.open(bg_path).convert("RGBA").resize((1920, 1080), Image.Resampling.LANCZOS)

    depth_arr = None
    if "depth" in spec and spec["depth"]:
        dp = resolve_asset_path(spec["depth"], assets_root, sets_path.parent)
        if not dp:
            raise SystemExit(f"Declared depth map '{spec['depth']}' not found under {assets_root}")
        depth_arr = np.asarray(
            Image.open(dp).convert("L").resize((1920, 1080), Image.Resampling.BILINEAR),
            dtype=np.float32,
        )

    overlay = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    dr = ImageDraw.Draw(overlay)

    occluder_count = 0
    for occ in spec.get("occluders", []):
        op = resolve_asset_path(occ["img"], assets_root, sets_path.parent)
        if not op:
            raise SystemExit(f"Declared occluder image '{occ['img']}' not found under {assets_root}")
        oim = Image.open(op).convert("RGBA")
        sc = float(occ.get("scale", 1.0))
        ow, oh = int(round(oim.width * sc)), int(round(oim.height * sc))
        oim_rs = oim.resize((ow, oh), Image.Resampling.LANCZOS)
        ox = int(round(float(occ["x"]) - ow * 0.5))
        oy = int(round(float(occ["y_floor"]) - oh))
        canvas.alpha_composite(oim_rs, (ox, oy))
        dr.rectangle((ox, oy, ox + ow, oy + oh), outline=(0, 230, 255, 220), width=3)
        dr.text((ox + 8, max(8, oy + 6)), f"OCCLUDER: {occ.get('id', op.stem)} ({occ.get('plane', '')})", fill=(0, 240, 255, 255))
        occluder_count += 1

    step = max(25, args.grid_step)
    for gx in range(0, 1920, step):
        major = gx % 200 == 0
        dr.line((gx, 0, gx, 1080), fill=(255, 255, 160, 90 if major else 45), width=1)
        dr.text((gx + 4, 8), str(gx), fill=(255, 240, 120, 220))
    for gy in range(0, 1080, step):
        major = gy % 200 == 0
        dr.line((0, gy, 1920, gy), fill=(255, 255, 160, 90 if major else 45), width=1)
        dr.text((8, gy + 4), str(gy), fill=(255, 240, 120, 220))

    plane_colors = {
        "Z1": (120, 200, 255, 230),
        "Z2": (120, 255, 160, 230),
        "Z3": (255, 210, 90, 230),
    }
    for idx, (pname, pspec) in enumerate(spec.get("planes", {}).items()):
        py_floor = int(round(float(pspec["y"])))
        psc = float(pspec.get("scale", 1.0))
        col = plane_colors.get(pname, (255, 180, 100, 230))
        dr.line((0, py_floor, 1920, py_floor), fill=col, width=3)
        dr.text((90, py_floor - 22), f"{pname} y={py_floor} scale={psc:.2f}", fill=col)
        rx = 260 + idx * 140
        bh = int(round(420 * psc))
        bw = int(round(130 * psc))
        dr.rectangle((rx - bw // 2, py_floor - bh, rx + bw // 2, py_floor), outline=col, width=2)
        dr.text((rx - bw // 2 + 4, py_floor - bh + 4), f"{pname} ref", fill=col)

    if floor_bounds:
        fx0, fy0, fx1, fy1 = floor_bounds
        if fx0 >= fx1 or fy0 > fy1:
            raise SystemExit(f"Invalid floor_bounds coordinates: {floor_bounds}")
        y_top = fy0 if fy1 > fy0 else max(0, fy0 - 40)
        dr.rectangle((fx0, y_top, fx1, fy1), fill=(40, 235, 160, 42), outline=(40, 245, 170, 240), width=3)
        dr.line((fx0, 0, fx0, 1080), fill=(40, 245, 170, 140), width=2)
        dr.line((fx1, 0, fx1, 1080), fill=(40, 245, 170, 140), width=2)
        dr.text((fx0 + 8, max(8, y_top + 6)), f"FLOOR BOUNDS ({fx0}..{fx1}, y={fy0}..{fy1})", fill=(110, 255, 200, 255))

    for z in spec.get("no_cover_zones", []):
        zx, zy, zw, zh = z["x"], z["y"], z["w"], z["h"]
        dr.rectangle((zx, zy, zx + zw, zy + zh), fill=(255, 40, 180, 55), outline=(255, 70, 200, 240), width=3)
        dr.text((zx + 6, zy + 6), f"NO COVER: {z.get('label', 'zone')}", fill=(255, 160, 230, 255))

    for k, v in spec.items():
        if k == "floor_bounds":
            continue
        if isinstance(v, dict) and all(f in v for f in ("x", "y", "w", "h")):
            rx, ry, rw, rh = v["x"], v["y"], v["w"], v["h"]
            d_val = sample_depth(depth_arr, rx + rw * 0.5, ry + rh * 0.5)
            dr.rectangle((rx, ry, rx + rw, ry + rh), outline=(255, 240, 60, 255), width=3)
            dr.text((rx + 8, ry + 8), f"{k} ({rx},{ry},{rw}x{rh}) d={d_val:.2f}", fill=(255, 245, 90, 255))
            for sign, pcol in ((-1, (255, 110, 80, 180)), (1, (80, 255, 180, 180))):
                x0, y0 = project_plate_point(rx, ry, d_val, args.check_zoom, sign * args.check_px)
                x1, y1 = project_plate_point(rx + rw, ry + rh, d_val, args.check_zoom, sign * args.check_px)
                dr.rectangle((x0, y0, x1, y1), outline=pcol, width=2)

    for aname, aval in spec.get("anchors", {}).items():
        if isinstance(aval, dict) and "x" in aval and "y" in aval:
            ax, ay = float(aval["x"]), float(aval["y"])
            d_val = float(aval.get("depth", sample_depth(depth_arr, ax, ay)))
            dr.ellipse((ax - 12, ay - 12, ax + 12, ay + 12), outline=(255, 240, 60, 255), width=3)
            dr.line((ax - 22, ay, ax + 22, ay), fill=(255, 240, 60, 255), width=2)
            dr.line((ax, ay - 22, ax, ay + 22), fill=(255, 240, 60, 255), width=2)
            dr.text((ax + 16, ay - 14), f"ANCHOR:{aname} ({int(ax)},{int(ay)}) d={d_val:.2f}", fill=(255, 245, 100, 255))
            for sign, pcol in ((-1, (255, 110, 80, 220)), (1, (80, 255, 180, 220))):
                px2, py2 = project_plate_point(ax, ay, d_val, args.check_zoom, sign * args.check_px)
                dr.ellipse((px2 - 6, py2 - 6, px2 + 6, py2 + 6), outline=pcol, width=2)

    out_img = Image.alpha_composite(canvas, overlay).convert("RGB")
    out_path = pathlib.Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_img.save(out_path, quality=94)

    if args.json:
        print(
            json.dumps(
                {
                    "set_key": args.set_key,
                    "output": str(out_path),
                    "has_depth": depth_arr is not None,
                    "occluders": occluder_count,
                    "planes": sorted(planes.keys()),
                    "floor_bounds": list(floor_bounds) if floor_bounds else None,
                },
                indent=2,
            )
        )
    else:
        print(f"Wrote 1920x1080 set calibration plate -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
