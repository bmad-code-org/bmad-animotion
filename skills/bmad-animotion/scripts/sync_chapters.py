#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Sync HyperFrames chapter HTML attributes and local `data/` JSON manifests from `audio/timeline.json`.

Eliminates manual duration editing after scratch TTS or master voice swaps, scaffolds missing chapter
shells when `--scaffold` is passed, validates every `<audio>` tag carries an explicit `id`, and copies
runtime JSON manifests (`timeline.json`, `sets.json`, `assets/puppets/*.json`) into each chapter's
local `data/` folder so `fetch("./data/...")` resolves cleanly inside HyperFrames renders.

Example:
  uv run "{skill-root}/scripts/sync_chapters.py" --project ./my-film --scaffold
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import sys

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _env import SKILL_ROOT  # noqa: E402

CHAPTER_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{title}</title>
  <style>
    html, body, #root {{
      margin: 0;
      padding: 0;
      width: 1920px;
      height: 1080px;
      overflow: hidden;
      background: #140f0b;
    }}
    #stage-webgl {{
      display: block;
      width: 1920px;
      height: 1080px;
    }}
  </style>
  <script src="../../shared/gsap.min.js"></script>
</head>
<body>
  <div id="root" data-composition-id="{comp_id}" data-start="0" data-duration="{duration:.4f}" data-width="1920" data-height="1080" data-fps="{fps}">
    <canvas id="stage-webgl" width="1920" height="1080" data-layout-allow-overflow="true"></canvas>
    <audio id="audio-{comp_id}" class="clip" data-track-index="1" src="{audio_src}" data-start="0" data-duration="{duration:.4f}" data-volume="1.0"></audio>
  </div>
  <script type="module" src="./chapter_boot.js"></script>
