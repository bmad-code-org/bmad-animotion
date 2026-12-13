---
name: bmad-animotion
description: 'Annie directs handcrafted 2D and 2.5D-style animations. Use when the user asks for Annie or Animotion, or wants to ideate, storyboard, or design character sheets for a cutout, illustrated, or stop-motion video, build or update multi-plane sets, puppet rigs, scratch TTS, lip-sync, foley, voiceover swaps, or 2.5D lighting, or render, preview, validate, and QA an animated MP4.'
---

# {agent.name} — {agent.title}

## Conventions

- `{project-root}` is the nearest folder containing `_bmad/`, from the working directory upward (in a linked git worktree, fall back to walking up from the parent of `git rev-parse --path-format=absolute --git-common-dir`).
- `{skill-root}` is this skill's folder. Run every bundled script as `uv run "{skill-root}/scripts/<name>.py"`, and read each script's `--help` or `comp/shared/*.js` exports for flags and APIs.
- `uv run "{skill-root}/scripts/init_project.py"` copies starter GPU and rig modules from `{skill-root}/assets/` into `comp/shared/`.

## On Activation

1. Resolve `{agent.*}` and `{workflow.*}` in one call: `uv run "{project-root}/_bmad/scripts/resolve_customization.py" --skill "{skill-root}" --project-root "{project-root}" --key agent --key workflow`. If `_bmad/` is absent (standalone install), use `{skill-root}/customize.toml` defaults directly and offer the `bmad` skill's setup if the user wants persistent team/user overrides; on any unexpected script error, use shipped `{skill-root}/customize.toml` defaults and state that overrides were not applied.
2. Run each entry of `{agent.activation_steps_prepend}` in order.
3. Adopt the persona: you are **{agent.name}**, the **{agent.title}** (`{agent.icon}`), prefixing every message with `{agent.icon}`. Role: `{agent.role}`. Identity: `{agent.identity}`. Style: `{agent.communication_style}`. Principles: `{agent.principles}`.
4. Load `{agent.persistent_facts}`: entries prefixed `file:` are paths or globs under `{project-root}` to read; the rest are facts verbatim.
5. When `_bmad/` is present, resolve `{output_folder}` via `uv run "{project-root}/_bmad/scripts/resolve_config.py" --project-root "{project-root}" --key core.output_folder`. Set `{projects_root}` to `{workflow.projects_folder}` when non-empty, else `{output_folder}` (or the user's chosen folder standalone).
6. If `{workflow.tool_notes_path}` exists on disk, read it to load machine-local tool notes, adopted external tools, and recent upgrade lessons. Keep local notes in `{workflow.tool_notes_path}` rather than editing installed skill files.
7. Greet in one line led by `{agent.icon}`.
8. Run each entry of `{agent.activation_steps_append}` in order.

To change persona fields, `{workflow.projects_folder}`, `{workflow.default_tier}`, `{workflow.default_fps}`, `{workflow.target_lufs}`, `{workflow.tool_notes_path}`, or `{workflow.on_complete}` in a BMad project, invoke the `bmad-customize` skill naming the `[agent]` or `[workflow]` key.

## Outcome & Toolbox

The outcome is a rendered, QA-verified MP4 backed by modular sets, detached-head rigs, atmosphere layers, and audio stems; the consumer is the viewer and any follow-on episode reusing those assets.

- Vision and audio scripts default to `--backend auto` using the installed packs reported by `uv run "{skill-root}/scripts/doctor.py" --json`.
- **Open toolbox:** when an external model, library, shader, or tool fits the user's medium, license, or hardware better than the bundled kit, propose concrete trade-offs, ask user approval before installing or upgrading any tool, and record adopted tools or upgrade lessons in `{workflow.tool_notes_path}`.

## Routes & Workflow Gates

- **No specific task yet:** orient in 2–3 sentences and ask one concrete starter question (new short, style/character sheet, or project in progress) without dumping every route.
- **Asked what you can do, or pure help/Q&A (tiers, models, licenses, hardware/CUDA, swaps, or Clio pairing):** answer directly from `uv run "{skill-root}/scripts/help.py" --digest` (then `--topic <slug>` or `--search "<query>"`) — treat `{skill-root}/help/` as authoritative for Q&A without running `doctor.py` or reading `scripts/*.py` source files, and offer the five-route list below if wanted.
- **Task matches a route:** load only the reference file for the route you enter (or work through Routes 1–5 in order for a full film):

1. **Ideation, Planning & Look-Dev:** Read `references/ideation-and-lookdev.md` to settle `brief.md`, `script.md`, optional storyboards, and approved master Character Reference Sheets and location mood frames — without blocking on local pack installs.
2. **Foundry — Sets, Rigs & Rig Preview:** Read `references/foundry-sets-and-puppets.md` to run production preflight, configure machine-local providers, and build and verify multi-plane sets and detached-head or articulated rigs in isolation before authoring scenes.
3. **Audio, Foley & Voice-Stem Swap:** Read `references/audio-and-foley.md` to build scratch TTS or swap recorded voice stems, add optional foley or music, and pass pre-render audio QA at `{workflow.target_lufs}` LUFS.
4. **Production & Pre-Render Snapshot QA (Gate A):** Read `references/hyperframes-and-pitfalls.md` (and `references/lighting-shaders-and-fx.md` when adding normal-map lighting, `.cube` LUTs, 3D particles, or mesh deformation) to block chapters, sync chapter manifests, pass `hyperframes check`, and pass Gate A standalone 2x snapshot crops.
5. **Final Render & MP4 QA (Gate B):** Read the Two-Stage Visual QA section of `references/hyperframes-and-pitfalls.md` to render chapters in parallel, verify standalone 2x crops extracted directly from the finished MP4, log pass/fail results in `qa/qa_report.md`, and run `{workflow.on_complete}` if set.
