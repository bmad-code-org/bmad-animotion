#!/usr/bin/env python3
"""
Standalone `bmad-animotion` project scaffolder (works cleanly in any empty directory!).

Creates the standard Foundry + Production folder layout, heavy-media `.gitignore`, starter
`brief.md`, `script.md`, `audio_config.json`, and copies reusable GPU/rig runtime modules
(`webgl-25d.js`, `three-stage.js`, `mesh-deform.js`, `utils.js`, `rigs.js`) into `comp/shared/`.

Example:
  python3 <SKILL_DIR>/scripts/init_project.py --dir ./my-animated-film --title "My Film" --tier living --fps 24
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil

from _env import SKILL_ROOT

GITIGNORE = """# Heavy rendered video, audio stems, and temporary caches stay off git
raw/
renders/
audio/stems/*.wav
audio/chapters/*.wav
audio/music/*.wav
audio/sfx/*.wav
audio/master_mix*.wav
qa/
.hyperframes/
node_modules/
"""

BRIEF_TEMPLATE = """---
title: "{title}"
slug: {slug}
craft_tier: {tier}
atmosphere_tier: {tier}
fps: {fps}
resolution: 1920x1080
---

# {title}

## Story & Visual Style Bible

- Medium & material palette: (define exact handcrafted medium, surface textures, and lens look)
- Shared lighting bible: (define key light direction/color, rim light direction/color, and ground shadow tone)
- Craft & Atmosphere Tier: `{tier}`

## Recurring Cast & Subjects

- Subject 1: headless body poses + replacement head library (`assets/puppets/...`)

## Recurring Sets & Atmosphere Sockets

- Set 1: empty base plate + depth map + optional normal map + clean-plated animated slots (`assets/sets/sets.json`)
"""

SCRIPT_TEMPLATE = """---
title: "{title}"
slug: {slug}
fps: {fps}
---

# {title}

## Chapter 1: Opening

- `00_narrator` [warm]: Welcome to our first handmade scene.
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Scaffold a clean standalone bmad-animotion project.")
    ap.add_argument("--dir", required=True, help="Target project directory.")
    ap.add_argument("--title", default="Untitled Animotion", help="Film title.")
    ap.add_argument("--tier", default="living", choices=["minimal", "living", "cinematic", "obsessive"])
    ap.add_argument("--fps", type=int, default=24, choices=[24, 30, 60])
    args = ap.parse_args()

    proj = pathlib.Path(args.dir).expanduser().resolve()
    slug = proj.name
    for sub in [
        "raw",
        "assets/sets",
        "assets/puppets",
        "assets/props",
        "assets/atmosphere",
        "assets/fonts",
        "audio/stems",
        "audio/music",
        "audio/sfx",
        "audio/chapters",
        "comp/shared",
        "comp/chapters",
        "renders/chapters",
        "qa",
    ]:
        (proj / sub).mkdir(parents=True, exist_ok=True)

    # Copy reusable runtime JS modules from skill `resources/` into `comp/shared/`
    res_dir = SKILL_ROOT / "resources"
    copied = []
    if res_dir.exists():
        for js in sorted(res_dir.glob("*.js")):
            shutil.copy2(js, proj / "comp" / "shared" / js.name)
            copied.append(js.name)

    def write_if_missing(rel: str, text: str) -> None:
        p = proj / rel
        if not p.exists():
            p.write_text(text, encoding="utf-8")

    write_if_missing(".gitignore", GITIGNORE)
    write_if_missing("brief.md", BRIEF_TEMPLATE.format(title=args.title, slug=slug, tier=args.tier, fps=args.fps))
    write_if_missing("script.md", SCRIPT_TEMPLATE.format(title=args.title, slug=slug, fps=args.fps))
    write_if_missing(
        "audio_config.json",
        json.dumps(
            {
                "title": args.title,
                "fps": args.fps,
                "target_lufs": -14.0,
                "voices": {"narrator": {"voice": "af_heart", "lang_code": "a", "speed": 1.05}},
                "speaker_pan": {"narrator": 0.0},
                "pronunciations": {},
                "extra_pause_after": {},
                "foley_plan": [],
            },
            indent=2,
        )
        + "\n",
    )
    write_if_missing("assets/sets/sets.json", "{}\n")

    print(f"Scaffolded bmad-animotion project at {proj}")
    print(f"Copied shared runtime modules: {', '.join(copied) or '(none yet)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
