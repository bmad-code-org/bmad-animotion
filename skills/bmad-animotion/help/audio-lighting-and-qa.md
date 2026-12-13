---
title: "Audio-First Lip-Sync, Dynamic Lighting, FX, and Two-Stage Visual QA"
when: "TTS, voice swap, lip-sync, foley, shaders, lighting, LUTs, particles, visual QA"
tags: [animotion, audio, lip-sync, voice-swap, foley, lighting, shaders, particles, qa]
related: [animotion/sets-rigs-and-preview, animotion/workflow-and-tiers, animotion/tools-models-and-swaps]
---

# Audio-First Lip-Sync, Dynamic Lighting, FX, and Two-Stage Visual QA

Audio locks timing first so animations never outrun dialogue and recorded voices swap in cleanly without redoing scenes.

- **Audio & voice swaps (`build_audio.py`, `sfx.py`, `qa_audio.py`):** draft free with local Kokoro TTS (`mlx-audio` on Apple Silicon, `kokoro` elsewhere) and `faster-whisper` word alignment, optionally generate local AI foley (`AudioLDM2`) or drop royalty-free WAVs into `audio/sfx/`, and swap final recorded actor stems into `audio/stems/` by filename without touching animation code.
- **Lighting, shaders & FX:** `comp/shared/webgl-25d.js` drives depth parallax, tangent-space normal-map lighting (`normals.py`), `.cube` 3D LUT color grading, halation, and gate weave; `three-stage.js` adds depth-sorted 3D particles; `mesh-deform.js` bends 2D limbs, cloth, and smoke.
- **Two-Stage 2x Visual QA:** before rendering MP4s, Gate A inspects standalone 2x zoomed crops of active viseme/blink frames (`sample_qa_timestamps.py` + `qa_inspect.py --frames-dir`); after `render_chapters.py`, Gate B verifies loudness (`-14.0 LUFS` default, `<= -1.0 dBTP`, `0.000s` drift) and 2x crops extracted directly from the finished MP4 (`qa_inspect.py --mp4`).