</body>
</html>
"""

AUDIO_TAG_RE = re.compile(r"<audio\b[^>]*>", re.IGNORECASE | re.DOTALL)
AUDIO_ID_RE = re.compile(r'\bid\s*=\s*(?:"([^"]+)"|\'([^\']+)\')', re.IGNORECASE)
ROOT_TAG_RE = re.compile(r'<div\b[^>]*\bid\s*=\s*(?:"root"|\'root\')[^>]*>', re.IGNORECASE | re.DOTALL)


def _replace_or_add_attr(tag: str, attr: str, value: str) -> str:
    pat = re.compile(rf'({re.escape(attr)}\s*=\s*)(?:"[^"]*"|\'[^\']*\')', re.IGNORECASE)
    if pat.search(tag):
        return pat.sub(rf'\g<1>"{value}"', tag, count=1)
    return tag[:-1] + f' {attr}="{value}">'


def sync_chapter_html(html_text: str, *, duration: float, fps: int) -> tuple[str, list[str]]:
    """Update `#root` and `<audio>` durations/fps and verify every `<audio>` tag carries an explicit `id`."""
    errors: list[str] = []
    dur_str = f"{duration:.4f}"

    root_m = ROOT_TAG_RE.search(html_text)
    if not root_m:
        errors.append('missing `<div id="root" ...>` composition root')
    else:
        old_root = root_m.group(0)
        new_root = _replace_or_add_attr(old_root, "data-duration", dur_str)
        new_root = _replace_or_add_attr(new_root, "data-fps", str(fps))
        html_text = html_text[: root_m.start()] + new_root + html_text[root_m.end() :]

    def _patch_audio(match: re.Match[str]) -> str:
        tag = match.group(0)
        id_m = AUDIO_ID_RE.search(tag)
        if not id_m or not (id_m.group(1) or id_m.group(2) or "").strip():
            errors.append(f"<audio> tag missing non-empty id attribute: {tag[:80]}")
        return _replace_or_add_attr(tag, "data-duration", dur_str)

    html_text = AUDIO_TAG_RE.sub(_patch_audio, html_text)
    return html_text, errors


def collect_runtime_manifests(project_dir: pathlib.Path) -> list[pathlib.Path]:
    manifests: list[pathlib.Path] = []
    for fixed in (project_dir / "audio" / "timeline.json", project_dir / "assets" / "sets" / "sets.json"):
        if fixed.is_file():
            manifests.append(fixed)
    puppets_dir = project_dir / "assets" / "puppets"
    if puppets_dir.is_dir():
        manifests.extend(sorted(puppets_dir.glob("*.json")))
    return manifests


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sync chapter index.html durations/fps and copy local data/ manifests from timeline.json.")
    ap.add_argument("--project", default=".", help="Project root directory.")
    ap.add_argument("--scaffold", action="store_true", help="Create starter index.html for chapters missing one.")
    ap.add_argument("--no-copy-data", action="store_true", help="Skip copying runtime JSON manifests into chapter data/ folders.")
    args = ap.parse_args(argv)

    project_dir = pathlib.Path(args.project).expanduser().resolve()
    tl_path = project_dir / "audio" / "timeline.json"
    if not tl_path.is_file():
        raise SystemExit(f'Missing {tl_path}; run `uv run "{SKILL_ROOT}/scripts/build_audio.py" --project . --stage align` first.')

    # Ensure offline-deterministic local GSAP bundle in comp/shared/gsap.min.js when node_modules/gsap is installed.
    shared_gsap = project_dir / "comp" / "shared" / "gsap.min.js"
    nm_gsap = project_dir / "node_modules" / "gsap" / "dist" / "gsap.min.js"
    if not shared_gsap.is_file() and nm_gsap.is_file():
        shared_gsap.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(nm_gsap, shared_gsap)
    gsap_local = shared_gsap.is_file()

    tl = json.loads(tl_path.read_text(encoding="utf-8"))
    fps = int(tl.get("fps", 24))
    chapters = tl.get("chapters") or []
    if not chapters:
        raise SystemExit(f"No chapters found in {tl_path}.")

    manifests = [] if args.no_copy_data else collect_runtime_manifests(project_dir)
    synced: list[dict] = []
    errors: list[str] = []

    for ch in chapters:
        ch_id = ch["id"]
        dur = float(ch["duration"])
        ch_dir = project_dir / "comp" / "chapters" / ch_id
        html_path = ch_dir / "index.html"
        scaffolded = False

        if not html_path.is_file():
            if not args.scaffold:
                errors.append(f"{ch_id}: missing {html_path} (pass --scaffold to create starter chapter HTML)")
                continue
            ch_dir.mkdir(parents=True, exist_ok=True)
            audio_rel = f"../../../{ch.get('audio_wav', f'audio/chapters/{ch_id}_mix.wav')}"
            html_text = CHAPTER_HTML_TEMPLATE.format(
                title=ch.get("title", ch_id),
                comp_id=ch_id,
                duration=dur,
                fps=fps,
                audio_src=audio_rel,
            )
            html_path.write_text(html_text, encoding="utf-8")
            scaffolded = True
        else:
            raw_html = html_path.read_text(encoding="utf-8")
            updated_html, ch_errors = sync_chapter_html(raw_html, duration=dur, fps=fps)
            if ch_errors:
                errors.extend(f"{ch_id}: {e}" for e in ch_errors)
            else:
                html_path.write_text(updated_html, encoding="utf-8")

        copied_names: list[str] = []
        if manifests:
            data_dir = ch_dir / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            for mf in manifests:
                shutil.copy2(mf, data_dir / mf.name)
                copied_names.append(mf.name)

        synced.append(
            {
                "chapter_id": ch_id,
                "duration": round(dur, 4),
                "fps": fps,
                "index_html": str(html_path),
                "scaffolded": scaffolded,
                "copied_data": copied_names,
            }
        )

    ok = len(errors) == 0
    payload = {"ok": ok, "project": str(project_dir), "gsap_local": gsap_local, "chapters": synced, "errors": errors}
    if not gsap_local:
        payload["gsap_hint"] = "Install local GSAP (`npm i gsap`) and re-run sync_chapters.py to copy comp/shared/gsap.min.js for offline renders."
    print(json.dumps(payload, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
