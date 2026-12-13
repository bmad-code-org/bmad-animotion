"""Unit tests for skills/bmad-animotion/scripts/sample_qa_timestamps.py."""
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

import sample_qa_timestamps  # noqa: E402


class TestSampleQaTimestamps(unittest.TestCase):
    def test_samples_all_visemes_blink_and_wide_frames(self) -> None:
        tl = {
            "fps": 24,
            "viseme_hz": 30,
            "chapters": [
                {
                    "id": "ch01_intro",
                    "global_start": 0.0,
                    "duration": 6.0,
                    "cues": [
                        {
                            "id": "00_annie",
                            "speaker": "annie",
                            "local_start": 1.0,
                            "global_start": 1.0,
                            "duration": 3.0,
                            "visemes30": ["closed", "mid", "wide", "o", "wide"],
                            "rms30": [0.05, 0.4, 0.75, 0.82, 0.91],
                        }
                    ],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            tl_p = pathlib.Path(td) / "timeline.json"
            out_p = pathlib.Path(td) / "qa_targets.json"
            tl_p.write_text(json.dumps(tl), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = sample_qa_timestamps.main(["--timeline", str(tl_p), "--out", str(out_p)])
            self.assertEqual(rc, 0)
            res = json.loads(buf.getvalue())
            self.assertEqual(len(res["wide_samples"]), 3)
            self.assertEqual(len(res["speech_samples"]), 1)
            states = {s["viseme"]: s for s in res["speech_samples"][0]["states"]}
            self.assertEqual(set(states.keys()), {"closed", "mid", "wide", "o", "blink"})
            self.assertEqual(res["speech_samples"][0]["missing_visemes"], [])
            self.assertTrue(out_p.is_file())


if __name__ == "__main__":
    unittest.main()
