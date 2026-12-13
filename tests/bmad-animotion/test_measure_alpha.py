"""Unit tests for skills/bmad-animotion/scripts/measure_alpha.py."""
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

try:
    import numpy as np
    from PIL import Image
    import measure_alpha  # noqa: E402

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


@unittest.skipUnless(HAS_DEPS, "requires numpy and pillow")
class TestMeasureAlpha(unittest.TestCase):
    def test_measure_soles_finds_two_feet(self) -> None:
        alpha = np.zeros((100, 100), dtype=np.uint8)
        alpha[20:70, 30:70] = 255  # torso
        alpha[70:95, 25:40] = 255  # left boot
        alpha[70:92, 60:76] = 255  # recessed right boot
        res = measure_alpha.measure_soles(alpha)
        self.assertEqual(len(res["boots"]), 2)
        self.assertEqual(res["boots"][0][1], 94.0)
        self.assertEqual(res["boots"][1][1], 91.0)
        self.assertEqual(res["feet"][1], 94.0)

    def test_measure_aperture_finds_enclosed_lens_hole(self) -> None:
        alpha = np.zeros((100, 100), dtype=np.uint8)
        yy, xx = np.mgrid[0:100, 0:100]
        dist = np.hypot(xx - 50, yy - 50)
        alpha[(dist <= 35) & (dist >= 18)] = 255  # opaque bezel ring
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "loupe.png"
            rgba = np.zeros((100, 100, 4), dtype=np.uint8)
            rgba[:, :, 3] = alpha
            Image.fromarray(rgba, "RGBA").save(p)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = measure_alpha.main(["--input", str(p), "--mode", "aperture"])
            self.assertEqual(rc, 0)
            res = json.loads(buf.getvalue())
            self.assertAlmostEqual(res["center"][0], 50.0, delta=1.0)
            self.assertAlmostEqual(res["center"][1], 50.0, delta=1.0)
            self.assertAlmostEqual(res["radius"], 17.5, delta=1.5)

    def test_measure_aperture_raises_when_no_hole(self) -> None:
        alpha = np.zeros((40, 40), dtype=np.uint8)
        alpha[10:30, 10:30] = 255
        with self.assertRaises(ValueError):
            measure_alpha.measure_aperture(alpha)


if __name__ == "__main__":
    unittest.main()
