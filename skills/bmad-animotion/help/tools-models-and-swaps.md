---
title: "Local Packs, Model Licenses, Open Toolbox, and Annie's Tool Notes"
when: "Install packs, model licenses, commercial swaps, tool updates, tool-notes, external tools"
tags: [animotion, doctor, models, licenses, commercial, updates, tool-notes, providers]
related: [animotion/workflow-and-tiers, animotion/ideation-and-lookdev, animotion/audio-lighting-and-qa]
---

# Local Packs, Model Licenses, Open Toolbox, and Annie's Tool Notes

No model weights ship in the repository; every download is opt-in via `doctor.py --install`, and users confirm and own license compliance for any downloaded weights.

- **Local packs & commercial swaps:** `core` (MIT `BiRefNet` matting, `Depth-Anything-V2-Base-hf` default with Apache-2.0 `Depth-Anything-V2-Small-hf` swap via `depth.py --model`, Apache-2.0 `Kokoro-82M` + MIT `faster-whisper`), optional `cleanplate` (Apache-2.0 LaMa / built-in OpenCV), `lighting` (Apache-2.0 Marigold-Normals / built-in depth-grad), and `audio-fx` (`AudioLDM2` / BYO royalty-free WAVs).
- **Open toolbox:** bundled scripts, packs, and runtime modules are a tested starting kit, not a closed wall. Annie can research and suggest alternative open models, libraries, shaders, or external apps (image/voice/music/foley tools, vector/mesh utilities, color/audio tools) whenever your medium, hardware, or licensing needs call for it — always keeping new installs or services opt-in.
- **Updates & living notes:** run `doctor.py --json --check-updates` to check for newer tool releases and version changes. Annie reads and maintains machine-local notes at `~/.local/share/bmad-animotion/tool-notes.md` (next to `config.json`, surviving skill updates) so she retains adopted external tools, newly discovered CLI flags/features after updates, and hardware quirks.
