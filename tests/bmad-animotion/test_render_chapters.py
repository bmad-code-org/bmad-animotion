"""Unit tests for skills/bmad-animotion/scripts/render_chapters.py."""
from __future__ import annotations

import io
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import render_chapters  # noqa: E402


class TestRenderChapters(unittest.TestCase):
    def test_stitch_final_fails_when_master_audio_missing_without_allow_silent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td)
            ch_out = proj / "renders" / "chapters"
            ch_out.mkdir(parents=True)
            (ch_out / "ch01_intro.mp4").write_bytes(b"stub")
            tl = {"chapters": [{"id": "ch01_intro", "duration": 2.0}]}
            with self.assertRaises(FileNotFoundError) as ctx:
                render_chapters.stitch_final(proj, tl, proj / "renders" / "final.mp4", allow_silent=False)
            self.assertIn("master_mix.wav", str(ctx.exception))

    def test_stitch_final_writes_posix_concat_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td)
            ch_out = proj / "renders" / "chapters"
            ch_out.mkdir(parents=True)
            (ch_out / "ch01_intro.mp4").write_bytes(b"stub")
            tl = {"chapters": [{"id": "ch01_intro", "duration": 2.0}]}
            out_mp4 = proj / "renders" / "final.mp4"
            def fake_ffmpeg(cmd, **kwargs) -> None:
                pathlib.Path(cmd[-1]).write_bytes(b"mp4")

            with mock.patch.object(render_chapters.subprocess, "check_call", side_effect=fake_ffmpeg) as m_call:
                muxed = render_chapters.stitch_final(proj, tl, out_mp4, allow_silent=True, log_stream=io.StringIO())
            self.assertFalse(muxed)
            self.assertTrue(m_call.called)
            self.assertTrue(out_mp4.is_file())
            concat_text = (ch_out / "concat_list.txt").read_text(encoding="utf-8")
            self.assertNotIn("\\", concat_text)
            self.assertIn("ch01_intro.mp4", concat_text)


if __name__ == "__main__":
    unittest.main()
