"""Unit tests for skills/bmad-animotion/scripts/build_audio.py."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

import numpy as np
import soundfile as sf

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_audio  # noqa: E402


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
