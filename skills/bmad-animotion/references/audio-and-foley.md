# Audio-First Pipeline, Local Foley, Music, and Pre-Render Audio QA

Build every film audio-first so lip-sync, acting beats, visual reveals, and chapter durations lock automatically to real speech timing, while final studio voice recordings can swap in later with zero art or choreography changes.

## 1. Portable Script Format (`script.md`)

Write spoken lines in clean numbered chapter blocks:

```markdown
## Chapter 1: Opening

- `00_narrator` [warm, inviting]: Welcome to our handmade miniature stage.
- `01_companion` [curious]: How does every frame stay locked in sync?
```

Each numbered stem maps directly to `audio/stems/<stem_id>.wav` (for example `audio/stems/00_narrator.wav`).

## 2. Cross-Platform Scratch TTS, Alignment & One-Command Voice Swap (`build_audio.py`)

Run `scripts/build_audio.py` to generate `$0` local Kokoro scratch stems, compute millisecond word timestamps + 30fps normalized RMS + vowel-aware visemes (`closed`, `mid`, `wide`, `o`) into `audio/timeline.json`, duck music cleanly under dialogue, and master a unified `-14.0 LUFS / -1.6 dBTP` track sliced seamlessly across chapters:

```bash
# On Apple Silicon (uses mlx-audio Kokoro):
uv run --python 3.12 --with mlx-audio --with 'misaki[en]' --with faster-whisper \
  --with soundfile --with numpy --with num2words --with phonemizer-fork \
  python <SKILL_DIR>/scripts/build_audio.py --project . --stage all --fps 24

# On Linux / Windows / NVIDIA CUDA / Intel Mac (uses cross-platform PyTorch kokoro):
uv run --python 3.12 --with kokoro --with faster-whisper --with soundfile --with numpy \
  python <SKILL_DIR>/scripts/build_audio.py --project . --stage all --tts-backend kokoro --fps 24
```

### Final Master Voice Swap (Zero Art Redone)

1. Drop recorded human voice stems or final studio WAVs into `audio/stems/` matching the exact filenames (`00_narrator.wav`, `01_companion.wav`, ...).
2. Re-run alignment and mixing ONLY (never overwrites stems unless `--force-tts` is passed):

```bash
uv run --python 3.12 --with faster-whisper --with soundfile --with numpy \
  python <SKILL_DIR>/scripts/build_audio.py --project . --stage align,mix --fps 24
```

3. Sync chapter HTML durations to the refreshed `audio/timeline.json` and re-render via `scripts/render_chapters.py`.

## 3. Local Copyright-Safe Foley & Ambient Beds (`sfx.py`)

Rich miniature films sound alive because rooms carry subtle continuous beds (hearth crackle, quiet wind, rain, room tone) plus crisp synced foley hits (door bells, wooden latches, chimes, footsteps, mechanical clicks).

Use `scripts/sfx.py` to generate 48kHz stereo WAVs into `audio/sfx/`:

```bash
# Local AI foley (requires `--pack audio-fx` / diffusers):
python3 <SKILL_DIR>/scripts/sfx.py \
  --prompt "gentle crackling wood fireplace inside a cozy timber room" \
  --duration 12 --out audio/sfx/hearth_bed.wav

# Zero-download deterministic procedural fallback presets:
# hearth, wind, rain, whoosh, chime, latch, ratchet, metronome, bell, room_tone
python3 <SKILL_DIR>/scripts/sfx.py --preset bell --duration 1.4 --out audio/sfx/door_bell.wav
python3 <SKILL_DIR>/scripts/sfx.py --preset hearth --duration 12 --out audio/sfx/hearth_bed.wav
```

Wire timed foley hits inside `audio_config.json` under `foley_plan`:

```json
{
  "foley_plan": [
    { "chapter": 1, "cue": "00_narrator", "offset": 0.25, "sfx": "door_bell", "gain": 0.35 }
  ]
}
```

## 4. Background Music Sources

Place one or more copyright-safe `.wav` tracks in `audio/music/` (`build_audio.py` crossfade-loops and smoothly ducks them under active speech with dilated +/- 0.8s envelopes so the score never pumps up awkwardly between sentences):

- Local open-source music generator (if configured in `doctor.py --configure --music-provider local-acestep --music-cmd <path>`, such as MIT-licensed ACE-Step 1.5).
- Host app media/music tools (if the user's host environment provides licensed music tools).
- User-supplied royalty-free WAV/MP3 files converted to 48kHz stereo WAV into `audio/music/`.

## 5. Mandatory Pre-Render Audio QA Gate (`qa_audio.py`)

Always pass `qa_audio.py` BEFORE rendering a single video chapter:

```bash
python3 <SKILL_DIR>/scripts/qa_audio.py \
  --timeline audio/timeline.json \
  --chapters-dir audio/chapters \
  --min-snr-db 12.0 \
  --max-spread-db 2.5
```

- Zero clipped opening consonants (`clipped_onset: false`, protected by `0.0015 * peak` trim + `0.09s` lead buffer).
- Fix any phonetic mispronunciations in `audio_config.json` -> `pronunciations` and regenerate only affected stems with `--only-stems <id>`.
- Speech-over-music SNR `>= 12.0 dB` across every chapter and cross-chapter loudness spread `<= 2.5 dB`.
- Unified single-pass two-pass loudnorm (`I=-14.0`, `TP=-1.6`, `LRA=11` for web/YouTube; configurable for `-24 LKFS` broadcast TV) ensures `<= -1.0 dBTP` even after AAC encoding and `0.0 dB` loudness jumps across chapter cuts.
