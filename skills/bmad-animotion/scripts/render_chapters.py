#!/usr/bin/env python3
"""
Hardware-aware parallel HyperFrames chapter renderer and zero-reencode MP4 stitcher.

Reads auto-tuned machine defaults (`parallel_chapters`, `workers_per_chapter`, `use_gpu_encode`,
cached `hyperframes` binary) from `~/.local/share/bmad-animotion/config.json` with full CLI overrides.

Examples:
  # Render all chapters in parallel using hardware-tuned settings + stitch final MP4:
  python3 <SKILL_DIR>/scripts/render_chapters.py --project ./my-film

  # Fast draft review render:
  python3 <SKILL_DIR>/scripts/render_chapters.py --project ./my-film --quality draft --fps 24

  # Re-render only chapters 4 and 7 and re-stitch:
  python3 <SKILL_DIR>/scripts/render_chapters.py --project ./my-film --chapters 4,7
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import pathlib
import subprocess
import time

from _env import detect_hardware_profile, load_config, resolve_hyperframes_cmd


def render_one_chapter(
    ch: dict,
    chapters_comp: pathlib.Path,
    chapters_out: pathlib.Path,
    hf_cmd: list[str],
    fps: int,
    quality: str,
    workers: int,
    use_gpu: bool,
) -> tuple[str, float]:
    t0 = time.monotonic()
    ch_id = ch["id"]
    ch_dir = chapters_comp / ch_id
    out_mp4 = chapters_out / f"{ch_id}.mp4"
    cmd = [
        *hf_cmd,
        "render",
        str(ch_dir),
        "-o",
        str(out_mp4),
        "-f",
        str(fps),
        "-q",
        quality,
        "--workers",
        str(workers),
        "--include-outside-files",
    ]
    if use_gpu:
        cmd.append("--gpu")
    print(f"[render] START {ch_id} ({ch['duration']:.2f}s @ {fps}fps, workers={workers}, gpu={use_gpu})", flush=True)
    subprocess.check_call(cmd)
    elapsed = time.monotonic() - t0
    print(f"[render] DONE  {ch_id} in {elapsed:.1f}s -> {out_mp4.name}", flush=True)
    return ch_id, elapsed


def stitch_final(project_dir: pathlib.Path, tl: dict, out_mp4: pathlib.Path) -> None:
    chapters_out = project_dir / "renders" / "chapters"
    concat_txt = chapters_out / "concat_list.txt"
    lines = []
    for ch in tl["chapters"]:
        p = chapters_out / f"{ch['id']}.mp4"
        if not p.exists():
            raise FileNotFoundError(f"Missing rendered chapter: {p}")
        lines.append(f"file '{p.resolve()}'")
    concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

    video_only = chapters_out / "_stitched_video.mp4"
    print("[stitch] Concatenating chapter video streams (zero re-encode)...")
    subprocess.check_call(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-an", "-c:v", "copy", str(video_only)]
    )

    master_wav = project_dir / "audio" / "master_mix.wav"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    if master_wav.exists():
        print(f"[stitch] Muxing unified mastered audio -> {out_mp4}")
        subprocess.check_call(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(video_only),
                "-i", str(master_wav),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart",
                "-shortest",
                str(out_mp4),
            ]
        )
    else:
        video_only.replace(out_mp4)
    video_only.unlink(missing_ok=True)
    print(f"[stitch] FINAL MASTER COMPLETE -> {out_mp4}")


def main() -> int:
    cfg = load_config()
    hw = cfg.get("hardware") or detect_hardware_profile()
    rd = hw.get("render_defaults") or {}

    ap = argparse.ArgumentParser(description="Render modular HyperFrames chapters in parallel and stitch final MP4.")
    ap.add_argument("--project", default=".", help="Project root directory.")
    ap.add_argument("--chapters", default="", help="Comma-separated chapter numbers (omit for all).")
    ap.add_argument("--fps", type=int, default=0, help="Override FPS (defaults to timeline.json fps or hardware default).")
    ap.add_argument("--quality", default="high", choices=["draft", "looks", "standard", "high", "delivery"])
    ap.add_argument("--parallel-chapters", type=int, default=int(rd.get("parallel_chapters", 1)))
    ap.add_argument("--workers", type=int, default=int(rd.get("workers_per_chapter", 6)))
    ap.add_argument("--no-gpu", action="store_true", help="Disable FFmpeg hardware encoding (--gpu).")
    ap.add_argument("--stitch-only", action="store_true", help="Skip rendering and stitch existing chapter MP4s.")
    ap.add_argument("--no-stitch", action="store_true", help="Render selected chapters without stitching.")
    ap.add_argument("--out", default="", help="Final stitched MP4 path (default: renders/<project>_final.mp4).")
    args = ap.parse_args()

    project_dir = pathlib.Path(args.project).expanduser().resolve()
    tl = json.loads((project_dir / "audio" / "timeline.json").read_text(encoding="utf-8"))
    fps = args.fps or int(tl.get("fps") or rd.get("stop_motion_fps", 24))
    use_gpu = (not args.no_gpu) and bool(rd.get("use_gpu_encode", False))
    hf_cmd = resolve_hyperframes_cmd(project_dir)

    chapters_comp = project_dir / "comp" / "chapters"
    chapters_out = project_dir / "renders" / "chapters"
    chapters_out.mkdir(parents=True, exist_ok=True)
    out_mp4 = pathlib.Path(args.out) if args.out else (project_dir / "renders" / f"{project_dir.name}_final.mp4")

    if not args.stitch_only:
        wanted = {int(x.strip()) for x in args.chapters.split(",") if x.strip()} if args.chapters else {c["chapter"] for c in tl["chapters"]}
        targets = [c for c in tl["chapters"] if c["chapter"] in wanted]
        if not targets:
            raise SystemExit("No matching chapters found in timeline.json.")
        max_par = max(1, min(args.parallel_chapters, len(targets)))
        print(f"[render] Rendering {len(targets)} chapter(s) | parallel={max_par} x workers={args.workers} | fps={fps} | gpu={use_gpu}")
        t_all = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_par) as pool:
            futs = [
                pool.submit(render_one_chapter, ch, chapters_comp, chapters_out, hf_cmd, fps, args.quality, args.workers, use_gpu)
                for ch in targets
            ]
            for f in concurrent.futures.as_completed(futs):
                f.result()
        print(f"[render] All {len(targets)} chapter(s) rendered in {time.monotonic() - t_all:.1f}s")

    if not args.no_stitch:
        stitch_final(project_dir, tl, out_mp4)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
