"""Unit tests for skills/bmad-animotion/scripts/qa_audio.py."""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest
import wave
from contextlib import redirect_stdout

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import numpy as np
    import qa_audio  # noqa: E402

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


def _write_wav(path: pathlib.Path, samples, sr: int = 48000) -> None:
    pcm = np.clip(samples * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


@unittest.skipUnless(HAS_DEPS, "requires numpy")
class TestQaAudio(unittest.TestCase):
    def test_missing_words_and_missing_chapters_dir_fail_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tl_p = pathlib.Path(td) / "timeline.json"
            tl_p.write_text(
                json.dumps({"chapters": [{"id": "ch01", "cues": [{"id": "00_a", "text": "Hello world", "words": []}]}]}),
                encoding="utf-8",
            )
            out = io.StringIO()
            with redirect_stdout(out):
                rc = qa_audio.main(["--timeline", str(tl_p), "--chapters-dir", str(pathlib.Path(td) / "nope")])
            self.assertEqual(rc, 1)
            rep = json.loads(out.getvalue())
            self.assertFalse(rep["all_ok"])
            self.assertFalse(rep["transcript"]["ok"])
            self.assertEqual(rep["transcript"]["missing_words"], ["00_a"])
            self.assertFalse(rep["chapter_mix"]["ok"])

    def test_passing_transcript_and_snr_passes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            ch_dir = td_p / "chapters"
            ch_dir.mkdir()
            sr = 48000
            t = np.linspace(0, 4.0, sr * 4, endpoint=False, dtype=np.float32)
            audio = np.sin(2 * np.pi * 220 * t) * 0.02  # quiet bed (-34 dB)
            audio[sr : sr * 2] += np.sin(2 * np.pi * 440 * t[:sr]) * 0.45  # loud speech (~-7 dB -> SNR > 20 dB)
            _write_wav(ch_dir / "ch01_open_mix.wav", audio, sr)

            tl_p = td_p / "timeline.json"
            tl_p.write_text(
                json.dumps(
                    {
                        "chapters": [
                            {
                                "id": "ch01_open",
                                "cues": [
                                    {
                                        "id": "00_n",
                                        "text": "Welcome to our stage",
                                        "local_start": 1.0,
                                        "local_end": 2.0,
                                        "words": [{"word": w} for w in ("Welcome", "to", "our", "stage")],
                                    }
                                ],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            out = io.StringIO()
            with redirect_stdout(out):
                rc = qa_audio.main(["--timeline", str(tl_p), "--chapters-dir", str(ch_dir)])
            self.assertEqual(rc, 0)
            rep = json.loads(out.getvalue())
            self.assertTrue(rep["all_ok"])
            self.assertTrue(rep["chapter_mix"]["snr_ok"])


if __name__ == "__main__":
    unittest.main()
