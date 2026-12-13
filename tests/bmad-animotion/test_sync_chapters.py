"""Unit tests for skills/bmad-animotion/scripts/sync_chapters.py."""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import sync_chapters  # noqa: E402


class TestSyncChapters(unittest.TestCase):
    def test_scaffold_and_resync_updates_durations_and_copies_manifests(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td)
            (proj / "audio").mkdir(parents=True)
            (proj / "assets" / "sets").mkdir(parents=True)
            (proj / "assets" / "puppets").mkdir(parents=True)
            (proj / "assets" / "sets" / "sets.json").write_text('{"stage": {}}\n', encoding="utf-8")
            (proj / "assets" / "puppets" / "detached_rigs.json").write_text('{"hero": {}}\n', encoding="utf-8")

            tl = {
                "fps": 24,
                "chapters": [{"chapter": 1, "id": "ch01_open", "title": "Opening", "duration": 12.5, "audio_wav": "audio/chapters/ch01_open_mix.wav"}],
            }
            (proj / "audio" / "timeline.json").write_text(json.dumps(tl), encoding="utf-8")

            out = io.StringIO()
            with redirect_stdout(out):
                rc = sync_chapters.main(["--project", str(proj), "--scaffold"])
            self.assertEqual(rc, 0)
            res = json.loads(out.getvalue())
            self.assertTrue(res["ok"])
            html_path = proj / "comp" / "chapters" / "ch01_open" / "index.html"
            html_content = html_path.read_text(encoding="utf-8")
            self.assertIn('data-duration="12.5000"', html_content)
            self.assertNotIn("cdn.jsdelivr.net", html_content)
            self.assertIn("../../shared/gsap.min.js", html_content)
            self.assertFalse(res["gsap_local"])
            self.assertTrue((proj / "comp" / "chapters" / "ch01_open" / "data" / "timeline.json").is_file())
            self.assertTrue((proj / "comp" / "chapters" / "ch01_open" / "data" / "detached_rigs.json").is_file())

            # Local node_modules/gsap is copied into comp/shared/gsap.min.js for offline renders.
            nm_gsap = proj / "node_modules" / "gsap" / "dist" / "gsap.min.js"
            nm_gsap.parent.mkdir(parents=True, exist_ok=True)
            nm_gsap.write_text("/* local gsap */\n", encoding="utf-8")

            # Voice swap changes duration -> resync updates existing HTML in place.
            tl["chapters"][0]["duration"] = 15.25
            tl["fps"] = 30
            (proj / "audio" / "timeline.json").write_text(json.dumps(tl), encoding="utf-8")
            out2 = io.StringIO()
            with redirect_stdout(out2):
                rc2 = sync_chapters.main(["--project", str(proj)])
            self.assertEqual(rc2, 0)
            res2 = json.loads(out2.getvalue())
            self.assertTrue(res2["gsap_local"])
            self.assertTrue((proj / "comp" / "shared" / "gsap.min.js").is_file())
            html_updated = html_path.read_text(encoding="utf-8")
            self.assertIn('data-duration="15.2500"', html_updated)
            self.assertIn('data-fps="30"', html_updated)

    def test_audio_tag_without_id_fails_nonzero(self) -> None:
        html = '<div id="root" data-duration="5" data-fps="24"><audio src="x.wav" data-duration="5"></audio></div>'
        _, errs = sync_chapters.sync_chapter_html(html, duration=8.0, fps=24)
        self.assertTrue(any("missing non-empty id" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
