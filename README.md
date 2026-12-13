# BMad Animotion

[![Version](https://img.shields.io/badge/version-1.0.0-blue)](.claude-plugin/marketplace.json)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-blue?logo=python&logoColor=white)](https://www.python.org)
[![Node](https://img.shields.io/badge/node-%3E%3D22-339933?logo=node.js&logoColor=white)](https://nodejs.org)
[![Discord](https://img.shields.io/badge/Discord-Join%20Community-7289da?logo=discord&logoColor=white)](https://discord.gg/gk8jAdXWmj)

Direct and produce 2.5D animated cutout, miniature, stop-motion, or illustrated 2D films in [HyperFrames](https://hyperframes.heygen.com) with zero generative AI video and zero 3D rebuilds.

BMad Animotion is a self-contained Agent Skill and local production toolchain. You supply still art in any medium (generated, illustrated, or photographed), and the pipeline turns those plates and modular parts into calibrated sets, detached-head rigs, articulated mechanisms, audio-first lip-synced dialogue, WebGL2 depth parallax and dynamic normal-map lighting, 3D depth-sorted particles, interactive rig previews, and broadcast-loudness MP4 renders with tight 1:1 visual QA.

Every default runs locally and free with MIT or open-weights models. External image generators, paid voices, and custom studio stems are pluggable opt-ins configured once per machine.

## Install

Requires [Node.js](https://nodejs.org) 22+, [uv](https://docs.astral.sh/uv/) (Python 3.11+), [FFmpeg](https://ffmpeg.org) (with `ffprobe`), and an AI coding tool that supports Agent Skills (Claude Code, OpenAI Codex, Cursor, Antigravity, Gemini CLI, GitHub Copilot CLI, Qwen Code, OpenCode, Windsurf, and others).

### Skills CLI (`npx`, recommended)

Install into the current project:

```bash
npx skills add bmad-code-org/bmad-animotion
```

Install globally for every project on your machine:

```bash
npx skills add bmad-code-org/bmad-animotion -g
```

### Native Plugin Marketplaces

<details>
<summary>Claude Code</summary>

In an active session:

```text
/plugin marketplace add bmad-code-org/bmad-animotion
/plugin install bmad-animotion@bmad-animotion
```

Or from your terminal:

```bash
claude plugin install bmad-animotion --marketplace bmad-code-org/bmad-animotion
```

</details>

<details>
<summary>GitHub Copilot CLI</summary>

```bash
copilot plugin marketplace add bmad-code-org/bmad-animotion
copilot plugin install bmad-animotion@bmad-animotion
```

</details>

<details>
<summary>Qwen Code</summary>

```bash
qwen extensions install bmad-code-org/bmad-animotion:bmad-animotion
```

</details>

<details>
<summary>OpenAI Codex</summary>

```bash
codex plugin marketplace add bmad-code-org/bmad-animotion
```

Then run `/plugins` in Codex CLI or open the plugin browser in the Codex App to install `bmad-animotion`.

</details>

<details>
<summary>Cursor</summary>

Register this repository's `.cursor-plugin/marketplace.json` in Cursor (`Settings -> Plugins / Marketplaces`), or load the cloned repo folder directly as a plugin.

</details>

<details>
<summary>Antigravity</summary>

Clone the repository and install it as a local plugin:

```bash
git clone --depth 1 https://github.com/bmad-code-org/bmad-animotion.git
agy plugin install ./bmad-animotion
```

</details>

## Quick Start

After installing the skill, open your AI coding agent in a project folder and ask for an animated film, or invoke `/bmad-animotion`.

On first run, the agent runs `doctor.py` to detect your CPU cores, RAM/VRAM, PyTorch accelerator (`mps`, `cuda`, or `cpu`), and FFmpeg hardware encoder (`videotoolbox`, `nvenc`, or `vaapi`), saves tuned render defaults to `~/.local/share/bmad-animotion/config.json`, asks one concise setup check for your preferred image, voice, music, and SFX sources, and installs the local model packs you choose.

You can also invoke the core CLIs directly:

```bash
# Check hardware profile, installed packs, and active backends
python3 skills/bmad-animotion/scripts/doctor.py

# Install core local models (MIT BiRefNet matting, Depth-Anything-V2, Kokoro TTS, faster-whisper)
python3 skills/bmad-animotion/scripts/doctor.py --install --pack core

# Optional: add all local AI packs (LaMa clean-plating, Marigold normals, AudioLDM2 foley)
python3 skills/bmad-animotion/scripts/doctor.py --install --pack all

# Scaffold a new film project anywhere on disk
python3 skills/bmad-animotion/scripts/init_project.py --dir ./my-film --title "My Short Film" --tier living --fps 24

# Launch the local browser Rig & Routine Inspector
python3 skills/bmad-animotion/scripts/preview_rig.py --project ./my-film --port 8765

# Render all chapters in parallel using hardware-tuned defaults and stitch the final MP4
python3 skills/bmad-animotion/scripts/render_chapters.py --project ./my-film
```

## How the Pipeline Works

Production runs through four hard gates so defects are caught before expensive full renders:

1. Setup and project scaffold: hardware profiling via `doctor.py`, one-time creative provider selection, and folder/runtime scaffolding via `init_project.py`.
2. Foundry gate (sets, rigs, and audio): build reusable multi-plane sets with depth maps, clean-plated animated slots, optional surface normal maps, detached replacement-head character rigs, articulated mechanisms, and audio-first timing stems. Verify every asset in isolation with `calibrate_set.py`, `calibrate_rig.py`, `preview_rig.py`, and `qa_audio.py` before writing scenes.
3. Production and pre-render snapshot gate: author modular HyperFrames chapters from a per-beat blocking plan, pass `hyperframes check`, and visually inspect standalone zoomed tight crops of speaking states, blinks, facing turns, joint extremes, and VFX anchors before rendering video.
4. Parallel render and final MP4 QA gate: render chapters concurrently with `render_chapters.py`, normalize unified broadcast audio (`-14.0 LUFS`, `<= -1.0 dBTP`, `0.000s` A/V drift), and inspect standalone 2x zoomed crops extracted directly from the finished MP4 via `qa_inspect.py`.

## Craft and Atmosphere Tiers

Pick a target tier before entering Foundry (set globally, overridden per character or per scene, or upgraded later in a modular polish pass after story lock):

| Tier | What it builds |
| --- | --- |
| `minimal` | Fast story-lock draft: core acting poses, essential speech and blink replacement heads, clean base lighting, and quiet backgrounds. |
| `living` | Warm believable world: expanded expression and reaction heads, secondary follow-through, clean-plated environmental slots, and subtle layered ambient motion. |
| `cinematic` | Rich multi-layered storytelling: deep expression libraries, articulated locomotion or mechanisms, wardrobe reuse, dynamic normal-map lighting, 3D depth-sorted particles, and `.cube` LUT color grading. |
| `obsessive` | Feature-artisan miniature density: micro-expressions, independent secondary attachments, multi-part mechanisms, ambient background life, dynamic light and weather interplay, and bespoke world details subordinate to the story beat. |

## Modular Local Packs and Fallbacks

Every local script defaults to `--backend auto` and selects the strongest installed backend automatically, while remaining usable on lighter hardware through zero-download fallbacks:

| Pack | Local AI Backend | Approx. Size | Zero-Download Fallback | Used For |
| --- | --- | --- | --- | --- |
| `core` | `ZhengPeng7/BiRefNet` (MIT) + `Depth-Anything-V2` + `Kokoro` + `faster-whisper` | ~1.5 GB | `RMBG-1.4` matting | Background removal, 3x3 head slicing + ECC locking, 2.5D depth maps, local scratch TTS, word alignment |
| `cleanplate` | TorchScript `big-lama.pt` (LaMa) | ~220 MB | Grain-matched OpenCV Navier-Stokes | Removing baked art behind animated set slots (fires, wheels, screens, swaying props) |
| `lighting` | `prs-eth/marigold-normals-lcm-v0-1` | ~3.5 GB | Depth-gradient + micro-relief normals | Dynamic colored 2D point lights wrapping physically around flat art |
| `audio-fx` | `cvssp/audioldm2` | ~2.8 GB | 10 deterministic 48kHz procedural presets | Local copyright-safe room tone, ambient beds, and bespoke tactile foley |

## Pluggable Creative Providers

BMad Animotion never locks you into one generator or paid service. Configure your preferred lanes once via `doctor.py --configure`:

- Still art and sprites: host agent image tool or connected image MCP (`host-agent`), local generator endpoint or CLI (`local-comfyui` / `local-cli`), or bring-your-own illustrated or photographed sheets (`byo-manual`).
- Dialogue and narration: `$0` local Kokoro draft voices (`local-kokoro`), swapped cleanly for recorded actor stems or studio TTS (`byo-stems` / `external-tts`) by filename without touching animation code.
- Music and SFX: local music generators (`local-acestep` / `local-diffrhythm`), local AI or procedural foley (`local-ai` / `procedural`), host media tools (`host-media`), or user-supplied WAVs (`byo-audio`).

## Supported Platforms

| Platform | Status | Notes |
| --- | --- | --- |
| macOS (Apple Silicon) | Reference platform | Tested end to end with MPS acceleration, `mlx-audio` Kokoro TTS, and `h264_videotoolbox` hardware encoding. |
| Linux (NVIDIA CUDA / CPU) | Supported | Auto-detects CUDA PyTorch acceleration, `kokoro` ONNX/PyTorch TTS, and `h264_nvenc` / `h264_vaapi` encoding with `libx264` fallback. |
| Windows (NVIDIA CUDA / CPU) | Supported | Uses cross-platform Python paths (`~/.local/share/bmad-animotion/`), CUDA/CPU PyTorch, and hardware encoder probing with `libx264` fallback. |

## What Is Inside

All skill instructions, references, scripts, and GPU runtime modules live under [skills/bmad-animotion](skills/bmad-animotion):

| Path | Role |
| --- | --- |
| [SKILL.md](skills/bmad-animotion/SKILL.md) | Skill entry point, workflow gates, capability routing, and core animation invariants. |
| [references/foundry-sets-and-puppets.md](skills/bmad-animotion/references/foundry-sets-and-puppets.md) | Detached-head rigging, Chassis + Slots architecture, craft tiers, clean-plating, and calibration. |
| [references/lighting-shaders-and-fx.md](skills/bmad-animotion/references/lighting-shaders-and-fx.md) | WebGL2 normal-map lighting, `.cube` 3D LUTs, halation, gate-weave, Three.js 3D particles, and 2D mesh deformation. |
| [references/audio-and-foley.md](skills/bmad-animotion/references/audio-and-foley.md) | Audio-first TTS, `faster-whisper` word alignment, speech ducking, foley beds, voice swaps, and broadcast mastering. |
| [references/hyperframes-and-pitfalls.md](skills/bmad-animotion/references/hyperframes-and-pitfalls.md) | Determinism, `hf-seek` contracts, 2.5D anchor locking, facing laws, and anti-blind-spot QA checklist. |
| [scripts/](skills/bmad-animotion/scripts/) | `doctor.py`, `init_project.py`, `segment.py`, `depth.py`, `cleanplate.py`, `normals.py`, `extract_face_pack.py`, `build_audio.py`, `sfx.py`, `calibrate_set.py`, `calibrate_rig.py`, `preview_rig.py`, `render_chapters.py`, `qa_audio.py`, `qa_inspect.py`. |
| [resources/](skills/bmad-animotion/resources/) | Drop-in seek-safe ESM modules: `webgl-25d.js`, `three-stage.js`, `mesh-deform.js`, `utils.js`, and `rigs.js`. |

## Community

- [Discord](https://discord.gg/gk8jAdXWmj)
- [YouTube](https://www.youtube.com/@BMadCode)
- [X (Twitter)](https://x.com/BMadCode)
- [Website](https://bmadcode.com/)

## Support BMad

BMad projects are free and open source. Star this repository or [buy BMad a coffee](https://buymeacoffee.com/bmad) if it saves you time.

## License

MIT. See [LICENSE](LICENSE) and [TRADEMARK.md](TRADEMARK.md).
