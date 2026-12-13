#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Standalone `bmad-animotion` project scaffolder (works cleanly in any empty directory).

Creates the Foundry + Production folder layout, heavy-media `.gitignore`, starter
`brief.md`, `script.md`, `audio_config.json`, and copies reusable GPU/rig runtime modules
(`webgl-25d.js`, `three-stage.js`, `mesh-deform.js`, `utils.js`, `rigs.js`) from `assets/`
into `comp/shared/`.

Example:
  uv run "{skill-root}/scripts/init_project.py" --dir ./my-animated-film --title "My Film" --tier living --fps 24
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import sys

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _env import SKILL_ROOT, ConfigError, load_config  # noqa: E402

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
target_lufs: {target_lufs}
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Scaffold a clean standalone bmad-animotion project.")
    ap.add_argument("--dir", required=True, help="Target project directory.")
    ap.add_argument("--title", default="Untitled Animotion", help="Film title.")
    ap.add_argument("--tier", default="living", choices=["minimal", "living", "cinematic", "obsessive"])
    ap.add_argument("--fps", type=int, default=None, choices=[24, 30, 60], help="Project FPS (default: saved default_fps or 24).")
    ap.add_argument("--target-lufs", type=float, default=-14.0, help="Target integrated loudness in LUFS (default -14.0).")
    ap.add_argument("--json", action="store_true", help="Emit clean JSON summary on stdout.")
    args = ap.parse_args(argv)

    default_fps = 24
    try:
        cfg = load_config()
        saved_fps = (cfg.get("defaults") or {}).get("fps")
        if saved_fps in (24, 30, 60):
            default_fps = int(saved_fps)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    fps = args.fps if args.fps is not None else default_fps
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

    assets_dir = SKILL_ROOT / "assets"
    copied = []
    if assets_dir.exists():
        for js in sorted(assets_dir.glob("*.js")):
            shutil.copy2(js, proj / "comp" / "shared" / js.name)
            copied.append(js.name)

    created: list[str] = []

    def write_if_missing(rel: str, text: str) -> None:
        p = proj / rel
        if not p.exists():
            p.write_text(text, encoding="utf-8")
            created.append(rel)

    write_if_missing(".gitignore", GITIGNORE)
    write_if_missing(
        "brief.md",
        BRIEF_TEMPLATE.format(title=args.title, slug=slug, tier=args.tier, fps=fps, target_lufs=args.target_lufs),
    )
    write_if_missing("script.md", SCRIPT_TEMPLATE.format(title=args.title, slug=slug, fps=fps))
    write_if_missing(
        "audio_config.json",
        json.dumps(
            {
                "title": args.title,
                "fps": fps,
                "target_lufs": args.target_lufs,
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

    result = {
        "project_dir": str(proj),
        "title": args.title,
        "slug": slug,
        "tier": args.tier,
        "fps": fps,
        "target_lufs": args.target_lufs,
        "created_files": created,
        "copied_runtime_modules": copied,
    }
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Scaffolded bmad-animotion project at {proj}")
        print(f"Copied shared runtime modules: {', '.join(copied) or '(none)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
