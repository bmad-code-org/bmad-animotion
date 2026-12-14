# Audio-First Pipeline, Local Foley, Music, and Pre-Render Audio QA

Build every film audio-first so lip-sync, acting beats, visual reveals, and chapter durations lock automatically to real speech timing, while final studio voice recordings swap in later with zero art or choreography changes.

Conventions: `{skill-root}` is the `bmad-animotion` skill folder.

## Script & Audio Config Contracts

- Edit scaffolded `script.md` (`## Chapter <n>: <Title>` with lines formatted as ``- `<stem_id>` [<delivery>]: <text>``, mapping directly to `audio/stems/<stem_id>.wav`). Run `uv run "{skill-root}/scripts/build_audio.py" --project . --stats` anytime to check spoken word counts and 130–150 WPM duration bounds without running TTS.
- Edit scaffolded `audio_config.json` (voice mappings, `pronunciations` regex fixes, `foley_plan`, and `target_lufs` — defaulting to saved `target_lufs`, `-14.0` for web/YouTube or `-24.0` for broadcast TV).

## Cross-Platform Scratch TTS, Alignment & Voice Swap

Run one identical command on macOS Apple Silicon (`mlx-audio` Kokoro-82M) and Linux/Windows/Intel (PyTorch `kokoro` Kokoro-82M):

```bash
uv run "{skill-root}/scripts/build_audio.py" --project . --stage all --fps <fps> --json
```

`scripts/build_audio.py` generates local Kokoro scratch stems, aligns word timestamps and visemes into `audio/timeline.json`, ducks background music under speech, and writes unified loudness-matched per-chapter WAVs (`audio/chapters/<ch>_mix.wav`) so chapter cuts have zero loudness jumps.

### Final Master Voice Swap (Zero Art Redone)

1. Drop recorded actor WAVs or studio TTS files from any source into `audio/stems/` using the exact stem filenames (`00_narrator.wav`, ...); non-48 kHz WAVs resample automatically to 48 kHz during mixing.
2. Re-run alignment and mixing without overwriting stems (existing WAVs stay untouched unless `--force-tts` is passed):
   ```bash
   uv run "{skill-root}/scripts/build_audio.py" --project . --stage align,mix --json
   ```
3. Sync chapter HTML durations and local `data/` manifests with `uv run "{skill-root}/scripts/sync_chapters.py" --project .`, then re-render via `uv run "{skill-root}/scripts/render_chapters.py" --project .`.

## Foley, Ambient Beds, and Background Music

- **Local AI foley & ambient beds (`scripts/sfx.py`):** When `packs["audio-fx"]` is true in `uv run "{skill-root}/scripts/doctor.py" --json` (installed via `uv run "{skill-root}/scripts/doctor.py" --install --pack audio-fx`; `AudioLDM2`, licensed `CC-BY-NC-SA-4.0`), generate 48 kHz stereo WAVs into `audio/sfx/` via `uv run "{skill-root}/scripts/sfx.py" --prompt "..." --duration <sec> --out audio/sfx/<name>.wav --json`. AudioLDM2 works best for longer atmospheric/ambient beds (`5–15s`) and defaults to CPU on Apple Silicon to avoid MPS vocoder glitches; for **short crisp mechanical foley** (clicks, shutters, snaps, pops, slides) or commercial projects, prefer external studio SFX (e.g., ElevenLabs Sound Effects) or royalty-free 48 kHz WAVs dropped directly into `audio/sfx/`.
- **Background music:** Place one or more royalty-free `.wav` tracks in `audio/music/` (from a local generator, host media tool, or user-supplied library). `scripts/build_audio.py` crossfade-loops and ducks music under active speech.

## Pre-Render Audio QA Gate

1. **Direct-listening audition (mandatory):** Never rely on numeric metrics alone — `qa_audio.py` cannot hear mangled foley screeches, off-prompt sound effects, or voice onset glitches. Directly audition every generated voice stem (`audio/stems/*.wav`) and every foley cue (`audio/sfx/*.wav`) using audio-capable file reading when available (or flag them for user audition) before mixing, and regenerate or replace any harsh, clipped, or off-prompt clip.
2. **Automated pre-render Audio QA:** Pass `scripts/qa_audio.py` before rendering a single video chapter:

```bash
uv run "{skill-root}/scripts/qa_audio.py" --timeline audio/timeline.json --chapters-dir audio/chapters
```

Proceed to video rendering only when every voice/foley stem sounds clean on audition **and** `scripts/qa_audio.py` returns `all_ok: true`. Fix flagged transcript mismatches in `audio_config.json` -> `pronunciations` and regenerate only affected stems via `--stage tts,align,mix --only-stems <id>`.
