# Creative Ideation, Planning, and Look-Dev

Conventions: `{skill-root}` is the `bmad-animotion` skill folder. Defaults come from `{workflow.default_resolution}`, `{workflow.default_tier}`, `{workflow.default_fps}`, `{workflow.target_lufs}`, `{workflow.tool_notes_path}`, and `{projects_root}` (from `~/.local/share/bmad-animotion/config.json` `preferences` standalone, `_bmad/custom/bmad-animotion*.toml` in a BMad project, or `customize.toml` shipped defaults).

Act as an adaptive animation co-director, not a form: meet the user at whatever spark, existing script (including work drafted with BMad Creative), style reference, or craft photos they bring. Offer only the pre-production pieces below that unblock their next decision, skip anything already settled, and stop here if they are only planning or pitching.

## Visual Bible & Craft Tier (`brief.md`)

When visual direction is still open, offer 2–3 distinct handmade style directions (or quick moodboard frames) before locking one. Record settled choices in `<project>/brief.md` so Foundry and returning sessions never re-ask them:

- **Physical medium & lighting bible:** the tactile world (claymation, wood-and-felt puppets, backlit paper cutouts, illustrated gouache, miniature diorama, photographed toys, or hybrid), core palette, key-light direction and temperature, and camera feel — one shared lighting direction and palette keeps every character sheet and set plate belonging to the same film.
- **Resolution, Craft & Atmosphere Tier, and FPS** — before locking `brief.md`, confirm (or let the user override) the film's output **resolution / aspect ratio** (e.g., `1920x1080` 1080p, `3840x2160` 4K, `1080x1920` vertical), **Craft Tier**, and **FPS** against their saved defaults rather than silently assuming `1080p` / `living` (tiers are overridable per subject or scene; draft at `minimal` to lock story and timing, then upgrade in a modular polish pass):
  - `minimal`: core poses, essential speech/blink replacement heads, clean base lighting.
  - `living`: expanded expressions, subtle secondary follow-through, quiet ambient set layers.
  - `cinematic`: multiple distinct hero body poses (`body_<pose>.png`, 2–3 poses/angles), articulated locomotion or mechanisms, wardrobe swaps, multi-plane depth activity, dynamic normal lighting, 3D particles or `.cube` LUTs, and genuine shot-scale/framing variety across beats (never one static pose or flat Canvas2D `roundRect` placeholder cards where handcrafted physical assets belong).
  - `obsessive`: **creatively over-the-top artisan craft** — do not settle for literally executing only what the user asked for. Proactively invent and pitch **5–10 surprise-and-delight handcrafted details per scene** that fit the Visual Bible and elevate the story beat (living background critters reacting to dialogue, working miniature mechanisms, multi-pose hero acting across 2–4 body poses and varied camera framing, light/weather/particle interplay, tactile props with physical follow-through, playful visual gags, foreground depth reveals, and bespoke world easter eggs) — all built as real handcrafted assets, never sterile UI boxes.
- **Recurring cast & set economy:** list the cast, props, and 1–3 reusable sets the piece actually needs rather than sprawling one-off backgrounds.

## Script Review & Optional Storyboarding (`script.md`)

- **Draft and tighten `<project>/script.md`** (or a silent beat sheet for music-driven shorts): trim spoken exposition that an expression or prop can carry, note cast or sets meant to recur across episodes, or invoke the BMad Creative storytelling skill if installed.
- **Check spoken runtime deterministically:** run `uv run "{skill-root}/scripts/build_audio.py" --project <project> --stats` to measure spoken word counts and 130–150 WPM duration bounds per chapter without loading TTS models.
- **Optional rough storyboards:** before rigging or rendering full scenes, offer to lay out key-shot thumbnails under `<project>/raw/storyboards/` to test framing, camera angles, and emotional turns cheaply.

## Master Character Reference Sheets & Location Look-Dev

Before exploding any character into Foundry headless bodies, replacement heads, or limb kits, lock **one approved master Character Reference Sheet per hero** and **one empty depth-layered mood frame per recurring set** under `<project>/raw/concepts/`. Every downstream Foundry sheet anchors to these masters so proportions, materials, and face identity never drift across cuts.

- **Character Reference Sheet:** produce one master plate on flat `#dcdcdc` neutral gray showing the neutral full-body stance, costume/material details, consistent proportions, and 2–3 signature expressions. Use whichever image lane the user prefers: host built-in image tool or MCP (`host-agent`), local ComfyUI API (`local-comfyui`), local generator CLI/server (`local-cli`), or a concise numbered photo/drawing checklist (`byo-manual`).
- **Style & rig-readiness critique:** inspect every candidate Character Sheet and location frame with the user by opening the rendered image directly before locking it. Verify thumbnail silhouette readability, value contrast against the set palette, unified materials, clear expressions at frame scale, a natural collar/scarf/seam for detached replacement heads, and moving parts matched to the Craft Tier.

## Handoff to Production

When the user is ready to animate, run `uv run "{skill-root}/scripts/doctor.py" --json --project "{projects_root}/<slug>" --tool-notes-path "{workflow.tool_notes_path}"` (adding `--probe-local-endpoints` when configuring local image servers or `--check-updates` when checking upstream releases). Scaffold new projects with `uv run "{skill-root}/scripts/init_project.py" --dir "{projects_root}/<slug>" --title "..." --resolution {workflow.default_resolution} --tier {workflow.default_tier} --fps {workflow.default_fps} --target-lufs {workflow.target_lufs}` (using the film's locked values from `brief.md`), then load `references/foundry-sets-and-puppets.md` carrying `brief.md` and approved `<project>/raw/concepts/` sheets directly into Foundry.
