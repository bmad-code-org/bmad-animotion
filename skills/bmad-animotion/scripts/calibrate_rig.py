#!/usr/bin/env python3
"""
Foundry isolated rig & pose calibration proof generator for bmad-animotion.

Works for any medium, creature, puppet, or contraption:
  1. `--mode bones`:
     - Renders a LARGE 2x-zoomed sprite grid (`--out-pivots`) with every pivot,
       end/ankle, socket, and unmirror_rect crosshair overlaid so off-center
       joints are immediately visible before animating.
     - Computes and prints each limb's true natural bone axis angle
       `atan2(end - pivot)` and flags any limb tilted away from 90 deg so IK
       rotations subtract the true rest angle rather than hardcoding -90 deg.
     - Optionally renders a LARGE 1:1 articulated 6-pose stress sheet
       (`--out-stress`) testing neutral stand, horizontal flip (badge check),
       arm raise, deep bend, and mid-stride walks on a studio floor grid.
  2. `--mode tier-a`:
     - Renders every Tier A pose at LARGE scale side-by-side unflipped and
       flipped, stamping declared `natural_facing` arrows, `framing` tags,
       mouth/eye/grille/unmirror_rect crosshairs, and foot contact points so
       wrong facing metadata, backwards badges, and off-eye blinks are caught
       before any scene exists.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib

from _env import ensure_venv_python

ensure_venv_python()

import numpy as np
from PIL import Image, ImageDraw


def resolve_path(raw: str, assets_root: pathlib.Path, json_dir: pathlib.Path) -> pathlib.Path | None:
    p = pathlib.Path(raw)
    if p.is_absolute() and p.exists():
        return p
    for base in (assets_root, json_dir, json_dir.parent):
        cand = base / raw
        if cand.exists():
            return cand
        if raw.startswith("foundry/"):
            cand2 = base / raw[len("foundry/") :]
            if cand2.exists():
                return cand2
    return None


def draw_crosshair(dr: ImageDraw.ImageDraw, x: float, y: float, color: tuple[int, int, int], label: str) -> None:
    r = 7
    dr.ellipse((x - r, y - r, x + r, y + r), outline=color, width=2)
    dr.line((x - 13, y, x + 13, y), fill=color, width=2)
    dr.line((x, y - 13, x, y + 13), fill=color, width=2)
    dr.text((x + 10, y - 8), label, fill=color)


def solve_two_bone_ik(
    sx: float, sy: float, tx: float, ty: float, L1: float, L2: float, bend_dir: int = 1
) -> tuple[float, float, float, float]:
    dx, dy = tx - sx, ty - sy
    d = max(1e-3, min(L1 + L2 - 0.5, math.hypot(dx, dy)))
    d = max(abs(L1 - L2) + 0.5, d)
    base = math.atan2(dy, dx)
    cos_a = max(-1.0, min(1.0, (L1 * L1 + d * d - L2 * L2) / (2.0 * L1 * d)))
    a = math.acos(cos_a)
    theta1 = base - bend_dir * a
    jx = sx + math.cos(theta1) * L1
    jy = sy + math.sin(theta1) * L1
    theta2 = math.atan2(ty - jy, tx - jx)
    return theta1, theta2, jx, jy


def mat_mul(a: list[float], b: list[float]) -> list[float]:
    return [
        a[0] * b[0] + a[2] * b[1],
        a[1] * b[0] + a[3] * b[1],
        a[0] * b[2] + a[2] * b[3],
        a[1] * b[2] + a[3] * b[3],
        a[0] * b[4] + a[2] * b[5] + a[4],
        a[1] * b[4] + a[3] * b[5] + a[5],
    ]


def mat_inv(m: list[float]) -> list[float]:
    det = m[0] * m[3] - m[1] * m[2]
    if abs(det) < 1e-9:
        return [1, 0, 0, 1, 0, 0]
    inv = 1.0 / det
    return [
        m[3] * inv,
        -m[1] * inv,
        -m[2] * inv,
        m[0] * inv,
        (m[2] * m[5] - m[3] * m[4]) * inv,
        (m[1] * m[4] - m[0] * m[5]) * inv,
    ]


def mat_t(tx: float, ty: float) -> list[float]:
    return [1.0, 0.0, 0.0, 1.0, tx, ty]


def mat_s(sx: float, sy: float) -> list[float]:
    return [sx, 0.0, 0.0, sy, 0.0, 0.0]


def mat_r(rad: float) -> list[float]:
    c, s = math.cos(rad), math.sin(rad)
    return [c, s, -s, c, 0.0, 0.0]


def mat_pt(m: list[float], x: float, y: float) -> tuple[float, float]:
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def paste_transformed(dst: Image.Image, src: Image.Image, mat: list[float], darken: float = 1.0) -> None:
    if darken < 0.99:
        arr = np.asarray(src, dtype=np.float32).copy()
        arr[:, :, :3] *= darken
        src = Image.fromarray(arr.clip(0, 255).astype(np.uint8), mode="RGBA")
    inv = mat_inv(mat)
    # PIL AFFINE uses (a, b, c, d, e, f) mapping output (x, y) -> input (ax + by + c, dx + ey + f)
    coeffs = (inv[0], inv[2], inv[4], inv[1], inv[3], inv[5])
    warped = src.transform(dst.size, Image.Transform.AFFINE, coeffs, resample=Image.Resampling.BICUBIC)
    dst.alpha_composite(warped)


def run_bones_mode(args: argparse.Namespace) -> int:
    rig_path = pathlib.Path(args.rig_json).resolve()
    assets_root = pathlib.Path(args.assets_root).resolve()
    rig = json.loads(rig_path.read_text())
    parts = rig["parts"]

    # 1. Build 2x-zoomed pivot verification sheet
    loaded: dict[str, Image.Image] = {}
    max_w, max_h = 0, 0
    report: dict = {"parts": {}, "warnings": []}

    for name, spec in parts.items():
        p = resolve_path(spec["img"], assets_root, rig_path.parent)
        if not p:
            raise SystemExit(f"Missing part image for '{name}': {spec['img']}")
        im = Image.open(p).convert("RGBA")
        loaded[name] = im
        max_w = max(max_w, im.width)
        max_h = max(max_h, im.height)

        piv = spec["pivot"]
        end_pt = spec.get("end") or spec.get("ankle")
        info = {"size": [im.width, im.height], "pivot": piv}
        if end_pt:
            dx, dy = end_pt[0] - piv[0], end_pt[1] - piv[1]
            ang_deg = math.degrees(math.atan2(dy, dx))
            info["end"] = end_pt
            info["length_px"] = round(math.hypot(dx, dy), 2)
            info["natural_axis_deg"] = round(ang_deg, 2)
            info["offset_from_vertical_deg"] = round(ang_deg - 90.0, 2)
            if abs(ang_deg - 90.0) > 0.5:
                report["warnings"].append(
                    f"Part '{name}' natural bone axis is {ang_deg:.1f} deg ({ang_deg - 90.0:+.1f} deg from vertical); subtract natural_axis_rad in IK."
                )
        report["parts"][name] = info

    zoom = 2
    cols = 3
    names = list(parts.keys())
    rows = math.ceil(len(names) / cols)
    cell_w = max_w * zoom + 80
    cell_h = max_h * zoom + 90
    sheet = Image.new("RGBA", (cell_w * cols, cell_h * rows), (38, 40, 46, 255))
    dr = ImageDraw.Draw(sheet)

    for idx, name in enumerate(names):
        spec = parts[name]
        im = loaded[name]
        im2 = im.resize((im.width * zoom, im.height * zoom), Image.Resampling.NEAREST)
        cx_cell = (idx % cols) * cell_w
        cy_cell = (idx // cols) * cell_h
        ox = cx_cell + 36
        oy = cy_cell + 48
        dr.rectangle((cx_cell + 4, cy_cell + 4, cx_cell + cell_w - 4, cy_cell + cell_h - 4), outline=(80, 84, 96, 255), width=2)
        sheet.alpha_composite(im2, (ox, oy))
        axis_txt = ""
        if "natural_axis_deg" in report["parts"][name]:
            axis_txt = f" | axis={report['parts'][name]['natural_axis_deg']}deg"
        dr.text((cx_cell + 14, cy_cell + 14), f"{name} ({im.width}x{im.height}) sc={spec.get('scale', 1)}{axis_txt}", fill=(255, 255, 255, 255))

        piv = spec["pivot"]
        draw_crosshair(dr, ox + piv[0] * zoom, oy + piv[1] * zoom, (40, 255, 90), f"piv {piv}")
        if "end" in spec:
            e = spec["end"]
            draw_crosshair(dr, ox + e[0] * zoom, oy + e[1] * zoom, (255, 70, 70), f"end {e}")
            dr.line((ox + piv[0] * zoom, oy + piv[1] * zoom, ox + e[0] * zoom, oy + e[1] * zoom), fill=(255, 220, 60), width=2)
        if "ankle" in spec:
            a = spec["ankle"]
            draw_crosshair(dr, ox + a[0] * zoom, oy + a[1] * zoom, (255, 70, 70), f"ank {a}")
            dr.line((ox + piv[0] * zoom, oy + piv[1] * zoom, ox + a[0] * zoom, oy + a[1] * zoom), fill=(255, 220, 60), width=2)
        if "sole" in spec:
            s = spec["sole"]
            draw_crosshair(dr, ox + s[0] * zoom, oy + s[1] * zoom, (255, 180, 40), f"sole {s}")
        for sname, spt in spec.get("sockets", {}).items():
            draw_crosshair(dr, ox + spt[0] * zoom, oy + spt[1] * zoom, (60, 230, 255), f"{sname}")
        badge = spec.get("unmirror_rect") or spec.get("bmad_badge_rect")
        if badge:
            bx, by, bw, bh = badge
            dr.rectangle((ox + bx * zoom, oy + by * zoom, ox + (bx + bw) * zoom, oy + (by + bh) * zoom), outline=(255, 240, 40), width=3)

    out_piv = pathlib.Path(args.out_pivots)
    out_piv.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_piv, quality=94)
    print(f"Wrote 2x bone pivot sheet -> {out_piv}")

    # 2. Optional 1:1 6-pose articulated stress sheet (for standard humanoid/biped kits)
    req_biped = {"pelvis", "torso", "upper_arm", "thigh"}
    shin_key = "shin" if "shin" in parts else ("shin_boot" if "shin_boot" in parts else None)
    boot_key = "boot" if "boot" in parts else None
    forearm_key = "forearm_open" if "forearm_open" in parts else next((k for k in parts if k.startswith("forearm")), None)
    head_key = "head_3q" if "head_3q" in parts else next((k for k in parts if k.startswith("head")), None)
    if args.out_stress and req_biped.issubset(parts.keys()) and shin_key and forearm_key and head_key:
        pw, ph = 540, 620
        stress_poses = [
            ("1. Stand Right", False, 0, -20, 0, 24, 0, -34, 120, 64, 112),
            ("2. Flip Left (Badge)", True, 0, -20, 0, 24, 0, -34, 120, 64, 112),
            ("3. High Reach + Bend", False, 0, -18, 0, 26, 0, 72, -18, 86, 20),
            ("4. Deep Squat/Knee", False, 34, -28, 0, 32, 0, -45, 95, 78, 88),
            ("5. Walk Stride Right", False, 8, -48, 22, 46, 0, 48, 86, -42, 108),
            ("6. Walk Stride Left", True, 8, -48, 22, 46, 0, 48, 86, -42, 108),
        ]
        s_grid = Image.new("RGBA", (pw * 3, ph * 2), (212, 214, 218, 255))
        y_floor_rel = ph - 70
        rig_scale = 1.05
        y_foot_off = float(rig.get("y_foot_offset", 240))

        def limb_axis(spec: dict) -> float:
            end_p = spec.get("end") or spec.get("ankle")
            if not end_p:
                return math.pi * 0.5
            return math.atan2(end_p[1] - spec["pivot"][1], end_p[0] - spec["pivot"][0])

        def make_limb_mat(ax: float, ay: float, theta: float, spec: dict) -> list[float]:
            rest = limb_axis(spec)
            sc = float(spec["scale"])
            return mat_mul(
                mat_mul(mat_t(ax, ay), mat_r(theta - rest)),
                mat_mul(mat_s(sc, sc), mat_t(-spec["pivot"][0], -spec["pivot"][1])),
            )

        for idx, (label, flip_x, pdy, nfdx, nflift, ffdx, fflift, nadx, nady, fadx, fady) in enumerate(stress_poses):
            tile = Image.new("RGBA", (pw, ph), (218, 220, 224, 255))
            tdr = ImageDraw.Draw(tile)
            # Studio grid + floor baseline
            for gx in range(0, pw, 40):
                tdr.line((gx, 0, gx, ph), fill=(200, 202, 208, 255), width=1)
            for gy in range(0, ph, 40):
                tdr.line((0, gy, pw, gy), fill=(200, 202, 208, 255), width=1)
            tdr.line((0, y_floor_rel, pw, y_floor_rel), fill=(60, 140, 220, 255), width=3)

            flip = -1.0 if flip_x else 1.0
            stage = mat_mul(mat_t(pw * 0.5, y_floor_rel), mat_s(rig_scale * flip, rig_scale))
            p_spec = parts["pelvis"]
            t_spec = parts["torso"]
            h_spec = parts[head_key]

            pelvis_m = mat_mul(
                mat_t(0.0, -y_foot_off + pdy),
                mat_mul(mat_s(p_spec["scale"], p_spec["scale"]), mat_t(-p_spec["pivot"][0], -p_spec["pivot"][1])),
            )
            hip_n = mat_pt(pelvis_m, *p_spec["sockets"]["hip_near"])
            hip_f = mat_pt(pelvis_m, *p_spec["sockets"]["hip_far"])
            waist = mat_pt(pelvis_m, *p_spec["sockets"]["waist_top"])

            torso_m = mat_mul(
                mat_t(waist[0], waist[1]),
                mat_mul(mat_s(t_spec["scale"], t_spec["scale"]), mat_t(-t_spec["pivot"][0], -t_spec["pivot"][1])),
            )
            neck = mat_pt(torso_m, *t_spec["sockets"]["neck_top"])
            sh_n = mat_pt(torso_m, *t_spec["sockets"]["shoulder_near"])
            sh_f = mat_pt(torso_m, *t_spec["sockets"]["shoulder_far"])

            head_m = mat_mul(
                mat_t(neck[0], neck[1]),
                mat_mul(mat_s(h_spec["scale"], h_spec["scale"]), mat_t(-h_spec["pivot"][0], -h_spec["pivot"][1])),
            )

            L1_leg = math.hypot(parts["thigh"]["end"][0] - parts["thigh"]["pivot"][0], parts["thigh"]["end"][1] - parts["thigh"]["pivot"][1]) * parts["thigh"]["scale"]
            shin_end = parts[shin_key].get("ankle") or parts[shin_key].get("end")
            L2_leg = math.hypot(shin_end[0] - parts[shin_key]["pivot"][0], shin_end[1] - parts[shin_key]["pivot"][1]) * parts[shin_key]["scale"]
            L1_arm = math.hypot(parts["upper_arm"]["end"][0] - parts["upper_arm"]["pivot"][0], parts["upper_arm"]["end"][1] - parts["upper_arm"]["pivot"][1]) * parts["upper_arm"]["scale"]
            L2_arm = math.hypot(parts[forearm_key]["end"][0] - parts[forearm_key]["pivot"][0], parts[forearm_key]["end"][1] - parts[forearm_key]["pivot"][1]) * parts[forearm_key]["scale"]

            ankle_h = float(rig.get("ankle_height", 24.0))
            f_leg = solve_two_bone_ik(hip_f[0], hip_f[1], ffdx, -ankle_h - fflift, L1_leg, L2_leg, 1)
            n_leg = solve_two_bone_ik(hip_n[0], hip_n[1], nfdx, -ankle_h - nflift, L1_leg, L2_leg, 1)
            f_arm = solve_two_bone_ik(sh_f[0], sh_f[1], sh_f[0] + fadx, sh_f[1] + fady, L1_arm, L2_arm, -1)
            n_arm = solve_two_bone_ik(sh_n[0], sh_n[1], sh_n[0] + nadx, sh_n[1] + nady, L1_arm, L2_arm, -1)

            def make_boot_mat(ax: float, ay: float, tilt_rad: float, bspec: dict) -> list[float]:
                sc = float(bspec["scale"])
                return mat_mul(
                    mat_mul(mat_t(ax, ay), mat_r(tilt_rad)),
                    mat_mul(mat_s(sc, sc), mat_t(-bspec["pivot"][0], -bspec["pivot"][1])),
                )

            # Draw Z-order stack
            paste_transformed(tile, loaded["upper_arm"], mat_mul(stage, make_limb_mat(sh_f[0], sh_f[1], f_arm[0], parts["upper_arm"])), 0.84)
            paste_transformed(tile, loaded[forearm_key], mat_mul(stage, make_limb_mat(f_arm[2], f_arm[3], f_arm[1], parts[forearm_key])), 0.84)
            paste_transformed(tile, loaded["thigh"], mat_mul(stage, make_limb_mat(hip_f[0], hip_f[1], f_leg[0], parts["thigh"])), 0.84)
            f_shin_m = make_limb_mat(f_leg[2], f_leg[3], f_leg[1], parts[shin_key])
            paste_transformed(tile, loaded[shin_key], mat_mul(stage, f_shin_m), 0.84)
            if boot_key:
                f_ank = mat_pt(f_shin_m, *shin_end)
                paste_transformed(tile, loaded[boot_key], mat_mul(stage, make_boot_mat(f_ank[0], f_ank[1], 0.0, parts[boot_key])), 0.84)

            if "windup_key" in parts and "key_hub" in t_spec.get("sockets", {}):
                kh = mat_pt(torso_m, *t_spec["sockets"]["key_hub"])
                ks = parts["windup_key"]
                key_rot_deg = float(ks.get("rest_rot_deg", -45.0))
                key_m = mat_mul(
                    stage,
                    mat_mul(
                        mat_mul(mat_t(kh[0], kh[1]), mat_r(math.radians(key_rot_deg))),
                        mat_mul(mat_s(ks["scale"], ks["scale"]), mat_t(-ks["pivot"][0], -ks["pivot"][1])),
                    ),
                )
                paste_transformed(tile, loaded["windup_key"], key_m)

            paste_transformed(tile, loaded["pelvis"], mat_mul(stage, pelvis_m))
            torso_w = mat_mul(stage, torso_m)
            paste_transformed(tile, loaded["torso"], torso_w)

            # Un-mirror badge full coverage if flipped
            badge = t_spec.get("unmirror_rect") or t_spec.get("bmad_badge_rect")
            if flip_x and badge:
                bx, by, bw, bh = badge
                bc = mat_pt(torso_w, bx + bw * 0.5, by + bh * 0.5)
                crop_b = loaded["torso"].crop((bx, by, bx + bw, by + bh))
                dw = max(1, int(round(bw * t_spec["scale"] * rig_scale)))
                dh = max(1, int(round(bh * t_spec["scale"] * rig_scale)))
                crop_rs = crop_b.resize((dw, dh), Image.Resampling.LANCZOS)
                tile.alpha_composite(crop_rs, (int(round(bc[0] - dw * 0.5)), int(round(bc[1] - dh * 0.5))))

            paste_transformed(tile, loaded[head_key], mat_mul(stage, head_m))
            paste_transformed(tile, loaded["thigh"], mat_mul(stage, make_limb_mat(hip_n[0], hip_n[1], n_leg[0], parts["thigh"])))
            n_shin_m = make_limb_mat(n_leg[2], n_leg[3], n_leg[1], parts[shin_key])
            paste_transformed(tile, loaded[shin_key], mat_mul(stage, n_shin_m))
            if boot_key:
                n_ank = mat_pt(n_shin_m, *shin_end)
                paste_transformed(tile, loaded[boot_key], mat_mul(stage, make_boot_mat(n_ank[0], n_ank[1], 0.0, parts[boot_key])))
            paste_transformed(tile, loaded["upper_arm"], mat_mul(stage, make_limb_mat(sh_n[0], sh_n[1], n_arm[0], parts["upper_arm"])))
            paste_transformed(tile, loaded[forearm_key], mat_mul(stage, make_limb_mat(n_arm[2], n_arm[3], n_arm[1], parts[forearm_key])))

            if args.show_joints:
                for jname, jpt in [
                    ("shN", sh_n), ("elN", (n_arm[2], n_arm[3])), ("hipN", hip_n),
                    ("knN", (n_leg[2], n_leg[3])), ("shF", sh_f), ("knF", (f_leg[2], f_leg[3])),
                ]:
                    wx, wy = mat_pt(stage, jpt[0], jpt[1])
                    tdr.ellipse((wx - 5, wy - 5, wx + 5, wy + 5), outline=(255, 30, 30, 255), width=2)

            tdr.rectangle((0, 0, pw - 1, 34), fill=(26, 28, 34, 230))
            tdr.text((12, 10), label, fill=(255, 240, 170, 255))
            s_grid.alpha_composite(tile, ((idx % 3) * pw, (idx // 3) * ph))

        out_st = pathlib.Path(args.out_stress)
        out_st.parent.mkdir(parents=True, exist_ok=True)
        s_grid.convert("RGB").save(out_st, quality=94)
        print(f"Wrote 1:1 6-pose rig stress sheet -> {out_st}")

    print(json.dumps(report, indent=2))
    return 0


def run_tier_a_mode(args: argparse.Namespace) -> int:
    poses_path = pathlib.Path(args.poses_json).resolve()
    assets_root = pathlib.Path(args.assets_root).resolve()
    cfg = json.loads(poses_path.read_text())
    char_key = args.char
    if char_key not in cfg:
        raise SystemExit(f"Character '{char_key}' not found in {poses_path}. Keys: {list(cfg.keys())}")
    cspec = cfg[char_key]
    poses = cspec.get("poses", {})

    # Render each pose unflipped + flipped side by side at large scale (cell 480x560)
    cw, ch = 480, 560
    rows = len(poses)
    sheet = Image.new("RGBA", (cw * 2, ch * rows), (36, 38, 44, 255))
    dr = ImageDraw.Draw(sheet)

    for r_idx, (pname, pspec) in enumerate(poses.items()):
        img_raw = pspec.get("img") or f"puppets/{char_key}/{pname}.png"
        p = resolve_path(img_raw, assets_root, poses_path.parent)
        if not p:
            raise SystemExit(f"Could not find pose image for {char_key}/{pname}: {img_raw}")
        im = Image.open(p).convert("RGBA")
        # Fit into 440x480 preserving aspect ratio
        sc = min(430.0 / im.width, 470.0 / im.height, 1.0)
        dw, dh = int(round(im.width * sc)), int(round(im.height * sc))
        im_rs = im.resize((dw, dh), Image.Resampling.LANCZOS)
        im_fl = im_rs.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

        nat_face = pspec.get("natural_facing", "UNSPECIFIED!")
        framing = pspec.get("framing", "UNSPECIFIED")
        arrow_un = {"right": "--> RIGHT", "left": "<-- LEFT", "front": "o FRONT"}.get(nat_face, "???")
        arrow_fl = {"right": "<-- LEFT", "left": "--> RIGHT", "front": "o FRONT"}.get(nat_face, "???")

        for col_i, (img_draw, tag, arrow, is_flip) in enumerate([
            (im_rs, f"{pname} | unflipped | {framing}", arrow_un, False),
            (im_fl, f"{pname} | FLIPPED (check badges!)", arrow_fl, True),
        ]):
            x0 = col_i * cw
            y0 = r_idx * ch
            dr.rectangle((x0 + 4, y0 + 4, x0 + cw - 4, y0 + ch - 4), outline=(90, 94, 108, 255), width=2)
            ox = x0 + (cw - dw) // 2
            oy = y0 + ch - 24 - dh
            sheet.alpha_composite(img_draw, (ox, oy))
            # If flipped and unmirror_rect is defined, composite un-mirrored badge preview so seam is testable!
            badge = pspec.get("unmirror_rect")
            if is_flip and badge:
                bx, by, bw, bh = badge
                crop_b = im.crop((bx, by, bx + bw, by + bh)).resize((max(1, int(round(bw * sc))), max(1, int(round(bh * sc)))), Image.Resampling.LANCZOS)
                fx_center = (im.width - (bx + bw * 0.5)) * sc
                fy_center = (by + bh * 0.5) * sc
                sheet.alpha_composite(crop_b, (int(round(ox + fx_center - crop_b.width * 0.5)), int(round(oy + fy_center - crop_b.height * 0.5))))

            # Overlay annotated landmarks on unflipped view
            if not is_flip:
                if "mouth" in pspec:
                    mx, my = pspec["mouth"]
                    draw_crosshair(dr, ox + mx * sc, oy + my * sc, (255, 100, 100), "mouth")
                if "blink" in pspec:
                    bx, by = pspec["blink"]
                    draw_crosshair(dr, ox + bx * sc, oy + by * sc, (80, 230, 255), "blink")
                for e_idx, ep in enumerate(pspec.get("eyes", [])):
                    draw_crosshair(dr, ox + ep[0] * sc, oy + ep[1] * sc, (80, 230, 255), f"eye{e_idx}")
                if "grille" in pspec:
                    gx, gy, gw, gh = pspec["grille"]
                    dr.rectangle((ox + gx * sc, oy + gy * sc, ox + (gx + gw) * sc, oy + (gy + gh) * sc), outline=(255, 220, 60), width=2)
                if badge:
                    bx, by, bw, bh = badge
                    dr.rectangle((ox + bx * sc, oy + by * sc, ox + (bx + bw) * sc, oy + (by + bh) * sc), outline=(120, 255, 120), width=2)
                for fp in pspec.get("feet", []):
                    draw_crosshair(dr, ox + fp[0] * sc, oy + fp[1] * sc, (255, 190, 60), "foot")

            dr.rectangle((x0 + 6, y0 + 6, x0 + cw - 6, y0 + 52), fill=(22, 24, 30, 220))
            dr.text((x0 + 14, y0 + 10), tag, fill=(255, 255, 255, 255))
            dr.text((x0 + 14, y0 + 30), f"FACING: {arrow}", fill=(255, 225, 90, 255) if nat_face != "UNSPECIFIED!" else (255, 80, 80, 255))

    out_p = pathlib.Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(out_p, quality=94)
    print(f"Wrote Tier A facing/badge/landmark proof sheet -> {out_p}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Foundry isolated rig & pose calibration verifier.")
    ap.add_argument("--mode", required=True, choices=["bones", "tier-a"])
    ap.add_argument("--rig-json", help="Path to articulated rig JSON (bones mode).")
    ap.add_argument("--poses-json", help="Path to Tier A poses JSON (tier-a mode).")
    ap.add_argument("--char", help="Character key inside poses JSON (tier-a mode).")
    ap.add_argument("--assets-root", default="assets", help="Assets base directory.")
    ap.add_argument("--out-pivots", help="Output 2x pivot crosshair sheet (bones mode).")
    ap.add_argument("--out-stress", help="Optional 1:1 6-pose stress sheet (bones mode).")
    ap.add_argument("--show-joints", action="store_true", help="Overlay red hinge markers on stress sheet.")
    ap.add_argument("--out", help="Output proof sheet path (tier-a mode).")
    args = ap.parse_args()

    if args.mode == "bones":
        if not args.rig_json or not args.out_pivots:
            raise SystemExit("--rig-json and --out-pivots are required in bones mode.")
        return run_bones_mode(args)
    if not args.poses_json or not args.char or not args.out:
        raise SystemExit("--poses-json, --char, and --out are required in tier-a mode.")
    return run_tier_a_mode(args)


if __name__ == "__main__":
    raise SystemExit(main())
