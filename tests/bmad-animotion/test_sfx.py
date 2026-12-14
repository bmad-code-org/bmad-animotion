"""Unit tests for skills/bmad-animotion/scripts/sfx.py."""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import sfx  # noqa: E402

try:
    import numpy as np
    import soundfile as sf

    HAS_AUDIO_DEPS = True
except ImportError:
    HAS_AUDIO_DEPS = False


class TestSfx(unittest.TestCase):
    def test_no_keyword_prompt_classifier_exists(self) -> None:
        self.assertFalse(hasattr(sfx, "infer_preset_from_prompt"))

    @unittest.skipUnless(HAS_AUDIO_DEPS, "requires numpy and soundfile")
    def test_save_stereo_48k_normalizes_and_writes_stereo_wav(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_p = pathlib.Path(td) / "hit.wav"
            mono = np.sin(np.linspace(0, 40, 4800, dtype=np.float32)) * 0.25
            sfx._save_stereo_48k(mono, 48000, out_p, peak_level=0.72)
            data, sr = sf.read(str(out_p))
            self.assertEqual(sr, 48000)
            self.assertEqual(data.shape, (4800, 2))
            self.assertAlmostEqual(float(np.max(np.abs(data))), 0.72, delta=0.02)

    @unittest.skipUnless(HAS_AUDIO_DEPS, "requires numpy and soundfile")
    def test_save_stereo_48k_rejects_nan_and_silent_audio(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_p = pathlib.Path(td) / "bad.wav"
            with self.assertRaises(RuntimeError):
                sfx._save_stereo_48k(np.array([0.0, np.nan, 0.1], dtype=np.float32), 48000, out_p)
            with self.assertRaises(RuntimeError):
                sfx._save_stereo_48k(np.zeros(4800, dtype=np.float32), 48000, out_p)

    def test_missing_diffusers_exits_nonzero_with_install_hint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_p = pathlib.Path(td) / "hearth.wav"
            with (
                mock.patch.dict(os.environ, {"ANIMOTION_NO_REEXEC": "1"}),
                mock.patch.object(sfx.importlib.util, "find_spec", return_value=None),
            ):
                with self.assertRaises(SystemExit) as ctx:
                    sfx.main(["--prompt", "crackling fireplace", "--out", str(out_p)])
            self.assertIn("--pack audio-fx", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
