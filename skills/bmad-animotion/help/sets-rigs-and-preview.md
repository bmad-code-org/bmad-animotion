---
title: "Multi-Plane Sets, Modular Rigs, and Interactive Preview"
when: "Sets, cleanplate, depth parallax, puppet rigs, preview_rig, wardrobe swaps"
tags: [animotion, foundry, sets, parallax, cleanplate, rigs, puppets, preview, calibration]
related: [animotion/ideation-and-lookdev, animotion/audio-lighting-and-qa, animotion/workflow-and-tiers]
---

# Multi-Plane Sets, Modular Rigs, and Interactive Preview

Foundry builds and verifies every recurring location and character in isolation before authoring scenes, anchoring every `#dcdcdc` sheet visually to your locked Visual Bible and Character Reference Sheets.

- **Multi-plane living sets:** empty `1920x1080` plates (`bg.png`), erased animated slots (`bg_clean.png`), grayscale depth maps (`bg_depth.png`), optional tangent-space normal maps (`bg_normal.png`), extracted foreground occluders, and measured geometry in `sets.json` verified on a calibration plate.
- **Detached replacement heads:** headless bodies plus ECC-aligned 3x3 replacement head sheets avoid double mouths and cheek seams, with exact alpha-measured boot/sole contact points and optical apertures.
- **Articulated kits & wardrobe reuse:** exploded limb kits with rounded overlap caps, separated feet/paws at ankle pivots, secondary follow-through attachments, and swappable outfits sharing one locked head assembly.
- **Isolated rig verification:** standalone 2x joint and neck proof crops verify seams before authoring scenes, and an interactive browser rig preview lets you test zoom, horizontal flips, expressions, wardrobes, and walk routines live.
