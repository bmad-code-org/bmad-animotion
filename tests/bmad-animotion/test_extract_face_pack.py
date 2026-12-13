"""Unit tests for skills/bmad-animotion/scripts/extract_face_pack.py."""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import cv2
    import numpy as np
    import extract_face_pack  # noqa: E402

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


@unittest.skipUnless(HAS_DEPS, "requires opencv-python-headless and numpy")
class TestExtractFacePack(unittest.TestCase):
    def test_make_feathered_ellipse_patch_has_opaque_center_and_transparent_corners(self) -> None:
        bgr = np.full((120, 120, 3), 180, dtype=np.uint8)
        bgra, bbox = extract_face_pack.make_feathered_ellipse_patch(bgr, 60.0, 60.0, 20.0, 15.0)
        h, w = bgra.shape[:2]
        self.assertEqual(int(bgra[h // 2, w // 2, 3]), 255)
        self.assertEqual(int(bgra[0, 0, 3]), 0)
        self.assertEqual(len(bbox), 4)

    def test_unaligned_flat_image_fails_nonzero_without_allow_unaligned(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            # Zero-gradient constant plate cannot converge in ECC.
            flat = np.full((120, 120, 3), 128, dtype=np.uint8)
            ref_p = td_p / "ref.png"
            grid_p = td_p / "grid.png"
            cv2.imwrite(str(ref_p), flat)
            cv2.imwrite(str(grid_p), flat)
            out_buf = io.StringIO()
            with redirect_stdout(out_buf), redirect_stderr(io.StringIO()):
                rc = extract_face_pack.main(
                    [
                        "--ref-plate",
                        str(ref_p),
                        "--grid-image",
                        str(grid_p),
                        "--head-crop",
                        "0,0,120,120",
                        "--patch-ellipse",
                        "60,60,20,15",
                        "--grid",
                        "1x1",
                        "--names",
                        "state0",
                        "--out-dir",
                        str(td_p / "out"),
                        "--qa-sheet",
                        str(td_p / "qa.jpg"),
                        "--json",
                    ]
                )
            self.assertEqual(rc, 1)
            rep = json.loads(out_buf.getvalue())
            self.assertFalse(rep["ok"])
            self.assertFalse(rep["patches"]["state0"]["aligned"])


if __name__ == "__main__":
    unittest.main()
