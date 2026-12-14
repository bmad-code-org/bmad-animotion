#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
# Uses the managed 2d-tools/.venv via ensure_venv_python(); install with doctor.py --install --pack audio-fx.
"""
Local AI SFX & ambient room-bed generator for `bmad-animotion` using AudioLDM2 (`cvssp/audioldm2`).

Generates 48 kHz stereo PCM16 WAV files into `audio/sfx/` from natural-language prompts
(requires `--pack audio-fx`; weights are licensed CC-BY-NC-SA-4.0 — see `help/tools-models-and-swaps.md` for commercial BYO/external audio options).

Example:
  uv run "{skill-root}/scripts/sfx.py" \
    --prompt "gentle crackling wood fireplace inside a cozy timber room" \
    --duration 10 --out audio/sfx/hearth.wav --json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import subprocess
import sys

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _env import SKILL_ROOT, ensure_venv_python, place_diffusers_pipeline, resolve_hf_cache  # noqa: E402

try:
    import numpy as np  # noqa: E402
    import soundfile as sf  # noqa: E402
except ImportError:  # pragma: no cover - deferred until ensure_venv_python() re-execs inside 2d-tools/.venv
    np = None  # type: ignore[assignment]
    sf = None  # type: ignore[assignment]


def _require_deps() -> None:
    if np is None or sf is None:
        raise SystemExit(
            'Missing 2d-tools audio dependencies (numpy, soundfile). '
            f'Install core/audio-fx packs via `uv run "{SKILL_ROOT}/scripts/doctor.py" --install --pack core,audio-fx`.'
        )

SR_OUT = 48000


def _find_audioldm2_snapshot() -> pathlib.Path | None:
    cache_roots = [resolve_hf_cache(), pathlib.Path.home() / ".cache" / "huggingface"]
    folder = "models--cvssp--audioldm2"
    for root in cache_roots:
        for base in (root / "hub" / folder, root / folder):
            snaps = base / "snapshots"
            if snaps.exists():
                dirs = sorted([p for p in snaps.iterdir() if p.is_dir()])
                if dirs:
                    return dirs[-1]
    return None


def _save_stereo_48k(mono_or_stereo: np.ndarray, sr: int, out_path: pathlib.Path, peak_level: float = 0.72) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.asarray(mono_or_stereo, dtype=np.float32)
    if arr.size == 0 or not np.all(np.isfinite(arr)):
        raise RuntimeError("Generated audio contains NaN/Inf or is empty (try --device cpu or an external SFX provider).")
    raw_peak = float(np.max(np.abs(arr)))
    if raw_peak < 1e-6:
        raise RuntimeError("Generated audio is silent (try a different seed, --device cpu, or an external SFX provider).")
    if arr.ndim == 1:
        delay = max(1, int(0.003 * sr))
        right = np.roll(arr, delay)
        arr = np.stack([arr, right], axis=1)
    peak = raw_peak + 1e-8
    arr = arr / peak * peak_level
    if sr == SR_OUT:
        sf.write(str(out_path), arr, SR_OUT, subtype="PCM_16")
        return
    tmp = out_path.with_suffix(".tmp_sfx.wav")
    sf.write(str(tmp), arr, sr, subtype="PCM_16")
    try:
        subprocess.check_call(
            ["ffmpeg", "-y", "-v", "error", "-i", str(tmp), "-ar", str(SR_OUT), "-ac", "2", "-c:a", "pcm_s16le", str(out_path)]
        )
    finally:
        tmp.unlink(missing_ok=True)


def generate_audioldm2(prompt: str, duration: float, device: str, seed: int, steps: int = 35) -> tuple[np.ndarray, int]:
    import torch
    from diffusers import AudioLDM2Pipeline
    from transformers import GPT2LMHeadModel

    snap = _find_audioldm2_snapshot()
    repo_or_path = str(snap) if snap else "cvssp/audioldm2"
    dtype = torch.float16 if device == "cuda" else torch.float32
    lm = GPT2LMHeadModel.from_pretrained(repo_or_path, subfolder="language_model", torch_dtype=dtype)
    pipe = AudioLDM2Pipeline.from_pretrained(repo_or_path, language_model=lm, torch_dtype=dtype)
    pipe = place_diffusers_pipeline(pipe, device, torch)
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate local AI SFX & ambient beds via AudioLDM2.")
    ap.add_argument("--prompt", required=True, help="Text description of the foley or ambient sound.")
    ap.add_argument("--out", required=True, help="Output 48 kHz stereo WAV path.")
    ap.add_argument("--duration", type=float, default=3.0, help="Target duration in seconds (1.5..15.0, default 3.0).")
    ap.add_argument("--seed", type=int, default=1964, help="Deterministic RNG seed.")
    ap.add_argument("--steps", type=int, default=35, help="Diffusion steps (default 35).")
    ap.add_argument(
        "--device",
        default="auto",
        choices=["auto", "mps", "cuda", "cpu"],
        help="Compute device (`auto` uses cuda if available, else cpu — avoids known AudioLDM2 MPS vocoder artifacts).",
    )
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    ensure_venv_python()
    os.environ.setdefault("HF_HOME", str(resolve_hf_cache()))

    if importlib.util.find_spec("diffusers") is None or importlib.util.find_spec("torch") is None:
        raise SystemExit(
            "AudioLDM2 dependencies (`diffusers`, `torch`, `accelerate`) are not installed. "
            f'Install the optional pack with `uv run "{SKILL_ROOT}/scripts/doctor.py" --install --pack audio-fx`, '
            "or drop royalty-free 48 kHz WAVs directly into `audio/sfx/`."
        )
    _require_deps()

    import torch

    dev = args.device
    if dev == "auto":
        # AudioLDM2's HiFi-GAN vocoder frequently produces harsh metallic artifacts on Apple Silicon MPS;
        # default to CUDA when available and CPU (float32) otherwise unless --device mps is explicitly requested.
        dev = "cuda" if torch.cuda.is_available() else "cpu"

    audio, sr = generate_audioldm2(args.prompt, args.duration, dev, args.seed, steps=args.steps)
    out_path = pathlib.Path(args.out)
    _save_stereo_48k(audio, sr, out_path)
    actual_dur = round(len(audio) / float(sr), 3)

    if args.json:
        print(
            json.dumps(
                {
                    "output": str(out_path),
                    "duration_sec": actual_dur,
                    "sample_rate": SR_OUT,
                    "backend": "audioldm2",
                    "device": dev,
                    "seed": args.seed,
                },
                indent=2,
            )
        )
    else:
        print(f"Wrote {out_path} ({actual_dur:.2f}s) via audioldm2 on {dev}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
