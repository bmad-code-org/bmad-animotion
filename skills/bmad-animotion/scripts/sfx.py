#!/usr/bin/env python3
"""
Local copyright-safe SFX & ambient room-bed generator for `bmad-animotion`.

Backends:
  - `audioldm2`: local AI foley & ambient sound generation (`cvssp/audioldm2` via diffusers `--pack audio-fx`)
  - `procedural`: zero-download deterministic 48kHz stereo tactile foley & ambient synthesizer
    (presets: `hearth`, `wind`, `rain`, `whoosh`, `chime`, `latch`, `ratchet`, `metronome`, `bell`, `room_tone`)
  - `auto`: uses `audioldm2` when `--prompt` is given and diffusers is installed, else `procedural`.

Examples:
  # Local AI foley (requires `--pack audio-fx`):
  python3 <SKILL_DIR>/scripts/sfx.py --prompt "gentle crackling wood fireplace inside a cozy room" --duration 10 --out audio/sfx/hearth.wav

  # Instant zero-download procedural tactile foley:
  python3 <SKILL_DIR>/scripts/sfx.py --preset chime --out audio/sfx/chime.wav
  python3 <SKILL_DIR>/scripts/sfx.py --preset hearth --duration 12 --out audio/sfx/hearth_bed.wav
"""
from __future__ import annotations

import argparse
import os
import pathlib
import subprocess
import sys

from _env import ensure_venv_python, resolve_hf_cache

ensure_venv_python()
os.environ.setdefault("HF_HOME", str(resolve_hf_cache()))

import numpy as np
import soundfile as sf

SR_OUT = 48000


def _save_stereo_48k(mono_or_stereo: np.ndarray, sr: int, out_path: pathlib.Path, peak_level: float = 0.72) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(mono_or_stereo, dtype=np.float32)
    if arr.ndim == 1:
        delay = max(1, int(0.003 * sr))
        right = np.roll(arr, delay)
        arr = np.stack([arr, right], axis=1)
    peak = float(np.max(np.abs(arr))) + 1e-8
    arr = arr / peak * peak_level
    if sr == SR_OUT:
        sf.write(str(out_path), arr, SR_OUT, subtype="PCM_16")
        return
    tmp = out_path.with_suffix(".tmp_sfx.wav")
    sf.write(str(tmp), arr, sr, subtype="PCM_16")
    subprocess.check_call(
        ["ffmpeg", "-y", "-v", "error", "-i", str(tmp), "-ar", str(SR_OUT), "-ac", "2", "-c:a", "pcm_s16le", str(out_path)]
    )
    tmp.unlink(missing_ok=True)


