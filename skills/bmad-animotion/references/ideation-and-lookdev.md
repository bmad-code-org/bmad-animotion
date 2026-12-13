# Creative Ideation, Planning, and Look-Dev

Meet the user wherever they start — a rough spark, an existing story or script (including work drafted with BMad Creative / Clio), style inspirations, or photos of real handmade crafts and toys. Act as an adaptive creative co-director, not a form: riff on what makes the piece feel alive in handcrafted 2D/2.5D, skip anything already settled, and build only the pre-production pieces that unlock the user's next step.

## 1. Concept, Style Exploration, and Visual Bible (`brief.md`)

Explore lightweight creative options before locking production details. When the user is still choosing a look, offer 2–3 distinct handmade directions (or quick style moodboard frames via their image provider) rather than locking the first idea.

Capture settled choices in `<project>/brief.md` so Foundry and returning sessions never re-ask them:

- **Premise & tone:** story hook, audience, approximate runtime, and emotional feel.
- **Physical medium & lighting bible:** the tactile world (claymation, wood-and-felt puppets, backlit paper cutouts, illustrated gouache, miniature diorama, photographed toys, or hybrid), core color palette, key light direction and temperature, and camera feel. Keeping one shared lighting direction and palette ensures every character sheet and background plate belongs to the same film.
- **Craft & Atmosphere Tier + FPS:** starting tier (`minimal` for fast story-lock drafts, or `living` / `cinematic` / `obsessive`) and frame rate (`24` for cinematic stop-motion feel, `30` for crisp motion).
- **Recurring cast & set economy:** list only the characters, props, and 1–3 reusable locations the piece actually needs. Reusing rich sets across multiple angles and chapters creates stronger visual cohesion than sprawling one-off backgrounds.

## 2. Beat Outline, Storyboards, and Draft Script (`script.md`)

Shape pacing before generating final assets so you never rig poses or sets a cut deletes:

- Draft a short **beat outline** (chapter or scene goals, camera framing, visual gags, and emotional turns). For visual-heavy pieces, optionally sketch rough thumbnail storyboard frames to test composition and sightlines.
- Expand into `<project>/script.md` with spoken dialogue cues (when voiced) and action/audio beats (or pure visual/music cues for silent shorts). Note which assets are meant to carry into future episodes.

## 3. Initial Character Reference Sheets & Location Look-Dev

Before exploding any character into Foundry headless bodies, replacement heads, or limb kits, lock **one approved master Character Reference Sheet per hero** and **one key look-dev frame per recurring location**. Every downstream Foundry sheet uses these approved masters as visual anchors so proportions, materials, and face identity never drift across cuts.

- **Character Reference Sheet:** generate, illustrate, or photograph one clean master plate on flat `#dcdcdc` neutral gray showing the character's full-body neutral stance, signature costume/material details, consistent proportions, and 2–3 signature expressions. Save approved masters under `<project>/raw/concepts/`.
- **Location Look-Dev Frame:** establish one empty mood frame per recurring set showing depth layers (foreground frame, midground stage, far backdrop) and key light sources before painting clean production plates.
- **Rig-friendly design instincts (without restricting style):**
  - Favor clear silhouettes and distinct color/value separation between characters and backgrounds.
  - Give speaking characters a natural collar, scarf, neckline, or mechanical seam so replacement heads seat cleanly without exposed skin seams.
  - Decide early which parts truly need articulated motion (arms, legs, tails, wings, wheels, eyes) versus expressive swaps or gentle follow-through — matching the chosen Craft Tier instead of over-rigging every detail.
- **Source-agnostic creation & open toolbox:** if the user uses `host-agent` or a local image generator, generate concept sheets directly and inspect them together via `read_file` to iterate; if the user is drawing or photographing physical crafts (`byo-manual`), give them a concise shot/sheet checklist (flat neutral lighting, neutral backdrop, consistent distance) and review their drops together. If the user's medium, style, or workflow would benefit from external or specialized tools outside the bundled defaults, research options and propose trade-offs — recording any adopted tool in `~/.local/share/bmad-animotion/tool-notes.md`.

## 4. Clean Stop or Handoff to Production

Some sessions finish happily at a locked `brief.md`, beat outline, and approved Character Reference Sheets — summarize what is ready and stop cleanly if the user is only planning or pitching. When the user is ready to animate, run `doctor.py --json` (if not checked yet), scaffold with `init_project.py` (if new), and carry the locked Visual Bible and approved `<project>/raw/concepts/` sheets straight into Foundry without re-asking settled choices.
