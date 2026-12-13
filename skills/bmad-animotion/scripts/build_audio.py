#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "numpy>=1.26",
#   "soundfile>=0.12",
#   "faster-whisper>=1.0",
#   "mlx-audio; sys_platform == 'darwin' and platform_machine == 'arm64'",
#   "misaki[en]; sys_platform == 'darwin' and platform_machine == 'arm64'",
#   "num2words; sys_platform == 'darwin' and platform_machine == 'arm64'",
#   "phonemizer-fork; sys_platform == 'darwin' and platform_machine == 'arm64'",
#   "kokoro>=0.9; sys_platform != 'darwin' or platform_machine != 'arm64'",
# ]
# ///
"""
Portable, cross-platform Audio-First Dialogue, Alignment, Foley, Score Mixing & One-Command
Voice-Swap Engine for `bmad-animotion`.

Script format (`script.md`):
  ## Chapter 1: Chapter Title
  - `00_narrator` [warm]: First spoken line here.
  - `01_sidekick` [curious]: Reply line here.

Modes:
  1. Initial $0 local scratch build (Apple Silicon MLX Kokoro or cross-platform PyTorch Kokoro + faster-whisper + unified -14 LUFS mix):
       uv run "{skill-root}/scripts/build_audio.py" --project ./my-film --stage all
  2. Seamless final master voice swap (after dropping recorded WAVs into `audio/stems/00_*.wav`):
       uv run "{skill-root}/scripts/build_audio.py" --project ./my-film --stage align,mix

Never overwrites existing stem WAVs unless `--force-tts` is explicitly passed.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import platform
import re
import subprocess
import sys
from typing import Any

sys.dont_write_bytecode = True

try:
    import numpy as np  # noqa: E402
    import soundfile as sf  # noqa: E402
except ImportError:  # pragma: no cover - allows stdlib-only `--stats` and unit tests
    np = None  # type: ignore[assignment]
    sf = None  # type: ignore[assignment]

SR_OUT = 48000
VISEME_HZ = 30
VALID_STAGES = frozenset({"tts", "align", "mix", "all"})


def _default_tts_backend() -> str:
    if platform.system() == "Darwin" and platform.machine().lower() in ("arm64", "aarch64"):
        return "mlx"
    return "kokoro"


def load_audio_config(project_dir: pathlib.Path, cfg_path: str | None) -> dict[str, Any]:
    if cfg_path:
        path = pathlib.Path(cfg_path).expanduser()
        if not path.is_file():
            raise SystemExit(f"Audio config not found: {path}")
        return json.loads(path.read_text(encoding="utf-8"))
    path = project_dir / "audio_config.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def compute_script_stats(cues: list[dict], chapters_meta: dict[int, dict]) -> dict[str, Any]:
    """Deterministically count spoken words per chapter and estimate 130–150 WPM duration bounds."""
    by_ch: dict[int, list[dict]] = {}
    for cue in cues:
        by_ch.setdefault(int(cue["chapter"]), []).append(cue)

    chapter_rows: list[dict[str, Any]] = []
    total_words = 0
    for ch_num in sorted(chapters_meta):
        meta = chapters_meta[ch_num]
        ch_cues = by_ch.get(ch_num, [])
        words = sum(len(re.findall(r"[A-Za-z0-9']+", c.get("tts_text") or c.get("text") or "")) for c in ch_cues)
        total_words += words
        pad = float(meta.get("intro_pad", 2.0)) + float(meta.get("outro_pad", 1.6))
        chapter_rows.append(
            {
                "chapter": ch_num,
                "id": meta["id"],
                "title": meta["title"],
                "cues": len(ch_cues),
                "spoken_words": words,
                "est_sec_150wpm": round(words / 2.5 + pad, 1),
                "est_sec_130wpm": round(words / (130.0 / 60.0) + pad, 1),
            }
        )
    return {
        "chapters": chapter_rows,
        "total_cues": len(cues),
        "total_words": total_words,
        "est_sec_150wpm": round(sum(r["est_sec_150wpm"] for r in chapter_rows), 1),
        "est_sec_130wpm": round(sum(r["est_sec_130wpm"] for r in chapter_rows), 1),
    }


def normalize_for_tts(text: str, custom_pronunciations: dict[str, str] | None = None) -> str:
    s = text.replace("_", "").replace("`", "")
    if custom_pronunciations:
        for pat, rep in custom_pronunciations.items():
            s = re.sub(pat, rep, s)
    return s.strip()


def parse_script(script_md: pathlib.Path, cfg: dict[str, Any]) -> tuple[list[dict], dict[int, dict]]:
    raw = script_md.read_text(encoding="utf-8")
    parts = re.split(r"^## Chapter (\d+):\s*(.+?)\s*$", raw, flags=re.M)
    pron = cfg.get("pronunciations") or {}
    ch_overrides = {int(k): v for k, v in (cfg.get("chapters") or {}).items()}

    chapters_meta: dict[int, dict] = {}
    cues: list[dict] = []
    for i in range(1, len(parts), 3):
        ch_num = int(parts[i])
        ch_title = re.sub(r"\s*\([^)]*\)\s*$", "", parts[i + 1]).strip()
        body = parts[i + 2]
        slug = re.sub(r"[^a-z0-9]+", "_", ch_title.lower()).strip("_")[:28] or f"chapter_{ch_num:02d}"
        ov = ch_overrides.get(ch_num, {})
        ch_id = ov.get("id") or f"ch{ch_num:02d}_{slug}"
        chapters_meta[ch_num] = {
            "id": ch_id,
            "title": ov.get("title") or ch_title,
            "intro_pad": float(ov.get("intro_pad", 2.0)),
            "outro_pad": float(ov.get("outro_pad", 1.6)),
        }
        for m in re.finditer(r"^- `(\d+_[a-zA-Z0-9_]+)`(?:\s*\[([^\]]*)\])?:\s*(.+)$", body, flags=re.M):
            stem_id = m.group(1)
            direction = (m.group(2) or "").strip()
            text = m.group(3).strip()
            speaker = stem_id.split("_", 1)[1].lower()
            cues.append(
                {
                    "id": stem_id,
                    "chapter": ch_num,
                    "chapter_id": ch_id,
                    "speaker": speaker,
                    "direction": direction,
                    "text": text,
                    "tts_text": normalize_for_tts(text, pron),
                    "wav": f"audio/stems/{stem_id}.wav",
                }
            )
    if not cues:
        raise RuntimeError(f"No cues found in {script_md}. Expected lines like: - `00_narrator`: Hello world.")
    return cues, chapters_meta


def _read_wav_resampled(wav_path: pathlib.Path, *, channels: int) -> np.ndarray:
    """Read a WAV file at SR_OUT (48 kHz), resampling via FFmpeg when input sample rate differs."""
    data, sr = sf.read(str(wav_path), dtype="float32")
    if sr != SR_OUT:
        tmp = wav_path.with_suffix(".48k_tmp.wav")
        try:
            subprocess.check_call(
                ["ffmpeg", "-y", "-v", "error", "-i", str(wav_path), "-ar", str(SR_OUT), "-ac", str(channels), str(tmp)]
            )
            data, _ = sf.read(str(tmp), dtype="float32")
        finally:
            tmp.unlink(missing_ok=True)
    if channels == 1:
        if data.ndim > 1:
            data = data.mean(axis=1)
    else:
        if data.ndim == 1:
            data = np.stack([data, data], axis=1)
        elif data.shape[1] > 2:
            data = data[:, :2]
    return data.astype(np.float32)


def _postprocess_stem(audio: np.ndarray, sr: int, out_wav: pathlib.Path) -> float:
    """Gentle onset-preserving trim + 48kHz mono PCM16 normalization (never clips soft consonants)."""
    peak = float(np.max(np.abs(audio))) + 1e-8
    mask = np.abs(audio) > peak * 0.0015
    if mask.any():
        i0 = max(0, int(np.argmax(mask)) - int(0.09 * sr))
        i1 = min(len(audio), len(mask) - int(np.argmax(mask[::-1])) + int(0.08 * sr))
        audio = audio[i0:i1]
    audio = audio / (float(np.max(np.abs(audio))) + 1e-8) * 0.84
    tmp = out_wav.with_suffix(".tmp_raw.wav")
    sf.write(str(tmp), audio.astype(np.float32), sr, subtype="PCM_16")
    try:
        subprocess.check_call(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(tmp),
                "-af", "highpass=f=75,loudnorm=I=-16:TP=-1.5:LRA=9",
                "-ar", str(SR_OUT), "-ac", "1", "-c:a", "pcm_s16le", str(out_wav),
            ]
        )
    finally:
        tmp.unlink(missing_ok=True)
    return len(sf.read(str(out_wav))[0]) / float(SR_OUT)


def generate_scratch_tts(
    project_dir: pathlib.Path,
    cues: list[dict],
    cfg: dict[str, Any],
    backend: str,
    force: bool = False,
    only_stems: set[str] | None = None,
    log_stream=sys.stdout,
) -> list[str]:
    stems_dir = project_dir / "audio" / "stems"
    stems_dir.mkdir(parents=True, exist_ok=True)
    known_ids = {c["id"] for c in cues}
    if only_stems:
        unknown = sorted(only_stems - known_ids)
        if unknown:
            raise SystemExit(f"Unknown --only-stems ID(s): {', '.join(unknown)}. Available: {', '.join(sorted(known_ids))}")
        needed = [c for c in cues if c["id"] in only_stems]
    else:
        needed = [c for c in cues if force or not (project_dir / c["wav"]).exists()]
    if not needed:
        print(f"[tts] All {len(cues)} stems exist (preserving existing/master WAVs).", file=log_stream)
        return []

    voices_cfg = cfg.get("voices") or {}
    default_voice = {"voice": "af_heart", "lang_code": "a", "speed": 1.05}
    generated: list[str] = []

    if backend == "mlx":
        from mlx_audio.tts.utils import load_model

        print(f"[tts:mlx] Loading mlx-community/Kokoro-82M-bf16 for {len(needed)} stems...", file=log_stream)
        model = load_model("mlx-community/Kokoro-82M-bf16")
        for idx, cue in enumerate(needed, 1):
            vcfg = {**default_voice, **voices_cfg.get(cue["speaker"], {})}
            chunks = []
            sr = 24000
            for res in model.generate(
                text=cue["tts_text"],
                voice=vcfg["voice"],
                speed=float(vcfg["speed"]),
                lang_code=vcfg["lang_code"],
            ):
                chunks.append(np.asarray(res.audio, dtype=np.float32).reshape(-1))
                sr = getattr(res, "sample_rate", 24000) or 24000
            dur = _postprocess_stem(np.concatenate(chunks), sr, project_dir / cue["wav"])
            generated.append(cue["id"])
            print(f"  [{idx:02d}/{len(needed):02d}] {cue['id']} ({dur:.2f}s)", file=log_stream)
    else:
        from kokoro import KPipeline

        print(f"[tts:kokoro] Loading cross-platform Kokoro KPipeline for {len(needed)} stems...", file=log_stream)
        pipes: dict[str, Any] = {}
        for idx, cue in enumerate(needed, 1):
            vcfg = {**default_voice, **voices_cfg.get(cue["speaker"], {})}
            lc = vcfg["lang_code"]
            if lc not in pipes:
                pipes[lc] = KPipeline(lang_code=lc)
            chunks = [
                np.asarray(audio, dtype=np.float32).reshape(-1)
                for _, _, audio in pipes[lc](cue["tts_text"], voice=vcfg["voice"], speed=float(vcfg["speed"]))
            ]
            dur = _postprocess_stem(np.concatenate(chunks), 24000, project_dir / cue["wav"])
            generated.append(cue["id"])
            print(f"  [{idx:02d}/{len(needed):02d}] {cue['id']} ({dur:.2f}s)", file=log_stream)
    return generated


def compute_rms_and_visemes(
    wav_path: pathlib.Path, words: list[dict], sample_hz: int = VISEME_HZ
) -> tuple[float, list[float], list[str]]:
    """Compute normalized RMS and vowel-aware visemes at `sample_hz` (always 30 Hz for `rms30`/`visemes30`)."""
    data, sr = sf.read(str(wav_path), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    dur = len(data) / float(sr)
    n_frames = max(1, int(math.ceil(dur * sample_hz)))
    hop = sr / float(sample_hz)
    raw_rms = []
    for f in range(n_frames):
        s0 = int(f * hop)
        s1 = min(len(data), max(s0 + 1, int((f + 1) * hop)))
        seg = data[s0:s1]
        raw_rms.append(float(np.sqrt(np.mean(seg * seg) + 1e-12)))
    arr = np.asarray(raw_rms, dtype=np.float32)
    nonzero = arr[arr > 1e-4]
    p95 = float(np.percentile(nonzero, 95)) if len(nonzero) > 4 else (float(arr.max()) + 1e-6)
    norm = np.clip(arr / max(p95, 1e-5), 0.0, 1.0)

    o_vowels = set("ouwy")
    wide_vowels = set("aei")
    visemes: list[str] = []
    for f in range(n_frames):
        t = (f + 0.5) / sample_hz
        amp = float(norm[f])
        if amp < 0.14:
            visemes.append("closed")
            continue
        w_text = ""
        for w in words:
            if w["start"] - 0.02 <= t <= w["end"] + 0.02:
                w_text = w["word"].lower()
                break
        has_o = any(ch in o_vowels for ch in w_text)
        has_wide = any(ch in wide_vowels for ch in w_text)
        if amp > 0.62:
            visemes.append("o" if (has_o and not has_wide) or any(k in w_text for k in ("oo", "oh", "ow", "go")) else "wide")
        elif amp > 0.34:
            visemes.append("o" if (has_o and not has_wide) else "mid")
        else:
            visemes.append("mid")
    return round(dur, 4), [round(float(x), 3) for x in norm], visemes


def align_and_build_timeline(
    project_dir: pathlib.Path,
    cues: list[dict],
    chapters_meta: dict[int, dict],
    cfg: dict[str, Any],
    fps: int,
    log_stream=sys.stdout,
) -> dict[str, Any]:
    from faster_whisper import WhisperModel

    print("[align] Loading faster-whisper base.en for exact word timestamps...", file=log_stream)
    wmodel = WhisperModel("base.en", device="cpu", compute_type="int8")

    by_chapter: dict[int, list[dict]] = {ch: [] for ch in sorted(chapters_meta)}
    for cue in cues:
        wav_path = project_dir / cue["wav"]
        if not wav_path.exists():
            raise FileNotFoundError(f"Missing stem WAV: {wav_path}")
        raw_audio, raw_sr = sf.read(str(wav_path), dtype="float32")
        if raw_audio.ndim > 1:
            raw_audio = raw_audio.mean(axis=1)
        if raw_sr == 48000:
            audio_16k = raw_audio[::3].astype(np.float32)
        elif raw_sr != 16000:
            n_out = max(1, int(round(len(raw_audio) * 16000.0 / raw_sr)))
            audio_16k = np.interp(
                np.linspace(0.0, 1.0, n_out, endpoint=False),
                np.linspace(0.0, 1.0, len(raw_audio), endpoint=False),
                raw_audio,
            ).astype(np.float32)
        else:
            audio_16k = raw_audio.astype(np.float32)
        segments, _ = wmodel.transcribe(audio_16k, word_timestamps=True, language="en")
        words, heard = [], []
        for seg in segments:
            heard.append(seg.text.strip())
            if seg.words:
                for w in seg.words:
                    words.append({"word": w.word.strip(), "start": round(float(w.start), 3), "end": round(float(w.end), 3)})
        # Always compute rms30/visemes30 at 30 Hz so keys stay truthful regardless of video fps (24/30/60).
        dur, rms, visemes = compute_rms_and_visemes(wav_path, words, sample_hz=VISEME_HZ)
        entry = dict(cue)
        entry.update({"duration": dur, "heard_text": " ".join(heard).strip(), "words": words, "rms30": rms, "visemes30": visemes})
        by_chapter[cue["chapter"]].append(entry)

    extra_pauses = cfg.get("extra_pause_after") or {}
    chapters_out = []
    all_cues = []
    global_cursor = 0.0

    for ch_num in sorted(chapters_meta):
        meta = chapters_meta[ch_num]
        local_cursor = meta["intro_pad"]
        ch_cues = []
        items = by_chapter[ch_num]
        for idx, item in enumerate(items):
            c = dict(item)
            c["local_start"] = round(local_cursor, 4)
            c["local_end"] = round(local_cursor + c["duration"], 4)
            c["global_start"] = round(global_cursor + local_cursor, 4)
            c["global_end"] = round(global_cursor + local_cursor + c["duration"], 4)
            ch_cues.append(c)
            all_cues.append(c)
            gap = 0.36 if (idx + 1 < len(items) and items[idx + 1]["speaker"] != c["speaker"]) else 0.48
            gap += float(extra_pauses.get(c["id"], 0.0))
            local_cursor += c["duration"] + gap
        ch_dur = round(math.ceil((local_cursor + meta["outro_pad"]) * fps) / fps, 4)
        chapters_out.append(
            {
                "chapter": ch_num,
                "id": meta["id"],
                "title": meta["title"],
                "global_start": round(global_cursor, 4),
                "duration": ch_dur,
                "global_end": round(global_cursor + ch_dur, 4),
                "frames": int(round(ch_dur * fps)),
                "audio_wav": f"audio/chapters/{meta['id']}_mix.wav",
                "cues": ch_cues,
            }
        )
        global_cursor = round(global_cursor + ch_dur, 4)
        print(f"  Ch{ch_num} ({meta['id']}): {len(ch_cues)} cues -> {ch_dur:.2f}s ({int(round(ch_dur * fps))} frames)", file=log_stream)

    timeline = {
        "title": cfg.get("title") or project_dir.name,
        "fps": fps,
        "viseme_hz": VISEME_HZ,
        "sample_rate": SR_OUT,
        "total_duration": global_cursor,
        "total_frames": int(round(global_cursor * fps)),
        "chapters": chapters_out,
        "cues": all_cues,
    }
    out_json = project_dir / "audio" / "timeline.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(timeline, indent=2) + "\n", encoding="utf-8")
    print(f"[align] Wrote {out_json} ({global_cursor:.2f}s total)", file=log_stream)
    return timeline


def two_pass_loudnorm(in_wav: pathlib.Path, out_wav: pathlib.Path, target_lufs: float = -14.0, tp: float = -1.6) -> None:
    p1 = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(in_wav), "-af", f"loudnorm=I={target_lufs}:TP={tp}:LRA=11:print_format=json", "-f", "null", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=True,
    )
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stdout, re.S)
    if not m:
        raise RuntimeError(f"loudnorm pass 1 JSON missing for {in_wav}")
    st = json.loads(m.group(0))
    af2 = (
        f"loudnorm=I={target_lufs}:TP={tp}:LRA=11:linear=true:"
        f"measured_I={st['input_i']}:measured_LRA={st['input_lra']}:"
        f"measured_TP={st['input_tp']}:measured_thresh={st['input_thresh']}:offset={st['target_offset']}"
    )
    subprocess.check_call(
        ["ffmpeg", "-y", "-v", "error", "-i", str(in_wav), "-af", af2, "-ar", str(SR_OUT), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)]
    )


def validate_foley_plan(foley_plan: list[dict], timeline: dict[str, Any], sfx_bank: dict[str, np.ndarray]) -> None:
    """Fail non-zero if foley_plan references unknown chapters, cues, or missing SFX WAVs."""
    chapters_by_num = {ch["chapter"]: {c["id"] for c in ch["cues"]} for ch in timeline["chapters"]}
    errors: list[str] = []
    for idx, hit in enumerate(foley_plan):
        ch_num = hit.get("chapter")
        cue_id = hit.get("cue")
        sfx_name = hit.get("sfx")
        if ch_num not in chapters_by_num:
            errors.append(f"foley_plan[{idx}]: unknown chapter {ch_num!r}")
        elif cue_id not in chapters_by_num[ch_num]:
            errors.append(f"foley_plan[{idx}]: cue {cue_id!r} not found in chapter {ch_num}")
        if sfx_name not in sfx_bank:
            errors.append(f"foley_plan[{idx}]: SFX '{sfx_name}.wav' not found in audio/sfx/")
    if errors:
        raise SystemExit("Invalid foley_plan:\n  - " + "\n  - ".join(errors))


def mix_all_chapters(project_dir: pathlib.Path, timeline: dict[str, Any], cfg: dict[str, Any], log_stream=sys.stdout) -> list[str]:
    audio_dir = project_dir / "audio"
    ch_audio_dir = audio_dir / "chapters"
    ch_audio_dir.mkdir(parents=True, exist_ok=True)
    music_files = sorted((audio_dir / "music").glob("*.wav")) if (audio_dir / "music").exists() else []

    total_samples = int(math.ceil((timeline["total_duration"] + 30.0) * SR_OUT))
    if music_files:
        chunks = []
        for mf in music_files:
            md = _read_wav_resampled(mf, channels=2)
            rms = float(np.sqrt(np.mean(md * md) + 1e-12))
            chunks.append(md * (0.042 / max(rms, 1e-5)))
        long_bed = chunks[0]
        for nxt in chunks[1:]:
            xf = min(int(3.0 * SR_OUT), len(long_bed) // 4, len(nxt) // 4)
            w = np.linspace(0, 1, xf, dtype=np.float32)[:, None]
            long_bed = np.vstack([long_bed[:-xf], long_bed[-xf:] * (1 - w) + nxt[:xf] * w, nxt[xf:]])
        while len(long_bed) < total_samples:
            xf = min(int(4.0 * SR_OUT), len(long_bed) // 4)
            w = np.linspace(0, 1, xf, dtype=np.float32)[:, None]
            long_bed = np.vstack([long_bed[:-xf], long_bed[-xf:] * (1 - w) + long_bed[:xf] * w, long_bed[xf:]])
    else:
        long_bed = np.zeros((total_samples, 2), dtype=np.float32)

    sfx_bank: dict[str, np.ndarray] = {}
    if (audio_dir / "sfx").exists():
        for sp in sorted((audio_dir / "sfx").glob("*.wav")):
            sfx_bank[sp.stem] = _read_wav_resampled(sp, channels=2)

    pan_map = cfg.get("speaker_pan") or {}
    foley_plan = cfg.get("foley_plan") or []
    validate_foley_plan(foley_plan, timeline, sfx_bank)
    full_unmastered = []

    for ch in timeline["chapters"]:
        ch_num = ch["chapter"]
        n_samp = int(round(ch["duration"] * SR_OUT))
        g0 = int(round(ch["global_start"] * SR_OUT))
        music = long_bed[g0 : g0 + n_samp].copy()
        if len(music) < n_samp:
            music = np.pad(music, ((0, n_samp - len(music)), (0, 0)))

        dialogue = np.zeros((n_samp, 2), dtype=np.float32)
        speech_mask = np.zeros(n_samp, dtype=np.float32)
        for cue in ch["cues"]:
            sd = _read_wav_resampled(project_dir / cue["wav"], channels=1)
            pan = float(pan_map.get(cue["speaker"], 0.0))
            gl, gr = math.sqrt(0.5 * (1.0 - pan)), math.sqrt(0.5 * (1.0 + pan))
            i0 = int(round(cue["local_start"] * SR_OUT))
            i1 = min(n_samp, i0 + len(sd))
            if i1 > i0:
                seg = sd[: i1 - i0] * 0.92
                dialogue[i0:i1, 0] += seg * gl
                dialogue[i0:i1, 1] += seg * gr
                speech_mask[i0:i1] = 1.0

        dilated = np.clip(np.convolve(speech_mask, np.ones(int(1.6 * SR_OUT), dtype=np.float32), mode="same"), 0.0, 1.0)
        smooth_sp = np.convolve(dilated, np.ones(int(0.8 * SR_OUT), dtype=np.float32) / int(0.8 * SR_OUT), mode="same")
        duck = 0.25 + (0.38 - 0.25) * (1.0 - np.clip(smooth_sp, 0.0, 1.0))
        if ch_num == timeline["chapters"][0]["chapter"]:
            fi = min(n_samp, int(1.5 * SR_OUT))
            duck[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)
        if ch_num == timeline["chapters"][-1]["chapter"]:
            fo = min(n_samp, int(2.8 * SR_OUT))
            duck[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)
        music *= duck[:, None]

        foley = np.zeros((n_samp, 2), dtype=np.float32)
        cue_map = {c["id"]: c for c in ch["cues"]}
        for hit in foley_plan:
            if hit.get("chapter") != ch_num:
                continue
            t_hit = cue_map[hit["cue"]]["local_end"] + float(hit.get("offset", 0.0))
            i0 = int(round(t_hit * SR_OUT))
            sd = sfx_bank[hit["sfx"]]
            i1 = min(n_samp, i0 + len(sd))
            if i0 >= 0 and i1 > i0:
                foley[i0:i1] += sd[: i1 - i0] * float(hit.get("gain", 0.35))

        full_unmastered.append((ch["id"], ch["duration"], n_samp, np.clip(dialogue + music + foley, -0.98, 0.98)))

    full_raw = audio_dir / "master_mix_raw.wav"
    full_out = audio_dir / "master_mix.wav"
    sf.write(str(full_raw), np.vstack([x[3] for x in full_unmastered]), SR_OUT, subtype="PCM_16")
    target_lufs = float(cfg.get("target_lufs", -14.0))
    try:
        two_pass_loudnorm(full_raw, full_out, target_lufs=target_lufs, tp=-1.6)
    finally:
        full_raw.unlink(missing_ok=True)
    mastered, _ = sf.read(str(full_out), dtype="float32")
    print(f"[mix] Unified master -> {full_out} ({len(mastered)/SR_OUT:.2f}s at {target_lufs} LUFS)", file=log_stream)

    chapter_wavs: list[str] = []
    cursor = 0
    for ch_id, ch_dur, n_samp, _ in full_unmastered:
        seg = mastered[cursor : cursor + n_samp]
        if len(seg) < n_samp:
            seg = np.pad(seg, ((0, n_samp - len(seg)), (0, 0)))
        out_p = ch_audio_dir / f"{ch_id}_mix.wav"
        sf.write(str(out_p), seg, SR_OUT, subtype="PCM_16")
        chapter_wavs.append(str(out_p))
        cursor += n_samp
        print(f"  [mix] Sliced {out_p.name} ({ch_dur:.2f}s)", file=log_stream)
    return chapter_wavs


def parse_stages(raw_stage: str) -> set[str]:
    tokens = {s.strip().lower() for s in raw_stage.split(",") if s.strip()}
    if not tokens:
        raise SystemExit("--stage must specify at least one of: tts, align, mix, all")
    unknown = sorted(tokens - VALID_STAGES)
    if unknown:
        raise SystemExit(f"Unknown --stage value(s): {', '.join(unknown)}. Valid: tts, align, mix, all")
    return {"tts", "align", "mix"} if "all" in tokens else tokens


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build or voice-swap audio stems, timeline.json, and unified master mix.")
    ap.add_argument("--project", default=".", help="Project root directory containing script.md.")
    ap.add_argument("--script", default="", help="Override script.md path.")
    ap.add_argument("--config", default="", help="Optional audio_config.json path.")
    ap.add_argument("--stage", default="all", help="Comma-separated stages: tts,align,mix or all.")
    ap.add_argument("--fps", type=int, default=None, help="Override timeline FPS grid (default: audio_config.json fps or 24).")
    ap.add_argument("--tts-backend", default="auto", choices=["auto", "mlx", "kokoro"])
    ap.add_argument("--force-tts", action="store_true", help="Overwrite existing stem WAVs with scratch TTS.")
    ap.add_argument("--only-stems", default="", help="Comma-separated stem IDs to regenerate.")
    ap.add_argument("--stats", action="store_true", help="Parse script.md and print spoken word counts and 130-150 WPM runtime bounds as JSON without running TTS/Whisper.")
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    project_dir = pathlib.Path(args.project).expanduser().resolve()
    script_md = pathlib.Path(args.script) if args.script else (project_dir / "script.md")
    cfg = load_audio_config(project_dir, args.config or None)
    cues, chapters_meta = parse_script(script_md, cfg)

    if args.stats:
        stats = compute_script_stats(cues, chapters_meta)
        stats["script"] = str(script_md)
        print(json.dumps(stats, indent=2))
        return 0

    if np is None or sf is None:
        raise SystemExit("Missing numpy/soundfile; invoke via `uv run` so PEP 723 dependencies install automatically.")

    stages = parse_stages(args.stage)
    fps = args.fps if args.fps is not None else int(cfg.get("fps", 24))
    only_stems = {s.strip() for s in args.only_stems.split(",") if s.strip()} if args.only_stems else None
    log_stream = sys.stderr if args.json else sys.stdout

    print(f"[audio] Parsed {len(cues)} stems across {len(chapters_meta)} chapter(s) from {script_md.name}", file=log_stream)

    generated_stems: list[str] = []
    backend = _default_tts_backend() if args.tts_backend == "auto" else args.tts_backend
    if "tts" in stages:
        generated_stems = generate_scratch_tts(
            project_dir, cues, cfg, backend, force=args.force_tts, only_stems=only_stems, log_stream=log_stream
        )
    if "align" in stages:
        timeline = align_and_build_timeline(project_dir, cues, chapters_meta, cfg, fps, log_stream=log_stream)
    else:
        tl_path = project_dir / "audio" / "timeline.json"
        if not tl_path.is_file():
            raise SystemExit(f"Missing {tl_path}; run with --stage align first.")
        timeline = json.loads(tl_path.read_text(encoding="utf-8"))

    chapter_wavs: list[str] = []
    if "mix" in stages:
        chapter_wavs = mix_all_chapters(project_dir, timeline, cfg, log_stream=log_stream)

    if args.json:
        print(
            json.dumps(
                {
                    "project": str(project_dir),
                    "stages": sorted(stages),
                    "fps": fps,
                    "viseme_hz": VISEME_HZ,
                    "tts_backend": backend,
                    "generated_stems": generated_stems,
                    "timeline": str(project_dir / "audio" / "timeline.json"),
                    "total_duration": timeline["total_duration"],
                    "chapter_wavs": chapter_wavs,
                },
                indent=2,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
