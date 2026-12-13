#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Deterministic Gate A batch snapshot capturer for `bmad-animotion`.

Reads unique `(chapter, local_ts)` targets from `qa/qa_targets.json` (`wide_samples` and `crops`)
and invokes `hyperframes snapshot <chapter_dir> --at <csv> --no-end --keep -o <out_dir>/<chapter>`
once per chapter so `scripts/qa_inspect.py --frames-dir` resolves every snapshot cleanly.

Example:
  uv run "{skill-root}/scripts/capture_snapshots.py" \
    --project . --manifest qa/qa_targets.json --out-dir qa/snapshots --json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
from typing import Any

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _env import ConfigError, resolve_hyperframes_cmd  # noqa: E402


def _format_ts_arg(ts: float) -> str:
    s = f"{round(ts, 3):.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def collect_chapter_targets(spec: dict[str, Any]) -> dict[str, list[float]]:
    """Deduplicate and sort `(chapter, local_ts)` targets across `wide_samples` and `crops`."""
    grouped: dict[str, dict[str, float]] = {}
    for bucket in ("wide_samples", "crops"):
        for item in spec.get(bucket, []) or []:
            ch = str(item.get("chapter") or "").strip()
            if not ch:
                raise SystemExit(
                    f"Entry in '{bucket}' is missing 'chapter' required for per-chapter Gate A snapshots: {item}"
                )
            if "local_ts" in item:
                ts = float(item["local_ts"])
            elif "ts" in item:
                ts = float(item["ts"])
            else:
                raise SystemExit(f"Entry in '{bucket}' is missing 'local_ts' or 'ts': {item}")
            key = _format_ts_arg(ts)
            grouped.setdefault(ch, {})[key] = round(ts, 3)
    return {ch: sorted(vals.values()) for ch, vals in sorted(grouped.items())}


def build_snapshot_plan(
    project_dir: pathlib.Path,
    spec: dict[str, Any],
    out_dir: pathlib.Path,
    hf_cmd: list[str],
    *,
    timeout_ms: int = 45000,
) -> list[dict[str, Any]]:
    targets = collect_chapter_targets(spec)
    if not targets:
        raise SystemExit("Manifest has no chapter timestamps in 'wide_samples' or 'crops'.")
    plan: list[dict[str, Any]] = []
    for ch, timestamps in targets.items():
        ch_dir = project_dir / "comp" / "chapters" / ch
        ch_out = out_dir / ch
        ts_strs = [_format_ts_arg(t) for t in timestamps]
        cmd = [
            *hf_cmd,
            "snapshot",
            str(ch_dir),
            "--at",
            ",".join(ts_strs),
            "--no-end",
            "--keep",
            "--timeout",
            str(timeout_ms),
            "-o",
            str(ch_out),
            "--json",
        ]
        expected_files = [str(ch_out / f"at-{s}s.png") for s in ts_strs]
        plan.append(
            {
                "chapter": ch,
                "chapter_dir": str(ch_dir),
                "out_dir": str(ch_out),
                "timestamps": timestamps,
                "expected_files": expected_files,
                "cmd": cmd,
            }
        )
    return plan


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Capture Gate A pre-render chapter snapshots from a qa_targets.json manifest.")
    ap.add_argument("--project", default=".", help="Project root directory.")
    ap.add_argument("--manifest", default="qa/qa_targets.json", help="Path to qa_targets.json.")
    ap.add_argument("--out-dir", default="qa/snapshots", help="Root directory for captured per-chapter PNGs.")
    ap.add_argument("--timeout", type=int, default=45000, help="Per-chapter HyperFrames snapshot timeout in ms (default 45000).")
    ap.add_argument("--dry-run", action="store_true", help="Print the deduplicated per-chapter capture plan without running HyperFrames.")
    ap.add_argument("--json", action="store_true", help="Emit structured JSON summary on stdout.")
    args = ap.parse_args(argv)

    project_dir = pathlib.Path(args.project).expanduser().resolve()
    manifest_path = pathlib.Path(args.manifest)
    if not manifest_path.is_absolute():
        manifest_path = (project_dir / manifest_path).resolve()
    if not manifest_path.is_file():
        raise SystemExit(f"Manifest not found: {manifest_path}")

    out_dir = pathlib.Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = (project_dir / out_dir).resolve()

    try:
        hf_cmd = resolve_hyperframes_cmd(project_dir)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    spec = json.loads(manifest_path.read_text(encoding="utf-8"))
    plan = build_snapshot_plan(project_dir, spec, out_dir, hf_cmd, timeout_ms=args.timeout)

    if not args.dry_run:
        log_stream = sys.stderr if args.json else sys.stdout
        for step in plan:
            ch_dir = pathlib.Path(step["chapter_dir"])
            if not ch_dir.is_dir():
                raise SystemExit(f"Chapter directory not found: {ch_dir}")
            pathlib.Path(step["out_dir"]).mkdir(parents=True, exist_ok=True)
            print(
                f"[snapshot] {step['chapter']} ({len(step['timestamps'])} frame(s)) -> {step['out_dir']}",
                file=log_stream,
                flush=True,
            )
            subprocess.check_call(step["cmd"], stdout=log_stream, stderr=log_stream)

    report = {
        "project": str(project_dir),
        "manifest": str(manifest_path),
        "out_dir": str(out_dir),
        "dry_run": bool(args.dry_run),
        "chapters": plan,
        "total_frames": sum(len(s["timestamps"]) for s in plan),
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        mode = "Planned" if args.dry_run else "Captured"
        print(f"{mode} {report['total_frames']} snapshot(s) across {len(plan)} chapter(s) -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
