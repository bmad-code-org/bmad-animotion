![BMad Animotion — Ideate, Plan, Craft & QA 2D/2.5D Animations with Annie](assets/banner.png)

[![Built with BMad v7](https://img.shields.io/badge/Built%20with-BMad%20v7-0f35e0)](https://github.com/bmad-code-org/BMAD-METHOD)
[![Version](https://img.shields.io/badge/version-1.0.0-blue)](.claude-plugin/marketplace.json)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-%3E%3D3.11-blue?logo=python&logoColor=white)](https://www.python.org)
[![Node](https://img.shields.io/badge/node-%3E%3D22-339933?logo=node.js&logoColor=white)](https://nodejs.org)
[![Discord](https://img.shields.io/badge/Discord-Join%20Community-7289da?logo=discord&logoColor=white)](https://discord.gg/gk8jAdXWmj)

> **Fully developed with [BMad v7](https://github.com/bmad-code-org/BMAD-METHOD)** — designed, built, tested, and packaged end to end using BMad Method v7.

## A Love Letter to Handmade Animation Craft

There is a tactile magic to handmade animation that black-box generative video never captures — the stop-motion wonder of Ray Harryhausen's creatures, the cozy 1960s holiday stop-motion classics from Ichiro Komuro and Tadahito Mochinaga, and a century of real studio craft stretching back to Lotte Reiniger's 1926 backlit glass cutout table, Ub Iwerks' 1933 Chevrolet-parts multiplane camera, William Garity's 1937 vertical rig, and George Pal's replacement-head Puppetoons.

Instead of rolling the dice on black-box generative video clips where faces drift and camera angles break between cuts, **BMad Animotion** pairs the ideas of those animation masters with modern video game technology for programmatically controlling character routines — translated into open, local tools you direct from your own machine. By combining still art in any visual style you like — claymation, wood-and-felt puppets, backlit paper cutouts, illustrated gouache, or photographs of your own toys — with local neural models, AI coding agents, and deterministic HTML, Canvas, and WebGL2 code (rendered via [HyperFrames](https://hyperframes.heygen.com)), you keep exact control over every expression, camera glide, and lip-sync beat down to the millisecond.

## Meet Annie, Your Animotion Director

Meet **Annie**, the BMad Animotion Director — ideate, plan, create, update, and QA handcrafted 2D and 2.5D-style animations with zero generative AI video and zero 3D rebuilds.

BMad Animotion is a self-contained Agent Skill, BMad v7-compatible single-skill module (`bmod.toml` + `help/routing.toml` + `roster.toml`), and local production toolchain. It runs **100% standalone** without BMad installed, and also pairs naturally with **BMad Creative** (the v7 evolution of **BMad CIS**, the Creative Intelligence Suite) — automatically plugging into `bmad` help, status, updates, and `bmad-party-mode` so brainstorming, story development, character lore, and scripts flow straight into Annie's animation production pipeline. You supply still art in any medium (generated, illustrated, or photographed), and Annie's pipeline turns those plates and modular parts into calibrated sets, detached-head rigs, articulated mechanisms, audio-first lip-synced dialogue, WebGL2 depth parallax and dynamic normal-map lighting, 3D depth-sorted particles, interactive rig previews, and broadcast-loudness MP4 renders with tight 1:1/2x visual QA.

Every local pack runs free on your own machine and requires explicit user confirmation before downloading; external image generators, studio voices, and custom audio stems are pluggable opt-ins configured once per machine.

### Watch: *Meet Annie* (60s Showcase — Made End-to-End with BMad Animotion)

[![Watch Meet Annie — 1080p Showcase MP4](assets/meet-annie-poster.jpg)](https://github.com/bmad-code-org/bmad-animotion/raw/main/assets/meet-annie-1080p.mp4)

> **[Play / Download 1080p MP4 (`assets/meet-annie-1080p.mp4`, 60s, H.264, -14.0 LUFS)](assets/meet-annie-1080p.mp4)** — directed, rigged (8 poses, 9 ECC-locked replacement heads, behind-body scarf tail, clean-chassis Pip the owl + Barnaby the lantern moth), lit with `Depth-Anything-V2` parallax and `Marigold-Normals`, voiced with ElevenLabs `eleven_v4` + studio foley, and verified through cold-context Foundry, Gate A, and Gate B visual QA (`obsessive` tier).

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

Pair with **BMad Creative / CIS** (installs BMad Core Tools, Creative, and Animotion together for brainstorming, storytelling, party mode, and 2D/2.5D animation):

```bash
npx skills add bmad-code-org/BMAD-METHOD/skills/core-tools --skill '*' \
  && npx skills add bmad-code-org/BMAD-METHOD/skills/creative --skill '*' \
  && npx skills add bmad-code-org/bmad-animotion
```

> Prefer the classic standalone [BMad CIS](https://github.com/bmad-code-org/bmad-module-creative-intelligence-suite) suite instead of v7 Creative? Run:
> `npx skills add bmad-code-org/BMAD-METHOD --skill bmad && npx skills add bmad-code-org/bmad-module-creative-intelligence-suite && npx skills add bmad-code-org/bmad-animotion`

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

After installing the skill, open your AI coding agent in a project folder and ask for **Annie** or **Animotion** (for example, *"Talk to Annie to make a stop-motion short film"*), or invoke `/bmad-animotion`.

On activation, Annie runs a fast, zero-download `doctor.py --status` check to acknowledge any packs already installed on your machine and — if you haven't set up yet — offers a quick one-shot setup for your preferred default resolution (`1080p`, `4K`, vertical, etc.), Craft Tier, FPS, and creative providers. Before entering Foundry, `doctor.py --check-updates` probes your CPU cores, RAM/VRAM, PyTorch accelerator (`mps`, `cuda`, or `cpu`), FFmpeg hardware encoder (`videotoolbox`, `nvenc`, or `vaapi`), and available tool updates. Standalone preferences, providers, and hardware settings all persist in `~/.local/share/bmad-animotion/config.json` (no `_bmad/` required), and Annie's living tool notes (adopted external tools, newly discovered CLI flags after upgrades, and machine quirks) live beside it in `~/.local/share/bmad-animotion/tool-notes.md` so they persist cleanly across skill updates.

You can also invoke the core CLIs directly with `uv run` (PEP 723 headers resolve dependencies automatically):

```bash
# Check hardware profile, installed packs, active backends, and available tool updates
uv run skills/bmad-animotion/scripts/doctor.py --check-updates

# Install core local models (MIT BiRefNet matting, Depth-Anything-V2-Base, Kokoro TTS, faster-whisper)
uv run skills/bmad-animotion/scripts/doctor.py --install --pack core

# Optional: add all local AI packs (LaMa clean-plating, Marigold normals, AudioLDM2 foley)
uv run skills/bmad-animotion/scripts/doctor.py --install --pack all

# Scaffold a new film project anywhere on disk
uv run skills/bmad-animotion/scripts/init_project.py --dir ./my-film --title "My Short Film" --tier living --fps 24

# Launch the local browser Rig & Routine Inspector (auto-discovers assets/puppets/*.json)
uv run skills/bmad-animotion/scripts/preview_rig.py --project ./my-film --port 8765

# Sync chapter HTML durations and local data/ manifests from audio/timeline.json
uv run skills/bmad-animotion/scripts/sync_chapters.py --project ./my-film --scaffold

# Render all chapters in parallel using hardware-tuned defaults and stitch the final MP4
uv run skills/bmad-animotion/scripts/render_chapters.py --project ./my-film
```

## How the Pipeline Works

Production flows cleanly from creative ideation through hard quality gates so defects are caught before expensive full renders:

1. **Creative Ideation & Look-Dev (Optional Entry):** Collaborate with Annie on concept, handmade visual style, lighting bible (`brief.md`), beat outline/script (`script.md`), and approved master Character Reference Sheets and key location mood frames before building rigs.
2. **Setup & Project Scaffold:** Hardware profiling via `doctor.py`, one-time creative provider selection, and folder/runtime scaffolding via `init_project.py` (returning sessions resume from `brief.md`).
3. **Foundry Gate (Sets, Rigs & Audio):** Build reusable multi-plane sets with depth maps, clean-plated animated slots, optional surface normal maps, detached replacement-head character rigs, articulated mechanisms, and audio-first timing stems. Verify every asset in isolation with `measure_alpha.py`, `calibrate_set.py`, `calibrate_rig.py --mode detached|bones`, `preview_rig.py`, and `qa_audio.py` before writing scenes.
4. **Production & Pre-Render Snapshot Gate (Gate A):** Write per-chapter blocking plans, sync HTML/data manifests via `sync_chapters.py`, pass `hyperframes check`, sample active viseme/blink and wide-plate timestamps via `sample_qa_timestamps.py`, extract standalone full-frame wide plates (`wide/*.jpg`) and 2x detail crops (`singles/*.jpg`) via `qa_inspect.py --frames-dir --save-singles --upscale 2`, and pass mandatory cold-context fresh-subagent QA (`references/visual-qa.md`) before rendering video (automatically re-running a fresh reviewer after any change).
5. **Parallel Render & Final MP4 QA Gate (Gate B):** Render chapters concurrently with `render_chapters.py`, master unified broadcast audio (`-14.0 LUFS` default or custom `--target-lufs`, `<= -1.0 dBTP`, `<= 0.05s` A/V drift), and pass mandatory cold-context fresh-subagent QA (`references/visual-qa.md`) across both standalone full-frame wide plates (`wide/*.jpg`) and 2x detail crops (`singles/*.jpg`) extracted directly from the finished MP4.

## Craft and Atmosphere Tiers

Pick a target tier before entering Foundry (overridable per character or per scene, or upgraded later in a modular polish pass after story lock):

| Tier | What it builds |
| --- | --- |
| `minimal` | Fast story-lock draft: core acting poses, essential speech and blink replacement heads, clean base lighting, and quiet backgrounds. |
| `living` | Warm believable world: expanded expression and reaction heads, secondary follow-through, clean-plated environmental slots, and subtle layered ambient motion. |
| `cinematic` | Rich multi-layered storytelling: deep expression libraries, articulated locomotion or mechanisms, wardrobe reuse, dynamic normal-map lighting, 3D depth-sorted particles, and `.cube` LUT color grading. |
| `obsessive` | Creatively over-the-top artisan craft: proactively invents 5–10 handcrafted surprise-and-delight details per scene (multi-pose acting, reactive background critters, working miniature mechanisms, physical follow-through, dynamic light/weather interplay, and playful world easter eggs) subordinate to the story beat — zero sterile placeholder UI. |

## Modular Local Packs, Model Licenses & Commercial Swaps

Every local script defaults to `--backend auto` and uses the strongest installed pack on your machine. **No model weights are bundled in this repository** — every download requires explicit user confirmation via `doctor.py --install`, and you are responsible for complying with the license of any third-party model weights you choose to download and use.

| Pack | Local Model / Tool | Model License | Approx. Size | Zero-Download Fallback / Commercial-Friendly Swap | Used For |
| --- | --- | --- | --- | --- | --- |
| `core` | `ZhengPeng7/BiRefNet` | **MIT** | ~900 MB | — | Background matting, 2x2/3x3 slicing, ECC head locking |
| `core` | `depth-anything/Depth-Anything-V2-Base-hf` | **CC-BY-NC-4.0** *(non-commercial)* | ~390 MB | Swap to `depth-anything/Depth-Anything-V2-Small-hf` (**Apache 2.0**) via `depth.py --model depth-anything/Depth-Anything-V2-Small-hf` | 2.5D depth maps for WebGL2 parallax |
| `core` | `Kokoro-82M` (`mlx-audio` on Apple Silicon / `kokoro` elsewhere) + `faster-whisper` | **Apache 2.0** + **MIT** | ~300 MB | Swap finished stems with recorded human or licensed studio WAVs in `audio/stems/` | Scratch TTS dialogue and word-level lip-sync alignment |
| `cleanplate` | TorchScript `big-lama.pt` (LaMa) | **Apache 2.0** | ~220 MB | Grain-matched OpenCV Navier-Stokes (built-in) | Erasing static baked art behind animated set/prop slots |
| `lighting` | `prs-eth/marigold-normals-lcm-v0-1` | **Apache 2.0** | ~3.5 GB | Depth-gradient + micro-relief normals (built-in) | Dynamic colored 2D point lights wrapping physically around flat art |
| `audio-fx` | `cvssp/audioldm2` | **CC-BY-NC-SA-4.0** *(non-commercial)* | ~2.8 GB | Drop royalty-free / CC0 WAVs (or host-media audio) directly into `audio/sfx/` | Local AI ambient room beds and bespoke foley hits |

## Pluggable Creative Providers

BMad Animotion never locks you into one generator or paid service. Configure your preferred lanes once via `uv run skills/bmad-animotion/scripts/doctor.py --configure`:

- **Still art and sprites:** host agent image tool or connected image MCP (`host-agent`), local generator endpoint or CLI (`local-comfyui` / `local-cli`), or bring-your-own illustrated or photographed sheets (`byo-manual`).
- **Dialogue and narration:** `$0` local Kokoro draft voices (`local-kokoro`), swapped cleanly for recorded actor stems or studio TTS (`byo-stems` / `external-tts`) by filename without touching animation code.
- **Music and SFX:** local music generators (`local-acestep`), optional local AI foley (`local-ai` via AudioLDM2), host media tools (`host-media`), or user-supplied royalty-free WAVs (`byo-audio`).

## Supported Platforms

| Platform | Status | Notes |
| --- | --- | --- |
| macOS (Apple Silicon) | Reference platform | Tested end to end with MPS acceleration, `mlx-audio` Kokoro TTS, and `h264_videotoolbox` hardware encoding. |
| Linux (NVIDIA CUDA / CPU) | Supported | Auto-selects CUDA PyTorch (`--torch-backend auto`), probes VRAM via `nvidia-smi`, enables low-VRAM diffusion offload on <=12 GB cards, and uses PyTorch `kokoro` + `h264_nvenc` / `h264_vaapi` (`libx264` fallback). |
| Windows (NVIDIA CUDA / CPU) | Supported | Auto-selects CUDA PyTorch (`--torch-backend auto`), uses Windows-safe venv dispatch, `.cmd` resolution, POSIX FFmpeg concat paths, `nvidia-smi` VRAM probing, low-VRAM CUDA offload, and hardware encoder probing (`libx264` fallback). |

## What Is Inside

All skill instructions, BMad module metadata, references, scripts, and GPU runtime modules live under [skills/bmad-animotion](skills/bmad-animotion):

| Path | Role |
| --- | --- |
| [SKILL.md](skills/bmad-animotion/SKILL.md) | Annie's persona, core principles, activation & saved-settings check, open-toolbox rule, and route map. |
| [bmod.toml](skills/bmad-animotion/bmod.toml), [help/](skills/bmad-animotion/help/), [roster.toml](skills/bmad-animotion/roster.toml) | Optional BMad v7 single-skill module metadata: discovery, topic help docs (`help/*.md` + `routing.toml`), update checks, and Annie's party-mode roster entry (inert for standalone installs). |
| [references/ideation-and-lookdev.md](skills/bmad-animotion/references/ideation-and-lookdev.md) | Adaptive creative ideation, Visual Bible (`brief.md`), beat outlines/storyboards, and master Character Reference Sheets & location look-dev. |
| [references/foundry-sets-and-puppets.md](skills/bmad-animotion/references/foundry-sets-and-puppets.md) | Detached-head rigging, articulated parts, clean-plating, alpha measurement, and Foundry calibration gates. |
| [references/lighting-shaders-and-fx.md](skills/bmad-animotion/references/lighting-shaders-and-fx.md) | WebGL2 normal-map lighting, `.cube` 3D LUTs, halation, gate-weave, Three.js 3D particles, and 2D mesh deformation. |
| [references/audio-and-foley.md](skills/bmad-animotion/references/audio-and-foley.md) | Audio-first TTS, `faster-whisper` word alignment, speech ducking, local AI foley, voice swaps, and pre-render audio QA. |
| [references/hyperframes-and-pitfalls.md](skills/bmad-animotion/references/hyperframes-and-pitfalls.md) | Blocking laws, HyperFrames determinism, 2.5D overlay lock, and Two-Stage Visual QA (Gate A snapshots + Gate B MP4). |
| [scripts/](skills/bmad-animotion/scripts/) | PEP 723 CLI tools: `doctor.py`, `init_project.py`, `segment.py`, `depth.py`, `cleanplate.py`, `normals.py`, `measure_alpha.py`, `extract_face_pack.py`, `build_audio.py`, `sfx.py`, `calibrate_set.py`, `calibrate_rig.py`, `preview_rig.py`, `sync_chapters.py`, `sample_qa_timestamps.py`, `render_chapters.py`, `qa_audio.py`, `qa_inspect.py`. |
| [assets/](skills/bmad-animotion/assets/) | Seek-safe drop-in ESM runtime modules copied into `comp/shared/`: `webgl-25d.js`, `three-stage.js`, `mesh-deform.js`, `utils.js`, and `rigs.js`. |
| [tests/bmad-animotion/](tests/bmad-animotion/) & [evals/bmad-animotion/triggers.json](evals/bmad-animotion/triggers.json) | `unittest` script test suite and trigger evaluation cases. |

## Community

- [Discord](https://discord.gg/gk8jAdXWmj)
- [YouTube](https://www.youtube.com/@BMadCode)
- [X (Twitter)](https://x.com/BMadCode)
- [Website](https://bmadcode.com/)

## Support BMad

BMad projects are free and open source. Star this repository or [buy BMad a coffee](https://buymeacoffee.com/bmad) if it saves you time.

## License

Apache License 2.0. See [LICENSE](LICENSE) and [TRADEMARK.md](TRADEMARK.md).
