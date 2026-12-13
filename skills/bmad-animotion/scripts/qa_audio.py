#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26"]
# ///
"""
Pre-render audio & transcript integrity verifier for bmad-animotion.

Catches audio defects BEFORE rendering a single video frame:
  1. STT Back-Check: compares faster-whisper recognized words in timeline.json
     against intended script lines to catch TTS mispronunciations and clipped
     leading words before they reach captions or exposure sheets.
  2. Dialogue-over-Music Headroom (SNR): checks active-speech RMS vs music-bed
     RMS per chapter (must keep >= --min-snr-db headroom, default 12.0 dB).
  3. Cross-Chapter Loudness Consistency: verifies active speech loudness across
     chapters stays within --max-spread-db (default 2.5 dB) so chapter seams
     never jump abruptly in volume.

Example:
  uv run "{skill-root}/scripts/qa_audio.py" \
    --timeline audio/timeline.json \
    --chapters-dir audio/chapters
"""
from __future__ import annotations

import argparse
import difflib
import json
import pathlib
import re
import sys
import wave

sys.dont_write_bytecode = True

import numpy as np  # noqa: E402


def read_wav_mono(path: pathlib.Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sw == 2:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise RuntimeError(f"Unsupported WAV sample width {sw} in {path}")
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    return data, sr


def active_rms_db(samples: np.ndarray, sr: int, frame_ms: float = 50.0, top_pct: float = 70.0) -> float:
    hop = max(1, int(sr * frame_ms / 1000.0))
    n = len(samples) // hop
    if n <= 0:
        return -90.0
    frames = samples[: n * hop].reshape(n, hop)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    db = 20.0 * np.log10(rms)
    active = db[db > -50.0]
    if len(active) == 0:
        return -90.0
    return float(np.percentile(active, top_pct))


def norm_words(text: str) -> list[str]:
    clean = re.sub(r"[^a-z0-9'\s]", " ", text.lower())
    return [w for w in clean.split() if w]


def check_transcript(timeline: dict, min_ratio: float) -> dict:
    issues: list[dict] = []
    missing_words: list[str] = []
    checked = 0
    for ch in timeline.get("chapters", []):
        for cue in ch.get("cues", []):
            expected = cue.get("text") or cue.get("script_text") or ""
            if not expected:
                continue
            words = cue.get("words") or []
            if not words:
                missing_words.append(str(cue.get("id") or cue.get("stem") or "unknown"))
                continue
            checked += 1
            heard = " ".join(w.get("word", "").strip() for w in words).strip()
            ew = norm_words(expected)
            hw = norm_words(heard)
            ratio = difflib.SequenceMatcher(None, ew, hw).ratio()
            clipped_onset = bool(ew and hw and ew[0] != hw[0] and difflib.SequenceMatcher(None, ew[0], hw[0]).ratio() < 0.65)
            if ratio < min_ratio or clipped_onset:
                issues.append(
                    {
                        "stem": cue.get("id") or cue.get("stem"),
                        "chapter": ch.get("id") or ch.get("num"),
                        "similarity": round(ratio, 3),
                        "clipped_onset": clipped_onset,
                        "expected_head": " ".join(ew[:8]),
                        "heard_head": " ".join(hw[:8]),
                    }
                )
    ok = (checked > 0) and (len(missing_words) == 0) and (len(issues) == 0)
    return {
        "checked_cues": checked,
        "missing_words": missing_words,
        "flagged": issues,
        "ok": ok,
    }


def check_chapter_mixes(timeline: dict, chapters_dir: pathlib.Path, min_snr_db: float, max_spread_db: float) -> dict:
    results = []
    speech_levels = []
    snr_failures = []
    missing_chapters: list[str] = []
    chapters = timeline.get("chapters", [])

    for ch in chapters:
        cid = ch.get("id") or f"ch{int(ch.get('num', 0)):02d}"
        cands = list(chapters_dir.glob(f"{cid}*.wav"))
        if not cands:
            missing_chapters.append(cid)
            continue
        wav_path = sorted(cands)[0]
        samples, sr = read_wav_mono(wav_path)

        mask = np.zeros(len(samples), dtype=bool)
        for cue in ch.get("cues", []):
            s0 = int(max(0, float(cue.get("local_start", 0)) * sr))
            s1 = int(min(len(samples), float(cue.get("local_end", 0)) * sr))
            if s1 > s0:
                mask[s0:s1] = True

        speech_seg = samples[mask]
        bed_seg = samples[~mask]
        sp_db = active_rms_db(speech_seg, sr, top_pct=65.0) if len(speech_seg) > sr * 0.2 else -90.0
        bed_db = active_rms_db(bed_seg, sr, top_pct=65.0) if len(bed_seg) > sr * 0.5 else -90.0
        snr = round(sp_db - bed_db, 2) if bed_db > -80.0 else 99.0
        entry = {
            "chapter": cid,
            "wav": wav_path.name,
            "speech_db": round(sp_db, 2),
            "bed_db": round(bed_db, 2),
            "speech_over_bed_db": snr,
        }
        results.append(entry)
        if sp_db > -60.0:
            speech_levels.append(sp_db)
        if bed_db > -60.0 and snr < min_snr_db:
            snr_failures.append(entry)

    spread = round(max(speech_levels) - min(speech_levels), 2) if len(speech_levels) >= 2 else 0.0
    ok = (
        bool(results)
        and (len(missing_chapters) == 0)
        and (spread <= max_spread_db)
        and (len(snr_failures) == 0)
    )
    return {
        "chapters": results,
        "missing_chapters": missing_chapters,
        "speech_spread_db": spread,
        "spread_ok": spread <= max_spread_db,
        "snr_failures": snr_failures,
        "snr_ok": len(snr_failures) == 0,
        "ok": ok,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pre-render audio transcript, SNR, and chapter-loudness QA.")
    ap.add_argument("--timeline", required=True, help="Path to audio/timeline.json.")
    ap.add_argument("--chapters-dir", help="Optional directory containing per-chapter WAV mixes.")
    ap.add_argument("--min-transcript-sim", type=float, default=0.86, help="Minimum expected-vs-heard similarity (default 0.86).")
    ap.add_argument("--min-snr-db", type=float, default=12.0, help="Minimum speech-over-music headroom in dB (default 12.0).")
    ap.add_argument("--max-spread-db", type=float, default=2.5, help="Max speech RMS spread across chapters in dB (default 2.5).")
    args = ap.parse_args(argv)

    tl_path = pathlib.Path(args.timeline)
    if not tl_path.is_file():
        raise SystemExit(f"Timeline JSON not found: {tl_path}")
    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    report: dict = {"transcript": check_transcript(tl, args.min_transcript_sim)}
    ok = report["transcript"]["ok"]

    if args.chapters_dir:
        cdir = pathlib.Path(args.chapters_dir)
        if not cdir.is_dir():
            report["chapter_mix"] = {
                "ok": False,
                "error": f"chapters directory does not exist: {cdir}",
            }
            ok = False
        else:
            report["chapter_mix"] = check_chapter_mixes(tl, cdir, args.min_snr_db, args.max_spread_db)
            ok = ok and report["chapter_mix"]["ok"]

    report["all_ok"] = ok
    print(json.dumps(report, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
