---
title: "Local Packs, Model Licenses, Open Toolbox, and Annie's Tool Notes"
when: "Install packs, model licenses, commercial swaps, tool updates, tool-notes, external tools, windows, nvidia, comfyui"
tags: [animotion, doctor, models, licenses, commercial, updates, tool-notes, providers, cuda, windows, comfyui]
related: [animotion/workflow-and-tiers, animotion/ideation-and-lookdev, animotion/audio-lighting-and-qa]
---

# Local Packs, Model Licenses, Open Toolbox, and Annie's Tool Notes

No model weights ship in the repository; every download is opt-in via `doctor.py --install`, and users confirm and own license compliance for any downloaded weights.

- **Cross-platform & GPU support:** `doctor.py --install` auto-selects CUDA PyTorch on Windows and Linux NVIDIA machines via `uv` (`--torch-backend auto`) while keeping MPS on Apple Silicon; `nvidia-smi` probes VRAM pre-install so 8–12 GB GPUs get safe pack recommendations and automatic CPU offload on `normals.py`/`sfx.py`.
- **Local packs & commercial swaps:** `core` (MIT `BiRefNet` matting, `Depth-Anything-V2-Base-hf` default with Apache-2.0 `Depth-Anything-V2-Small-hf` swap via `depth.py --model`, Apache-2.0 `Kokoro-82M` + MIT `faster-whisper`), optional `cleanplate` (Apache-2.0 LaMa / built-in OpenCV), `lighting` (Apache-2.0 Marigold-Normals / built-in depth-grad), and `audio-fx` (`AudioLDM2` / BYO royalty-free WAVs).
- **Local image & audio freedom:** `doctor.py` probes localhost ComfyUI/Forge endpoints (`127.0.0.1:8188`, `7860`); when no host image tool exists, Annie offers to connect an image MCP, wire local ComfyUI/Forge/Draw Things/CLI, or use `byo-manual`. Final audio mastering is purely file-based WAV stem swapping (never locked to ElevenLabs or any vendor).
- **Open toolbox & living notes:** bundled scripts and packs are a starting kit, not a closed wall — Annie researches external tools when helpful and maintains `~/.local/share/bmad-animotion/tool-notes.md` alongside `config.json` across sessions and upgrades (`doctor.py --json --check-updates`).
