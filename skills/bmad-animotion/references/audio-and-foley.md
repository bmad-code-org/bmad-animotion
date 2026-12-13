# Audio-First Pipeline, Local Foley, Music, and Pre-Render Audio QA

Build every film audio-first so lip-sync, acting beats, visual reveals, and chapter durations lock automatically to real speech timing, while final studio voice recordings swap in later with zero art or choreography changes.

Conventions: `{skill-root}` is the `bmad-animotion` skill folder. Run scripts via `uv run "{skill-root}/scripts/<name>.py"` (PEP 723 headers resolve platform dependencies automatically) and check `--help` for full flags.

## 1. Script & Audio Config Contracts

- **`script.md`** (scaffolded by `init_project.py`): group spoken lines under `## Chapter <n>: <Title>` as `- \`<stem_id>\` [<delivery>]: <text>`, where `<stem_id>` maps directly to `audio/stems/<stem_id>.wav` (for example `00_narrator` -> `audio/stems/00_narrator.wav`).
- **`audio_config.json`** (scaffolded by `init_project.py`): configure per-speaker `voices`, `speaker_pan`, `pronunciations` regex fixes, `extra_pause_after`, `target_lufs` (default `-14.0` for web/YouTube; set `-24.0` for broadcast TV), and `foley_plan` entries (`{ "chapter", "cue", "offset", "sfx", "gain" }`).

## 2. Cross-Platform Scratch TTS, Alignment & Voice Swap

Run one identical command on macOS Apple Silicon (uses `mlx-audio` Kokoro-82M) and Linux/Windows/Intel (uses PyTorch `kokoro` Kokoro-82M):

```bash
uv run "{skill-root}/scripts/build_audio.py" --project . --stage all --fps 24 --json
```

`build_audio.py` generates local Kokoro scratch stems, aligns word timestamps via `faster-whisper`, computes 30 Hz `rms30`/`visemes30` (`closed`, `mid`, `wide`, `o`) into `audio/timeline.json`, ducks background music under speech, and runs unified two-pass loudnorm (`I=target_lufs`, `TP=-1.6`, `LRA=11`) before slicing per-chapter WAVs (`audio/chapters/<ch>_mix.wav`) so chapter cuts have `0.0 dB` loudness jumps.

### Final Master Voice Swap (Zero Art Redone)

1. Drop recorded actor WAVs or studio TTS files into `audio/stems/` using the exact stem filenames (`00_narrator.wav`, ...); any non-48 kHz WAV is resampled cleanly to 48 kHz during mixing.
2. Re-run alignment and mixing without overwriting stems (existing WAVs stay untouched unless `--force-tts` is passed):
   ```bash
   uv run "{skill-root}/scripts/build_audio.py" --project . --stage align,mix --json
   ```
3. Sync chapter HTML durations and local `data/` manifests with `uv run "{skill-root}/scripts/sync_chapters.py" --project .`, then re-render via `uv run "{skill-root}/scripts/render_chapters.py" --project .`.

## 3. Foley, Ambient Beds, and Background Music

- **Local AI foley & ambient beds (`sfx.py`):** When `packs["audio-fx"]` is installed (`AudioLDM2`, licensed `CC-BY-NC-SA-4.0`), generate 48 kHz stereo WAVs into `audio/sfx/` from natural-language prompts via `uv run "{skill-root}/scripts/sfx.py" --prompt "..." --duration <sec> --out audio/sfx/<name>.wav --json`. For commercial projects or machines without `--pack audio-fx`, place royalty-free 48 kHz WAVs from host media tools or external libraries directly into `audio/sfx/`.
- **Background music:** Place one or more royalty-free `.wav` tracks in `audio/music/` (from a local music generator such as `local-acestep`, host media tools, or user-supplied libraries). `build_audio.py` crossfade-loops and smoothly ducks music under active speech.

## 4. Pre-Render Audio QA Gate

Pass `qa_audio.py` before rendering a single video chapter:

```bash
uv run "{skill-root}/scripts/qa_audio.py" --timeline audio/timeline.json --chapters-dir audio/chapters
```

Proceed to video rendering only when `all_ok` is `true`:
- Zero flagged transcript mismatches or clipped opening consonants (`clipped_onset: false`). Fix phonetic mispronunciations in `audio_config.json` -> `pronunciations` and regenerate only affected stems via `--stage tts,align,mix --only-stems <id>`.
- Speech-over-music SNR `>= 12.0 dB` per chapter (clarity floor; measured values naturally vary above it) and cross-chapter speech loudness spread `<= 2.5 dB`.
- Every chapter in `timeline.json` has a matching WAV in `audio/chapters/` and aligned `words`.
