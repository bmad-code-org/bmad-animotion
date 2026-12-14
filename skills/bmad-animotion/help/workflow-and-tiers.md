---
title: "Workflow Routes, Craft Tiers, and Project Resume"
when: "Animotion workflow, craft tiers, standalone vs BMad Creative"
tags: [animotion, annie, workflow, tiers, minimal, living, cinematic, obsessive, standalone]
related: [animotion/ideation-and-lookdev, animotion/sets-rigs-and-preview, animotion/audio-lighting-and-qa, animotion/tools-models-and-swaps]
---

# Workflow Routes, Craft Tiers, and Project Resume

Annie (`bmad-animotion`) directs handcrafted 2D and 2.5D animations through five modular routes — run end to end or jump straight to the route you need:

1. **Ideation, Planning & Look-Dev:** concept, visual style, Visual Bible (`brief.md`), beat outline / `script.md`, and approved Character Reference Sheets.
2. **Foundry:** reusable multi-plane sets, clean-plated slots, detached-head or articulated rigs, and isolated rig verification before authoring scenes.
3. **Audio & Foley:** audio-first scratch TTS (`Kokoro`) or recorded voice stems, word-level lip-sync, optional local foley, and pre-render audio QA.
4. **Production & Gate A QA:** chapter blocking, HTML/data sync, WebGL2/Three.js lighting and FX, and inspecting full-frame wide plates across beats plus standalone 2x detail crops before rendering video.
5. **Parallel Render & Gate B QA:** hardware-tuned parallel chapter renders, broadcast loudness mastering, and full-frame wide plates plus standalone 2x detail crops verified directly from the final MP4.

**Craft & Atmosphere Tiers:** `minimal` (fast story-lock draft) → `living` (expanded expressions and quiet ambient motion) → `cinematic` (multi-pose acting, articulated locomotion or mechanisms, normal-map lighting, 3D particles, LUTs) → `obsessive` (creatively over-the-top artisan craft: 5–10 handcrafted surprise-and-delight details per scene — reactive critters, working mechanisms, multi-pose acting, physical follow-through, and rich light/weather interplay subordinate to the story beat). Draft at `minimal` and upgrade later without redoing blocking.

**Standalone & BMad pairing:** runs standalone with no `_bmad/` required; standalone preferences (default resolution, Craft Tier, FPS, loudness, projects folder, and tool providers) persist in `~/.local/share/bmad-animotion/config.json` via `doctor.py --configure`, and returning sessions resume from `brief.md`. Pairs naturally with BMad Creative (Clio handles stories, lore, and voice scripts; Annie directs animation production and joins `bmad-party-mode`).