def synth_procedural(preset: str, duration: float, seed: int = 1964) -> tuple[np.ndarray, int]:
    rng = np.random.default_rng(seed)
    sr = SR_OUT
    n = max(1, int(round(duration * sr)))
    t = np.linspace(0.0, duration, n, endpoint=False, dtype=np.float32)

    if preset == "hearth":
        # Low warm firebox rumble + crisp dry wood pops & ember crackles
        noise = rng.normal(0, 1, n).astype(np.float32)
        rumble = np.convolve(noise, np.ones(180, dtype=np.float32) / 180.0, mode="same")
        rumble *= 0.65 + 0.35 * np.sin(2 * np.pi * 0.37 * t) * np.cos(2 * np.pi * 0.19 * t)
        crackles = np.zeros(n, dtype=np.float32)
        n_pops = max(8, int(duration * 14))
        for _ in range(n_pops):
            pos = int(rng.integers(0, max(1, n - 1200)))
            plen = int(rng.integers(120, 900))
            pt = np.linspace(0, plen / sr, plen, endpoint=False, dtype=np.float32)
            pop = rng.normal(0, 1, plen).astype(np.float32) * np.exp(-pt * rng.uniform(55, 160))
            freq = rng.uniform(1400, 4800)
            pop *= 0.5 + 0.5 * np.sin(2 * np.pi * freq * pt)
            crackles[pos : pos + plen] += pop * rng.uniform(0.18, 0.75)
        sig = rumble * 0.55 + crackles * 0.75
        fade = min(n // 8, int(0.4 * sr))
        sig[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)
        sig[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
        return sig, sr

    if preset == "wind":
        noise = rng.normal(0, 1, n).astype(np.float32)
        base = np.convolve(noise, np.ones(95, dtype=np.float32) / 95.0, mode="same")
        gust = 0.45 + 0.55 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.18 * t + 0.6 * np.sin(2 * np.pi * 0.07 * t)))
        whistle = np.sin(2 * np.pi * (320 + 60 * np.sin(2 * np.pi * 0.22 * t)) * t) * 0.06 * gust
        return base * gust + whistle, sr

    if preset == "rain":
        noise = rng.normal(0, 1, n).astype(np.float32)
        steady = np.convolve(noise, np.ones(14, dtype=np.float32) / 14.0, mode="same") * 0.55
        drops = np.zeros(n, dtype=np.float32)
        for _ in range(max(12, int(duration * 25))):
            pos = int(rng.integers(0, max(1, n - 400)))
            dt = np.linspace(0, 300 / sr, 300, endpoint=False, dtype=np.float32)
            drops[pos : pos + 300] += np.exp(-dt * 120) * np.sin(2 * np.pi * rng.uniform(900, 2600) * dt) * 0.35
        return steady + drops, sr

    if preset == "bell":
        sig = np.zeros(n, dtype=np.float32)
        for k, dt0 in enumerate([0.0, 0.14, 0.28, 0.42]):
            if dt0 >= duration:
                break
            tt = np.maximum(0.0, t - dt0)
            env = np.exp(-tt * 7.5) * (t >= dt0)
            for freq, amp in [(2637, 0.45), (3951, 0.30), (5274, 0.22), (7040, 0.12)]:
                sig += amp * env * np.sin(2 * np.pi * (freq + k * 45) * tt)
        return sig, sr

    if preset == "chime":
        sig = np.zeros(n, dtype=np.float32)
        for idx, freq in enumerate([783.99, 987.77, 1174.66, 1567.98, 1975.53, 2349.32]):
            dt0 = idx * 0.065
            tt = np.maximum(0.0, t - dt0)
            env = np.exp(-tt * 4.2) * (t >= dt0)
            sig += (0.5 / (1 + idx * 0.1)) * env * (np.sin(2 * np.pi * freq * tt) + 0.35 * np.sin(2 * np.pi * freq * 2 * tt))
        return sig, sr

    if preset == "latch":
        click = np.exp(-t * 95.0) * (np.sin(2 * np.pi * 1650 * t) + 0.5 * np.sin(2 * np.pi * 3200 * t))
        tt = np.maximum(0.0, t - 0.12)
        noise = rng.normal(0, 1, n).astype(np.float32)
        wood = np.convolve(noise, np.ones(28, dtype=np.float32) / 28.0, mode="same") * np.exp(-((tt - 0.25) / 0.18) ** 2) * (t >= 0.12)
        return click * 0.8 + wood * 0.65, sr

    if preset == "ratchet":
        sig = np.zeros(n, dtype=np.float32)
        for idx in range(9):
            dt0 = idx * 0.095
            if dt0 >= duration:
                break
            tt = np.maximum(0.0, t - dt0)
            env = np.exp(-tt * 42.0) * (t >= dt0)
            f0 = 540 + idx * 95
            sig += env * (np.sin(2 * np.pi * f0 * tt) + 0.4 * np.sin(2 * np.pi * f0 * 2.4 * tt))
        return sig, sr

    if preset == "metronome":
        sig = np.zeros(n, dtype=np.float32)
        steps = max(2, int(duration / 0.333))
        for k in range(steps):
            dt0 = k * 0.333
            tt = np.maximum(0.0, t - dt0)
            env = np.exp(-tt * 75.0) * (t >= dt0)
            f = 1320 if k % 2 == 0 else 980
            sig += env * (np.sin(2 * np.pi * f * tt) + 0.5 * np.sin(2 * np.pi * f * 1.8 * tt))
        return sig, sr

    if preset == "whoosh":
        noise = rng.normal(0, 1, n).astype(np.float32)
        smooth = np.convolve(noise, np.ones(45, dtype=np.float32) / 45.0, mode="same")
        env = np.sin(np.pi * t / max(duration, 1e-4)) ** 2
        return smooth * env, sr

    # Default: warm subtle room_tone
    noise = rng.normal(0, 1, n).astype(np.float32)
    return np.convolve(noise, np.ones(120, dtype=np.float32) / 120.0, mode="same") * 0.25, sr


