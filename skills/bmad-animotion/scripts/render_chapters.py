#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Hardware-aware parallel HyperFrames chapter renderer and zero-reencode MP4 stitcher.

Reads auto-tuned machine defaults (`parallel_chapters`, `workers_per_chapter`, `use_gpu_encode`,
cached `hyperframes` binary) from `~/.local/share/bmad-animotion/config.json` with full CLI overrides.

Examples:
  uv run "{skill-root}/scripts/render_chapters.py" --project ./my-film
  uv run "{skill-root}/scripts/render_chapters.py" --project ./my-film --quality draft --fps 24 --json
  uv run "{skill-root}/scripts/render_chapters.py" --project ./my-film --chapters 4,7
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import pathlib
import subprocess
import sys
import time

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _env import SKILL_ROOT, ConfigError, detect_hardware_profile, load_config, resolve_hyperframes_cmd  # noqa: E402


def render_one_chapter(
    ch: dict,
    chapters_comp: pathlib.Path,
    chapters_out: pathlib.Path,
    hf_cmd: list[str],
    fps: int,
    quality: str,
    workers: int,
    use_gpu: bool,
    log_stream=sys.stdout,
) -> tuple[str, float]:
    t0 = time.monotonic()
    ch_id = ch["id"]
    ch_dir = chapters_comp / ch_id
    if not ch_dir.is_dir():
        raise FileNotFoundError(f"Chapter directory not found: {ch_dir}")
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
    print(f"[render] START {ch_id} ({ch['duration']:.2f}s @ {fps}fps, workers={workers}, gpu={use_gpu})", file=log_stream, flush=True)
    subprocess.check_call(cmd, stdout=log_stream, stderr=log_stream)
    elapsed = time.monotonic() - t0
    print(f"[render] DONE  {ch_id} in {elapsed:.1f}s -> {out_mp4.name}", file=log_stream, flush=True)
    return ch_id, elapsed


def stitch_final(
    project_dir: pathlib.Path,
    tl: dict,
    out_mp4: pathlib.Path,
    *,
    allow_silent: bool = False,
    log_stream=sys.stdout,
) -> bool:
    chapters_out = project_dir / "renders" / "chapters"
    concat_txt = chapters_out / "concat_list.txt"
    lines = []
    for ch in tl["chapters"]:
        p = chapters_out / f"{ch['id']}.mp4"
        if not p.exists():
            raise FileNotFoundError(f"Missing rendered chapter: {p}")
        escaped = p.resolve().as_posix().replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    concat_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")

    master_wav = project_dir / "audio" / "master_mix.wav"
    if not master_wav.exists() and not allow_silent:
        raise FileNotFoundError(
            f'Missing unified mastered audio {master_wav}. Run `uv run "{SKILL_ROOT}/scripts/build_audio.py" --project . --stage mix` first, '
            "or pass `--allow-silent` to intentionally stitch a mute MP4."
        )

    video_only = chapters_out / "_stitched_video.mp4"
    print("[stitch] Concatenating chapter video streams (zero re-encode)...", file=log_stream)
    subprocess.check_call(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-an", "-c:v", "copy", str(video_only)]
    )

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    muxed_audio = False
    if master_wav.exists():
        print(f"[stitch] Muxing unified mastered audio -> {out_mp4}", file=log_stream)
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
        muxed_audio = True
    else:
        video_only.replace(out_mp4)
    video_only.unlink(missing_ok=True)
    print(f"[stitch] FINAL MASTER COMPLETE -> {out_mp4}", file=log_stream)
    return muxed_audio


def main(argv: list[str] | None = None) -> int:
    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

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
    ap.add_argument("--allow-silent", action="store_true", help="Allow stitching a video-only MP4 if audio/master_mix.wav is absent.")
    ap.add_argument("--out", default="", help="Final stitched MP4 path (default: renders/<project>_final.mp4).")
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    project_dir = pathlib.Path(args.project).expanduser().resolve()
    tl_path = project_dir / "audio" / "timeline.json"
    if not tl_path.is_file():
        raise SystemExit(f'Missing {tl_path}; run `uv run "{SKILL_ROOT}/scripts/build_audio.py" --project .` first.')
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    fps = args.fps or int(tl.get("fps") or rd.get("stop_motion_fps", 24))
    use_gpu = (not args.no_gpu) and bool(rd.get("use_gpu_encode", False))
    hf_cmd = resolve_hyperframes_cmd(project_dir)

    chapters_comp = project_dir / "comp" / "chapters"
    chapters_out = project_dir / "renders" / "chapters"
    chapters_out.mkdir(parents=True, exist_ok=True)
    out_mp4 = pathlib.Path(args.out) if args.out else (project_dir / "renders" / f"{project_dir.name}_final.mp4")
    log_stream = sys.stderr if args.json else sys.stdout

    rendered: list[dict] = []
    if not args.stitch_only:
        wanted = {int(x.strip()) for x in args.chapters.split(",") if x.strip()} if args.chapters else {c["chapter"] for c in tl["chapters"]}
        targets = [c for c in tl["chapters"] if c["chapter"] in wanted]
        if not targets:
            raise SystemExit("No matching chapters found in timeline.json.")
        max_par = max(1, min(args.parallel_chapters, len(targets)))
        print(f"[render] Rendering {len(targets)} chapter(s) | parallel={max_par} x workers={args.workers} | fps={fps} | gpu={use_gpu}", file=log_stream)
        t_all = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_par) as pool:
            futs = [
                pool.submit(render_one_chapter, ch, chapters_comp, chapters_out, hf_cmd, fps, args.quality, args.workers, use_gpu, log_stream)
                for ch in targets
            ]
            for f in concurrent.futures.as_completed(futs):
                cid, secs = f.result()
                rendered.append({"chapter_id": cid, "elapsed_sec": round(secs, 2)})
        print(f"[render] All {len(targets)} chapter(s) rendered in {time.monotonic() - t_all:.1f}s", file=log_stream)

    muxed_audio = False
    stitched_path = None
    if not args.no_stitch:
        muxed_audio = stitch_final(project_dir, tl, out_mp4, allow_silent=args.allow_silent, log_stream=log_stream)
        stitched_path = str(out_mp4)

    if args.json:
        print(
            json.dumps(
                {
                    "project": str(project_dir),
                    "fps": fps,
                    "quality": args.quality,
                    "gpu": use_gpu,
                    "rendered": sorted(rendered, key=lambda x: x["chapter_id"]),
                    "stitched_mp4": stitched_path,
                    "muxed_audio": muxed_audio,
                },
                indent=2,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
