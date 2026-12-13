---
title: "Multi-Plane Sets, Modular Rigs, and Interactive Preview"
when: "Sets, cleanplate, depth parallax, puppet rigs, preview_rig, wardrobe swaps"
tags: [animotion, foundry, sets, parallax, cleanplate, rigs, puppets, preview, calibration]
related: [animotion/ideation-and-lookdev, animotion/audio-lighting-and-qa, animotion/workflow-and-tiers]
---

# Multi-Plane Sets, Modular Rigs, and Interactive Preview

Foundry builds and verifies every recurring location and character in isolation before authoring scenes, anchoring every `#dcdcdc` sheet visually to your locked Visual Bible and Character Reference Sheets.

- **Multi-plane living sets:** empty `1920x1080` plates (`bg.png`), erased animated slots (`cleanplate.py`), depth maps (`depth.py`), optional normal maps (`normals.py`), foreground occluders (`segment.py`), and measured geometry in `sets.json` verified via `calibrate_set.py`.
- **Detached replacement heads:** headless bodies plus ECC-aligned 3x3 replacement head sheets (`segment.py --align-heads`) avoid double mouths and cheek seams; `measure_alpha.py` measures exact boot/sole contact points and optical apertures.
- **Articulated kits & wardrobe reuse:** exploded limb kits with rounded overlap caps, separated feet/paws at ankle pivots, secondary follow-through attachments, and swappable outfits sharing one locked head assembly.
- **Isolated rig verification:** run `calibrate_rig.py --mode detached|bones` for standalone 2x joint/neck proof crops, or launch `preview_rig.py --project <dir>` for live browser inspection of zoom, horizontal flips, expressions, wardrobes, and walk routines.
