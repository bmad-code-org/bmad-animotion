"""Unit tests for skills/bmad-animotion/scripts/normals.py."""
from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import cv2  # noqa: F401
    import numpy as np
    from PIL import Image
    import normals  # noqa: E402

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


@unittest.skipUnless(HAS_DEPS, "requires opencv-python-headless, numpy, and pillow")
class TestNormals(unittest.TestCase):
    def test_depth_grad_normals_preserves_shape_and_unit_z_on_flat_plate(self) -> None:
        rgb = Image.new("RGB", (64, 64), (128, 128, 128))
        depth = Image.new("L", (64, 64), 128)
        out = normals.derive_depth_grad_normals(rgb, depth, None)
        self.assertEqual(out.shape, (64, 64, 3))
        # Flat neutral normal is approximately (128, 128, 255).
        self.assertAlmostEqual(int(out[32, 32, 0]), 128, delta=2)
        self.assertAlmostEqual(int(out[32, 32, 1]), 128, delta=2)
        self.assertGreaterEqual(int(out[32, 32, 2]), 250)

    def test_cli_depth_grad_preserves_rgba_alpha_and_emits_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            inp = td_p / "sprite.png"
            out_p = td_p / "sprite_normal.png"
            arr = np.zeros((48, 48, 4), dtype=np.uint8)
            arr[10:38, 10:38] = [180, 140, 100, 255]
            Image.fromarray(arr, "RGBA").save(inp)
            buf = io.StringIO()
            with mock.patch.dict(os.environ, {"ANIMOTION_NO_REEXEC": "1"}):
                with redirect_stdout(buf):
                    rc = normals.main(["--input", str(inp), "--output", str(out_p), "--backend", "depth-grad", "--json"])
            self.assertEqual(rc, 0)
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["backend"], "depth-grad")
            self.assertTrue(rep["has_alpha"])
            with Image.open(out_p) as out_im:
                self.assertEqual(out_im.mode, "RGBA")


if __name__ == "__main__":
    unittest.main()