def infer_preset_from_prompt(prompt: str) -> str:
    p = prompt.lower()
    if any(k in p for k in ("fire", "hearth", "crackle", "flame", "ember")):
        return "hearth"
    if any(k in p for k in ("wind", "breeze", "snowstorm", "howl")):
        return "wind"
    if any(k in p for k in ("rain", "storm", "drizzle", "water")):
        return "rain"
    if any(k in p for k in ("bell", "jingle", "ding")):
        return "bell"
    if any(k in p for k in ("chime", "sparkle", "magic", "shimmer")):
        return "chime"
    if any(k in p for k in ("drawer", "latch", "click", "door", "wood")):
        return "latch"
    if any(k in p for k in ("gear", "ratchet", "clockwork", "mechanical")):
        return "ratchet"
    if any(k in p for k in ("tick", "metronome", "beat")):
        return "metronome"
    if any(k in p for k in ("whoosh", "swipe", "whip", "transition")):
        return "whoosh"
    return "room_tone"


def generate_audioldm2(prompt: str, duration: float, device: str, seed: int, steps: int = 35) -> tuple[np.ndarray, int]:
    import torch
    from diffusers import AudioLDM2Pipeline
    from transformers import GPT2LMHeadModel

    dtype = torch.float16 if device in ("cuda",) else torch.float32
    lm = GPT2LMHeadModel.from_pretrained("cvssp/audioldm2", subfolder="language_model", dtype=dtype)
    pipe = AudioLDM2Pipeline.from_pretrained("cvssp/audioldm2", language_model=lm, dtype=dtype).to(device)
    gen = torch.Generator(device="cpu").manual_seed(seed)
    res = pipe(
        prompt,
        negative_prompt="low quality, harsh clipping, distorted speech",
        num_inference_steps=steps,
        audio_length_in_s=float(max(1.5, min(duration, 15.0))),
        generator=gen,
    )
    audio = np.asarray(res.audios[0], dtype=np.float32).reshape(-1)
    return audio, 16000


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate local copyright-safe SFX & ambient beds.")
    ap.add_argument("--out", required=True, help="Output 48kHz stereo WAV path.")
    ap.add_argument("--prompt", default="", help="Text description for local AI foley generation.")
    ap.add_argument(
        "--preset",
        default="",
        choices=["", "hearth", "wind", "rain", "whoosh", "chime", "latch", "ratchet", "metronome", "bell", "room_tone"],
        help="Deterministic procedural foley/ambient preset.",
    )
    ap.add_argument("--duration", type=float, default=2.0, help="Target duration in seconds (default 2.0).")
    ap.add_argument("--seed", type=int, default=1964, help="Deterministic RNG seed.")
    ap.add_argument("--steps", type=int, default=35, help="Diffusion steps when using audioldm2.")
    ap.add_argument("--backend", default="auto", choices=["auto", "audioldm2", "procedural"])
    ap.add_argument("--device", default="auto", choices=["auto", "mps", "cuda", "cpu"])
    args = ap.parse_args()

    if not args.prompt and not args.preset:
        raise SystemExit("Provide --prompt and/or --preset.")

    out_path = pathlib.Path(args.out)
    use_ai = args.backend == "audioldm2" or (args.backend == "auto" and bool(args.prompt) and not args.preset)
    if use_ai:
        try:
            import torch

            dev = args.device
            if dev == "auto":
                dev = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
            audio, sr = generate_audioldm2(args.prompt, args.duration, dev, args.seed, steps=args.steps)
            _save_stereo_48k(audio, sr, out_path)
            print(f"Wrote {out_path} ({len(audio)/sr:.2f}s) via audioldm2 on {dev}")
            return 0
        except Exception as exc:
            if args.backend == "audioldm2":
                raise
            print(f"[sfx] AudioLDM2 unavailable ({exc}); using procedural fallback.", file=sys.stderr)

    preset = args.preset or infer_preset_from_prompt(args.prompt)
    audio, sr = synth_procedural(preset, args.duration, seed=args.seed)
    _save_stereo_48k(audio, sr, out_path)
    print(f"Wrote {out_path} ({args.duration:.2f}s) via procedural/{preset}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
