#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26", "opencv-python-headless>=4.9"]
# ///
"""
Two-stage visual & technical QA verifier for bmad-animotion renders and pre-render snapshots.

Supports two input modes:
  1. Gate B (`--mp4`): direct-from-MP4 A/V sync (`<= 0.05s`), broadcast loudness
     (`target_lufs +/- 1.0 LUFS`, `<= max_true_peak dBTP`), raw freeze + blurred dead-hold scans,
     plus standalone full-frame wide plates (`wide/*.jpg`) and standalone 2x zoomed tight crops (`singles/*.jpg`, `--save-singles --upscale 2`).
  2. Gate A (`--frames-dir`): runs the exact same `--manifest --save-singles --upscale 2`
     standalone wide-plate + tight-crop extractor on pre-render `hyperframes snapshot` PNG/JPG directories
     (matching crop item `frame` filename or `ts` timestamp naming).

Examples:
  # Gate B (rendered MP4):
  uv run "{skill-root}/scripts/qa_inspect.py" \
    --mp4 renders/final.mp4 --manifest qa/qa_targets.json --out-dir qa/mp4_audit \
    --save-singles --upscale 2

  # Gate A (pre-render snapshot directory):
  uv run "{skill-root}/scripts/qa_inspect.py" \
    --frames-dir qa/snapshots --manifest qa/qa_targets.json --out-dir qa/snap_audit \
    --save-singles --upscale 2
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable

sys.dont_write_bytecode = True

import cv2  # noqa: E402
import numpy as np  # noqa: E402


def probe_mp4(mp4: pathlib.Path) -> dict:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        str(mp4),
    ]
    raw = subprocess.check_output(cmd, text=True)
    data = json.loads(raw)
    v_stream = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    a_stream = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    if not v_stream:
        raise RuntimeError("No video stream found.")
    v_dur = float(v_stream.get("duration") or data["format"]["duration"])
    a_dur = float(a_stream.get("duration") or v_dur) if a_stream else 0.0
    drift = abs(v_dur - a_dur) if a_stream else 0.0
    return {
        "width": int(v_stream["width"]),
        "height": int(v_stream["height"]),
        "fps": v_stream.get("r_frame_rate"),
        "frames": int(v_stream.get("nb_frames") or 0),
        "video_dur": round(v_dur, 4),
        "audio_dur": round(a_dur, 4),
        "av_drift_sec": round(drift, 4),
        "sync_ok": drift <= 0.05,
    }


def measure_loudness(
    mp4: pathlib.Path,
    target_lufs: float = -14.0,
    lufs_tolerance: float = 1.0,
    max_true_peak: float = -1.0,
) -> dict:
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-i",
        str(mp4),
        "-af",
        f"loudnorm=I={target_lufs}:TP={max_true_peak}:LRA=11:print_format=json",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stdout, re.S)
    if not m:
        return {"ok": False, "error": "loudnorm JSON not found (no audio stream?)"}
    parsed = json.loads(m.group(0))
    lufs = float(parsed["input_i"])
    tp = float(parsed["input_tp"])
    return {
        "lufs": round(lufs, 2),
        "target_lufs": target_lufs,
        "lufs_tolerance": lufs_tolerance,
        "true_peak_dbtp": round(tp, 2),
        "max_true_peak_dbtp": max_true_peak,
        "ok": (abs(lufs - target_lufs) <= lufs_tolerance) and (tp <= max_true_peak),
    }


def scan_motion_and_holds(
    mp4: pathlib.Path,
    max_static_sec: float,
    max_dead_hold_sec: float,
    raw_diff_thresh: float = 0.65,
    blur_diff_thresh: float = 1.05,
) -> dict:
    sample_fps = 1.0
    with tempfile.TemporaryDirectory() as td:
        pattern = str(pathlib.Path(td) / "f_%05d.jpg")
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(mp4),
                "-vf",
                f"fps={sample_fps},scale=320:180",
                pattern,
            ],
            check=True,
        )
        files = sorted(pathlib.Path(td).glob("f_*.jpg"))
        frozen_runs: list[dict] = []
        dead_holds: list[dict] = []
        raw_start: float | None = None
        hold_anchor: np.ndarray | None = None
        hold_start: float = 0.0
        prev_raw = None

        for idx, f in enumerate(files):
            img = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE).astype(np.float32)
            blurred = cv2.GaussianBlur(cv2.resize(img, (160, 90), interpolation=cv2.INTER_AREA), (11, 11), 0)
            t = idx / sample_fps

            if prev_raw is not None:
                mad = float(np.mean(np.abs(img - prev_raw)))
                if mad < raw_diff_thresh:
                    if raw_start is None:
                        raw_start = (idx - 1) / sample_fps
                else:
                    if raw_start is not None and (t - raw_start) >= max_static_sec:
                        frozen_runs.append({"start": round(raw_start, 2), "end": round(t, 2), "dur": round(t - raw_start, 2)})
                    raw_start = None
            prev_raw = img

            if hold_anchor is None:
                hold_anchor = blurred
                hold_start = t
            else:
                drift = float(np.mean(np.abs(blurred - hold_anchor)))
                if drift >= blur_diff_thresh * 3.2:
                    if (t - hold_start) >= max_dead_hold_sec:
                        dead_holds.append({"start": round(hold_start, 2), "end": round(t, 2), "dur": round(t - hold_start, 2)})
                    hold_anchor = blurred
                    hold_start = t

        end_t = (len(files) - 1) / sample_fps if files else 0.0
        if raw_start is not None and (end_t - raw_start) >= max_static_sec:
            frozen_runs.append({"start": round(raw_start, 2), "end": round(end_t, 2), "dur": round(end_t - raw_start, 2)})
        if hold_anchor is not None and (end_t - hold_start) >= max_dead_hold_sec:
            dead_holds.append({"start": round(hold_start, 2), "end": round(end_t, 2), "dur": round(end_t - hold_start, 2)})

        return {
            "sampled_frames": len(files),
            "frozen_segments": frozen_runs,
            "dead_visual_holds": dead_holds,
            "ok": len(frozen_runs) == 0,
        }


def extract_frame_at(mp4: pathlib.Path, ts: float, out_png: pathlib.Path) -> np.ndarray:
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(mp4),
            "-frames:v",
            "1",
            "-y",
            str(out_png),
        ],
        check=True,
    )
    img = cv2.imread(str(out_png), cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError(f"Failed to extract frame at {ts}s from {mp4}")
    return img


def save_grid(imgs: list[np.ndarray], dst: pathlib.Path, cols: int) -> None:
    if not imgs:
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    max_h = max(im.shape[0] for im in imgs)
    max_w = max(im.shape[1] for im in imgs)
    normed = []
    for im in imgs:
        if im.shape[0] == max_h and im.shape[1] == max_w:
            normed.append(im)
        else:
            pad = np.zeros((max_h, max_w, 3), dtype=np.uint8)
            pad[: im.shape[0], : im.shape[1]] = im
            normed.append(pad)
    while len(normed) % cols != 0:
        normed.append(np.zeros((max_h, max_w, 3), dtype=np.uint8))
    rows = [np.hstack(normed[i : i + cols]) for i in range(0, len(normed), cols)]
    cv2.imwrite(str(dst), np.vstack(rows), [int(cv2.IMWRITE_JPEG_QUALITY), 94])


def stamp_header(img: np.ndarray, text: str, color: tuple[int, int, int] = (255, 240, 180)) -> np.ndarray:
    out = img.copy()
    cv2.rectangle(out, (0, 0), (out.shape[1], 34), (16, 18, 22), -1)
    cv2.putText(out, text, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.72, color, 2, cv2.LINE_AA)
    return out


def build_contact_sheet(
    mp4: pathlib.Path,
    timestamps: list[float],
    out_sheet: pathlib.Path | None,
    crop_box: tuple[int, int, int, int] | None,
    out_crops: pathlib.Path | None,
) -> None:
    tiles = []
    crops = []
    with tempfile.TemporaryDirectory() as td:
        for i, ts in enumerate(timestamps):
            frame = extract_frame_at(mp4, ts, pathlib.Path(td) / f"t_{i}.png")
            if out_sheet:
                large = cv2.resize(frame, (960, 540), interpolation=cv2.INTER_AREA)
                tiles.append(stamp_header(large, f"t={ts:.2f}s"))
            if crop_box and out_crops:
                cx, cy, cw, ch = crop_box
                sub = frame[max(0, cy) : min(frame.shape[0], cy + ch), max(0, cx) : min(frame.shape[1], cx + cw)].copy()
                crops.append(stamp_header(sub, f"1:1 t={ts:.2f}s", (0, 255, 180)))

    if out_sheet and tiles:
        save_grid(tiles, out_sheet, cols=min(2, len(tiles)))
    if out_crops and crops:
        save_grid(crops, out_crops, cols=min(3, len(crops)))


def _format_hf_keep_ts(ts: float) -> str:
    """Format timestamp to match `hyperframes snapshot --keep` naming (`at-0s`, `at-1.5s`, `at-12.25s`)."""
    s = f"{round(ts, 3):.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def _resolve_snapshot_frame(frames_dir: pathlib.Path, item: dict) -> pathlib.Path:
    if item.get("frame"):
        cand = frames_dir / str(item["frame"])
        if cand.is_file():
            return cand
        raise FileNotFoundError(f"Snapshot frame not found: {cand}")
    ts = float(item["local_ts"]) if "local_ts" in item else float(item["ts"])
    ch = str(item.get("chapter") or "").strip()
    ts_keep = _format_hf_keep_ts(ts)
    base_patterns = (
        f"at-{ts_keep}s.png",
        f"at-{ts_keep}s.jpg",
        f"t_{ts:.3f}.png",
        f"t_{ts:.2f}.png",
        f"t_{ts:.3f}.jpg",
        f"t_{ts:.2f}.jpg",
        f"{ts:.3f}s.png",
        f"{ts:.2f}s.png",
    )
    candidates: list[pathlib.Path] = []
    if ch:
        for pat in base_patterns:
            candidates.append(frames_dir / ch / pat)
            candidates.append(frames_dir / f"{ch}_{pat}")
    for pat in base_patterns:
        candidates.append(frames_dir / pat)
    for cand in candidates:
        if cand.is_file():
            return cand
    # Numeric tolerance fallback (<= 5ms) for `at-<sec>s.png` / `t_<sec>.png` in chapter or flat dir.
    search_dirs = [frames_dir / ch, frames_dir] if ch else [frames_dir]
    ts_pat = re.compile(r"^(?:at-|t_)?(\d+(?:\.\d+)?)s?\.(?:png|jpg)$", re.I)
    for sdir in search_dirs:
        if not sdir.is_dir():
            continue
        for fp in sorted(sdir.iterdir()):
            m = ts_pat.match(fp.name)
            if m and abs(float(m.group(1)) - ts) <= 0.005:
                return fp
    scope = f"chapter={ch} local_ts={ts}" if ch else f"ts={ts}"
    raise FileNotFoundError(
        f"No snapshot frame matching {scope} in {frames_dir} "
        "(run scripts/capture_snapshots.py or name files `<chapter>/at-<local_ts>s.png` or `<chapter>/t_<local_ts:.2f>.png`)"
    )


def _run_manifest_with_loader(
    spec: dict,
    load_frame: Callable[[dict], np.ndarray],
    out_dir: pathlib.Path,
    *,
    save_singles: bool = False,
    upscale: float = 1.0,
) -> list[str]:
    wide_items = spec.get("wide_samples", [])
    crops_items = spec.get("crops", [])
    if save_singles and not crops_items:
        raise SystemExit(
            "Manifest has an empty 'crops' list; add tight crop boxes (`{label, group, ts|local_ts, box}`) "
            "before running --save-singles."
        )
    if not wide_items and not crops_items:
        raise SystemExit("Manifest has neither 'wide_samples' nor 'crops'; nothing to audit.")

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    if save_singles and not wide_items:
        print(
            "[qa_inspect] warning: manifest has an empty 'wide_samples' list; no standalone full-frame wide plates written to wide/",
            file=sys.stderr,
        )

    if wide_items:
        wide_dir = out_dir / "wide"
        if save_singles:
            wide_dir.mkdir(parents=True, exist_ok=True)
        chunk = 6
        wide_idx = 0
        for part_idx in range(0, len(wide_items), chunk):
            batch = wide_items[part_idx : part_idx + chunk]
            tiles = []
            for item in batch:
                wide_idx += 1
                fr = load_frame(item)
                h_fr, w_fr = fr.shape[:2]
                ts_lbl = f"t={item['ts']:.2f}s" if "ts" in item else str(item.get("frame", ""))
                if save_singles:
                    # Save each wide plate as an individual full-frame image (preserving aspect ratio, max 1920px long edge).
                    long_edge = max(w_fr, h_fr)
                    if long_edge > 1920:
                        scale = 1920.0 / long_edge
                        standalone_wide = cv2.resize(
                            fr,
                            (max(1, int(round(w_fr * scale))), max(1, int(round(h_fr * scale)))),
                            interpolation=cv2.INTER_AREA,
                        )
                    else:
                        standalone_wide = fr
                    raw_lbl = str(item.get("label") or "").strip()
                    safe_lbl = re.sub(r"[^a-zA-Z0-9._-]+", "_", raw_lbl).strip("_.") or f"wide_{wide_idx}"
                    wide_dst = wide_dir / f"{wide_idx:02d}_{safe_lbl}.jpg"
                    cv2.imwrite(str(wide_dst), standalone_wide, [int(cv2.IMWRITE_JPEG_QUALITY), 94])
                    written.append(str(wide_dst))
                grid_scale = min(960.0 / max(1, w_fr), 540.0 / max(1, h_fr), 1.0)
                lg = cv2.resize(
                    fr,
                    (max(1, int(round(w_fr * grid_scale))), max(1, int(round(h_fr * grid_scale)))),
                    interpolation=cv2.INTER_AREA,
                )
                tiles.append(stamp_header(lg, f"{item.get('label', '')} | {ts_lbl}"))
            dst = out_dir / f"wide_part{part_idx // chunk + 1:02d}.jpg"
            save_grid(tiles, dst, cols=min(2, len(tiles)))
            written.append(str(dst))

    grouped: dict[str, list[np.ndarray]] = {}
    singles_dir = out_dir / "singles"
    if save_singles:
        singles_dir.mkdir(parents=True, exist_ok=True)

    for idx, item in enumerate(crops_items):
        grp = item.get("group", "crops")
        fr = load_frame(item)
        x, y, w, h = [int(v) for v in item["box"]]
        sub = fr[max(0, y) : min(fr.shape[0], y + h), max(0, x) : min(fr.shape[1], x + w)].copy()
        if sub.size == 0:
            raise ValueError(f"Empty crop box {item['box']} for '{item.get('label', idx)}' on frame {fr.shape[1]}x{fr.shape[0]}")
        if upscale > 1.01:
            sub_up = cv2.resize(
                sub,
                (int(round(sub.shape[1] * upscale)), int(round(sub.shape[0] * upscale))),
                interpolation=cv2.INTER_CUBIC,
            )
        else:
            sub_up = sub
        ts_lbl = f"{item['ts']:.2f}s" if "ts" in item else str(item.get("frame", ""))
        labeled = stamp_header(sub_up, f"{upscale:.0f}x {item.get('label', '')} ({ts_lbl})", (0, 255, 180))
        if save_singles:
            safe_lbl = re.sub(r"[^a-z0-9]+", "_", f"{grp}_{idx:02d}_{item.get('label', 'crop')}".lower()).strip("_")
            sp = singles_dir / f"{safe_lbl}.jpg"
            cv2.imwrite(str(sp), labeled, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            written.append(str(sp))
        grouped.setdefault(grp, []).append(stamp_header(sub, f"1:1 {item.get('label', '')} ({ts_lbl})", (0, 255, 180)))

    for grp, tiles in grouped.items():
        chunk = 4
        for part_idx in range(0, len(tiles), chunk):
            batch = tiles[part_idx : part_idx + chunk]
            suffix = f"_p{part_idx // chunk + 1:02d}" if len(tiles) > chunk else ""
            dst = out_dir / f"{grp}_1to1{suffix}.jpg"
            save_grid(batch, dst, cols=min(2, len(batch)))
            written.append(str(dst))

    if not written:
        raise SystemExit("Manifest produced zero QA images; add 'wide_samples' or 'crops' entries.")

    return written


def run_manifest_audit(
    mp4: pathlib.Path,
    manifest_path: pathlib.Path,
    out_dir: pathlib.Path,
    save_singles: bool = False,
    upscale: float = 1.0,
) -> list[str]:
    spec = json.loads(manifest_path.read_text(encoding="utf-8"))
    frame_cache: dict[float, np.ndarray] = {}
    with tempfile.TemporaryDirectory() as td:
        def load_mp4_frame(item: dict) -> np.ndarray:
            key = round(float(item["ts"]), 3)
            if key not in frame_cache:
                frame_cache[key] = extract_frame_at(mp4, key, pathlib.Path(td) / f"f_{len(frame_cache)}.png")
            return frame_cache[key]

        return _run_manifest_with_loader(spec, load_mp4_frame, out_dir, save_singles=save_singles, upscale=upscale)


def run_frames_dir_audit(
    frames_dir: pathlib.Path,
    manifest_path: pathlib.Path,
    out_dir: pathlib.Path,
    save_singles: bool = False,
    upscale: float = 1.0,
) -> list[str]:
    spec = json.loads(manifest_path.read_text(encoding="utf-8"))
    cache: dict[pathlib.Path, np.ndarray] = {}

    def load_snapshot(item: dict) -> np.ndarray:
        fp = _resolve_snapshot_frame(frames_dir, item)
        if fp not in cache:
            img = cv2.imread(str(fp), cv2.IMREAD_COLOR)
            if img is None:
                raise RuntimeError(f"Failed to read snapshot image: {fp}")
            cache[fp] = img
        return cache[fp]

    return _run_manifest_with_loader(spec, load_snapshot, out_dir, save_singles=save_singles, upscale=upscale)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gate A snapshot cropper & Gate B direct-from-MP4 sync, loudness, motion, and visual QA.")
    ap.add_argument("--mp4", help="Rendered MP4 path (Gate B).")
    ap.add_argument("--frames-dir", help="Pre-render snapshot PNG/JPG directory (Gate A; requires --manifest).")
    ap.add_argument("--timestamps", help="Comma-separated timestamps (seconds) for visual QA sheet (--mp4 mode).")
    ap.add_argument("--out-sheet", help="Output large 960x540 (2-up) contact sheet JPG.")
    ap.add_argument("--crops", help="1:1 native-resolution crop box x,y,w,h extracted at each timestamp.")
    ap.add_argument("--out-crops", help="Output 1:1 tight-crop sheet JPG.")
    ap.add_argument("--manifest", help="JSON manifest with wide_samples and grouped 1:1 crop boxes.")
    ap.add_argument("--out-dir", help="Output directory for --manifest visual sheets.")
    ap.add_argument("--save-singles", action="store_true", help="Write each full-frame wide plate (wide/*.jpg) and tight crop (singles/*.jpg) as its own standalone image.")
    ap.add_argument("--upscale", type=float, default=1.0, help="Upscale factor for standalone single crops (e.g. 2.0 for 200%% face/joint inspection).")
    ap.add_argument("--target-lufs", type=float, default=-14.0, help="Expected integrated loudness target in LUFS (default -14.0).")
    ap.add_argument("--lufs-tolerance", type=float, default=1.0, help="Allowed +/- LUFS tolerance around --target-lufs (default 1.0).")
    ap.add_argument("--max-true-peak", type=float, default=-1.0, help="Maximum allowed true peak in dBTP (default -1.0).")
    ap.add_argument("--max-static-sec", type=float, default=3.5, help="Flag raw frozen segments >= this duration (default 3.5s).")
    ap.add_argument("--max-dead-hold-sec", type=float, default=14.0, help="Warn on visually unchanged holds >= this duration (default 14.0s).")
    ap.add_argument("--skip-motion", action="store_true", help="Skip frozen-segment scan.")
    ap.add_argument("--skip-loudness", action="store_true", help="Skip loudness check.")
    args = ap.parse_args(argv)

    if bool(args.mp4) == bool(args.frames_dir):
        raise SystemExit("Provide exactly one of --mp4 (Gate B) or --frames-dir (Gate A).")

    if args.frames_dir:
        fdir = pathlib.Path(args.frames_dir)
        if not fdir.is_dir():
            raise SystemExit(f"Frames directory not found: {fdir}")
        if not args.manifest:
            raise SystemExit("--manifest is required with --frames-dir.")
        out_dir = pathlib.Path(args.out_dir or "qa/snap_audit")
        written = run_frames_dir_audit(
            fdir,
            pathlib.Path(args.manifest),
            out_dir,
            save_singles=args.save_singles,
            upscale=args.upscale,
        )
        print(json.dumps({"mode": "frames-dir", "frames_dir": str(fdir), "manifest_sheets": written, "all_ok": True}, indent=2))
        return 0

    mp4 = pathlib.Path(args.mp4)
    if not mp4.exists():
        raise SystemExit(f"MP4 not found: {mp4}")

    report: dict = {"mode": "mp4", "mp4": str(mp4), "probe": probe_mp4(mp4)}
    if not args.skip_loudness:
        report["loudness"] = measure_loudness(
            mp4,
            target_lufs=args.target_lufs,
            lufs_tolerance=args.lufs_tolerance,
            max_true_peak=args.max_true_peak,
        )
    if not args.skip_motion:
        report["motion"] = scan_motion_and_holds(
            mp4,
            max_static_sec=args.max_static_sec,
            max_dead_hold_sec=args.max_dead_hold_sec,
        )

    if args.timestamps:
        ts_list = [float(x) for x in args.timestamps.split(",")]
        crop_box = tuple(int(x) for x in args.crops.split(",")) if args.crops else None
        build_contact_sheet(
            mp4,
            ts_list,
            pathlib.Path(args.out_sheet) if args.out_sheet else None,
            crop_box,
            pathlib.Path(args.out_crops) if args.out_crops else None,
        )
        if args.out_sheet:
            report["out_sheet"] = args.out_sheet
        if args.out_crops:
            report["out_crops"] = args.out_crops

    if args.manifest:
        out_dir = pathlib.Path(args.out_dir or "qa/mp4_audit")
        report["manifest_sheets"] = run_manifest_audit(
            mp4,
            pathlib.Path(args.manifest),
            out_dir,
            save_singles=args.save_singles,
            upscale=args.upscale,
        )

    ok = report["probe"]["sync_ok"]
    if "loudness" in report:
        ok = ok and report["loudness"].get("ok", False)
    if "motion" in report:
        ok = ok and report["motion"].get("ok", False)
    report["all_ok"] = ok

    print(json.dumps(report, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
