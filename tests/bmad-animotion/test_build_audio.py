"""Unit tests for skills/bmad-animotion/scripts/build_audio.py."""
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

import build_audio  # noqa: E402

try:
    import numpy as np
    import soundfile as sf

    HAS_AUDIO_DEPS = True
except ImportError:
    HAS_AUDIO_DEPS = False


class TestBuildAudio(unittest.TestCase):
    def test_parse_script_and_pronunciations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            md = pathlib.Path(td) / "script.md"
            md.write_text(
                "## Chapter 1: Opening\n"
                "- `00_narrator` [warm]: Welcome to `BMad` Animotion.\n"
                "- `01_annie`: Ready on stage!\n",
                encoding="utf-8",
            )
            cues, chapters = build_audio.parse_script(md, {"pronunciations": {"BMad": "Bee Mad"}})
            self.assertEqual(len(cues), 2)
            self.assertEqual(cues[0]["tts_text"], "Welcome to Bee Mad Animotion.")
            self.assertEqual(cues[1]["speaker"], "annie")
            self.assertIn(1, chapters)

    def test_explicit_missing_config_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(SystemExit) as ctx:
                build_audio.load_audio_config(pathlib.Path(td), str(pathlib.Path(td) / "does_not_exist.json"))
            self.assertIn("Audio config not found", str(ctx.exception))

    def test_stats_flag_reports_word_counts_and_wpm_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td)
            (proj / "script.md").write_text(
                "## Chapter 1: Opening\n"
                "- `00_narrator` [warm]: One two three four five six seven eight nine ten.\n",
                encoding="utf-8",
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = build_audio.main(["--project", str(proj), "--stats"])
            self.assertEqual(rc, 0)
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["total_cues"], 1)
            self.assertEqual(rep["total_words"], 10)
            self.assertGreater(rep["est_sec_130wpm"], rep["est_sec_150wpm"])

    @unittest.skipUnless(HAS_AUDIO_DEPS, "requires numpy and soundfile")
    def test_visemes_always_computed_at_30hz(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            wav = pathlib.Path(td) / "stem.wav"
            sr = 48000
            t = np.linspace(0, 1.0, sr, endpoint=False, dtype=np.float32)
            sf.write(str(wav), (np.sin(2 * np.pi * 300 * t) * 0.5).astype(np.float32), sr)
            dur, rms, visemes = build_audio.compute_rms_and_visemes(wav, [{"word": "go", "start": 0.0, "end": 1.0}])
            self.assertAlmostEqual(dur, 1.0, places=2)
            self.assertEqual(len(rms), 30)
            self.assertEqual(len(visemes), 30)
            self.assertIn("o", visemes)

    def test_parse_stages_rejects_unknown_stage(self) -> None:
        self.assertEqual(build_audio.parse_stages("all"), {"tts", "align", "mix"})
        with self.assertRaises(SystemExit):
            build_audio.parse_stages("align,bogus")

    def test_validate_foley_plan_rejects_missing_cue_or_sfx(self) -> None:
        tl = {"chapters": [{"chapter": 1, "cues": [{"id": "00_a"}]}]}
        with self.assertRaises(SystemExit):
            build_audio.validate_foley_plan([{"chapter": 1, "cue": "00_a", "sfx": "missing_bell"}], tl, {})


if __name__ == "__main__":
    unittest.main()
