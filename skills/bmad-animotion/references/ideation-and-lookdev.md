# Creative Ideation, Planning, and Look-Dev

Meet the user wherever they start — a rough spark, an existing story or script (including work drafted with BMad Creative / Clio), style inspirations, or photos of real handmade crafts and toys. Act as an adaptive creative co-director, not a form: riff on what makes the piece feel alive in handcrafted 2D/2.5D, skip anything already settled, and build only the pre-production pieces that unlock the user's next step.

## Optional Creative Moves (Offer, Never Force)

When a user arrives with an early idea, briefly suggest the moves below that fit where they are and let them pick or skip freely — nothing here is mandatory ceremony:

- **Style exploration:** test 2–3 distinct handmade looks (moodboard frames or tactile references) before locking a Visual Bible.
- **Script writing & table-read review:** draft, punch up, or critique spoken lines, estimate runtime (~130–150 words/minute), cut exposition that visuals can show instead, or invite Clio when BMad Creative is installed.
- **Rough storyboarding / beat boards:** sketch key-shot thumbnail frames or a fast still-frame beat board before rigging and rendering full scenes so framing, camera moves, and pacing are proven cheaply.
- **Character sheet design & style critique:** create neutral `#dcdcdc` master Character Reference Sheets and review them together for silhouette clarity, palette contrast against the set, neck/collar seam, and expression readability before Foundry.
- **Location look-dev:** paint or test one empty depth-layered mood frame per recurring set.

## 1. Concept, Style Exploration, and Visual Bible (`brief.md`)

Explore lightweight creative options before locking production details. Capture settled choices in `<project>/brief.md` so Foundry and returning sessions never re-ask them:

- **Premise & tone:** story hook, audience, approximate runtime, and emotional feel.
- **Physical medium & lighting bible:** the tactile world (claymation, wood-and-felt puppets, backlit paper cutouts, illustrated gouache, miniature diorama, photographed toys, or hybrid), core color palette, key light direction and temperature, and camera feel. Keeping one shared lighting direction and palette ensures every character sheet and background plate belongs to the same film.
- **Craft & Atmosphere Tier + FPS:** starting tier (`minimal` for fast story-lock drafts, or `living` / `cinematic` / `obsessive`) and frame rate (`24` for cinematic stop-motion feel, `30` for crisp motion).
- **Recurring cast & set economy:** list only the characters, props, and 1–3 reusable locations the piece actually needs. Reusing rich sets across multiple angles and chapters creates stronger visual cohesion than sprawling one-off backgrounds.

## 2. Script Writing, Review, and Optional Storyboarding (`script.md`)

Shape pacing before generating final assets so you never rig poses or sets a cut deletes:

- **Draft & review the script:** help write or tighten `<project>/script.md` (or a silent beat sheet for music-driven shorts). On a review pass, flag over-explained lines that an expression or prop can carry, check spoken word count against target duration, and note which cast or sets will recur in future episodes.
- **Optional storyboard / beat board:** before entering Foundry or full chapter renders, offer to generate or lay out rough key-shot thumbnails (saved under `<project>/raw/storyboards/`) so the user can check shot variety, sightlines, and emotional turns while changes still take seconds.

## 3. Initial Character Reference Sheets, Style Review, and Location Look-Dev

Before exploding any character into Foundry headless bodies, replacement heads, or limb kits, lock **one approved master Character Reference Sheet per hero** and **one key look-dev frame per recurring location**. Every downstream Foundry sheet uses these approved masters as visual anchors so proportions, materials, and face identity never drift across cuts.

- **Character Reference Sheet:** generate, illustrate, or photograph one clean master plate on flat `#dcdcdc` neutral gray showing the character's full-body neutral stance, signature costume/material details, consistent proportions, and 2–3 signature expressions. Save approved masters under `<project>/raw/concepts/`.
- **Active style critique via `read_file`:** inspect every candidate Character Sheet and look-dev frame with the user before locking it — check whether the silhouette reads clearly at thumbnail scale, whether colors separate cleanly from the set palette, whether materials feel unified across characters and locations, and whether expressions land warmly. Offer targeted regenerations or tweaks rather than rubber-stamping the first draft.
- **Location Look-Dev Frame:** establish one empty mood frame per recurring set showing depth layers (foreground frame, midground stage, far backdrop) and key light sources before painting clean production plates.
- **Rig-friendly design instincts (without restricting style):**
  - Favor clear silhouettes and distinct color/value separation between characters and backgrounds.
  - Give speaking characters a natural collar, scarf, neckline, or mechanical seam so replacement heads seat cleanly without exposed skin seams.
  - Decide early which parts truly need articulated motion (arms, legs, tails, wings, wheels, eyes) versus expressive swaps or gentle follow-through — matching the chosen Craft Tier instead of over-rigging every detail.
- **Source-agnostic creation & open toolbox:** if the user uses `host-agent` or a local image generator (`local-comfyui`, Automatic1111/Forge, Draw Things, or `local-cli`), generate concept sheets directly and inspect them together via `read_file` to iterate; if no image generator is configured yet, offer concrete local, MCP, or `byo-manual` options (with a concise photo/drawing checklist for physical crafts). Whenever the user's medium or style would benefit from specialized external tools outside the bundled defaults, research options and propose trade-offs — recording any adopted tool in `~/.local/share/bmad-animotion/tool-notes.md`.

## 4. Clean Stop or Handoff to Production

Some sessions finish happily at a locked `brief.md`, reviewed `script.md`, rough storyboards, and approved Character Reference Sheets — summarize what is ready and stop cleanly if the user is only planning or pitching. When the user is ready to animate, run `doctor.py --json` (if not checked yet), scaffold with `init_project.py` (if new), and carry the locked Visual Bible and approved `<project>/raw/concepts/` sheets straight into Foundry without re-asking settled choices.
