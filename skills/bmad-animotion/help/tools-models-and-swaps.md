---
title: "Local Packs, Model Licenses, Open Toolbox, and Annie's Tool Notes"
when: "Model licenses, commercial swaps, tool updates, tool-notes, external tools, windows, nvidia, comfyui"
tags: [animotion, models, licenses, commercial, updates, tool-notes, providers, cuda, windows, comfyui]
related: [animotion/workflow-and-tiers, animotion/ideation-and-lookdev, animotion/audio-lighting-and-qa]
---

# Local Packs, Model Licenses, Open Toolbox, and Annie's Tool Notes

No model weights ship in the repository; local downloads are opt-in and users confirm and own license compliance for any third-party weights they choose to use.

- **Platform & GPU coverage:** runs on macOS (Apple Silicon MPS + `mlx-audio`), Linux, and Windows (`doctor.py --install` auto-selects CUDA PyTorch on Windows/Linux NVIDIA via `uv --torch-backend auto` with PyTorch `kokoro`, `nvidia-smi` probes VRAM pre-install so `8–12 GB` recommends `core` + `cleanplate`, `16+ GB` adds `audio-fx`, and `24+ GB` adds `lighting` + `audio-fx`; `normals.py` and `sfx.py` auto-enable attention slicing + CPU offload on `<=12 GB` CUDA cards, `normals.py` also works on CPU via `depth-grad` with zero extra VRAM, and hardware video encode falls back cleanly).
- **Local model licenses & commercial swaps:** MIT `BiRefNet` matting, `Depth-Anything-V2-Base-hf` default (`CC-BY-NC-4.0`, non-commercial — swap to Apache-2.0 `Depth-Anything-V2-Small-hf` via `depth.py --model depth-anything/Depth-Anything-V2-Small-hf` for commercial projects), Apache-2.0 `Kokoro-82M` + MIT `faster-whisper`, optional Apache-2.0 LaMa clean-plating (built-in OpenCV fallback), optional Apache-2.0 Marigold-Normals lighting (built-in `depth-grad` fallback), and optional `AudioLDM2` foley (`CC-BY-NC-SA-4.0`, non-commercial — skip for commercial work and drop royalty-free 48 kHz WAVs into `audio/sfx/`).
- **Local image & audio freedom:** supports host image tools/MCPs, local ComfyUI/Forge/Draw Things/CLI wrappers, or illustrated/photographed art (`byo-manual`); final audio mastering is file-based WAV stem swapping with zero lock-in to any TTS vendor.
- **Open toolbox & living notes:** bundled tools are a default kit rather than a closed list — Annie researches external tools when helpful and maintains machine-local notes at `~/.local/share/bmad-animotion/tool-notes.md` across sessions and upgrades.
