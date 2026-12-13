"""Unit tests for skills/bmad-animotion/scripts/cleanplate.py."""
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
    import cleanplate  # noqa: E402

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


@unittest.skipUnless(HAS_DEPS, "requires opencv-python-headless, numpy, and pillow")
class TestCleanplate(unittest.TestCase):
    def test_build_mask_respects_boxes_and_max_y(self) -> None:
        mask = cleanplate.build_mask(100, 100, None, "10,10,30,50", "", dilate_px=0, max_y=40)
        self.assertEqual(int(mask[20, 20]), 255)
        self.assertEqual(int(mask[45, 20]), 0)

    def test_opencv_cleanplate_cli_emits_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            inp = td_p / "in.png"
            out = td_p / "out.png"
            arr = np.full((64, 64, 3), 120, dtype=np.uint8)
            arr[20:30, 20:30] = [255, 0, 0]
            Image.fromarray(arr, "RGB").save(inp)
            buf = io.StringIO()
            with mock.patch.dict(os.environ, {"ANIMOTION_NO_REEXEC": "1"}):
                with redirect_stdout(buf):
                    rc = cleanplate.main(
                        ["--input", str(inp), "--output", str(out), "--boxes", "20,20,10,10", "--backend", "opencv", "--json"]
                    )
            self.assertEqual(rc, 0)
            self.assertTrue(out.is_file())
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["backend"], "opencv")
            self.assertGreater(rep["masked_pixels"], 0)


if __name__ == "__main__":
    unittest.main()
