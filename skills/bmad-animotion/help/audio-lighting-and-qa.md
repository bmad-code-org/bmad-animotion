---
title: "Audio-First Lip-Sync, Dynamic Lighting, FX, and Two-Stage Visual QA"
when: "TTS, voice swap, lip-sync, foley, shaders, lighting, LUTs, particles, visual QA"
tags: [animotion, audio, lip-sync, voice-swap, foley, lighting, shaders, particles, qa]
related: [animotion/sets-rigs-and-preview, animotion/workflow-and-tiers, animotion/tools-models-and-swaps]
---

# Audio-First Lip-Sync, Dynamic Lighting, FX, and Two-Stage Visual QA

Audio locks timing first so animations never outrun dialogue and recorded voices swap in cleanly without redoing scenes.

- **Audio & voice swaps:** draft free with local Kokoro TTS (`mlx-audio` on Apple Silicon, `kokoro` elsewhere) and `faster-whisper` word alignment, optionally generate local AI foley (`AudioLDM2`) or drop royalty-free WAVs into `audio/sfx/`, and swap final recorded actor stems into `audio/stems/` by filename without touching animation code.
- **Lighting, shaders & FX:** WebGL2 multi-plane rendering drives depth parallax, tangent-space normal-map lighting, `.cube` 3D LUT color grading, halation, and gate weave; optional 3D particle and 2D mesh-deformation helpers add depth-sorted particles and cloth/limb bending.
- **Two-Stage 2x Visual QA:** before rendering MP4s, Gate A inspects standalone 2x zoomed crops of active viseme/blink chapter snapshots; after parallel chapter rendering, Gate B verifies loudness (`-14.0 LUFS` web default / `-24.0 LUFS` broadcast, `<= -1.0 dBTP`, `<= 0.05s` A/V drift) and 2x crops extracted directly from the finished MP4.
