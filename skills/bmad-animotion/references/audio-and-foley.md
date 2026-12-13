# Audio-First Pipeline, Local Foley, Music, and Pre-Render Audio QA

Build every film audio-first so lip-sync, acting beats, visual reveals, and chapter durations lock automatically to real speech timing, while final studio voice recordings swap in later with zero art or choreography changes.

Conventions: `{skill-root}` is the `bmad-animotion` skill folder. Run scripts via `uv run "{skill-root}/scripts/<name>.py"` (PEP 723 headers resolve platform dependencies automatically) and check `--help` for full flags.

## Script & Audio Config Contracts

- Edit scaffolded `script.md` (`## Chapter <n>: <Title>` with lines formatted as ``- `<stem_id>` [<delivery>]: <text>``, mapping directly to `audio/stems/<stem_id>.wav`). Run `uv run "{skill-root}/scripts/build_audio.py" --project . --stats` anytime to check spoken word counts and 130–150 WPM duration bounds without running TTS.
- Edit scaffolded `audio_config.json` (voice mappings, `pronunciations` regex fixes, `foley_plan`, and `target_lufs` — defaulting to `{workflow.target_lufs}`, `-14.0` for web/YouTube or `-24.0` for broadcast TV).

## Cross-Platform Scratch TTS, Alignment & Voice Swap

Run one identical command on macOS Apple Silicon (`mlx-audio` Kokoro-82M) and Linux/Windows/Intel (PyTorch `kokoro` Kokoro-82M):

```bash
uv run "{skill-root}/scripts/build_audio.py" --project . --stage all --fps {workflow.default_fps} --json
```

`scripts/build_audio.py` generates local Kokoro scratch stems, aligns word timestamps via `faster-whisper`, computes 30 Hz `rms30`/`visemes30` (`closed`, `mid`, `wide`, `o`) into `audio/timeline.json`, ducks background music under speech, and runs unified two-pass loudnorm (`I=target_lufs`, `TP=-1.6`, `LRA=11`) before slicing per-chapter WAVs (`audio/chapters/<ch>_mix.wav`) so chapter cuts have `0.0 dB` loudness jumps.

### Final Master Voice Swap (Zero Art Redone)

1. Drop recorded actor WAVs or studio TTS files from any source into `audio/stems/` using the exact stem filenames (`00_narrator.wav`, ...); non-48 kHz WAVs resample cleanly to 48 kHz during mixing.
2. Re-run alignment and mixing without overwriting stems (existing WAVs stay untouched unless `--force-tts` is passed):
   ```bash
   uv run "{skill-root}/scripts/build_audio.py" --project . --stage align,mix --json
   ```
3. Sync chapter HTML durations and local `data/` manifests with `uv run "{skill-root}/scripts/sync_chapters.py" --project .`, then re-render via `uv run "{skill-root}/scripts/render_chapters.py" --project .`.

## Foley, Ambient Beds, and Background Music

- **Local AI foley & ambient beds (`scripts/sfx.py`):** When `packs["audio-fx"]` is installed (`AudioLDM2`, licensed `CC-BY-NC-SA-4.0`), generate 48 kHz stereo WAVs into `audio/sfx/` via `uv run "{skill-root}/scripts/sfx.py" --prompt "..." --duration <sec> --out audio/sfx/<name>.wav --json`. For commercial projects or machines without `--pack audio-fx`, place royalty-free 48 kHz WAVs directly into `audio/sfx/`.
- **Background music:** Place one or more royalty-free `.wav` tracks in `audio/music/` (from a local generator, host media tool, or user-supplied library). `scripts/build_audio.py` crossfade-loops and ducks music under active speech.

## Pre-Render Audio QA Gate

Pass `scripts/qa_audio.py` before rendering a single video chapter:

```bash
uv run "{skill-root}/scripts/qa_audio.py" --timeline audio/timeline.json --chapters-dir audio/chapters
```

Proceed to video rendering only when `all_ok` is `true`:
- Zero flagged transcript mismatches or clipped opening consonants (`clipped_onset: false`). Fix phonetic mispronunciations in `audio_config.json` -> `pronunciations` and regenerate only affected stems via `--stage tts,align,mix --only-stems <id>`.
- Speech-over-music SNR `>= 12.0 dB` per chapter and cross-chapter speech loudness spread `<= 2.5 dB`.
- Every chapter in `timeline.json` has a matching WAV in `audio/chapters/` and aligned `words`.
