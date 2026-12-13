#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Deterministic QA timestamp sampler for `bmad-animotion`.

Reads a potentially large `audio/timeline.json` and emits compact JSON listing:
  - `wide_samples`: start, midpoint, and near-end wide-plate timestamps for every chapter
  - `speech_samples`: per-chapter, per-speaker active speech timestamps covering every present
    viseme state (`closed`, `mid`, `wide`, `o`) plus an active blink moment (`isBlinkingAt`),
    returning both chapter-local (`local_ts`) and global MP4 (`ts`) timestamps.

Optional `--out qa/qa_targets.json` writes a starter manifest directly usable by `qa_inspect.py --manifest`
(add `crops` boxes for tight 2x face/joint/badge inspection).

Example:
  uv run "{skill-root}/scripts/sample_qa_timestamps.py" --timeline audio/timeline.json --out qa/qa_targets.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.dont_write_bytecode = True


def is_blinking_at(t: float, phase_offset: float = 0.0, period: float = 3.25) -> bool:
    cyc = ((t + phase_offset) % period + period) % period
    return cyc > (period - 0.14)


def find_blink_in_window(start: float, end: float, phase_offset: float = 0.0, period: float = 3.25) -> float | None:
    """Return a timestamp inside `[start, end]` where `isBlinkingAt` is true, or None."""
    if end <= start:
        return None
    k0 = int((start + phase_offset) // period) - 1
    k1 = int((end + phase_offset) // period) + 1
    for k in range(k0, k1 + 1):
        t_blink = (k + 1) * period - 0.07 - phase_offset
        if start <= t_blink <= end:
            return round(t_blink, 3)
    return None


def sample_timeline(
    timeline: dict,
    *,
    blink_period: float = 3.25,
    blink_phase: float = 0.0,
) -> dict:
    viseme_hz = float(timeline.get("viseme_hz") or 30.0)
    chapters = timeline.get("chapters") or []
    if not chapters:
        raise SystemExit("No chapters found in timeline JSON.")

    wide_samples: list[dict] = []
    speech_samples: list[dict] = []

    for ch in chapters:
        ch_id = ch["id"]
        g_start = float(ch.get("global_start", 0.0))
        dur = float(ch.get("duration", 0.0))
        for tag, frac in (("start", 0.15), ("mid", 0.50), ("late", 0.85)):
            lts = round(max(0.05, min(dur - 0.05, dur * frac)), 3) if dur > 0.2 else 0.0
            wide_samples.append(
                {
                    "chapter": ch_id,
                    "label": f"{ch_id}_{tag}",
                    "local_ts": lts,
                    "ts": round(g_start + lts, 3),
                }
            )

        by_speaker: dict[str, dict[str, dict]] = {}
        speaker_blink: dict[str, dict | None] = {}

        for cue in ch.get("cues") or []:
            spk = str(cue.get("speaker", "speaker"))
            by_speaker.setdefault(spk, {})
            speaker_blink.setdefault(spk, None)
            local_start = float(cue.get("local_start", 0.0))
            global_start = float(cue.get("global_start", g_start + local_start))
            cue_dur = float(cue.get("duration", 0.0))
            visemes = cue.get("visemes30") or []
            rms_vals = cue.get("rms30") or []

            # Record strongest/cleanest frame per viseme state across the speaker's cues in this chapter.
            for idx, v in enumerate(visemes):
                if v not in ("closed", "mid", "wide", "o"):
                    continue
                offset = (idx + 0.5) / viseme_hz
                amp = float(rms_vals[idx]) if idx < len(rms_vals) else 0.0
                prev = by_speaker[spk].get(v)
                better = prev is None or (amp < prev["rms"] if v == "closed" else amp > prev["rms"])
                if better:
                    by_speaker[spk][v] = {
                        "viseme": v,
                        "cue": cue.get("id"),
                        "local_ts": round(local_start + offset, 3),
                        "ts": round(global_start + offset, 3),
                        "rms": round(amp, 3),
                    }

            if speaker_blink[spk] is None:
                bt = find_blink_in_window(local_start, local_start + cue_dur, phase_offset=blink_phase, period=blink_period)
                if bt is not None:
                    speaker_blink[spk] = {
                        "viseme": "blink",
                        "cue": cue.get("id"),
                        "local_ts": bt,
                        "ts": round(g_start + bt, 3),
                    }

        for spk, states in sorted(by_speaker.items()):
            # Fallback blink timestamp anywhere in chapter if no blink landed inside dialogue.
            blink_entry = speaker_blink.get(spk)
            if blink_entry is None:
                bt = find_blink_in_window(0.0, dur, phase_offset=blink_phase, period=blink_period)
                if bt is not None:
                    blink_entry = {"viseme": "blink", "cue": None, "local_ts": bt, "ts": round(g_start + bt, 3)}
            ordered_states = [states[k] for k in ("closed", "mid", "wide", "o") if k in states]
            if blink_entry is not None:
                ordered_states.append(blink_entry)
            speech_samples.append(
                {
                    "chapter": ch_id,
                    "speaker": spk,
                    "states": ordered_states,
                    "missing_visemes": [k for k in ("closed", "mid", "wide", "o") if k not in states],
                }
            )

    return {
        "fps": timeline.get("fps", 24),
        "viseme_hz": viseme_hz,
        "wide_samples": wide_samples,
        "speech_samples": speech_samples,
        "crops": [],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sample active viseme, blink, and wide-plate QA timestamps from timeline.json.")
    ap.add_argument("--timeline", required=True, help="Path to audio/timeline.json.")
    ap.add_argument("--out", default="", help="Optional output path for starter qa_targets.json manifest.")
    ap.add_argument("--blink-period", type=float, default=3.25, help="Blink period in seconds matching rigs.js (default 3.25).")
    ap.add_argument("--blink-phase", type=float, default=0.0, help="Blink phase offset in seconds (default 0.0).")
    args = ap.parse_args(argv)

    tl_path = pathlib.Path(args.timeline)
    if not tl_path.is_file():
        raise SystemExit(f"Timeline JSON not found: {tl_path}")
    timeline = json.loads(tl_path.read_text(encoding="utf-8"))
    result = sample_timeline(timeline, blink_period=args.blink_period, blink_phase=args.blink_phase)

    if args.out:
        out_path = pathlib.Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
